"""Executes a run: get the UI, compare, store. Used by the web job queue and by the CLI."""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image
from sqlalchemy import delete, text
from sqlmodel import Session, select

from ..models import Capture, Design, Finding, Project, Run, RunEvent, RunScreen, Screen, now
from ..store import Store, UserError, add_capture, latest_capture, latest_design, parse_capture, read_json, screens_of
from . import cases, compare_image, compare_spec, evidence, matching, normalize, pipeline, robolectric
from .device import Device, DeviceError, TestRun
from .figma import FigmaError
from .process import Cancelled, run as run_process
from .repo import RepoConfig
from .workflow import config_of, flags_of, screen_design

log = logging.getLogger("ui_match")
STALE_S = 60  # a run whose program died stops blocking the device after this long
SETTLED = pipeline.SETTLED
EXPECTED = (UserError, DeviceError, FigmaError, normalize.SizeMismatch)


def create_run(s: Session, project: Project, screens: list[Screen], *, kind="compare", source="existing", serial=None,
               build=False, fix_round=0, batch: int | None = None) -> Run:
    if not screens:
        raise UserError("Chưa chọn màn hình nào.")
    if source == "compose" and not serial:
        raise UserError("Chưa chọn thiết bị để chạy kiểm thử Compose.")
    if source == "compose":
        config = config_of(project)
        unknown = [x.name for x in screens if not config or not config.screen(x.name)]
        if unknown:
            raise UserError(f"Chưa khai báo trong screens.yaml: {', '.join(unknown)}.")
    run = Run(project_id=project.id, kind=kind, source=source, serial=serial, build=build, fix_round=fix_round, batch=batch)
    s.add(run)
    s.flush()
    for x in screens:
        s.add(RunScreen(run_id=run.id, screen_id=x.id, name=x.name, pass_percent=project.thresholds["pass_percent"]))
    s.commit()
    return run


def create_batch(s: Session, project: Project, screens: list[Screen], serials: list[str], **options) -> list[Run]:
    """One run per device. They work at the same time and are built once."""
    first = create_run(s, project, screens, serial=serials[0], **options)
    if len(serials) == 1:
        return [first]
    first.batch = first.id
    s.add(first)
    return [first, *(create_run(s, project, screens, serial=x, batch=first.id, **options) for x in serials[1:])]


def execute_all(store: Store, runs: list[Run], echo=None, **options) -> str:
    """Executes the runs next to each other and returns the worst result."""
    def one(run: Run) -> str:
        say = echo and (lambda text: echo(f"[{run.serial}] {text}" if len(runs) > 1 else text))
        return Execution(store, run.id, echo=say, **options).execute()
    with ThreadPoolExecutor(len(runs)) as pool:
        return worst(list(pool.map(one, runs)))


def worst(states: list[str]) -> str:
    return next((x for x in ("RUNNING", "QUEUED", "CANCELLED", "ERROR", "FAIL") if x in states), "PASS")


_repo_locks: dict[str, threading.Lock] = {}
_builds: dict[tuple[str, int], str | None] = {}  # database and batch -> why its build failed, or None


def preview_size(store: Store, s: Session, project: Project, config: RepoConfig) -> tuple[int, int, int]:
    """Width, height (px) and density of the display that Robolectric plays: that of the last device, or else of the design."""
    whole = [x for x in screens_of(s, project.id) if (y := config.screen(x.name)) and not y.component]
    seen = [c for x in whole for c in s.exec(select(Capture).where(Capture.screen_id == x.id, Capture.source == "compose_test").order_by(Capture.id.desc()))
            if c.device != robolectric.NAME]
    if seen:
        last = max(seen, key=lambda c: c.id)
        return last.width_px, last.height_px, last.density_dpi
    dpi = project.density_dpi or 160
    frames = [normalize.frame_dp(read_json(store.design_file(d.id, "json")), dpi) for x in whole if (d := latest_design(s, x.id)) and d.has_spec]
    w, h = max(frames, key=lambda f: f[0] * f[1], default=(1280, 800))
    return round(w * dpi / 160), round(h * dpi / 160), dpi


