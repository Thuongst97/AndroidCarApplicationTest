import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ComposeRobot import instrumentation as ins  # noqa: E402
from ComposeRobot.config import Config  # noqa: E402

LISTING = """INSTRUMENTATION_STATUS: class=com.app.FooTest
INSTRUMENTATION_STATUS: current=1
INSTRUMENTATION_STATUS: test=a
INSTRUMENTATION_STATUS_CODE: 1
INSTRUMENTATION_STATUS: class=com.app.FooTest
INSTRUMENTATION_STATUS: test=a
INSTRUMENTATION_STATUS_CODE: 0
INSTRUMENTATION_STATUS: class=com.app.BarTest
INSTRUMENTATION_STATUS: test=b
INSTRUMENTATION_STATUS_CODE: 1
INSTRUMENTATION_STATUS: class=com.app.BarTest
INSTRUMENTATION_STATUS: test=b
INSTRUMENTATION_STATUS_CODE: 0
INSTRUMENTATION_RESULT: stream=
OK (2 tests)
INSTRUMENTATION_CODE: -1
"""

FAILED = """INSTRUMENTATION_STATUS: class=com.app.FooTest
INSTRUMENTATION_STATUS: test=a
INSTRUMENTATION_STATUS_CODE: 1
INSTRUMENTATION_STATUS: class=com.app.FooTest
INSTRUMENTATION_STATUS: stack=java.lang.AssertionError: Failed to assert the following: (Text + EditableText = [42 km/h])
\tat androidx.compose.ui.test.SemanticsNodeInteraction.assertTextEquals(Assertions.kt:12)
INSTRUMENTATION_STATUS: test=a
INSTRUMENTATION_STATUS_CODE: -2
INSTRUMENTATION_CODE: -1
"""


def test_lists_tests_in_order():
    tests = ins.listed_tests(ins.parse(LISTING))
    assert [t.full_name for t in tests] == ["com.app.FooTest#a", "com.app.BarTest#b"]


def test_pass():
    out = ins.outcome_of(ins.TestId("com.app.FooTest", "a"), ins.parse(LISTING))
    assert out.status == ins.PASS and out.message is None


def test_failure_keeps_multiline_stack_and_first_line_as_message():
    out = ins.outcome_of(ins.TestId("com.app.FooTest", "a"), ins.parse(FAILED))
    assert out.status == ins.FAIL
    assert out.message.startswith("java.lang.AssertionError: Failed to assert")
    assert "Assertions.kt:12" in out.stack_trace


def test_crash_without_result_is_error():
    text = "INSTRUMENTATION_STATUS: class=com.app.FooTest\nINSTRUMENTATION_STATUS: test=a\nINSTRUMENTATION_STATUS_CODE: 1\n" \
           "INSTRUMENTATION_RESULT: shortMsg=Process crashed.\nINSTRUMENTATION_CODE: 0\n"
    out = ins.outcome_of(ins.TestId("com.app.FooTest", "a"), ins.parse(text))
    assert out.status == ins.ERROR and "Process crashed" in out.message


def test_missing_test_and_timeout():
    assert "not found" in ins.outcome_of(ins.TestId("x.Y", "z"), ins.parse("")).message
    assert ins.outcome_of(ins.TestId("x.Y", "z"), ins.parse(""), timed_out=True).status == ins.ERROR


def test_instrumentation_failed():
    out = ins.outcome_of(ins.TestId("x.Y", "z"), ins.parse("INSTRUMENTATION_FAILED: com.app.test/androidx.test.runner.AndroidJUnitRunner\n"))
    assert out.status == ins.ERROR and "Instrumentation failed" in out.message


def test_config_reads_atr_yml(monkeypatch):
    monkeypatch.delenv("ANDROID_SERIAL", raising=False)
    root = Path(__file__).resolve().parents[2]
    cfg = Config.load(root / "atr.yml")
    assert cfg.app_package == "com.pidash.companion"
    assert cfg.annotation_for("smoke") == "com.pidash.companion.Smoke"
    assert cfg.app_apk.name == "app-debug.apk"
    monkeypatch.setenv("ANDROID_SERIAL", "emulator-5554")
    assert Config.load(root / "atr.yml").serial == "emulator-5554"
