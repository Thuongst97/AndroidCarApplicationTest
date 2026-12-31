"""One link of a large design: an agent sees what is in it and takes the screens, a person reviews and removes."""
import json
import re

import httpx
import pytest
from helpers import FakeFigma, figma_frame, layer, words
from test_exported import new_app, web_with

from ui_match import cli
from ui_match.services import figma, pick, repo
from ui_match.store import Store

LINK = "https://www.figma.com/design/FILE/x?node-id=5-0"


def screen(node, name, x, y, *texts, w=1920, h=720):
    return layer(node, name, x, y, w, h, *(words(f"{node}{i}", t, x + 100, y + 100 + i * 50) for i, t in enumerate(texts)))


def sheet():
    """Screens without real names, with titles above, next to a version table. One is drawn at half size."""
    heating = screen("6:1", "Frame 1", 0, 500, "Seat", "Heating", "Level 3")
    heating["children"].append(screen("6:11", "panel of the same shape", 200, 600, "Left", w=960, h=360))
    return layer("5:0", "2.1 Seats", 0, 0, 6000, 6000,
                 layer("5:1", "Versions", 0, 0, 1500, 300, words("5:11", "R2.4 seat heating changed", 10, 10)),
                 layer("5:2", "Sheet", 0, 400, 5600, 2100,  # by chance in the shape of the display
                       words("5:21", "Seat heating", 0, 450), heating,
                       words("5:22", "Seat massage", 2500, 450), screen("6:2", "Frame 2", 2500, 500, "Seat", "Massage", "Wave"),
                       words("5:23", "Media", 0, 1950), screen("6:3", "Frame 3", 0, 2000, "Radio", w=960, h=360),
                       screen("6:4", "Popup", 2500, 2000, "Close the sunroof?", w=600, h=300)))


@pytest.fixture
def app(tmp_path, monkeypatch, capsys):
    root, fake = new_app(tmp_path), FakeFigma({"5:0": sheet()})
    monkeypatch.chdir(root)

    def run(*args, code=0, link=LINK):
        assert cli.main(["pick", link, *args, "--json", "--data", str(tmp_path / "data")], figma_client=fake.client) == code
        out = capsys.readouterr()
        return json.loads(out.out) if not code else out.err
    run.root, run.fake, run.data = root, fake, tmp_path / "data"
    run.calls = lambda: [r.url.path.split("/")[2] + ("/nodes" if r.url.path.endswith("nodes") else "") for r in fake.requests if r.url.host == "api.figma.com" and not r.url.path.endswith("/meta")]
    return run


def test_from_one_link_to_test_cases(app):
    seen = app()
    assert seen["display"] == "1920x720"
    assert [(x["node_id"], x["title"]) for x in seen["screens"]] == [("6:1", "Seat heating"), ("6:2", "Seat massage"), ("6:3", "Media")]
    assert seen["screens"][0] == {"node_id": "6:1", "name": "2.1 Seats / Seat heating", "title": "Seat heating", "path": "2.1 Seats / Sheet", "size": "1920x720",
                                  "texts": ["Seat", "Heating", "Level 3", "Left"], "screen_id": None}
    assert [x["node_id"] for x in seen["beside"]] == ["5:1", "6:4"]
    assert not (app.root / "ui-match").exists(), "looking changes nothing"
    assert app("--find", "wave")["found"][0]["frames"][0]["node_id"] == "6:2"
    assert app("--find", "?")["found"][0]["frames"] == []
    assert app.calls() == ["files/nodes"], "looking many times reads the design once"
    done = app("Seat / Heating=6:1", "Seat / Massage=6-2", "Media=6:3", "Sunroof popup=6:4")
    assert [x["screen_id"] for x in done["cases"]] == ["seat_heating", "seat_massage", "media", "sunroof_popup"]
    assert app.calls()[1:] == ["images", "images"], "the layers are known; one more for the design that is drawn smaller"
    assert [(x.figma_node, x.name, x.component) for x in repo.load_config(app.root).screens] == [
        ("6:1", "SeatScreen", False), ("6:2", "SeatScreen", False), ("6:3@0,0,960,360=1920x720", "MediaScreen", False), ("6:4", "SunroofPopup", True)]
    assert json.loads((app.root / "ui-match/specs/media.json").read_text())["frame"]["w"] == 1920
    assert [x["screen_id"] for x in app()["screens"]] == ["seat_heating", "seat_massage", "media"]
    app("--fresh")
    assert len(app.calls()) == 4


def reviewer(app):
    web = web_with(Store(app.data), app.fake)

    def review(name, **notes):
        text = web.get(f"/projects/1/cases?screen={name}", headers={"accept": "text/html"}).text
        seen = text.partition('name="seen" value="')[2].partition('"')[0]
        r = web.post(f"/projects/1/cases/{name}", data={"by": "An", "seen": seen, **notes})
        assert r.status_code == 200, r.text
        return r.json()["approved"]
    return web, review


def test_a_wrong_screen_is_replaced_until_a_person_approved_it(app):
    app("Seat / Massage=6:1")
    _, review = reviewer(app)
    assert not review("seat_massage", note_="This is the heating page")
    app("Seat / Massage=6:2")
    assert [(x.id, x.figma_node) for x in repo.load_config(app.root).screens] == [("seat_massage", "6:2")]
    assert "Massage" in (app.root / "ui-match/specs/seat_massage.json").read_text()
    assert "This is the heating page" not in (app.root / "ui-match/approvals.json").read_text()
    assert "seat_massage" in app("Other=6:2", code=2)
    assert "6:1" in app("Seat / Massage=6:1", "Other=6:1", code=2)
    assert review("seat_massage")
    assert "đã duyệt seat_massage" in app("Seat / Massage=6:1", code=2)
    assert repo.load_config(app.root).screens[0].figma_node == "6:2"