class Execution:
    def __init__(self, store: Store, run_id: int, device_factory=Device, process=run_process, echo=None):
        self.store, self.run_id = store, run_id
        self._device_factory, self._process, self._echo = device_factory, process, echo
        self._tests: tuple[int, int, str] | None = None  # finished, all, the one that runs
        self._beat = 0.0
        self._behaviour: dict[str, str | None] | None = None  # test: why it did not pass

    # Bookkeeping ------------------------------------------------------------------------------------

    def say(self, message: str, level: str = "info") -> None:
        with self.store.session() as s:
            s.add(RunEvent(run_id=self.run_id, level=level, message=message))
            s.commit()
        if self._echo:
            self._echo(message)

    def tick(self) -> None:
        """Called often while waiting: keeps the device reserved and notices the Stop button."""
        if time.time() - self._beat < 1:
            return
        self._beat = time.time()
        with self.store.session() as s:
            run = s.get(Run, self.run_id)
            run.heartbeat = self._beat
            if self._tests:
                run.tests_done, run.tests_total, run.test_now = self._tests
            s.add(run)
            s.commit()
            if run.cancel:
                raise Cancelled

    def _claim(self) -> None:
        """One run per device, also when the CLI and the web app run at the same time."""
        told = False
        while True:
            with self.store.engine.begin() as c:
                claimed = c.execute(text(
                    "UPDATE run SET status = 'RUNNING', heartbeat = :now WHERE id = :id AND status = 'QUEUED' AND NOT EXISTS "
                    "(SELECT 1 FROM run r WHERE r.serial = run.serial AND r.status = 'RUNNING' AND r.heartbeat > :stale)"),
                    {"now": time.time(), "id": self.run_id, "stale": time.time() - STALE_S}).rowcount
            if claimed:
                return
            with self.store.session() as s:
                if s.get(Run, self.run_id).cancel:
                    raise Cancelled
            if not told:
                self.say("Thiết bị đang bận với lần chạy khác, chờ đến lượt.")
                told = True
            time.sleep(0.5)

    # The run ----------------------------------------------------------------------------------------------

    def execute(self) -> str:
        try:
            self._claim()
            self._execute()
        except Cancelled:
            self._stop_rest("CANCELLED", None)
            self.say("Đã dừng.")
        except EXPECTED as e:
            self._stop_rest("ERROR", str(e))
            self.say(str(e), "error")
        except Exception as e:
            log.exception("Run %s failed", self.run_id)
            self._stop_rest("ERROR", f"Lỗi trong UI Match: {type(e).__name__}: {e}")
            self.say(f"Lỗi trong UI Match: {type(e).__name__}: {e}", "error")
        with self.store.session() as s:
            run = s.get(Run, self.run_id)
            finish(s, run)
            run.finished = now()
            s.add(run)
            s.commit()
            status = run.status
        self.say({"PASS": "Xong: đạt.", "FAIL": "Xong: chưa đạt.", "CANCELLED": "Xong: đã dừng."}.get(status, "Xong: bị lỗi."))
        return status

    def _stop_rest(self, status: str, error: str | None) -> None:
        with self.store.session() as s:
            for rs in s.exec(select(RunScreen).where(RunScreen.run_id == self.run_id, RunScreen.status.in_(("QUEUED", "RUNNING")))):
                rs.status, rs.error = status, error
                s.add(rs)
            s.commit()

    def _execute(self) -> None:
        with self.store.session() as s:
            run = s.get(Run, self.run_id)
            project = s.get(Project, run.project_id)
            config = config_of(project)
            ids = [rs.id for rs in s.exec(select(RunScreen).where(RunScreen.run_id == run.id).order_by(RunScreen.id))]
            if run.kind == "verify":
                names = [rs.name for rs in s.exec(select(RunScreen).where(RunScreen.run_id == run.id))]
                violations = pipeline.integrity(self.store, s, project, config) + cases.problems(project, config, names)
                if violations:
                    self._violation(s, run, violations)
                    self._stop_rest("CANCELLED", "Không chạy, vì có thay đổi trái phép.")
                    return
        code = pipeline.code_hash(config) if config else None

        device = user = None
        if run.serial == robolectric.SERIAL:
            if run.kind == "verify":
                self._gradle(config, f"{config.module}:clean")
            with self.store.session() as s:
                tests = [f"{config.test_class(config.screen(s.get(RunScreen, i).name))}#{s.get(RunScreen, i).name}" for i in ids]
                does = {t: f"{sid}/{r['id']}" for i in ids for sid in [s.get(RunScreen, i).name] for r in cases.behaviour(config, sid) if (t := r["test"])}
                device = robolectric.Robolectric(config, self._gradle, preview_size(self.store, s, project, config), tests, list(does))
            info = device.info()
            with self.store.session() as s:
                row = s.get(Run, self.run_id)
                row.device, row.device_build = info.model, info.build
                s.add(row)
                s.commit()
            user = device.current_user()
        elif run.source == "compose":
            device = self._device_factory(run.serial, tick=self.tick)
            info = device.info()
            with self.store.session() as s:
                row = s.get(Run, self.run_id)
                row.device, row.device_build = info.model, info.build
                s.add(row)
                s.commit()
            user = device.current_user()
            # A clean build must not remove the APK that another device is installing.
            lock = _repo_locks.setdefault(str(config.root), threading.Lock())
            while not lock.acquire(timeout=0.5):
                self.tick()
            try:
                why = None if run.build or run.kind == "verify" else self._outdated(config)
                if why:
                    self.say(why)
                if why or run.build or run.kind == "verify":
                    self._build_once(run, config)
                self._install(config, device)
            finally:
                lock.release()

        for rs_id in ids:
            self.tick()
            self._screen(rs_id, project, config, code, device, user)

        if run.serial == robolectric.SERIAL and does and not device.failed:
            results = self._behaviour = device.behaviour_results()
            self.say(f"Kiểm thử hành vi: {sum(not why for why in results.values())}/{len(results)} đạt")
            with self.store.session() as s:
                if found := [f"Kiểm thử hành vi chưa đạt: {does[test]}, {test}: {why}" for test, why in results.items() if why]:
                    self._violation(s, s.get(Run, self.run_id), found)

        if run.kind == "verify":
            with self.store.session() as s:
                broken = s.exec(select(RunScreen).where(RunScreen.run_id == self.run_id, RunScreen.status == "ERROR")).first()
            if broken:  # the result is certain, and these tests can take many minutes
                self.say("Bỏ qua các kiểm thử có sẵn, vì có màn hình bị lỗi khi chạy. Sửa lỗi đó rồi nghiệm thu lại.")
            elif run.serial == robolectric.SERIAL:
                for task in config.unit_tests:
                    self._gradle(config, task)
            else:
                self._existing_tests(project, config, device, user, names)
            with self.store.session() as s:  # again: a verify takes minutes, and files can change meanwhile
                if violations := pipeline.integrity(self.store, s, s.get(Project, project.id), config):
                    self._violation(s, s.get(Run, self.run_id), violations)
        if config:
            with self.store.session() as s:
                row = s.get(Run, self.run_id)
                row.evidence = evidence.collect(self.store, s, row, s.get(Project, project.id), config, self._behaviour)
                s.add(row)
                s.commit()

    def _violation(self, s: Session, run: Run, found: list[str]) -> None:
        run.violations = [*run.violations, *found]
        s.add(run)
        s.commit()
        for v in found:
            self.say(v, "error")

    def _gradle(self, config: RepoConfig, *tasks: str) -> None:
        self.say(f"Gradle: {' '.join(tasks)}")
        wrapper = ["cmd", "/c", ".\\gradlew.bat"] if os.name == "nt" else ["sh", "gradlew"]
        done = self._process([*wrapper, *tasks, "--console=plain"], timeout=3600, cwd=config.root, tick=self.tick)
        if done.code:
            lines = done.text.splitlines()
            errors = [x for x in lines if x.startswith("e: ")] or lines[next((i for i, x in enumerate(lines) if "went wrong" in x), -15):]
            for x in errors[:20]:
                self.say(x, "error")
            raise UserError("Biên dịch không thành công. Xem nhật ký của lần chạy.")

    def _build_once(self, run: Run, config: RepoConfig) -> None:
        key = (str(self.store.engine.url), run.batch)
        if key in _builds:
            if why := _builds[key]:
                raise UserError(why)
            return
        why = None
        try:
            self._build(config, clean=run.kind == "verify")
        except UserError as e:
            why = str(e)
            raise
        finally:
            if run.batch:
                _builds[key] = why

    def _build(self, config: RepoConfig, clean: bool) -> None:
        m = config.module
        self._gradle(config, *([f"{m}:clean"] if clean else []), f"{m}:assembleDebug", f"{m}:assembleDebugAndroidTest")

    @staticmethod
    def _apks(config: RepoConfig) -> list[tuple[Path, str]]:
        out = config.module_dir / "build" / "outputs" / "apk"
        return [(out / "debug", config.main_source), (out / "androidTest" / "debug", config.test_source)]

    def _outdated(self, config: RepoConfig) -> str | None:
        """Why the APKs cannot be used. A result of an older build would be recorded as a result of the current code."""
        for folder, source in self._apks(config):
            apks = sorted(folder.glob("*.apk"))
            if not apks:
                return f"Chưa có APK trong {folder.relative_to(config.root).as_posix()}. UI Match biên dịch lại."
            if apks[0].stat().st_mtime < max((p.stat().st_mtime for p in (config.root / source).rglob("*.kt")), default=0):
                return f"{apks[0].name} cũ hơn mã trong {source}. UI Match biên dịch lại."
        return None

    def _install(self, config: RepoConfig, device: Device) -> None:
        for folder, _ in self._apks(config):
            apks = sorted(folder.glob("*.apk"))
            if not apks:
                raise UserError(f"Biên dịch xong nhưng không có APK trong {folder.relative_to(config.root).as_posix()}.")
            self.say(f"Cài {apks[0].name}")
            device.install(apks[0])

    def _screen(self, rs_id: int, project: Project, config, code, device, user) -> None:
        with self.store.session() as s:
            rs = s.get(RunScreen, rs_id)
            rs.status, rs.code_hash = "RUNNING", code
            s.add(rs)
            s.commit()
            try:
                screen = s.get(Screen, rs.screen_id)
                design = latest_design(s, screen.id)
                if not design:
                    raise UserError("Chưa có thiết kế cho màn hình này.")
                rs.design_id = design.id
                if device:
                    capture = self._compose_capture(s, screen, project, config, code, device, user)
                else:
                    capture = latest_capture(s, screen.id)
                    if not capture:
                        raise UserError("Chưa có ảnh chụp từ thiết bị cho màn hình này.")
                    rs.code_hash = capture.code_hash
                rs.capture_id = capture.id
                compare_screen(self.store, s, project, s.get(Run, self.run_id), rs, screen, design, capture)
                s.commit()
                self.say(f"{rs.name}: {rs.status}, {compare_spec.percent(rs.passed, rs.total)}% ({rs.passed}/{rs.total})")
            except Cancelled:
                raise
            except Exception as e:  # one broken screen does not stop the others
                s.rollback()
                rs = s.get(RunScreen, rs_id)
                expected = isinstance(e, EXPECTED)
                if not expected:
                    log.exception("Screen %s failed", rs.name)
                rs.status, rs.error = "ERROR", str(e) if expected else f"Lỗi trong UI Match: {type(e).__name__}: {e}"
                s.add(rs)
                s.commit()
                self.say(f"{rs.name}: lỗi. {rs.error}", "error")

    def _compose_capture(self, s: Session, screen: Screen, project: Project, config: RepoConfig, code: str, device: Device, user: str) -> Capture:
        declared = config.screen(screen.name)
        test = f"{config.test_class(declared)}#{screen.name}"
        self.say(f"{screen.name}: chạy {test}")
        s.commit()  # do not hold the database while the test runs
        device.clear_capture(config.package, user, screen.name)
        result: TestRun = device.instrument(f"{config.package}.test", user, **{"class": test})
        if result.crash:  # a slow device can kill the app while it starts; a real crash happens again
            self.say(f"{screen.name}: kiểm thử bị dừng giữa chừng, chạy lại một lần. {result.crash[:200]}", "error")
            result = device.instrument(f"{config.package}.test", user, **{"class": test})
        if result.problems:
            raise DeviceError(f"Kiểm thử không chạy được. {result.problems[0]}")
        if result.crash or result.results.get(test, ("",))[0] != "PASS":
            raise DeviceError(f"Kiểm thử không có kết quả: {result.crash or 'không tìm thấy kiểm thử trong APK, cần biên dịch lại'}")
        png, raw = device.pull_capture(config.package, user, screen.name)
        run = s.get(Run, self.run_id)
        return add_capture(self.store, s, screen, png, parse_capture(raw, screen.name), device=run.device, build=run.device_build, code_hash=code)

    def _existing_tests(self, project: Project, config: RepoConfig, device: Device, user: str, names: list[str]) -> None:
        for task in config.unit_tests:
            self._gradle(config, task)
        self.say("Chạy các kiểm thử có sẵn của kho mã")
        generated = sorted({config.test_class(x) for x in config.screens})
        self._tests, self._beat = (0, len(project.known_tests), ""), 0
        self.tick()
        result = device.instrument(f"{config.package}.test", user, timeout=3600, notClass=",".join(generated),
                                   on_test=lambda *now: setattr(self, "_tests", now))
        self._tests, self._beat = (len(result.results), len(result.results), ""), 0
        self.tick()
        with self.store.session() as s:
            row = s.get(Project, project.id)
            self._behaviour = {t: None if status == "PASS" else why or "kiểm thử bị lỗi" for t, (status, why) in result.results.items()}
            passed = sorted(t for t, (status, _) in result.results.items() if status == "PASS")
            gone = [t for t in row.known_tests if t not in passed and result.results.get(t, ("",))[0] != "FAIL"]
            found = [f"Kiểm thử có sẵn bị lỗi: {p}" for p in result.problems]
            found += [f"Kiểm thử có sẵn đã bị xóa hoặc tắt: {t}" for t in gone]
            found += cases.problems(row, config, names, set(passed))
            if result.crash:
                found.append(f"Kiểm thử có sẵn không chạy hết: {result.crash}")
            self.say(f"Kiểm thử có sẵn: {len(passed)}/{len(result.results)} đạt")
            if found:
                self._violation(s, s.get(Run, self.run_id), found)
            else:
                row.known_tests = passed
                s.add(row)
                s.commit()


