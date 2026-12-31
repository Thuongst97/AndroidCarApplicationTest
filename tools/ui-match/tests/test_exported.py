"""Screens that a person named: the file of the Figma plugin, and one link for each screen."""
import base64
import io
import json
import zipfile

import httpx
import pytest
from helpers import FakeFigma, figma_frame, layer, png
from PIL import Image
from test_cases import GRADLE
from test_web import Web

from ui_match import cli
from ui_match.services import exported, figma, repo
from ui_match.store import UserError

URL = "https://www.figma.com/design/FILE/x?node-id="


def new_app(tmp_path):
    root = tmp_path / "app"
    (root / "app").mkdir(parents=True)
    (root / "settings.gradle.kts").write_text("", encoding="utf-8")
    (root / "app/build.gradle.kts").write_text(GRADLE, encoding="utf-8")
    return root


def web_with(store, fake):
    web = Web(store)
    web.app.state.figma = lambda value=None: fake.client(value or "figd_x")
    return web


def sheet_figma():
    """The screens are deep in an item with much else in it."""
    screens = [figma_frame(node_id="7:1"), {**figma_frame(node_id="7:2"), "name": "Seats"}]
    top = layer("5:0", "2.1 Release", 0, 0, 5000, 4000, layer("5:1", "Sheet", 0, 0, 5000, 4000, layer("5:2", "table", 0, 0, 900, 300), *screens))
    return FakeFigma({"5:0": top}, {n: png() for n in ("7:1", "7:2")})


def file_of(*frames, scale=2, names=None, **more) -> bytes:
    """What ui.html of the plugin saves."""
    screens = [{"id": f["id"], "name": (names or {}).get(f["id"], f["name"]), "document": f, "png": base64.b64encode(png(scale=scale)).decode()} for f in frames]
    return json.dumps({"format": "ui-match-figma", "version": 1, "file_key": "FILE", "file_name": "AVN", "display": None, "screens": screens, **more}).encode()


def upload(raw):
    return {"design": ("avn.uimatch.json", raw, "application/json")}


# ---- Several links ---------------------------------------------------------------------------------------

def test_links():
    assert figma.parse_links(f"{URL}1-2") == ("FILE", ["1:2"], False)
    assert figma.parse_links("https://www.figma.com/design/FILE/x") == ("FILE", [], False)
    assert figma.parse_links(f" {URL}1-2\n\n{URL}1-3&t=a\n{URL}1-2 ") == ("FILE", ["1:2", "1:3"], True)
    with pytest.raises(figma.FigmaError, match="nhiều tệp"):
        figma.parse_links(f"{URL}1-2 https://www.figma.com/design/OTHER/x?node-id=1-3")
    with pytest.raises(figma.FigmaError, match="Liên kết thứ 2"):
        figma.parse_links(f"{URL}1-2 https://www.figma.com/design/FILE/x")
    with pytest.raises(figma.FigmaError):
        figma.parse_links("  ")


def test_each_link_is_one_screen_of_a_new_project(store, tmp_path):
    root = new_app(tmp_path)
    fake = sheet_figma()
    web = web_with(store, fake)
    r = web.post("/projects", data={"repo_dir": str(root), "link": f"{URL}7-1\n{URL}7-2", "token": "figd_x", "review": "1"}, headers={"accept": "application/json"})
    assert r.status_code == 200 and r.json()["url"].endswith("/cases"), r.text
    assert [(x.id, x.figma_node, x.component) for x in repo.load_config(root).screens] == [("climate", "7:1", False), ("seats", "7:2", False)]
    asked = [x.url.path for x in fake.requests if x.url.host == "api.figma.com"]
    assert asked == ["/v1/files/FILE/nodes", "/v1/images/FILE"], "the file itself is not read, and the layers only once"


def test_links_on_the_page_of_the_designs(store):
    web = web_with(store, sheet_figma())
    p = web.post("/projects", data={"title": "Links"}, headers={"accept": "application/json"}).json()["id"]
    text = web.post(f"/projects/{p}/designs/figma-check", data={"link": f"{URL}7-1 {URL}7-2", "token": "figd_x"}).text
    assert text.count('checked aria-label="Lấy') == 2 and "2.1 Release" not in text and "Mỗi liên kết là một màn hình" in text


def test_a_section_is_not_a_screen():
    fake = FakeFigma({"1:1": figma_frame(), "9:0": {**layer("9:0", "All", 0, 0, 9000, 9000), "type": "SECTION"}})
    with pytest.raises(figma.FigmaError, match="“All” không phải một màn hình"):
        fake.client().exactly("FILE", ["1:1", "9:0"])


def test_screens_that_are_too_much_at_once_are_read_one_by_one():
    fake, answer = sheet_figma(), None

    def handle(request):
        if "," in request.url.params.get("ids", ""):
            return httpx.Response(400, json={"err": "Request too large"})
        return answer(request)
    answer, fake.handle = fake.handle, handle
    assert [f["name"] for f in fake.client().exactly("FILE", ["7:1", "7:2"])] == ["Climate", "Seats"]


# ---- The file of the plugin ------------------------------------------------------------------------------

