import httpx
import pytest
from helpers import FakeFigma, figma_frame, group, layer, LAYERS, words

from ui_match.services import figma, start
from ui_match.store import spec_hash


def test_links():
    assert figma.parse_link("https://www.figma.com/design/AbC123/Climate?node-id=12-345&t=x") == ("AbC123", "12:345")
    assert figma.parse_link("https://www.figma.com/file/AbC123/Climate")[0] == "AbC123"
    for bad in ("", "https://evil.example/design/AbC123/x", "AbC 123"):
        with pytest.raises(figma.FigmaError):
            figma.parse_link(bad)


def test_token_only_goes_to_the_api_host():
    fake = FakeFigma()
    fake.client("figd_secret").images("FILE", ["1:1"], 1)
    for r in fake.requests:
        assert ("X-Figma-Token" in r.headers) == (r.url.host == "api.figma.com")
        assert "figd_secret" not in str(r.url)


@pytest.mark.parametrize("response, title", [
    (httpx.Response(403, json={"err": "Invalid token"}), "Sai token"),
    (httpx.Response(403, json={"err": "Token expired"}), "hết hạn"),
    (httpx.Response(403, json={"err": "Invalid scope(s): need file_content:read"}), "thiếu quyền"),
    (httpx.Response(404, json={"err": "Not found"}), "Không có quyền đọc file"),
    (httpx.Response(429, headers={"Retry-After": "86400"}), "hết lượt"),
    (httpx.Response(500), "500"),
])
def test_every_failure_says_what_to_do(response, title):
    fake = FakeFigma()
    fake.failure = response
    with pytest.raises(figma.FigmaError) as e:
        fake.client().frames("FILE")
    assert title in e.value.title


def test_short_rate_limit_is_waited_out():
    waits, answers = [], [httpx.Response(429, headers={"Retry-After": "3"}), httpx.Response(200, json={"document": {"children": []}})]
    client = figma.FigmaClient("t", transport=httpx.MockTransport(lambda r: answers.pop(0)), sleep=waits.append)
    assert client.frames("FILE") == [] and waits == [3]


def test_hidden_layers_and_repeated_names():
    frame = figma_frame([("row", (0, 0, 80, 40), None, "2:1"), ("row", (0, 50, 80, 40), None, "2:2"), ("gone", (0, 90, 10, 10), None, "2:3")])
    frame["children"][2]["visible"] = False
    assert [e["id"] for e in figma.to_spec(frame, "s", "F", "dp", None)["elements"]] == ["row_0", "row_1"]


def test_hash_ignores_the_time_of_the_sync():
    a, b = (figma.to_spec(figma_frame(LAYERS), "s", "F", "dp", None, at) for at in ("2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z"))
    assert spec_hash(a) == spec_hash(b)
    assert spec_hash(a) != spec_hash(figma.to_spec(figma_frame(LAYERS[:2]), "s", "F", "dp", None))


# ---- Screens inside a large frame ------------------------------------------------------------------------

def client_of(*layers, deeper=None):
    fake = FakeFigma({x["id"]: x for x in layers})
    if deeper:
        handle = fake.handle
        fake.client = lambda token="figd_secret": figma.FigmaClient(token, transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"nodes": {deeper["id"]: {"document": deeper}}}) if fake.requests.append(r) is None and r.url.path.endswith("/nodes")
            else (fake.requests.pop(), handle(r))[1]), sleep=lambda _: None)
    return fake


def test_screens_and_notes_on_one_large_frame():
    fake = client_of(group("2:1", "2.1", "Climate", 10), group("2:2", "2.2", "Media", 15, x=4000))
    frames = fake.client().frames("k")
    chosen, _ = start.choose(frames, None, [], False)
    assert len(chosen) == 25 and len(fake.requests) == 1
    assert {(f["w"], f["h"]) for f in chosen} == {(1920, 720)}
    assert [f["name"] for f in chosen][:2] == ["2.1 / Climate 0", "2.1 / Climate 1"] and chosen[10]["name"] == "2.2 / Media 0"
    assert not any(start.is_component(f, frames) for f in chosen)
    assert start.composable_name(chosen[0]["name"]) == "Climate0Screen"
    # The link of one group, and of one screen in it.
    assert len(start.choose(frames, "2:2", [], False)[0]) == 15
    assert [f["node_id"] for f in start.choose(frames, "2:130", [], False)[0]] == ["2:130"]
    # A person who names the size of the large frame gets that.
    assert [f["node_id"] for f in start.choose(frames, None, [], False, [(2700, 9100)])[0]] == ["2:1"]