# ---- Comparing one screen -----------------------------------------------------------------------------------------

def measure(store: Store, project: Project, screen: Screen, design: Design, capture: Capture, **changed):
    """Both sides at the same scale, what their images say, and the result that counts."""
    thresholds = {**compare_spec.limits(project.thresholds), **changed}
    spec = screen_design(store, project, design)
    data = read_json(store.capture_file(capture.id, "json"))
    d, c = normalize.prepare(normalize.load_rgb(store.design_file(design.id)), spec, normalize.load_rgb(store.capture_file(capture.id)),
                             data, normalize.insets_of(project.insets, spec))
    image = compare_image.compare(d, c, thresholds, screen.masks)
    if spec:
        config = config_of(project)
        lock = config.read_lock()["screens"].get(screen.name, {}).get("elements", {}) if config else {}
        flags = flags_of(screen, spec, lock)
        pairs, free = matching.match(d.elements, c.elements, screen.mapping, {n: e["tag"] for n, e in lock.items()})

        def masked(b: dict) -> bool:
            x, y = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
            return any(m["x"] <= x <= m["x"] + m["w"] and m["y"] <= y <= m["y"] + m["h"] for m in screen.masks)

        def alike(pair: matching.Pair, inside: list[matching.Pair]) -> float | None:
            skip = [(p.design["bounds_dp"], p.capture and p.capture["bounds_dp"]) for p in inside] + [(m, m) for m in screen.masks]
            # The box of a text depends on the font. Of anything else, only the rounding of its bounds is allowed: 2 dp is
            # nothing on a card, but a quarter of a small dot.
            bare = compare_spec.is_bare_text(pair.design)
            slack = thresholds["text_size_dp"] if bare else 1
            return compare_image.alike(d, c, pair.design["bounds_dp"], pair.capture["bounds_dp"], skip, slack, shapes=not bare)

        result = compare_spec.compare(pairs, thresholds, flags,
                                      lambda side, b: normalize.dominant_color(d if side == "design" else c, b), masked, alike,
                                      lambda side, b: normalize.corner_radii(d if side == "design" else c, b),
                                      lambda side, e: normalize.seen_bounds(d if side == "design" else c, e), free)
    else:
        result = image.result
    return d, c, image, result


