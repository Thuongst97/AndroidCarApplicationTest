"""After the first time: what is different in Figma, and the icons and pictures of the design."""
import copy
import json

import httpx
import pytest
from helpers import FakeFigma, layer, png, words
from test_exported import new_app, web_with

from ui_match import cli
from ui_match.services import assets, design, repo
from ui_match.store import Store, UserError

LINK = "https://www.figma.com/design/FILE/x?node-id=5-0"
RED = [{"type": "SOLID", "color": {"r": 1, "g": 0, "b": 0}}]
SVG = b'<svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M1 1L9 9" fill="white"/></svg>'


def icon(node, x, y, name="Seat / heat", size=48, **more):
    return layer(node, name, x, y, size, size, layer(f"{node}v", "Vector", x + 4, y + 4, 40, 40, kind="VECTOR", fills=RED), kind="INSTANCE", **more)


def screen(node, name, x, *texts):
    return layer(node, name, x, 500, 1920, 720, *(words(f"{node}{i}", t, x + 100, 600 + i * 50) for i, t in enumerate(texts)),
                 layer(f"{node}9", "#btn_heat", x + 900, 700, 200, 100, icon(f"{node}8", x + 910, 710), kind="FRAME"))


class Designer(FakeFigma):
    """Every change gives the file a new version."""

    def __init__(self):
        super().__init__({"5:0": layer("5:0", "Seats", 0, 0, 9000, 3000, screen("6:1", "Seat heating", 0, "Seat", "Heating", "Level 3"),
                                       screen("6:2", "Seat massage", 2500, "Seat", "Massage", "Wave", "Strong"))})
        self.version, self.meta, self.asked = 1, True, []

    @property
    def screens(self):
        return self.frames["5:0"]["children"]

    def edit(self, change):
        change(self.screens)
        self.version += 1

    def handle(self, request):
        path = request.url.path
        if request.url.host != "api.figma.com":
            node = path[1:]
            return httpx.Response(200, content=self.images.get(node) or (SVG if node.startswith("svg-") else png(size=(1920, 720))))
        if path.endswith("/meta"):
            return httpx.Response(200, json={"file": {"version": str(self.version)}}) if self.meta else httpx.Response(403, json={"err": "Invalid scope"})
        if path == "/v1/files/FILE/images":
            self.asked.append("fills")
            return httpx.Response(200, json={"meta": {"images": {"photo": "https://files.example/photo"}}})
        self.asked.append(path.split("/")[2] + ("/nodes" if path.endswith("nodes") else ""))
        if "/images/" in path and request.url.params["format"] == "svg":
            return httpx.Response(200, json={"images": {i: f"https://files.example/svg-{i}" for i in request.url.params["ids"].split(",")}})
        return super().handle(request)


@pytest.fixture
def app(tmp_path, monkeypatch, capsys):
    root, fake = new_app(tmp_path), Designer()
    monkeypatch.chdir(root)

    def run(*args, code=0):
        fake.asked.clear()
        assert cli.main([*args, "--json", "--data", str(tmp_path / "data")], figma_client=fake.client) == code
        out = capsys.readouterr()
        run.err = out.err
        return json.loads(out.out) if not code else out.err
    run.root, run.fake, run.data = root, fake, tmp_path / "data"
    run("pick", LINK, "Seat / Heating=6:1", "Seat / Massage=6:2")
    return run


def rows(report):
    return {r["screen_id"]: (r["status"], r["do"]) for r in report["screens"]}


def test_nothing_changed_costs_no_call_of_the_month(app):
    seen = app("updates")
    assert seen["changed"] is False and seen["quick_check"] and app.fake.asked == []
    app.fake.version += 1  # something else in the file was edited
    seen = app("updates")
    assert seen["changed"] is False and app.fake.asked == ["files/nodes"]
    app("updates", "--seen")
    app("updates")
    assert app.fake.asked == []


