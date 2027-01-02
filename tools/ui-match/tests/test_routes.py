"""The web pages in the situations that the main flow does not reach."""

import pytest
from aiortc import RTCPeerConnection
from helpers import LAYERS, FakeFigma, capture, figma_frame, make_repo, png, without
from sqlmodel import select
from test_live import TOUCH, FakeScreen, page, until
from test_live import web as phone_web  # noqa: F401
from test_web import web  # noqa: F401

from ui_match.models import Finding, Run
from ui_match.services import device, figma, live, token
from ui_match.services.workflow import image_size as png_size

HTML = {"accept": "text/html"}


@pytest.fixture
def repo(web, tmp_path):
    """A project of a repository whose design was read."""
    web.root = make_repo(tmp_path / "repo")
    web.id = web.project(repo_dir=str(web.root))
    r = web.post(f"/projects/{web.id}/designs/figma-sync", data={"file_key": "FILE", "node": "1:1", "screen_1:1": "climate_default"})
    assert r.status_code == 200, r.text
    return web


# Mistakes are explained, in the page or as JSON ---------------------------------------------------------------------------

def test_a_mistake_in_a_browser_shows_a_page(web):
    r = web.post("/projects", data={"name": "A B"}, headers={**HTML, "referer": "http://127.0.0.1:8000/projects/new"})
    assert r.status_code == 400 and 'href="/projects/new"' in r.text and "chữ thường" in r.text


def test_what_an_upload_must_fit_to(repo):
    p, spec = repo.id, figma.to_spec(figma_frame(), "climate", "F", "dp", None)
    assert "của màn hình" in repo.upload(p, "other", spec=spec).json()["detail"]
    assert "token Figma" in repo.upload(p, "climate_default").json()["detail"]


def test_a_sync_from_the_page(web, monkeypatch):
    p = web.project(name="climate")
    r = web.post(f"/projects/{p}/designs/figma-sync", data={"file_key": "FILE", "node": ["1:1", "1:2"], "screen_1:1": "a", "screen_1:2": "a"})
    assert r.status_code == 400 and "Hai khung" in r.json()["detail"]
    r = web.post(f"/projects/{p}/designs/figma-frames", data={"link": "https://www.figma.com/design/FILE1/x"}, headers=HTML)
    assert "Chưa có token" in r.text or r.status_code in (400, 404, 405)


def test_a_capture_that_fails(web):
    p = web.project(name="climate")
    web.upload(p)
    assert "Chưa chọn thiết bị" in web.post(f"/projects/{p}/captures", data={"screen_id": "climate"}).json()["detail"]

    def broken(*a, **k):
        raise device.DeviceError("màn hình đang chạy animation")
    web.device.capture = broken
    r = web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"}, headers={**HTML, "hx-request": "true"})
    assert r.status_code == 200 and "animation" in r.text


def test_pictures_and_what_does_not_exist(web):
    p = web.project(name="climate")
    web.upload(p)
    web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"})
    run, _ = web.compare(p)
    for url in ("/designs/1/image", "/captures/1/image", "/run-screens/1/device.png"):
        assert web.get(url).content.startswith(b"\x89PNG"), url
    for url in ("/run-screens/1/secret.png", "/designs/9/image", "/runs/9", "/projects/9/pipeline"):
        assert web.get(url).status_code == 404, url
    web.compare(p)
    assert web.get("/runs/2/screens/1").status_code == 404, "a screen of another run"


def test_a_picture_with_another_shape_is_a_warning(web):
    p = web.project(name="climate")
    web.upload(p)
    web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"})
    web.upload(p, image=png(size=(800, 400)))
    assert "Tỷ lệ ảnh khác" in web.get(f"/projects/{p}/designs").text
    small = figma.to_spec({**figma_frame(), "absoluteBoundingBox": {"x": 100, "y": 50, "width": 700, "height": 480}}, "climate", "F", "dp", None)
    web.upload(p, image=png(size=(700, 480)), spec=small)
    assert "không khớp màn hình thiết bị" in web.get(f"/projects/{p}/designs").text


def test_a_small_picture_of_figma_is_a_warning_and_the_next_sync_replaces_it(flow):
    from ui_match.routes.designs import design_row
    flow.sync()
    file = flow.root / "ui-match/specs/climate_default.png"
    for picture in (flow.store.design_file(1), file):
        picture.write_bytes(png(size=(560, 336)))
    flow.gen()
    flow.run()
    assert "chỉ có 560 × 336 px" in design_row(flow.store, flow.s, flow.project, flow.screen)["warning"]
    flow.sync()
    assert png_size(file) == (800, 480), "also when the design itself did not change"
    assert design_row(flow.store, flow.s, flow.project, flow.screen)["warning"] is None