def look_file(store: Store, rs: RunScreen) -> Path:
    return store.run_file(rs.run_id, rs.id, "look").with_suffix(".json")


def look_of(design, device, width: float, project: Project, screen: Screen, result: compare_spec.Result | None) -> str:
    return json.dumps({**compare_image.likeness(design, device, width, compare_spec.limits(project.thresholds), screen.masks),
                       "good": result.good if result else [], "elements": result.alike if result else {}})


def look(store: Store, s: Session, project: Project, rs: RunScreen) -> dict:
    """What the report draws besides the findings: where the images differ, and the elements that passed.
    Older runs do not have it. It is made from what they kept, and only used if it leads to the result they had."""
    file = look_file(store, rs)
    if not file.exists() or "elements" not in read_json(file):
        screen = s.get(Screen, rs.screen_id)
        images = [normalize.load_rgb(store.run_file(rs.run_id, rs.id, side)) for side in ("design", "device")]
        found = None
        try:
            for changed in ({}, {"alike_percent": 0, "radius_dp": 0}):  # older runs did not have these checks
                *_, result = measure(store, project, screen, s.get(Design, rs.design_id), s.get(Capture, rs.capture_id), **changed)
                if (result.kind, result.passed, result.total) == (rs.kind, rs.passed, rs.total):
                    found = result
                    break
        except (UserError, OSError, AttributeError):
            pass  # the design or the capture is gone
        file.write_text(look_of(*images, rs.width, project, screen, found), encoding="utf-8")
    return read_json(file)


