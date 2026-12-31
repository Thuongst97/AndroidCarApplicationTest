"""Where each screen is in the end-to-end flow (plan section 0), and the checks of `verify`."""
from __future__ import annotations

import hashlib
import os
import re
import threading
from functools import cached_property
from pathlib import Path

from sqlmodel import Session, select

from ..models import Capture, Design, Finding, Project, Run, RunScreen, Screen
from ..store import Store, latest_capture, latest_design, read_json, screens_of, spec_hash
from . import approvals, cases, codegen
from .repo import RepoConfig, ScreenSpec

SETTLED = ("accepted", "false_positive")
FOR_A_PERSON = ("review_cases", "confirm_mapping", "review")  # next steps that wait for a person


# ---- What the source code says -----------------------------------------------------------------------------

_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_DECLARED = re.compile(r'(?:const\s+val\s+(\w+)\s*=|fun\s+(\w+)\s*\([^)]*\)\s*(?::\s*String\s*)?=)\s*"((?:[^"\\]|\\.)*)"')
_LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
_TEMPLATE = re.compile(r"\$\{[^}]*\}|\$\w+")


def _listing(base: Path) -> dict[str, tuple[int, int]]:
    """Every Kotlin file with its time and size. Much cheaper than reading them, also on Windows."""
    found, folders = {}, [str(base)]
    while folders:
        try:
            with os.scandir(folders.pop()) as entries:
                for e in entries:
                    if e.is_dir():
                        folders.append(e.path)
                    elif e.name.endswith(".kt"):
                        at = e.stat()
                        found[e.path] = at.st_mtime_ns, at.st_size
        except FileNotFoundError:
            pass  # deleted just now, or no code yet
    return found


class Code:
    """The source code of an app and what was found in it. Every page of the web app asks, so nothing is worked out twice."""

    def __init__(self, root: Path, files: dict[Path, str]):
        self.files, self._root = files, root

    @cached_property
    def hash(self) -> str:
        h = hashlib.sha256()
        for path, text in self.files.items():
            h.update(path.relative_to(self._root).as_posix().encode() + b"\0" + text.replace("\r\n", "\n").encode() + b"\0")
        return h.hexdigest()

    @cached_property
    def used(self) -> tuple[set[str], list[re.Pattern]]:
        """Tags the UI code sets, as texts and as patterns: `"category_$id"` stands for every category. A constant only
        counts where it is used, because a generated tags file declares all of them."""
        fixed, patterns, declared, words = set(), set(), [], set()

        def add(literal: str) -> None:
            parts = _TEMPLATE.split(literal)
            if literal and len(parts) == 1:
                fixed.add(literal)
            elif literal and len(parts[0]) >= 3:
                patterns.add(".+".join(re.escape(p) for p in parts))

        for text in self.files.values():
            text = _COMMENT.sub(" ", text)
            rest = _DECLARED.sub(" ", text)
            words.update(re.findall(r"\w+", rest))
            for literal in _LITERAL.findall(rest):
                add(literal)
            declared += _DECLARED.findall(text)
        for const, func, literal in declared:
            if (const or func) in words:
                add(literal)
        return fixed, [re.compile(p) for p in patterns]


_codes: dict[Path, tuple[dict, Code]] = {}
_reading: dict[Path, threading.Lock] = {}


def code_of(config: RepoConfig) -> Code:
    """Read again only when a file changed. Several people who open a page together wait for one reading, not for one each."""
    base = config.root / config.main_source
    with _reading.setdefault(base, threading.Lock()):
        listing = _listing(base)
        if base not in _codes or _codes[base][0] != listing:
            files = {p: p.read_text(encoding="utf-8", errors="replace") for p in sorted(map(Path, listing))}
            _codes[base] = listing, Code(config.root, files)
        return _codes[base][1]


def sources(config: RepoConfig) -> dict[Path, str]:
    return code_of(config).files


def code_hash(config: RepoConfig) -> str:
    return code_of(config).hash


def declares(files: dict[Path, str], screen: ScreenSpec) -> bool:
    declaration = re.compile(rf"^\s*(?:(?:internal|public)\s+)?fun\s+{re.escape(screen.name)}\s*\(", re.M)
    package = re.compile(rf"^package\s+{re.escape(screen.package)}\s*$", re.M)
    return any(screen.name in t and package.search(t) and declaration.search(t) for t in files.values())


