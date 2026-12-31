"""Runs that do not go as planned."""
import threading
import time

import pytest
from helpers import FakeDevice, fake_process, png, without
from sqlmodel import select

from ui_match.models import Finding, Run, RunEvent, RunScreen
from ui_match.services import device, pipeline, report, runner, workflow
from ui_match.services.process import Done
from ui_match.store import UserError, add_capture, create_project, screen_named, screens_of


def said(flow, run) -> str:
    return "\n".join(e.message for e in flow.s.exec(select(RunEvent).where(RunEvent.run_id == run.id)))


def queued(flow, **options):
    options = {"source": "compose", "serial": "fake", **options}
    return runner.create_run(flow.s, flow.project, screens_of(flow.s, flow.project.id), **options)


def execute(flow, run, **options):
    options = {"device_factory": flow.device, "process": fake_process(flow.calls), **options}
    status = runner.Execution(flow.store, run.id, **options).execute()
    flow.s.expire_all()
    return status


def test_what_a_run_needs(flow):
    with pytest.raises(UserError, match="Chưa chọn màn hình"):
        runner.create_run(flow.s, flow.project, [])
    with pytest.raises(UserError, match="Chưa chọn thiết bị"):
        queued(flow, serial=None)
    other = screen_named(flow.s, flow.project.id, "other", create=True)
    with pytest.raises(UserError, match="Chưa khai báo trong screens.yaml: other"):
        runner.create_run(flow.s, flow.project, [other], source="compose", serial="fake")


def test_a_busy_device_is_waited_for(flow):
    flow.sync(), flow.gen()
    busy = queued(flow)
    busy.status, busy.heartbeat = "RUNNING", time.time()
    flow.s.add(busy)
    flow.s.commit()
    run = queued(flow, build=True)
    result = []
    work = threading.Thread(target=lambda: result.append(runner.Execution(flow.store, run.id, device_factory=flow.device, process=fake_process([])).execute()))
    work.start()
    time.sleep(0.8)
    assert not result
    flow.s.refresh(busy)
    busy.status = "PASS"
    flow.s.add(busy)
    flow.s.commit()
    work.join(20)
    assert result and "chờ đến lượt" in said(flow, run)


def test_stop_while_waiting_for_the_device(flow):
    flow.sync()
    busy, run = queued(flow), queued(flow)
    busy.status, busy.heartbeat, run.cancel = "RUNNING", time.time(), True
    flow.s.add_all([busy, run])
    flow.s.commit()
    assert execute(flow, run) == "CANCELLED" and "Đã dừng" in said(flow, run)


def test_stop_while_a_test_runs(flow):
    flow.sync(), flow.gen()
    run = queued(flow, build=True)

    class Stopped(FakeDevice):
        def __call__(self, serial, tick):
            self.tick = tick
            return self

        def instrument(self, *a, **k):
            with flow.store.session() as s:
                row = s.get(Run, run.id)
                row.cancel = True
                s.add(row)
                s.commit()
            execution._beat = 0
            self.tick()
    execution = runner.Execution(flow.store, run.id, device_factory=Stopped(), process=fake_process([]))
    assert execution.execute() == "CANCELLED"


def test_a_build_that_fails_shows_the_errors(flow):
    flow.sync(), flow.gen()

    def broken(argv, **kw):
        flow.calls.append(argv)
        return Done(1, "> Task\ne: Climate.kt:3 Unresolved reference\nBUILD FAILED".encode())
    runs = runner.create_batch(flow.s, flow.project, screens_of(flow.s, flow.project.id), ["a", "b"], source="compose", build=True)
    flow.s.commit()
    assert runner.execute_all(flow.store, runs, echo=flow.calls.append, device_factory=flow.device, process=broken) == "ERROR"
    assert len([c for c in flow.calls if isinstance(c, list)]) == 1, "the second device does not build again"
    assert any("[a]" in c for c in flow.calls if isinstance(c, str))
    flow.s.expire_all()
    assert "Unresolved reference" in said(flow, runs[0]) + said(flow, runs[1])

    run = queued(flow, build=True)
    execute(flow, run, process=lambda *a, **k: Done(1, b"one\n* What went wrong:\nNo space left"))
    assert "No space left" in said(flow, run) and "one" not in said(flow, run).splitlines()


def test_a_build_without_an_apk(flow):
    flow.sync(), flow.gen()
    for apk in flow.root.rglob("*.apk"):
        apk.unlink()
    run = queued(flow)
    assert execute(flow, run) == "ERROR"
    assert "Chưa có APK" in said(flow, run) and "Biên dịch xong nhưng không có APK" in said(flow, run)