def compare_screen(store: Store, s: Session, project: Project, run: Run, rs: RunScreen, screen: Screen, design: Design, capture: Capture) -> None:
    d, c, image, result = measure(store, project, screen, design, capture)
    if not result.total:
        raise UserError("Không có gì để so: ảnh trống, hoặc chưa ghép được thành phần nào.")

    for what, picture in (("design", d.image), ("device", c.image), ("diff", image.picture)):
        Image.fromarray(picture).save(store.run_file(run.id, rs.id, what))
    rs.kind, rs.passed, rs.total, rs.not_checked = result.kind, result.passed, result.total, result.not_checked
    rs.width, rs.height, rs.pass_percent = d.width, d.height, project.thresholds["pass_percent"]
    look_file(store, rs).write_text(look_of(d.image, c.image, rs.width, project, screen, result), encoding="utf-8")

    texts = {e["id"]: e["text"] for e in d.elements}
    before = previous_findings(s, run, rs)
    rows = []
    for f in result.findings:
        row = Finding(run_screen_id=rs.id, project_id=project.id, screen=rs.name, label=texts.get(f.element_id), **f.__dict__)
        row.is_new = before is not None and not any(same_finding(row, old) for old in before)
        carry_review(s, row)
        s.add(row)
        rows.append(row)
    rs.status = verdict(rs, rows)
    s.add(rs)