def has_composable(files: dict[Path, str], screen: ScreenSpec) -> bool:
    """An empty body is there only so that the tests compile: the screen is still new."""
    empty = re.compile(rf"\bfun\s+{re.escape(screen.name)}\s*\([^{{]*\)\s*\{{\s*\}}")
    return declares({p: empty.sub(" ", _COMMENT.sub(" ", t)) for p, t in files.items() if screen.name in t}, screen)


def missing_tags(required: list[str], code: Code, captured: set[str] | None) -> list[str]:
    """A capture of the current code is certain; reading the code is the fallback before the first run."""
    if captured is not None:
        return [t for t in required if t not in captured]
    fixed, patterns = code.used
    return [t for t in required if t not in fixed and not any(p.fullmatch(t) for p in patterns)]


# ---- State of a screen ----------------------------------------------------------------------------------------

def classify(composable: bool, missing: list[str], verified_hash: str | None, design_hash: str | None,
             last_result: str | None) -> str:
    if not composable:
        return "NEW"
    if verified_hash and verified_hash != design_hash:
        return "CHANGED"
    if missing:
        return "PARTIAL"
    if verified_hash and last_result in (None, "PASS"):
        return "VERIFIED"
    return "IMPLEMENTED"


def next_step(state: str, needs_confirmation: bool, last_result: str | None, review: str = "none") -> str:
    """`last_result`: of a run with the current design and the current code, else None.
    `review`: of the behaviour cases. A new screen has nothing to match yet, so its test cases are
    all a person has to look at: one stop instead of two."""
    if review == "notes":
        return "edit_cases"
    if review == "waiting" or needs_confirmation and state == "NEW":
        return "review_cases"
    if state == "CHANGED" and last_result != "PASS":
        return "implement"
    if needs_confirmation:  # only Verify needs it, and the pairs are easier to judge with a picture of the app beside them
        return "confirm_mapping" if last_result in ("PASS", "FAIL") else "run"
    if state in ("NEW", "PARTIAL"):
        return "implement"
    if state == "VERIFIED":
        return "done"
    return "run" if last_result in (None, "ERROR", "CANCELLED") else "review"


def latest_result(s: Session, screen: Screen) -> tuple[Run, RunScreen] | None:
    return s.exec(select(Run, RunScreen).join(RunScreen, RunScreen.run_id == Run.id)
                  .where(RunScreen.screen_id == screen.id, RunScreen.status.in_(("PASS", "FAIL", "ERROR")))
                  .order_by(Run.id.desc())).first()


def design_spec(store: Store, design: Design) -> dict:
    return read_json(store.design_file(design.id, "json"))


def screen_status(store: Store, s: Session, project: Project, config: RepoConfig, screen: Screen, lock: dict,
                  source: Code) -> dict:
    declared = config.screen(screen.name)
    spec = codegen.read_spec(config, screen.name)
    entry = lock["screens"].get(screen.name)
    composable, code = has_composable(source.files, declared), source.hash
    if spec is None or entry is None:
        return {"screen_id": screen.name, "state": "IMPLEMENTED" if composable else "NEW", "missing_tags": [],
                "needs_confirmation": True, "next_step": "confirm_mapping" if composable else "review_cases", "problem": "Chưa có thông số: chạy ui-match sync rồi ui-match gen."}
    current = spec_hash(spec)
    removed = codegen.removed_nodes(lock, screen.name, spec)
    elements = {n: e for n, e in entry["elements"].items() if n not in removed}
    changed_config = bool([x for x in approvals.unapproved(project, [screen]) if screen.name in x])
    needs = bool(removed) or entry["spec_hash"] != current or changed_config or any(not e["confirmed"] for e in elements.values())
    if not elements and not composable and f"cases:{screen.name}" not in project.approved:
        needs = True  # a design without tagged layers: a person still looks at the picture before anything is built

    capture: Capture | None = latest_capture(s, screen.id)
    captured = None
    if capture and capture.source == "compose_test" and capture.code_hash == code:
        captured = {e["id"] for e in read_json(store.capture_file(capture.id, "json"))["elements"]}
    # An old tag that a person mapped to this layer counts as present under its old name.
    names = [(screen.mapping.get(e["tag"], {}).get("capture_id") or e["tag"], e["tag"])
             for e in elements.values() if e["required"] and not screen.mapping.get(e["tag"], {}).get("ignored")]
    gone = set(missing_tags([on_device for on_device, _ in names], source, captured))
    missing = [tag for on_device, tag in names if on_device in gone] if composable else [tag for _, tag in names]

    last = latest_result(s, screen)
    result = None
    if last:
        run, rs = last
        design = s.get(Design, rs.design_id) if rs.design_id else None
        if rs.code_hash == code and design and design.spec_hash == current:
            result = rs.status
    state = classify(composable, missing, screen.verified.get("spec_hash"), current, result)
    behaviour = cases.behaviour(config, screen.name)
    review = cases.review_of(project, screen.name, behaviour)
    row = {"screen_id": screen.name, "state": state, "missing_tags": missing, "needs_confirmation": needs,
           "next_step": next_step(state, needs, result, review["state"])}
    if review["state"] != "none":
        row["cases"] = {"review": review["state"], "notes": review["notes"], "without_test": [r["id"] for r in behaviour if not r["test"]]}
    return row