def test_each_screen_says_what_it_needs(app):
    def change(screens):
        heating, massage = screens
        heating["children"][2]["characters"] = "Level 2"
        massage["children"][-1]["children"][0]["children"][0]["fills"] = []
        screens.append(screen("6:3", "Seat cooling", 5000, "Ventilation", "Off"))
        screens.append(layer("6:4", "Notes", 7500, 500, 400, 300, words("6:41", "Please check", 7510, 510)))
    app.fake.edit(change)
    seen = app("updates")
    assert rows(seen) == {"seat_heating": ("changed", ["update_tests", "update_implementation"]), "seat_massage": ("picture", ["update_implementation"])}
    assert seen["screens"][0]["changes"] == [{"element_id": "root/text_3", "change": "text", "from": "Level 3", "to": "Level 2"}]
    assert [(f["node_id"], f["do"]) for f in seen["new"]] == [("6:3", ["write_tests", "implement"]), ("6:4", ["write_tests", "implement"])]
    assert "Level 3" in (app.root / "ui-match/specs/seat_heating.json").read_text(), "looking changes nothing"
    done = app("updates", "--apply", "seat_heating")
    assert app.fake.asked == ["images"] and done["still_waiting"] == ["seat_massage"] and done["review_again"] == []
    assert "Level 2" in (app.root / "ui-match/specs/seat_heating.json").read_text()
    assert app("updates", "--seen")["still_waiting"] == ["seat_massage"]
    assert rows(app("updates")) == {"seat_heating": ("same", []), "seat_massage": ("picture", ["update_implementation"])}, "the quick check hides nothing"
    app("updates", "--apply", "seat_massage")
    seen = app("updates")
    assert seen["changed"] is False and app.fake.asked == [], "notes that were looked at are not listed again"


def test_values_only_need_the_ui(app):
    def change(screens):
        screens[0]["children"][-1]["absoluteBoundingBox"]["x"] += 20
        screens[0]["children"][-1].update(cornerRadius=12, fills=RED)
    app.fake.edit(change)
    seen = app("updates")["screens"][0]
    assert seen["do"] == ["update_implementation"] and {(c["element_id"], c["change"]) for c in seen["changes"]} >= {("btn_heat", "x"), ("btn_heat", "radius")}


def copied(frame, prefix="9"):
    new = copy.deepcopy(frame)

    def rename(x):
        x["id"] = prefix + x["id"]
        for c in x["children"]:
            rename(c)
    rename(new)
    return new


def test_a_screen_that_was_copied_has_new_ids_but_keeps_its_tags(app):
    lock = (app.root / "ui-match/ui-match.lock.json")
    before = json.loads(lock.read_text())["screens"]["seat_heating"]["elements"]
    app.fake.edit(lambda screens: screens.__setitem__(0, copied(screens[0])))
    seen = app("updates")
    assert rows(seen) == {"seat_heating": ("moved", []), "seat_massage": ("same", [])} and seen["new"] == []
    assert seen["screens"][0]["figma_node"] == "96:1" and seen["screens"][0]["old_node"] == "6:1"
    done = app("updates", "--apply", "seat_heating")
    assert done["review_again"] == [] and not done["still_waiting"]
    assert repo.load_config(app.root).screen("seat_heating").figma_node == "96:1"
    after = json.loads(lock.read_text())["screens"]["seat_heating"]["elements"]
    assert after == {f"9{n}": e for n, e in before.items()} != {}


def test_a_newer_version_next_to_the_old_one(app):
    def change(screens):
        new = copied(screens[0])
        new["children"][2]["characters"] = "Level 1"
        new["children"].append(words("9new", "Auto", 100, 900))
        screens.append(new)
        for x in [new, *new["children"]]:
            x["absoluteBoundingBox"]["x"] += 5000
        new["children"][-2]["children"][0]["absoluteBoundingBox"]["x"] += 5000
        new["children"][-2]["children"][0]["children"][0]["absoluteBoundingBox"]["x"] += 5000
        new["children"][0]["characters"], new["children"][1]["characters"] = "Seat", "Heating"
    app.fake.edit(change)
    seen = app("updates")
    assert rows(seen)["seat_heating"] == ("same", []) and [f["node_id"] for f in seen["new"]] == ["96:1"]
    done = app("updates", "--apply", "seat_heating=96-1")
    assert done["review_again"] == ["seat_heating"] and "Auto" in (app.root / "ui-match/specs/seat_heating.json").read_text()