def adjusted(rs: RunScreen, findings: list[Finding]) -> int:
    return rs.passed + sum(f.weight for f in findings if f.status in SETTLED)


def verdict(rs: RunScreen, findings: list[Finding]) -> str:
    high = any(f.severity == "high" and f.status not in SETTLED for f in findings)
    return "FAIL" if high or compare_spec.percent(adjusted(rs, findings), rs.total) < rs.pass_percent else "PASS"


def finish(s: Session, run: Run) -> None:
    """ERROR wins: an incomplete run proves nothing, even when every other screen passed."""
    states = [rs.status for rs in s.exec(select(RunScreen).where(RunScreen.run_id == run.id))]
    run.status = ("FAIL" if run.violations and "ERROR" not in states else "CANCELLED" if "CANCELLED" in states else
                  "ERROR" if "ERROR" in states else "FAIL" if "FAIL" in states else "PASS")
    s.add(run)


# ---- Runs over time ------------------------------------------------------------------------------------------------

def _overlap(a: dict, b: dict) -> float:
    return matching._overlap(a, b)


def same_finding(a: Finding, b: Finding) -> bool:
    if a.screen != b.screen or a.check != b.check:
        return False
    if a.check == "region":  # a region has no name, only a place
        return _overlap(a.device_bounds, b.device_bounds) >= 0.5
    return a.element_id == b.element_id


