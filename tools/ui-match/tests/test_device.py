import io
import sys

import pytest
from helpers import png
from PIL import Image

from ui_match.services import device
from ui_match.services.process import Cancelled, Done, run

PASS = """INSTRUMENTATION_STATUS: class=com.a.T
INSTRUMENTATION_STATUS: test=ok
INSTRUMENTATION_STATUS_CODE: 1
INSTRUMENTATION_STATUS: class=com.a.T
INSTRUMENTATION_STATUS: test=ok
INSTRUMENTATION_STATUS_CODE: 0
"""
FAIL = """INSTRUMENTATION_STATUS: class=com.a.T
INSTRUMENTATION_STATUS: stack=java.lang.AssertionError: boom
\tat com.a.T.bad(T.kt:3)
INSTRUMENTATION_STATUS: test=bad
INSTRUMENTATION_STATUS_CODE: -2
"""


def test_instrumentation_results():
    r = device.parse_instrumentation(PASS + FAIL + "INSTRUMENTATION_RESULT: stream=\n\nTime: 1\n\nINSTRUMENTATION_CODE: -1\n")
    assert r.results == {"com.a.T#ok": ("PASS", ""), "com.a.T#bad": ("FAIL", "java.lang.AssertionError: boom")}
    assert r.crash is None


@pytest.mark.parametrize("text, reason", [
    (PASS + "INSTRUMENTATION_RESULT: shortMsg=Process crashed.\nINSTRUMENTATION_CODE: 0\n", "Process crashed."),
    ("INSTRUMENTATION_FAILED: com.a.test/x.Runner\nINSTRUMENTATION_CODE: 0", "com.a.test/x.Runner"),
    (PASS, "INSTRUMENTATION_STATUS"), ("", "không có kết quả"),
])
def test_a_crash_is_never_a_pass(text, reason):
    assert reason in device.parse_instrumentation(text).crash


class FakeAdb:
    def __init__(self, **answers):
        self.answers, self.calls = answers, []

    def __call__(self, argv, **kw):
        assert isinstance(argv, list)
        self.calls.append(argv)
        line = " ".join(argv[1:])
        return next((Done(0, v if isinstance(v, bytes) else v.encode()) for k, v in self.answers.items() if k.replace("_", " ") in line), Done(0, b""))


DUMP = """<?xml version='1.0'?><hierarchy><node bounds="[0,0][1200,720]" resource-id="" text="">
<node bounds="[600,300][744,444]" resource-id="com.a:id/btn_temp_up" text=""/><node bounds="[0,0][150,30]" resource-id="" text="Hi"/></node></hierarchy>"""


def test_quick_capture():
    adb = FakeAdb(wm_size="Physical size: 1920x720\nOverride size: 1200x720", wm_density="Physical density: 240",
                  screencap=b"[Warning] Multiple displays\n" + png(scale=1.5), cat=DUMP,
                  dumpsys_activity="topResumedActivity=ActivityRecord{1 u10 com.a/.Main t5}", dumpsys_package="versionName=2.1")
    image, data = device.Device("S1", adb, "adb").capture("climate")
    assert image.startswith(device.PNG)
    assert data["display"] == {"width_px": 1200, "height_px": 720, "density_dpi": 240}
    assert data["app"] == {"package": "com.a", "version": "2.1"}
    assert data["elements"][0]["bounds_dp"] == {"x": 400, "y": 200, "w": 96, "h": 96}
    assert all(c[:3] == ["adb", "-s", "S1"] for c in adb.calls)


def test_display_id_must_be_a_number():
    with pytest.raises(device.DeviceError):
        device.Device("S1", FakeAdb(), "adb").screenshot("0; rm -rf /")


def test_devices_that_are_not_ready_are_left_out():
    adb = FakeAdb(devices="List of devices attached\nA1\tdevice\nB2\tunauthorized\nC3\toffline\n\n")
    assert device.list_serials(adb, "adb") == ["A1"]


def test_process_timeout_and_cancel():
    sleep = [sys.executable, "-c", "import time; time.sleep(30)"]
    assert run(sleep, timeout=0.5).timed_out

    def stop():
        raise Cancelled
    with pytest.raises(Cancelled):
        run(sleep, timeout=20, tick=stop)


def test_quick_capture_leaves_out_what_is_around_the_app():
    xml = """<hierarchy><node package="com.android.systemui" bounds="[0,0][800,40]" text="12:00"/>
      <node package="com.car" bounds="[0,0][800,480]"><node package="com.car" resource-id="android:id/content" bounds="[100,40][800,400]">
      <node package="com.car" resource-id="com.car:id/play" bounds="[120,60][220,100]"/></node></node></hierarchy>"""
    area = device.app_area(xml, "com.car", 800, 480)
    assert area == (100, 40, 800, 400)
    found = {e["id"]: e for e in device.parse_ui_dump(xml, 160, "com.car", area)}
    assert found["play"]["bounds_dp"] == {"x": 20, "y": 20, "w": 100, "h": 40}
    assert not any(e["text"] == "12:00" for e in found.values())
    assert device.app_area(xml, "com.other", 800, 480) is None
    out = io.BytesIO()
    Image.new("RGB", (800, 480)).save(out, "PNG")
    assert Image.open(io.BytesIO(device.crop(out.getvalue(), area))).size == (700, 360)


def test_the_tests_are_followed_while_they_run():
    import sys
    from ui_match.services.device import started_tests
    seen = []
    code = "print('INSTRUMENTATION_STATUS: class=com.a.HomeTest\\nINSTRUMENTATION_STATUS: current=2\\nINSTRUMENTATION_STATUS: numtests=9\\n" \
           "INSTRUMENTATION_STATUS: test=opens\\nINSTRUMENTATION_STATUS_CODE: 1\\nINSTRUMENTATION_STATUS_CODE: 0')"
    done = run([sys.executable, "-c", code], on_line=started_tests(lambda *now: seen.append(now)))
    assert seen == [(1, 9, "HomeTest.opens")] and done.code == 0 and done.text.count("INSTRUMENTATION") == 6