@pytest.mark.parametrize("results, words", [
    ([device.TestRun({}, crash="Process crashed.")] * 2, "Process crashed"),
    ([device.TestRun({})], "cần biên dịch lại"),
    ([device.TestRun({"T#t": ("FAIL", "No runner")})], "No runner"),
])
def test_a_generated_test_without_a_result(flow, results, words):
    flow.sync(), flow.gen()
    todo = list(results)
    flow.device.instrument = lambda *a, **k: todo.pop(0)
    run = flow.run()
    assert run.status == "ERROR" and words in flow.result(run)[0].error and not todo


def test_a_crash_that_does_not_come_back(flow):
    flow.ready()
    real, todo = flow.device.instrument, [device.TestRun({}, crash="killed")]
    flow.device.instrument = lambda *a, **k: todo.pop(0) if todo else real(*a, **k)
    run = flow.run()
    assert run.status == "PASS" and "chạy lại một lần" in said(flow, run)


def test_a_mistake_in_ui_match_stops_one_screen_only(flow, monkeypatch):
    flow.sync(), flow.gen()

    def wrong(*a, **k):
        raise ZeroDivisionError("oops")
    monkeypatch.setattr(runner, "compare_screen", wrong)
    run = flow.run()
    assert run.status == "ERROR" and "ZeroDivisionError: oops" in flow.result(run)[0].error
    flow.device.info = wrong
    run = flow.run()
    assert run.status == "ERROR" and "ZeroDivisionError" in said(flow, run)


def test_screens_without_a_design_or_a_picture(store):
    with store.session() as s:
        project = create_project(s, "alone")
        screen = screen_named(s, project.id, "home", create=True)
        s.commit()
        for words in ("Chưa có thiết kế", "Chưa có ảnh chụp"):
            run = runner.create_run(s, project, [screen])
            assert runner.Execution(store, run.id).execute() == "ERROR"
            s.expire_all()
            assert words in s.exec(select(RunScreen).where(RunScreen.run_id == run.id)).one().error
            from ui_match.store import add_design
            add_design(store, s, screen, png(), None, "upload")
            s.commit()


def test_unit_tests_of_the_repository_and_files_that_change_during_a_verify(flow):
    flow.edit("ui-match/screens.yaml", "  theme:", '  unit_tests: [":app:testDebugUnitTest"]\n  theme:')
    flow.ready()
    flow.run()
    real = flow.device.instrument

    def edits(package, user, **args):
        if "notClass" in args:
            next(flow.root.rglob("ClimateFigmaTest.kt")).write_text("// nothing\n", encoding="utf-8")
        return real(package, user, **args)
    flow.device.instrument = edits
    run = flow.run(kind="verify")
    assert any(":app:testDebugUnitTest" in c for c in flow.calls)
    assert run.violations and run.status != "PASS"


def test_a_verify_without_an_approved_design_does_not_start(flow):
    flow.ready()
    next(flow.root.rglob("ClimateFigmaTest.kt")).write_text("// edited\n", encoding="utf-8")
    run = flow.run(kind="verify")
    assert run.violations and flow.result(run)[0].status == "CANCELLED" and not flow.device.installed


def test_runs_of_a_program_that_was_closed(flow):
    flow.sync()
    run = queued(flow)
    run.status, run.heartbeat = "RUNNING", time.time() - 2 * runner.STALE_S
    flow.s.add(run)
    flow.s.commit()
    runner.release_stale(flow.store)
    flow.s.expire_all()
    assert run.status == "ERROR" and run.finished and "bị tắt" in flow.result(run)[0].error


def test_decisions_about_a_region_hold_while_it_stays_the_same(store):
    """Projects with pictures only: the findings are places, not elements."""
    from helpers import capture
    from ui_match.store import add_design
    with store.session() as s:
        project = create_project(s, "pictures")
        screen = screen_named(s, project.id, "climate_default", create=True)
        add_design(store, s, screen, png(), None, "upload")

        def run(layers):
            add_capture(store, s, screen, png(layers), capture(layers))
            s.commit()
            row = runner.create_run(s, project, [screen])
            runner.Execution(store, row.id).execute()
            s.expire_all()
            return s.exec(select(Finding).join(RunScreen, RunScreen.id == Finding.run_screen_id).where(RunScreen.run_id == row.id)).all()
        missing = without("btn_temp_up")
        first = run(missing)[0]
        for status, by, reason, words in (("ok", "An", "", "không hợp lệ"), ("bug", " ", "", "tên người duyệt"), ("accepted", "An", " ", "lý do")):
            with pytest.raises(UserError, match=words):
                runner.review(s, first, status, by, reason)
        runner.review(s, first, "accepted", "An", "không dùng nữa")
        s.commit()
        assert run(missing)[0].status == "accepted"
        changed = run(missing)
        assert changed[0].reviewer == "An"
        runner.review(s, changed[0], "open", "An", "")
        s.commit()
        assert run(missing)[0].status == "open", "opened again by a person"


def test_an_empty_run_has_no_score():
    assert runner.worst([]) == "PASS" and runner.worst(["PASS", "FAIL", "ERROR"]) == "ERROR"