def status(store: Store, s: Session, project: Project, config: RepoConfig, only: list[str] | None = None) -> list[dict]:
    source, lock = code_of(config), config.read_lock()
    return [screen_status(store, s, project, config, x, lock, source) for x in screens_of(s, project.id)
            if config.screen(x.name) and (not only or x.name in only)]


def changes(store: Store, s: Session, screen: Screen, spec: dict, lock: dict) -> list[dict]:
    """What the designer changed since the version that was verified."""
    old = s.exec(select(Design).where(Design.screen_id == screen.id, Design.spec_hash == screen.verified.get("spec_hash"))).first()
    if not old:
        return []
    before = {e["node_id"]: e for e in codegen.with_tags(design_spec(store, old), lock)["elements"]}
    after = {e["node_id"]: e for e in codegen.with_tags(spec, lock)["elements"]}
    found = []
    for node in {**before, **after}:
        a, b = before.get(node), after.get(node)
        if a is None or b is None:
            found.append({"element_id": (b or a)["id"], "change": "added" if a is None else "removed"})
            continue
        flat_a, flat_b = ({"text": e["text"], **e["bounds_dp"], **(e["text_style"] or {})} for e in (a, b))
        for key in flat_b:
            if flat_a.get(key) != flat_b[key]:
                found.append({"element_id": b["id"], "change": key, "from": flat_a.get(key), "to": flat_b[key]})
    return found


def fix_rounds(s: Session, screen: Screen) -> list[int]:
    """Open findings of the last series of fix rounds, starting with the run before the first round."""
    rows = s.exec(select(Run, RunScreen).join(RunScreen, RunScreen.run_id == Run.id)
                  .where(RunScreen.screen_id == screen.id, RunScreen.status.in_(("PASS", "FAIL"))).order_by(Run.id)).all()
    series: list[int] = []
    fixed = False
    for run, rs in rows:
        if run.kind == "verify":
            continue
        count = len(s.exec(select(Finding.id).where(Finding.run_screen_id == rs.id, Finding.status.not_in(SETTLED))).all())
        if run.fix_round == 0:
            series, fixed = [count], False
        else:
            series.append(count)
            fixed = True
    return series if fixed else []


# ---- verify ----------------------------------------------------------------------------------------------------

def integrity(store: Store, s: Session, project: Project, config: RepoConfig) -> list[str]:
    """Everything that decides about PASS must be as the tool wrote it and as a person confirmed it."""
    found = []
    lock = config.read_lock()
    if project.lock_hash != config.lock_hash():
        found.append("ui-match.lock.json đã bị sửa ngoài UI Match.")
    screens = screens_of(s, project.id)
    for x in config.screens:
        entry = lock["screens"].get(x.id)
        spec = codegen.read_spec(config, x.id)
        if entry is None or spec is None:
            found.append(f"{x.id} chưa có thông số hoặc chưa chạy ui-match gen.")
            continue
        row = next((r for r in screens if r.name == x.id), None)
        design = latest_design(s, row.id) if row else None
        if spec_hash(spec) != entry["spec_hash"] or not design or design.spec_hash != entry["spec_hash"]:
            found.append(f"Thông số của {x.id} đã bị sửa, hoặc mới đồng bộ mà chưa chạy ui-match gen.")
    found += [f"Tệp được sinh đã bị sửa: {p}" for p in codegen.edited_files(config, lock)]
    found += approvals.unapproved(project, screens)
    if config.approvals_path.is_file() and read_json(config.approvals_path) != approvals.export(project, screens):
        found.append("ui-match/approvals.json khác với cấu hình trong UI Match.")
    return found