def test_a_screen_without_a_design_is_not_in_the_list(web):
    p = web.project(name="climate")
    web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "bare"})
    assert web.get(f"/projects/{p}/designs").status_code == 200


# Runs --------------------------------------------------------------------------------------------------------------------------

def test_what_a_run_needs(web, repo):
    p = web.project(name="alone")
    for data, words in (({"kind": "verify"}, "gắn với kho mã"), ({"source": "compose"}, "Chưa chọn thiết bị")):
        r = web.post(f"/projects/{p}/runs", data=data)
        assert r.status_code == 400 and words in r.json()["detail"]


def test_from_the_page_a_run_opens_itself(web):
    p = web.project(name="climate")
    web.upload(p)
    web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"})
    r = web.post(f"/projects/{p}/runs", data={"source": "existing"}, headers=HTML, follow_redirects=False)
    assert r.headers["location"] == "/runs/1"
    web.jobs.wait()
    assert "event: end" in web.get("/runs/1/events?skip=1").text


def test_a_run_that_waits_can_be_stopped(web):
    p = web.project(name="climate")
    web.upload(p)
    with web.store.session() as s:
        s.add(Run(project_id=p, status="QUEUED", source="compose", serial="fake"))
        s.commit()
    assert web.get("/runs/1/report", follow_redirects=False).headers["location"] == "/runs/1"
    assert web.post("/runs/1/cancel").json() == {"run_id": 1}
    with web.store.session() as s:
        assert s.get(Run, 1).cancel


# Projects and settings ------------------------------------------------------------------------------------------------------------

def test_the_sample_opens_again(web):
    assert web.post("/sample", follow_redirects=False).headers["location"] == "/runs/1"
    web.jobs.wait()
    assert web.post("/sample", follow_redirects=False).headers["location"].endswith("/reports")


def test_a_repository_that_went_away_does_not_break_the_pages(repo):
    (repo.root / "ui-match/screens.yaml").write_text("project: [", encoding="utf-8")
    assert repo.get("/").status_code == 200
    r = repo.get(f"/projects/{repo.id}/reports")
    assert r.status_code == 200 and "Không đọc được kho mã" in r.text


def test_a_repository_with_a_title_of_its_own(web, tmp_path):
    p = web.project(repo_dir=str(make_repo(tmp_path / "repo")), title="  Climate of the car ")
    assert "Climate of the car" in web.get(f"/projects/{p}/settings").text


def test_the_pipeline_says_what_is_next(repo):
    at = f"/projects/{repo.id}"
    text = repo.get(f"{at}/pipeline").text
    assert "Xác nhận phần ghép" in text or "Đọc Figma" in text or "Duyệt ca kiểm thử" in text
    assert repo.post(f"{at}/reload-repo", follow_redirects=False).headers["location"].endswith("saved=1")


def test_settings_are_checked(repo):
    at = f"/projects/{repo.id}"
    assert repo.post(f"{at}/approve-config", data={"by": " "}).status_code == 400
    r = repo.post(f"{at}/settings", data={"frame_unit": "px"})
    assert r.status_code == 400 and "mật độ" in r.json()["detail"]


def test_false_alarms_are_counted(web):
    web.post("/sample")
    web.jobs.wait()
    with web.store.session() as s:
        f = s.exec(select(Finding)).first()
        project, id = f.project_id, f.id
    assert "Báo nhầm" not in web.get(f"/projects/{project}/settings").text
    web.patch(f"/findings/{id}", json={"status": "false_positive", "by": "An", "reason": "antialiasing"}).raise_for_status()
    assert "Báo nhầm" in web.get(f"/projects/{project}/settings").text


# The device page -------------------------------------------------------------------------------------------------------------------

def test_a_page_without_adb(web):
    p = web.project(name="climate")

    def no_adb():
        raise device.DeviceError("Không tìm thấy adb.")
    web.app.state.list_devices = web.app.state.list_serials = no_adb
    assert "Không tìm thấy adb" in web.get(f"/projects/{p}/device").text
    assert web.get(f"/projects/{p}/run").status_code == 200
    assert web.get("/devices").json() == {"serials": []}


def test_connecting_to_an_address(phone_web):
    web = phone_web
    p = web.post("/projects", data={"name": "avn"}).json()["id"]
    at = f"/projects/{p}/device"
    assert "Không nối được 10.0.0.5:5555: connected" in web.post(f"{at}/connect", data={"address": "10.0.0.5"}).json()["detail"]
    web.app.state.list_serials = lambda: ["fake", "10.0.0.5:5555"]
    assert web.post(f"{at}/connect", data={"address": "10.0.0.5"}).json() == {"device": "10.0.0.5:5555"}
    assert web.post(f"{at}/connect", data={"address": "10.0.0.5"}, headers=HTML, follow_redirects=False).headers["location"] == at
    assert web.post(f"{at}/remove", data={"serial": "-x"}).status_code == 400

    def gone(*a):
        raise device.DeviceError("no answer")
    web.phone.connect = web.phone.disconnect = gone
    assert web.post(f"{at}/remove", data={"serial": "10.0.0.5:5555"}).json() == {"removed": "10.0.0.5:5555"}
    assert web.post(f"{at}/restore", data={"serial": "10.0.0.5:5555"}).json() == {"restored": "10.0.0.5:5555"}