def previous_screen(s: Session, run: Run, rs: RunScreen) -> RunScreen | None:
    """The last comparable result: same kind of percentage, and the same device when there is one."""
    rows = s.exec(select(RunScreen, Run).join(Run, Run.id == RunScreen.run_id).where(
        RunScreen.screen_id == rs.screen_id, RunScreen.run_id < run.id, RunScreen.kind == rs.kind,
        RunScreen.status.in_(("PASS", "FAIL"))).order_by(RunScreen.id.desc())).all()
    return next((r for r, other in rows if other.serial == run.serial), rows[0][0] if rows else None)


def findings_of(s: Session, rs_id: int) -> list[Finding]:
    return list(s.exec(select(Finding).where(Finding.run_screen_id == rs_id).order_by(Finding.id)))


def previous_findings(s: Session, run: Run, rs: RunScreen) -> list[Finding] | None:
    old = previous_screen(s, run, rs)
    return findings_of(s, old.id) if old else None


def _close(a, b, limit: float) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= limit
    return a == b


def carry_review(s: Session, f: Finding) -> None:
    """A decision holds as long as the values a person looked at stay the same."""
    reviewed = s.exec(select(Finding).where(
        Finding.project_id == f.project_id, Finding.screen == f.screen, Finding.check == f.check, Finding.reviewer.is_not(None),
        Finding.run_screen_id != f.run_screen_id).order_by(Finding.id.desc())).all()
    old = next((r for r in reviewed if same_finding(f, r)), None)
    if not old or old.status == "open":
        return
    seen = old.reviewed_values
    same = _close(f.expected, seen["expected"], 0.5) and _close(f.actual, seen["actual"], 3 if f.check in ("region", "image") else 0.5)
    if f.check == "region":
        same = same and _overlap(f.device_bounds, seen["bounds"]) >= 0.8
    if old.status == "bug" or same:
        f.status, f.reviewer, f.reason, f.reviewed_at, f.reviewed_values = old.status, old.reviewer, old.reason, old.reviewed_at, seen
    elif f.check == "region":
        f.note = "Vùng này đã được duyệt, nhưng nay đã khác."
    else:
        f.note = f"Đã được duyệt khi thiết bị là {seen['actual']}{f.unit or ''}, nay giá trị đã đổi."


def review(s: Session, f: Finding, status: str, by: str, reason: str) -> None:
    if status not in ("open", "bug", "accepted", "false_positive"):
        raise UserError("Trạng thái duyệt không hợp lệ.")
    if not by.strip():
        raise UserError("Nhập tên người duyệt.")
    if status in SETTLED and not reason.strip():
        raise UserError("Nhập lý do.")
    f.status, f.reviewer, f.reason, f.reviewed_at = status, by.strip()[:100], reason.strip()[:500] or None, now()
    f.reviewed_values = {"expected": f.expected, "actual": f.actual, "bounds": f.device_bounds}
    f.note = None
    s.add(f)
    s.flush()
    rs = s.get(RunScreen, f.run_screen_id)
    rs.status = verdict(rs, findings_of(s, rs.id))
    s.add(rs)
    s.flush()
    finish(s, s.get(Run, rs.run_id))