def test_a_person_removes_what_is_not_needed(app):
    app("Seat / Heating=6:1", "Media=6:3", "Seat / Massage=6:2")
    web, review = reviewer(app)
    review("media", note_="?")
    assert "Xóa luôn" in web.get("/projects/1/cases?screen=media", headers={"accept": "text/html"}).text
    ui = app.root / "app/src/main/java/com/example/climate/ui"
    assert (ui / "MediaScreen.kt").is_file()
    assert web.post("/projects/1/cases/media/drop").json()["url"] == "/projects/1/cases"
    assert [x.id for x in repo.load_config(app.root).screens] == ["seat_heating", "seat_massage"]
    left = [p.relative_to(app.root).as_posix() for p in app.root.rglob("*") if p.is_file() and "media" in p.name.lower()]
    assert left == [] and "media" not in (app.root / "ui-match/approvals.json").read_text()
    assert web.get("/projects/1/cases").status_code == 200
    (ui / "SeatScreen.kt").write_text("fun SeatScreen() { Text() }")
    assert web.post("/projects/1/cases/seat_heating/drop").status_code == 200
    assert (ui / "SeatScreen.kt").is_file()
    assert "cuối cùng" in web.post("/projects/1/cases/seat_massage/drop").json()["detail"]
    assert app("Seat / Heating=6:1")["cases"][0]["screen_id"] == "seat_heating", "it can be taken again"


def test_the_same_decision_for_several_screens(app):
    app("Seat / Heating=6:1", "Media=6:3", "Seat / Massage=6:2")
    web, _ = reviewer(app)

    def decide(action, *screens, **more):
        text = web.get("/projects/1/cases", headers={"accept": "text/html"}).text
        seen = dict(re.findall(r'name="(seen_\w+)" value="([^"]*)"', text))
        return web.post("/projects/1/cases", data={"by": "An", "action": action, "screen": list(screens), **seen, **more})
    kept = lambda: [x.id for x in repo.load_config(app.root).screens]  # noqa: E731
    assert "Chưa chọn" in decide("approved").json()["detail"]
    assert "góp ý" in decide("noted", "media").json()["detail"]
    assert "cuối cùng" in decide("deleted", *kept()).json()["detail"] and len(kept()) == 3, "all or none"
    assert decide("approved", "media", "seat_heating").json().get("approved") == 2
    text = (app.root / "ui-match/approvals.json").read_text()
    assert "media" in text and "seat_heating" in text and "seat_massage" not in text
    assert decide("noted", "seat_massage", "media", note="Too small").status_code == 200
    assert (app.root / "ui-match/approvals.json").read_text().count("Too small") == 2
    page = web.get(decide("deleted", "media", "seat_massage").json()["url"], headers={"accept": "text/html"}).text
    assert kept() == ["seat_heating"] and "Đã xóa 2 ca kiểm thử." in page


def test_what_is_wrong_is_said(app):
    assert "tên=node" in app("seat", code=2) and "tên=node" in app("=1:2", code=2)
    assert "cùng tên" in app("Seat A=6:1", "Seat / A=6:2", code=2)
    assert "1920x720" in app("--size", "wide", code=2)
    assert "9:9" in app("--picture", "9:9", code=2)
    shot = app("--picture", "6:1")["image"]
    calls = len(app.calls())
    assert app("--picture", "6:1")["image"] == shot and len(app.calls()) == calls


def test_another_display(app):
    seen = app("--size", "600x300")
    assert [x["node_id"] for x in seen["screens"]] == ["6:4"]


def test_a_whole_file():
    fake = FakeFigma({"5:0": sheet(), "1:1": figma_frame()})
    names = {f["node_id"]: f["name"] for f in fake.client().outline("FILE")}
    assert names["6:1"].endswith("Seat heating") and names["1:1"] == "Climate" and "5:21" not in names
    fake.failure = httpx.Response(400, json={"err": "Request too large"})
    with pytest.raises(figma.FigmaError, match="quá lớn"):
        fake.client().outline("FILE")
    fake.failure = httpx.Response(404, json={})
    with pytest.raises(figma.FigmaError, match="không tồn tại"):
        fake.client().outline("FILE")
    fake.failure = None
    with pytest.raises(figma.FigmaError, match="9:9"):
        fake.client().outline("FILE", "9:9")


def test_no_display_is_known():
    assert pick.display_of([]) is None and pick.split([], None) == ([], [])
    assert pick.fits_display({"w": 1, "h": 1}, None) is None


def test_small_ui_that_is_no_screen():
    def f(node, name, x, y, w, h, *texts):
        return {"node_id": node, "name": name, "page": "0:1", "x": x, "y": y, "w": w, "h": h, "texts": list(texts), "title": "", "path": []}
    frames = [f("1", "Sheet", 0, 0, 9000, 3000, "a"), f("2", "Seat", 0, 0, 1920, 720, "Seat", "OK"), f("3", "Popup / Roof", 600, 200, 600, 300, "OK"), f("4", "Left panel", 0, 0, 400, 700, "Seat"),
              f("5", "Seat 2", 2000, 0, 1920, 720, "Seat", "OK"), f("6", "Popup / Roof", 2600, 200, 600, 300, "OK"), f("7", "Note", 0, 1000, 400, 300, "Read me"), f("8", "Dial", 1000, 1000, 300, 300),
              f("9", "Dial inner", 1010, 1010, 250, 250), f("10", "Frame 7", 2000, 1000, 300, 300)]
    screens, beside = pick.split(frames, (1920, 720))
    assert [x["node_id"] for x in beside] == ["7"]
    assert [(x["node_id"], x["on"]) for x in pick.parts(frames, screens, beside)] == [("3", "2"), ("8", None)]