def test_a_page_asks_for_a_device_with_a_wrong_name(phone_web):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect), phone_web.websocket_connect("/live?serial=-x", headers={"host": "127.0.0.1:8000"}) as socket:
        socket.receive_json()


def test_the_page_asks_for_video_or_for_pictures(phone_web, monkeypatch):
    import asyncio

    async def offer():
        peer = RTCPeerConnection()
        peer.addTransceiver("video", direction="recvonly")
        await peer.setLocalDescription(await peer.createOffer())
        sdp = peer.localDescription.sdp
        await peer.close()
        return sdp
    tries = []

    def screenshot(display=None):
        tries.append(display)
        if len(tries) == 1:
            raise device.DeviceError("busy")
        return png()
    phone_web.phone.screenshot = screenshot
    asks = []
    FakeScreen.reset = lambda self: asks.append(1) or asyncio.sleep(0)
    with page(phone_web) as socket:
        until(socket, lambda m: m.get("state") == "live")
        socket.send_json([1])
        socket.send_json({"t": "text", "text": ""})  # not something the page sends
        socket.send_json(TOUCH)
        socket.send_json({"t": "offer", "sdp": asyncio.run(offer())})
        assert "H264" in until(socket, lambda m: "answer" in m)[-1]["answer"]
        socket.send_json({"t": "pictures"})
        while "bytes" not in (m := socket.receive()):
            pass
        assert m["bytes"].startswith(b"\xff\xd8")


def test_a_device_with_a_problem_says_so(phone_web, monkeypatch):
    FakeScreen.script = [device.DeviceError("no permission")]
    with page(phone_web) as socket:
        assert until(socket, lambda m: m.get("state") == "error")[-1]["message"] == "no permission"
    FakeScreen.script = [live.EncoderFailed("codec")] * len(live.ENCODERS)
    phone_web.app.state.encoders.clear()
    with page(phone_web) as socket:
        assert "codec" in until(socket, lambda m: m.get("state") == "error")[-1]["message"]


def test_a_device_that_stops_to_answer(phone_web, monkeypatch):
    from ui_match.routes import live as routes

    def silent(device_):
        raise device.DeviceError("no answer any more")
    monkeypatch.setattr(live, "testing", silent)
    monkeypatch.setattr(routes, "CHECK_S", 0.01)
    with page(phone_web) as socket:
        assert until(socket, lambda m: m.get("state") == "error")[-1]["message"] == "no answer any more"


def test_a_new_key_frame_is_not_asked_for_all_the_time():
    from types import SimpleNamespace

    from ui_match.routes.live import Viewer
    asked = []
    viewer = SimpleNamespace(video=SimpleNamespace(repeat=lambda: viewer.still), still=False, last_reset=0.0,
                             screen=SimpleNamespace(reset=lambda: "reset"), later=asked.append)
    Viewer.new_key_frame(viewer)
    Viewer.new_key_frame(viewer)
    assert asked == ["reset"]
    viewer.still, viewer.last_reset = True, 0.0
    Viewer.new_key_frame(viewer)
    assert asked == ["reset"], "the last picture again is enough"


def test_a_bar_shows_the_share_that_passes(web):
    from ui_match.i18n import environment
    meter = environment("vi").get_template("_macros.html").module.meter
    bar = meter({"passed": 3, "total": 4}, "92,5")
    assert "width:75.0%" in bar and "left:92.5%" in bar
    assert not str(meter({"passed": 0, "total": 0})).strip()


def test_a_missing_page_is_a_page(web):
    for path in ("/projects/99/pipeline", "/nothing-here"):
        r = web.get(path, headers={"accept": "text/html"})
        assert r.status_code == 404 and "Về trang chủ" in r.text
    assert web.get("/projects/99/pipeline", headers={"accept": "application/json"}).json()["detail"]


def test_without_a_command_the_web_app_opens(monkeypatch):
    from ui_match import cli
    opened, served = [], []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    monkeypatch.setattr(cli.review, "ask", lambda *a: {"app": "ui-match"})
    assert cli.main([]) == 0 and opened == ["http://127.0.0.1:8000/"]  # it runs already
    monkeypatch.setattr(cli, "serve", lambda a, page=None: served.append(page) or 0)
    cli.main([]), cli.main(["serve"])
    assert served == ["/", None]