def forget_screen(store: Store, s: Session, screen: Screen) -> list[Path]:
    """The results of one screen in every run. Returns the files to delete after the commit."""
    s.execute(text("UPDATE project SET title = title WHERE id = :id"), {"id": screen.project_id})  # no run can start meanwhile
    rows = s.exec(select(RunScreen).where(RunScreen.screen_id == screen.id)).all()
    runs = [s.get(Run, i) for i in dict.fromkeys(r.run_id for r in rows)]
    if any(not r.finished and (r.status == "QUEUED" or r.heartbeat > time.time() - STALE_S) for r in runs):
        raise UserError(f"{screen.name} đang được chạy kiểm thử. Chờ xong hoặc dừng lần chạy rồi xóa.")
    files = [f for r in rows for f in (*(store.run_file(r.run_id, r.id, x) for x in ("design", "device", "diff")), look_file(store, r))]
    ids = [r.id for r in rows]
    s.execute(delete(Finding).where(Finding.run_screen_id.in_(ids)))
    s.execute(delete(RunScreen).where(RunScreen.id.in_(ids)))
    for run in runs:
        if s.exec(select(RunScreen).where(RunScreen.run_id == run.id)).first():
            finish(s, run)
        else:
            s.execute(delete(RunEvent).where(RunEvent.run_id == run.id))
            s.execute(delete(Run).where(Run.id == run.id))
    return files


def delete_project(store: Store, s: Session, project: Project) -> None:
    """Everything that UI Match keeps about a project. The app's repository and Figma are left as they are."""
    # Takes the lock for writing, so that no run can start between the check and the end.
    s.execute(text("UPDATE project SET title = title WHERE id = :id"), {"id": project.id})
    runs = s.exec(select(Run).where(Run.project_id == project.id)).all()
    if any(r.status == "QUEUED" or r.status == "RUNNING" and r.heartbeat > time.time() - STALE_S for r in runs):
        raise UserError("Dự án đang có lần chạy chưa xong. Chờ xong hoặc dừng lần chạy rồi xóa.")
    screen_ids = [x.id for x in s.exec(select(Screen).where(Screen.project_id == project.id))]
    run_ids = [r.id for r in runs]
    designs, captures = ([x.id for x in s.exec(select(table).where(table.screen_id.in_(screen_ids)))] for table in (Design, Capture))
    s.execute(delete(Finding).where(Finding.project_id == project.id))
    for table, column, ids in ((RunEvent, RunEvent.run_id, run_ids), (RunScreen, RunScreen.run_id, run_ids), (Run, Run.id, run_ids),
                               (Design, Design.id, designs), (Capture, Capture.id, captures), (Screen, Screen.id, screen_ids)):
        s.execute(delete(table).where(column.in_(ids)))
    s.execute(delete(Project).where(Project.id == project.id))
    s.commit()
    # SQLite gives the numbers out again, so nothing may be left of the old ones.
    for key in [k for k in _builds if k[1] in run_ids]:
        _builds.pop(key, None)
    for file in [f(i, ext) for f, ids in ((store.design_file, designs), (store.capture_file, captures)) for i in ids for ext in ("png", "json")]:
        try:
            file.unlink(missing_ok=True)
        except OSError:  # open in another program: it is overwritten when the number is used again
            log.warning("Could not delete %s", file)
    for run_id in run_ids:
        shutil.rmtree(store.dir / "runs" / str(run_id), ignore_errors=True)


def release_stale(store: Store) -> None:
    """Runs left behind by a program that was closed."""
    with store.session() as s:
        for run in s.exec(select(Run).where(Run.status == "RUNNING", Run.heartbeat < time.time() - STALE_S)):
            for rs in s.exec(select(RunScreen).where(RunScreen.run_id == run.id, RunScreen.status.in_(("QUEUED", "RUNNING")))):
                rs.status, rs.error = "ERROR", "UI Match bị tắt khi đang chạy."
                s.add(rs)
            run.finished = now()
            s.flush()
            finish(s, run)
        s.commit()