def test_a_screen_that_is_gone(app):
    app.fake.edit(lambda screens: screens.pop(1))
    seen = app("updates")
    assert rows(seen)["seat_massage"] == ("gone", ["ask_person"])
    before = (app.root / "ui-match/screens.yaml").read_text()
    assert "seat_massage" in app("updates", "--apply", "seat_massage", code=2)
    assert "nope" in app("updates", "--apply", "nope", code=2)
    assert (app.root / "ui-match/screens.yaml").read_text() == before


def test_a_token_that_cannot_ask_for_the_version(app):
    app.fake.meta = False
    seen = app("updates")
    assert not seen["quick_check"] and seen["changed"] is False and "file_metadata:read" in app.err
    assert "tệp Figma khác" in app("updates", LINK.replace("FILE", "OTHER"), code=2)


def test_edited_again_between_looking_and_taking(app):
    app.fake.edit(lambda s: s[0]["children"][2].update(characters="Level 2"))
    app("updates")
    app.fake.edit(lambda s: s[0]["children"][2].update(characters="Level 1"))
    app("updates", "--apply", "seat_heating")
    assert "Level 1" in (app.root / "ui-match/specs/seat_heating.json").read_text()


def test_the_page(app):
    web = web_with(Store(app.data), app.fake)
    html = {"accept": "text/html"}
    assert "Kiểm tra Figma" in web.get("/projects/1/designs", headers=html).text
    app.fake.edit(lambda s: s[0]["children"][2].update(characters="Level 2"))
    assert web.post("/projects/1/designs/updates").json()["url"] == "/projects/1/designs"
    text = web.get("/projects/1/designs", headers=html).text
    assert "Bản thiết kế đã đổi" in text and "Sửa kiểm thử" in text and "Level 3 → Level 2" in text
    assert web.post("/projects/1/designs/updates/apply").status_code == 400
    assert web.post("/projects/1/designs/updates/apply", data={"screen": "seat_heating"}).status_code == 200
    assert "Mọi màn hình đang dùng bản thiết kế mới nhất" in web.get("/projects/1/designs", headers=html).text


# ---- Icons and pictures ----------------------------------------------------------------------------------

def test_icons_are_exported_once(app):
    listed = app("assets", "--list")
    assert [(a["name"], a["kind"], a["state"], [u["screen_id"] for u in a["used_in"]]) for a in listed["assets"]] == [
        ("ic_heat", "icon", "to_export", ["seat_heating", "seat_massage"])]
    assert listed["assets"][0]["used_in"][0]["bounds_dp"] == {"x": 910, "y": 210, "w": 48, "h": 48}
    assert app.fake.asked == [] and not (app.root / "ui-match/assets").exists()
    done = app("assets", "--screen", "seat_heating")["assets"][0]
    assert done["state"] == "new" and done["files"] == ["ic_heat.svg", "ic_heat.xml"] and done["put_in"] == "drawable" and app.fake.asked == ["images"]
    assert 'android:fillColor="#FFFFFF"' in (app.root / "ui-match/assets/ic_heat.xml").read_text()
    assert app("assets")["assets"][0]["state"] == "same" and app.fake.asked == []
    done = app("assets", "--only", "ic_heat", "--png", "--scale", "3")["assets"][0]
    assert "ic_heat.png" in done["files"]
    assert "nope" in app("assets", "--only", "nope", code=2)


def test_after_an_edit_only_the_new_icon_is_exported(app):
    app("assets")
    app.fake.edit(lambda s: s[0]["children"][-1]["children"][0]["children"][0].update(fills=[]))
    app("updates")
    app("updates", "--apply", "seat_heating")
    assert [(a["name"], a["state"]) for a in app("assets")["assets"]] == [("ic_heat_2", "new"), ("ic_heat", "same")]