def test_a_project_from_the_file_asks_figma_nothing(store, tmp_path):
    root = new_app(tmp_path)
    fake = sheet_figma()
    web = web_with(store, fake)
    raw = file_of(figma_frame(node_id="7:1"), figma_frame(node_id="7:2"), names={"7:2": "Seats / Off"})
    r = web.post("/projects", data={"repo_dir": str(root), "link": ""}, files=upload(raw), headers={"accept": "application/json"})
    assert r.status_code == 200 and r.json()["url"].endswith("/cases"), r.text
    assert not fake.requests
    config = repo.load_config(root)
    assert config.figma_file == "FILE" and [(x.id, x.figma_node) for x in config.screens] == [("climate", "7:1"), ("seats_off", "7:2")]
    assert len(json.loads((root / "ui-match/specs/climate.json").read_text())["elements"]) == 4
    with Image.open(root / "ui-match/specs/climate.png") as im:
        assert im.size == (800, 480), "in the size of the device, not in the one of the plugin"
    # The design changed: the same screens, and one more.
    p = r.json()["id"]
    raw = file_of(figma_frame(node_id="7:1"), figma_frame(node_id="7:3"), names={"7:1": "Another name", "7:3": "Media"})
    r = web.post(f"/projects/{p}/designs/exported", files=upload(raw), headers={"accept": "application/json"})
    assert r.status_code == 200 and len(r.json()["designs"]) == 2, r.text
    assert [x.id for x in repo.load_config(root).screens] == ["climate", "seats_off", "media"]


def test_without_a_repository(store):
    web = Web(store)
    r = web.post("/projects", data={"title": "Look"}, files=upload(file_of(figma_frame())), headers={"accept": "application/json"})
    p = r.json()["id"]
    raw = file_of(figma_frame(), figma_frame(node_id="1:9"), names={"1:1": "Other"})
    assert web.post(f"/projects/{p}/designs/exported", files=upload(raw)).status_code == 200
    text = web.get(f"/projects/{p}/designs?tab=plugin").text
    assert "Xem ca kiểm thử" in text and ">climate<" in text and ">climate_2<" in text and ">other<" not in text


def test_a_design_drawn_smaller_than_the_display():
    small = exported.Exported(file_of(figma_frame(), layer("1:8", "Popup", 0, 0, 300, 300), display="1600x960"))
    screen, popup = small.frames
    assert (screen["w"], screen["h"]) == (1600, 960) and popup["node_id"] == "1:8"
    frames, images = small.screens("FILE", [screen["node_id"]], 1)
    spec = figma.to_spec(frames[screen["node_id"]], "climate", "FILE", "dp", None)
    assert spec["elements"][0]["bounds_dp"] == {"x": 48, "y": 48, "w": 600, "h": 400}
    with Image.open(io.BytesIO(images[screen["node_id"]])) as im:
        assert im.size == (1600, 960)
    same = exported.Exported(file_of(figma_frame(), display="800x480"))
    assert same.frames[0]["node_id"] == "1:1"


@pytest.mark.parametrize("raw", [b"", b"\x89PNG", b"[]", b"{}", file_of(), file_of(figma_frame(), version=2), file_of(figma_frame(), file_key="../x"), file_of(figma_frame(), display=5),
                                 file_of(figma_frame(node_id="1/../2")), file_of({"id": "1:1", "name": "x"}), file_of(figma_frame()).replace(b'"png": "', b'"png": "*')])
def test_other_files_are_refused(store, raw):
    with pytest.raises(UserError, match="không phải tệp xuất"):
        exported.Exported(raw)
    r = Web(store).post("/projects", data={"title": "x"}, files=upload(raw), headers={"accept": "application/json"})
    assert r.status_code == 400 and "tiện ích UI Match" in r.json()["detail"]


def test_the_picture_must_be_a_png_and_the_file_not_too_large(monkeypatch):
    data = json.loads(file_of(figma_frame()))
    data["screens"][0]["png"] = base64.b64encode(b"GIF89a").decode()
    with pytest.raises(UserError, match="PNG"):
        exported.Exported(json.dumps(data).encode()).screens("FILE", ["1:1"], 1)
    with pytest.raises(UserError, match="3:3"):
        exported.Exported(file_of(figma_frame())).screens("FILE", ["3:3"], 1)
    monkeypatch.setattr(exported, "MAX_FILE", 100)
    with pytest.raises(UserError, match="300 MB"):
        exported.read(io.BytesIO(file_of(figma_frame())))


def test_in_a_terminal(tmp_path, monkeypatch, capsys):
    root = new_app(tmp_path)
    monkeypatch.chdir(root)
    (tmp_path / "avn.uimatch.json").write_bytes(file_of(figma_frame(node_id="7:1")))
    data = ["--json", "--data", str(tmp_path / "data")]
    assert cli.main(["cases", str(tmp_path / "avn.uimatch.json"), *data]) == 0
    assert [x["screen_id"] for x in json.loads(capsys.readouterr().out)["cases"]] == ["climate"]
    fake = sheet_figma()
    assert cli.main(["cases", f"{URL}7-1", f"{URL}7-2", *data], figma_client=fake.client) == 0
    assert [x["screen_id"] for x in json.loads(capsys.readouterr().out)["cases"]] == ["climate", "seats"]


def test_the_plugin_can_be_downloaded(store):
    r = Web(store).get("/ui-match-figma-plugin.zip")
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        manifest = json.loads(z.read("ui-match-figma-plugin/manifest.json"))
        assert {f"ui-match-figma-plugin/{manifest[x]}" for x in ("main", "ui")} < set(z.namelist())
    assert manifest["networkAccess"] == {"allowedDomains": ["none"]}