def test_panels_in_a_normal_screen_are_not_screens():
    home = layer("1:1", "Home", 0, 0, 1920, 720, layer("1:2", "Left", 0, 0, 900, 720), layer("1:3", "Right", 960, 0, 900, 720))
    frames = client_of(home).client().frames("k")
    assert [f["node_id"] for f in start.choose(frames, None, [], False)[0]] == ["1:1"] and "board" not in frames[0]


@pytest.mark.parametrize("kind", ["FRAME", "GROUP", "SECTION", "INSTANCE"])
@pytest.mark.parametrize("item", ["FRAME", "GROUP", "INSTANCE", "RECTANGLE"])
def test_a_design_is_not_a_screen_only_items_in_it_are(kind, item):
    """Popups, buttons, notes and pictures lie around the screens. Any kind of layer can hold them."""
    picture = {"fills": [{"type": "IMAGE"}]} if item == "RECTANGLE" else {}
    design = layer("1:0", "Design", 0, 0, 4000, 2000, layer("1:1", "Home", 100, 100, 1920, 720, kind=item, **picture), layer("1:2", "Popup", 2200, 100, 800, 400),
                   layer("1:3", "Button", 2200, 600, 300, 200), words("1:4", "Tap to open", 100, 900), layer("1:5", "Home on", 100, 1000, 1920, 720, kind=item, **picture), kind=kind)
    frames = client_of(design, layer("1:9", "Arrow", 0, 0, 40, 40, kind="GROUP")).client().frames("k")
    assert [f["name"] for f in start.choose(frames, None, [], False)[0]] == ["Home", "Home on"]
    popup = next(f for f in frames if f["name"] == "Popup")  # still there for who wants it, as a part of a screen
    assert start.is_component(popup, frames) and all(f["name"] != "Arrow" for f in frames)


def test_other_sizes_are_left_out():
    frames = client_of(layer("1:1", "Home", 0, 0, 1920, 720), layer("1:2", "Off", 0, 0, 1920, 720), layer("1:3", "Icon sheet", 0, 0, 700, 700)).client().frames("k")
    chosen, skipped = start.choose(frames, None, [], False)
    assert [f["name"] for f in chosen] == ["Home", "Off"] and [f["name"] for f in skipped] == ["Icon sheet"]
    assert [f["name"] for f in start.choose(frames, None, [], False, [(700, 700)])[0]] == ["Icon sheet"]


def test_link_to_a_frame_far_inside():
    far = layer("9:9", "Popup", 0, 0, 1920, 720)
    fake = client_of(layer("1:1", "Home", 0, 0, 1920, 720), deeper=far)
    frames = fake.client().frames("k", "9:9")
    assert len(fake.requests) == 2 and [f["node_id"] for f in start.choose(frames, "9:9", [], False)[0]] == ["9:9"]
    text = client_of(layer("1:1", "Home", 0, 0, 1920, 720), deeper=words("9:8", "Hello", 0, 0))
    assert [f["node_id"] for f in text.client().frames("k", "9:8")] == ["1:1"]


def test_look_further_into_a_frame():
    top = group("2:1", "2.1", "Climate", 2)
    fake = client_of(layer("2:1", "2.1", 0, 0, 2700, 1900), layer("1:1", "Home", 0, 0, 1920, 720), deeper=top)
    frames = fake.client().frames("k", "2:1", deep=True)
    assert sum(f["node_id"] == "2:1" for f in frames) == 1 and len(start.choose(frames, "2:1", [], False)[0]) == 2


def test_names_of_inner_layers():
    top = layer("1:0", "Home", 0, 0, 4000, 4000, layer("1:1", "Frame 1", 0, 0, 800, 480), words("1:8", "Off", 0, 960), layer("1:2", "Group 2", 0, 1000, 800, 480),
                layer("1:3", "Climate", 0, 2000, 800, 480), words("1:9", "On", 0, 2960), layer("1:4", "Climate", 0, 3000, 800, 480),
                layer("1:5", "Hidden", 0, 0, 800, 480, visible=False), layer("1:6", "Background", 0, 0, 4000, 4000), layer("1:7", "Icon", 0, 0, 48, 48))
    assert [f["name"] for f in figma.inner_frames(top, "0:1")] == ["Home / 1", "Home / Off", "Climate / 3", "Climate / On"]
