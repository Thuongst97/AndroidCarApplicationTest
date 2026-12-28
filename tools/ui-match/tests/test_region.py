"""Screens that are no layer of their own: a person draws them on the picture of the design."""
import io

import httpx
import pytest
from helpers import YAML, FakeFigma, layer, words
from PIL import Image, ImageDraw

from ui_match.services import figma, region, repo, start

NODE = "5:0@200,900,960,360=1920x720"


def sheet(width=2600, height=2000, opacity=1):
    """A title, a version table and two screens in one item, drawn at half size."""
    parts = [words("5:1", "SEAT CONTROL", 200, 80, 900, 100), layer("5:2", "table", 200, 260, 2200, 450)]
    for i, x in enumerate((200, 1400)):
        parts += [words(f"5:2{i}", ("Heating", "Massage")[i], x, 840, 300, 40),
                  layer(f"5:3{i}", "back", x, 900, 960, 360, kind="RECTANGLE"),
                  layer(f"5:4{i}", "#btn_heat", x + 100, 1000, 200, 160, kind="RECTANGLE", cornerRadius=10, fills=[{"type": "SOLID", "color": {"r": 1, "g": 0, "b": 0}}]),
                  {**words(f"5:5{i}", "21.5", x + 400, 1050, 100, 40), "style": {"fontSize": 20}}]
    return layer("5:0", "Seat_R2.4", 0, 0, width, height, layer("5:00", "Sheet", 0, 0, width, height, *parts, opacity=opacity))


def drawn(top, scale=1.0) -> bytes:
    im = Image.new("RGB", (round(top["absoluteBoundingBox"]["width"] * scale), round(top["absoluteBoundingBox"]["height"] * scale)), "white")
    pen = ImageDraw.Draw(im)
    for x in (200, 1400):
        pen.rectangle([v * scale for v in (x, 900, x + 960, 1260)], fill="black")
        pen.rectangle([v * scale for v in (x + 100, 1000, x + 300, 1160)], fill="red")
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def flat(color, size) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


def test_what_a_region_looks_like():
    r = region.parse(NODE)
    assert (r.node, r.x, r.w, r.width, r.height) == ("5:0", 200, 960, 1920, 720)
    assert region.parse("5:0@1.5,2,30,40").width == 30
    for bad in ("5:0", "5:0@1,2,3", "5:0@1,2,0,40", "5:0@-1,2,30,40", "5:0@1,2,30,40=1920", "5:0@1,2,30,40&x"):
        assert region.parse(bad) is None
    assert region.base(NODE) == region.base("5:0") == "5:0"


def test_only_the_screen_is_taken_and_in_the_size_of_the_display():
    top = sheet()
    frames, images = FakeFigma({"5:0": top}, {n: drawn(top, 2) for n in ("5:0", "5:00")}).client().screens("F", [NODE], 1)
    spec = figma.to_spec(frames[NODE], "heating", "F", "dp", None)
    assert (spec["frame"]["w"], spec["frame"]["h"]) == (1920, 720)
    button, text = spec["elements"]
    assert button["id"] == "btn_heat" and button["bounds_dp"] == {"x": 200, "y": 200, "w": 400, "h": 320} and button["radius_dp"] == [20] * 4
    assert text["text"] == "21.5" and text["text_style"]["font_size_sp"] == 40
    with Image.open(io.BytesIO(images[NODE])) as im:
        assert im.size == (1920, 720)
        assert im.getpixel((5, 5)) == im.getpixel((1914, 714)) == (0, 0, 0, 255) and im.getpixel((400, 360)) == (255, 0, 0, 255)


def test_two_screens_of_one_design_need_one_picture():
    top = sheet()
    fake = FakeFigma({"5:0": top}, {n: drawn(top, 2) for n in ("5:0", "5:00")})
    fake.client().screens("F", [NODE, NODE.replace("@200", "@1400")], 1)
    assert [r.url.path.split("/")[2] for r in fake.requests if r.url.host == "api.figma.com"] == ["files", "images"]
    assert sum(r.url.host != "api.figma.com" for r in fake.requests) == 1


def test_a_design_that_is_too_large_is_put_together_from_its_layers():
    top = sheet(6000, 5000)
    fake = FakeFigma({"5:0": top}, {n: drawn(top, 0.2) for n in ("5:0", "5:00")} | {"5:30": flat("#101010", (1920, 720)), "5:40": flat("red", (400, 320)), "5:50": flat("white", (200, 80))})
    _, images = fake.client().screens("F", [NODE], 1)
    with Image.open(io.BytesIO(images[NODE])) as im:
        assert im.size == (1920, 720) and im.getpixel((1, 1)) == (16, 16, 16, 255)
        assert im.getpixel((199, 300)) == (16, 16, 16, 255) and im.getpixel((200, 300)) == (255, 0, 0, 255), "sharp to the pixel"


def test_a_flat_picture_with_little_detail_is_not_made_larger():
    top = layer("6:0", "Sheet", 0, 0, 2600, 2000, kind="RECTANGLE")
    _, images = FakeFigma({"6:0": top}, {"6:0": drawn(top, 0.5)}).client().screens("F", ["6:0" + NODE[3:]], 1)
    with Image.open(io.BytesIO(images["6:0" + NODE[3:]])) as im:
        assert im.size == (480, 180)