def test_what_is_an_asset():
    photo = [{"type": "IMAGE", "imageRef": "photo"}]
    frame = layer("1:0", "Screen", 0, 0, 1920, 720,
                  layer("1:1", "Cover", 0, 0, 300, 300, kind="RECTANGLE", fills=photo),
                  layer("1:2", "Backdrop", 400, 0, 900, 700, words("1:3", "Now playing", 410, 10), icon("1:4", 500, 100), fills=photo),
                  layer("1:5", "Button", 0, 400, 100, 100, layer("1:6", "bg", 0, 400, 100, 100, kind="RECTANGLE")),
                  layer("1:7", "Toolbar", 0, 600, 600, 60, icon("1:8", 0, 600, "Icon / back"), icon("1:9", 100, 600, "Frame 12")),
                  icon("1:10", 0, 0, visible=False), layer("1:11", "Car", 1300, 0, 600, 600, kind="VECTOR"))
    assert [(a["node_id"], a["kind"]) for a in assets.find(frame)] == [("1:1", "picture"), ("1:2", "background"), ("1:4", "icon"), ("1:8", "icon"), ("1:9", "icon"), ("1:11", "icon")]
    row = {"kind": "icon", "name": "Frame 12", "node_id": "1:9", "used_in": [{"screen_id": "media"}]}
    assert assets.name_of(row, set()) == "ic_media_1_9" and assets.name_of({**row, "name": "Icon / back"}, {"ic_back"}) == "ic_back_2"


def test_pictures_and_backgrounds(app):
    def change(screens):
        screens[0]["children"].append(layer("7:1", "Cover", 10, 510, 100, 100, kind="RECTANGLE", fills=[{"type": "IMAGE", "imageRef": "cover"}]))
        screens[0]["children"].append(layer("7:2", "Backdrop", 10, 800, 400, 300, words("7:3", "On top", 20, 810), fills=[{"type": "IMAGE", "imageRef": "photo"}]))
    app.fake.images["photo"] = b"\xff\xd8\xff\xe0 jpg"
    app.fake.edit(change)
    app("updates")
    app("updates", "--apply", "seat_heating")
    done = {a["name"]: a for a in app("assets", "--screen", "seat_heating")["assets"]}
    assert done["img_cover"]["files"] == ["img_cover.png"] and done["img_cover"]["put_in"] == "drawable-xhdpi"
    assert done["img_backdrop"]["files"] == ["img_backdrop.jpg"] and done["img_backdrop"]["put_in"] == "drawable-nodpi"


def vector(body, head='width="24" height="24" viewBox="0 0 24 24" fill="none"'):
    return assets.to_vector(f'<svg {head} xmlns="http://www.w3.org/2000/svg">{body}</svg>'.encode())


def test_vector_drawables():
    import xml.etree.ElementTree as ET
    made = vector('<g clip-path="url(#a)"><path fill-rule="evenodd" d="M0 0h1v1z" fill="#f00" fill-opacity="0.5"/><circle cx="12" cy="12" r="4" stroke="white" stroke-width="2" stroke-linecap="round"/>'
                  '<rect x="1" y="1" width="10" height="4" rx="2" fill="black"/><rect width="3" height="3" fill="black"/><line x1="1" y1="2" x2="3" y2="4" stroke="#123456"/><ellipse cx="5" cy="5" rx="2" ry="1" fill="blue" opacity="0.4"/></g>'
                  '<defs><clipPath id="a"><rect width="24" height="24" fill="white"/></clipPath></defs>')
    ET.fromstring(made)
    assert made.count("<path") == 6 and 'android:fillAlpha="0.5"' in made and "#FF0000" in made and 'fillType="evenOdd"' in made and 'strokeLineCap="round"' in made
    for body in ('<path d="M0 0" fill="url(#g)"/>', '<path d="M0 0" transform="rotate(4)"/>', '<g mask="url(#m)"><path d="M0 0"/></g>', '<text>a</text>', "", '<g opacity="0.5"><path d="M0 0"/><path d="M1 1"/></g>',
                 '<g clip-path="url(#b)"><path d="M0 0"/></g>', '<path d="M0 0" stroke-width="1" stroke="gradient"/>', '<circle r="1em"/>'):
        assert vector(body) is None, body
    assert assets.to_vector(b"no") is None and vector('<path d="M0 0"/>', 'viewBox="1 1 2 2"') is None


def test_without_screens(store, tmp_path):
    from ui_match.services import start, workflow
    config, _ = start.declare(new_app(tmp_path), "FILE", [])
    with store.session() as s, pytest.raises(UserError, match="chưa có màn hình"):
        design.check(store, workflow.open_repo(store, s, config.root), None)