def test_a_box_that_is_not_on_the_design_any_more():
    with pytest.raises(figma.FigmaError, match="Seat_R2.4"):
        FakeFigma({"5:0": sheet(800, 600)}).client().screens("F", [NODE], 1)


def test_the_smallest_layer_that_shows_all_of_it_gives_the_picture():
    inner = layer("5:9", "Screens", 0, 800, 2600, 1200, layer("5:8", "a", 300, 950, 100, 100))
    alone = layer("5:0", "x", 0, 0, 2600, 2000, inner, layer("5:7", "note", 0, 0, 500, 500))
    covered = layer("5:0", "x", 0, 0, 2600, 2000, inner, layer("5:7", "popup", 400, 950, 500, 200))
    assert region.cut(alone, NODE).source == "5:9" and region.cut(covered, NODE).source == "5:0"
    assert region.cut(layer("5:0", "x", 0, 0, 2600, 2000, {**inner, "visible": False}), NODE).frame["children"] == []


def test_a_region_in_screens_yaml(tmp_path):
    (tmp_path / "ui-match").mkdir()
    (tmp_path / "ui-match" / "screens.yaml").write_text(YAML.replace("1:1", NODE), encoding="utf-8")
    assert repo.load_config(tmp_path).screens[0].figma_node == NODE


def test_large_items_are_read_to_the_bottom():
    """The first call to Figma ends after five levels, and a screen can be further inside."""
    def item(deep):
        inside = [layer("7:5", "Frame 1", 100, 100, 1920, 720), layer("7:6", "Frame 2", 100, 900, 1920, 720)] if deep else []
        return layer("7:1", "Sheet", 0, 0, 2600, 2000, layer("7:2", "a", 0, 0, 2500, 1900, layer("7:3", "b", 0, 0, 2400, 1850, layer("7:4", "c", 0, 0, 2300, 1800, *inside))))
    fake = FakeFigma({"7:1": item(False)})
    full = FakeFigma({"7:1": item(True)})
    handle = fake.handle
    fake.handle = lambda r: full.handle(r) if r.url.path.endswith("/nodes") else handle(r)
    for node in (None, "7:1"):
        frames = fake.client().frames("F", node)
        start.arrange(frames)
        assert [f["node_id"] for f in frames if f.get("screen")] == ["7:5", "7:6"]
        assert [100, 100, 1920, 720] in frames[0]["guides"]["boxes"]


def deep_file(levels, kind="GROUP", top="FRAME"):
    """Screens below `levels` wrappers. The first call answers like Figma: five levels, and nothing below."""
    inside = [layer("8:1", "Frame 1", 100, 100, 1920, 720), layer("8:2", "Frame 2", 100, 900, 1920, 720)]
    for i in range(levels):
        inside = [layer(f"9:{i}", f"Group {i}", 0, 0, 2600, 2000, *inside, kind=kind)]
    fake = FakeFigma({"7:1": layer("7:1", "Sheet", 0, 0, 2600, 2000, *inside, kind=top)})
    handle = fake.handle

    def cut(x, depth):
        return {**x, "children": [cut(c, depth - 1) for c in x.get("children", [])] if depth else []}

    def answer(r):
        depth = r.url.params.get("depth")
        if not depth or not r.url.host == "api.figma.com":
            return handle(r)
        data = handle(r).json()
        if "document" in data:
            data["document"] = cut(data["document"], int(depth))
        else:
            data["nodes"] = {k: {"document": cut(v["document"], int(depth))} for k, v in data["nodes"].items()}
        return httpx.Response(200, json=data)
    fake.handle = answer
    return fake


@pytest.mark.parametrize("levels", [1, 3, 11, 30, 100])
@pytest.mark.parametrize("node", [None, "7:1"])
def test_screens_are_found_at_any_depth(levels, node):
    fake = deep_file(levels)
    frames = fake.client().frames("F", node)
    start.arrange(frames)
    assert [f["node_id"] for f in frames if f.get("screen")] == ["8:1", "8:2"]
    assert len(fake.requests) <= 2


def test_sections_in_sections():
    frames = deep_file(9, "SECTION", "SECTION").client().frames("F")
    assert [f["node_id"] for f in frames] == ["8:1", "8:2"], "the screens are not inside anything but sections"


def test_a_design_that_is_too_much_for_figma_is_read_in_part():
    fake = deep_file(6)
    answer = fake.handle
    fake.handle = lambda r: httpx.Response(400, json={"err": "Request too large"}) if r.url.path.endswith("/nodes") and "depth" not in r.url.params else answer(r)
    frames = fake.client().frames("F")
    start.arrange(frames)
    assert sum(bool(f.get("screen")) for f in frames) == 2


def test_an_agent_can_name_a_region():
    frames = FakeFigma({"5:0": sheet()}).client().frames("F")
    assert [f["node_id"] for f in start.designs(frames)] == ["5:0"], "a person looks at it first"
    picked, _ = start.choose(frames, None, [NODE], False)
    assert picked[0]["node_id"] == NODE and (picked[0]["w"], picked[0]["h"]) == (1920, 720)
