import cv2
import numpy as np
import pytest
from helpers import LAYERS, capture, figma_frame, moved, png, without
from PIL import Image, ImageDraw, ImageFont

from ui_match import i18n, views
from ui_match.services import causes, compare_image, compare_spec, figma, matching, normalize
from ui_match.services.compare_spec import DEFAULT_THRESHOLDS

import io


def rgb(data):
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))


def spec_of(layers=LAYERS):
    return figma.to_spec(figma_frame(layers), "climate_default", "FILE", "dp", None)


def compare(device_layers, dpi=160, thresholds=DEFAULT_THRESHOLDS, **flags):
    d, c = normalize.prepare(rgb(png()), spec_of(), rgb(png(device_layers, dpi / 160)), capture(device_layers, dpi=dpi), normalize.Insets())
    pairs, _ = matching.match(d.elements, c.elements)
    return compare_spec.compare(pairs, thresholds, {x[0]: {"required": True, **flags} for x in LAYERS},
                                lambda side, b: normalize.dominant_color(d if side == "design" else c, b))


def compare_images(device_layers, masks=()):
    d, c = normalize.prepare(rgb(png()), None, rgb(png(device_layers)), capture(device_layers), normalize.Insets())
    return compare_image.compare(d, c, DEFAULT_THRESHOLDS, masks).result


# Units -----------------------------------------------------------------------------------------------------------

def test_px_to_dp():
    assert normalize.px_to_dp(300, 240) == 200
    assert normalize.px_to_dp(160, 160) == 160


def test_frame_in_px_becomes_dp():
    spec = figma.to_spec(figma_frame(scale=1.5), "s", "F", "px", 240)
    button = next(e for e in spec["elements"] if e["id"] == "btn_temp_up")
    assert button["bounds_dp"] == {"x": 400, "y": 200, "w": 96, "h": 96}
    assert normalize.frame_dp(spec, 240) == (800, 480)
    assert next(e for e in spec["elements"] if e["id"] == "label_temp")["text_style"]["font_size_sp"] == 24


def test_insets_cut_only_the_side_that_has_the_bar():
    bar = {**capture(), "display": {"width_px": 800, "height_px": 456, "density_dpi": 160}}
    d, c = normalize.prepare(rgb(png()), spec_of(), rgb(png())[24:], bar, normalize.Insets(top=24))
    assert (d.height, c.height) == (456, 456)
    assert next(e for e in d.elements if e["id"] == "panel")["bounds_dp"]["y"] == 0


def test_other_size_is_an_error_not_a_fail():
    with pytest.raises(normalize.SizeMismatch, match="wm size 800x480"):
        normalize.prepare(rgb(png()), spec_of(), rgb(png(size=(1280, 720))),
                          {**capture(), "display": {"width_px": 1280, "height_px": 720, "density_dpi": 160}}, normalize.Insets())


# Matching ------------------------------------------------------------------------------------------------------------

def element(i, text=None, x=0, y=0, w=50, h=20, **extra):
    return {"id": i, "text": text, "bounds_dp": {"x": x, "y": y, "w": w, "h": h}, "text_style": None, **extra}


def pair(design, captured, *args):
    return matching.match([design], captured, *args)[0][0]


def test_match_by_tag_then_text_then_place():
    assert pair(element("save"), [element("save", x=500)]).capture["id"] == "save"
    assert pair(element("root/text_1", "Hello"), [element("root/text_4", " Hello ", x=300)]).confidence == "sure"
    guess = pair(element("a"), [element("b", x=4)])
    assert (guess.confidence, guess.comparable) == ("likely", False)
    assert pair(element("a"), [element("b", x=400)]).capture is None


def test_text_that_occurs_twice_is_not_a_sure_match():
    assert pair(element("root/text_1", "OK"), [element("root/text_7", "OK", x=300), element("root/text_8", "OK", x=600)]).confidence != "sure"


def test_person_and_lock_file_win():
    captured = [element("old_name"), element("save")]
    assert pair(element("save"), captured, {"save": {"capture_id": "old_name"}}).capture["id"] == "old_name"
    assert pair(element("whatever", node_id="1:9"), captured, None, {"1:9": "save"}).capture["id"] == "save"
    assert pair(element("save"), captured, {"save": {"capture_id": None}}).capture is None


# Percentages and severity --------------------------------------------------------------------------------------------

def test_percent_never_rounds_up_to_100():
    assert compare_spec.percent(9999, 10000) == 99.9
    assert compare_spec.percent(3, 3) == 100
    assert compare_spec.percent(0, 0) == 0


@pytest.mark.parametrize("offset, severity", [(2, None), (2.5, "low"), (4, "low"), (4.5, "medium"), (8, "medium"), (8.5, "high"), (-20, "high")])
def test_severity_by_offset(offset, severity):
    result = compare(moved("btn_temp_up", x=offset))
    assert [f.severity for f in result.findings if f.check == "x"] == ([severity] if severity else [])


def test_correct_screen_has_no_findings():
    for dpi in (160, 240, 320):
        result = compare(LAYERS, dpi)
        assert result.findings == [] and result.passed == result.total > 20
    assert compare_images(LAYERS).findings == []


@pytest.mark.parametrize("layers, element_id, check", [
    (without("btn_temp_up"), "btn_temp_up", "presence"),
    (moved("btn_temp_down", x=12), "btn_temp_down", "x"),
    (moved("panel", h=-20), "panel", "h"),
    (moved("label_temp", text="25.0°"), "label_temp", "text"),
    (moved("btn_temp_up", w=-16, h=-16), "btn_temp_up", "w"),
])
def test_five_deliberate_faults_are_all_found(layers, element_id, check):
    result = compare(layers)
    assert (element_id, check) in {(f.element_id, f.check) for f in result.findings}
    assert {f.element_id for f in result.findings} == {element_id}, "nothing else may be reported"
    assert any(f.severity == "high" for f in result.findings)


def test_dynamic_text_is_not_compared_but_its_place_is():
    result = compare(moved("label_temp", text="25.0°", x=20), dynamic=True)
    assert {f.check for f in result.findings} == {"x"}


def test_colors():
    assert compare_spec.delta_e((200, 90, 40), (200, 90, 40)) == 0
    assert compare_spec.delta_e((200, 90, 40), (40, 90, 200)) > 20
    assert compare_spec.parse_color("#80FF0000") == ((255, 0, 0), 128 / 255)


# Only an image -----------------------------------------------------------------------------------------------------------

def test_missing_96_button_is_a_high_region():
    result = compare_images(without("btn_temp_up"))
    region = result.findings[0]
    assert region.severity == "high"
    assert region.design_bounds["x"] <= 400 and region.design_bounds["x"] + region.design_bounds["w"] >= 496


def test_mask_hides_and_is_counted_as_not_checked():
    result = compare_images(without("btn_temp_up"), [{"x": 390, "y": 190, "w": 120, "h": 120}])
    assert result.findings == []
    assert result.not_checked[0]["cells"] > 0


# ---- What the report draws ------------------------------------------------------------------------------

def test_red_boxes_go_around_what_differs():
    a = np.full((480, 800, 3), 20, np.uint8)
    b = a.copy()
    b[100:140, 200:300] = 200
    b[400, 700] = 200  # too small to be seen
    look = compare_image.likeness(a, b, 800, DEFAULT_THRESHOLDS)
    assert len(look["marks"]) == 1
    x, y, w, h = look["marks"][0]
    assert 190 <= x <= 200 and 90 <= y <= 100 and 300 <= x + w <= 310 and 140 <= y + h <= 150
    assert 98 < look["same"] < 99
    assert compare_image.likeness(a, a, 800, DEFAULT_THRESHOLDS)["same"] == 100
    assert compare_image.likeness(a, b, 800, DEFAULT_THRESHOLDS, [{"x": 190, "y": 90, "w": 120, "h": 60}])["marks"] == []


def rounded(radius, at=(100, 100), size=(200, 80), scale=1.0, border=None, background=(16, 18, 22)):
    """One button on a background, drawn smooth as Figma and Android draw it."""
    im = Image.new("RGB", (1600, 960), background)
    x, y = (v * 4 for v in at)
    ImageDraw.Draw(im).rounded_rectangle([x, y, x + size[0] * 4 - 1, y + size[1] * 4 - 1], radius * 4, fill=(200, 140, 90), outline=border, width=4)
    im = im.resize((round(400 * scale), round(240 * scale)), Image.LANCZOS)
    return normalize.Side(np.asarray(im), 400, 240, [])


@pytest.mark.parametrize("scale", [1, 1.5, 2])
@pytest.mark.parametrize("radius", [0, 4, 12, 24, 40])
def test_corner_radius_is_measured_in_the_image(scale, radius):
    box = {"x": 100, "y": 100, "w": 200, "h": 80}
    for border in (None, (250, 250, 250)):
        for r in normalize.corner_radii(rounded(radius, scale=scale, border=border), box):
            assert r == pytest.approx(radius, abs=1.2)


def test_corner_radius_of_a_faint_button_or_a_small_image_is_not_known():
    assert normalize.corner_radii(rounded(12, scale=0.7), {"x": 100, "y": 100, "w": 200, "h": 80}) == [None] * 4
    side = rounded(12, background=(199, 139, 90))
    assert normalize.corner_radii(side, {"x": 100, "y": 100, "w": 200, "h": 80}) == [None] * 4


def judge(design, device, box, **thresholds):
    e = {"id": "play", "text": None, "bounds_dp": box, "text_style": None}
    pair = matching.Pair(e, e, "", "sure")
    return compare_spec.compare([pair], {**DEFAULT_THRESHOLDS, **thresholds}, image=lambda p, inside: compare_image.alike(design, device, box, box),
                                corners=lambda side, b: normalize.corner_radii(design if side == "design" else device, b))


def test_other_corners_are_a_finding():
    box = {"x": 100, "y": 100, "w": 200, "h": 80}
    found = judge(rounded(12), rounded(24), box).findings
    assert [(f.check, f.severity) for f in found] == [("radius", "medium")]
    assert judge(rounded(12), rounded(13), box).findings == []
    assert judge(rounded(12), rounded(24), box, radius_dp=0, alike_percent=0).findings == []


def test_an_element_passes_only_when_its_picture_is_alike():
    box = {"x": 100, "y": 100, "w": 200, "h": 80}
    a, b = rounded(12), rounded(12)
    b.image = b.image.copy()
    b.image[120:160, 160:200] = 255  # an icon that the design does not have: 10% of the button
    result = judge(a, b, box)
    assert [(f.check, f.severity, f.expected) for f in result.findings] == [("image", "high", 95.0)]
    assert 88 < result.alike["play"] < 91 and not result.good
    assert judge(a, b, box, alike_percent=85).good
    # The icon is an element of its own: then it is judged there, and not a second time here.
    icon = {"x": 158, "y": 118, "w": 44, "h": 44}
    assert compare_image.alike(a, b, box, box, [(icon, icon)]) == 100
    # A place that is a little off is a check of its own.
    moved_side = rounded(12, at=(101, 100))
    assert compare_image.alike(a, moved_side, box, box) > 98
    # 2 dp less is a quarter of a small dot, and only what the caller allows for the font of a text.
    dot, smaller = {"x": 150, "y": 120, "w": 8, "h": 8}, {"x": 151, "y": 121, "w": 6, "h": 6}
    assert compare_image.alike(a, a, dot, smaller, slack_dp=1) < 60
    assert compare_image.alike(a, a, dot, smaller, slack_dp=4) == 100


def test_corner_radius_comes_from_figma_when_it_says_so():
    fill = [{"type": "SOLID", "color": {"r": 1, "g": 0, "b": 0}}]
    frame = figma_frame()
    panel, up, down, _ = frame["children"]
    panel["cornerRadius"] = 20
    up |= {"fills": [], "type": "FRAME", "children": [{"id": "9:1", "name": "bg", "type": "RECTANGLE", "fills": fill, "cornerRadius": 999,
                                                       "absoluteBoundingBox": up["absoluteBoundingBox"]}]}
    down["fills"] = []
    spec = {e["id"]: e for e in figma.to_spec(frame, "s", "F", "dp", None)["elements"]}
    assert spec["panel"]["radius_dp"] == [20] * 4
    assert spec["btn_temp_up"]["radius_dp"] == [48] * 4  # a pill is as round as it can be
    assert "radius_dp" not in spec["btn_temp_down"] and "radius_dp" not in spec["label_temp"]


def test_one_square_corner_is_seen():
    box = {"x": 100, "y": 100, "w": 200, "h": 80}
    im = Image.fromarray(rounded(24).image)
    ImageDraw.Draw(im).rectangle([260, 140, 299, 179], fill=(200, 140, 90))
    found = judge(rounded(24), normalize.Side(np.asarray(im), 400, 240, []), box).findings
    assert [f.check for f in found] == ["radius"] and found[0].actual < 1.5


# What is drawn on an element -------------------------------------------------------------------------------------------

def button(*lines, at=(0, 0), wide=3, background=(38, 41, 48)):
    """A round button of 64 dp with a drawing in its middle."""
    im = Image.new("RGB", (400, 400), (14, 15, 18))
    draw = ImageDraw.Draw(im)
    draw.ellipse([100, 100, 163, 163], fill=background)
    for line in lines:
        draw.line([(120 + x + at[0], 120 + y + at[1]) for x, y in line], fill=(255, 255, 255), width=wide)
    return normalize.Side(np.asarray(im), 400, 400, [])


BOX = {"x": 100, "y": 100, "w": 64, "h": 64}
CHEVRON = [(14, 4), (6, 12), (14, 20)]


def looks(a, b, **kw):
    return compare_image.alike(a, b, BOX, BOX, shapes=True, **kw)


def test_another_icon_in_the_same_button_is_seen():
    arrow = button(CHEVRON, [(6, 12), (24, 12)])
    assert compare_image.alike(button(CHEVRON), arrow, BOX, BOX) > 95, "it covers too little of the button"
    assert looks(button(CHEVRON), arrow) < 85
    assert looks(button(CHEVRON), button()) < 10, "no icon at all"


def test_the_same_icon_a_little_off_is_the_same():
    assert looks(button(CHEVRON), button(CHEVRON)) == 100
    assert looks(button(CHEVRON), button(CHEVRON, at=(1, 1))) > 95
    assert looks(button(CHEVRON), button(CHEVRON, wide=4)) > 95


def test_no_drawing_and_gradients_are_left_to_the_whole_picture():
    assert looks(button(), button()) == 100
    ramp = np.linspace(20, 90, 400).astype(np.uint8)
    side = normalize.Side(np.dstack([np.tile(ramp, (400, 1))] * 3), 400, 400, [])
    assert looks(side, side) == 100
    small = {"x": 100, "y": 100, "w": 6, "h": 6}
    assert compare_image.alike(button(), button(), small, small, shapes=True) == 100


def test_another_color_of_the_same_icon_is_seen():
    red = np.asarray(button(CHEVRON).image).copy()
    white = (red > 200).all(2)
    red[white] = (229, 72, 77)
    assert looks(button(CHEVRON), normalize.Side(red, 400, 400, [])) < 60


def card(*lines, word=0):
    """A wide card with a gradient, an icon at its right and, with `word`, a long outline that is the same on both sides."""
    ramp = np.linspace(40, 110, 400).astype(np.uint8)
    im = Image.fromarray(np.dstack([np.tile(ramp, (400, 1)), np.tile(ramp // 2 + 20, (400, 1)), np.full((400, 400), 40, np.uint8)]))
    draw = ImageDraw.Draw(im)
    for line in lines:
        draw.line([(320 + 2 * x, 130 + 2 * y) for x, y in line], fill=(255, 220, 180), width=4)
    if word:
        draw.rectangle([24, 104, 376, 206], outline=(255, 220, 180), width=2)
    return normalize.Side(np.asarray(im), 400, 400, [])


@pytest.mark.parametrize("word", [0, 1])
def test_an_icon_on_a_gradient_and_beside_a_larger_drawing(word):
    wide = {"x": 20, "y": 100, "w": 360, "h": 110}

    def of(a, b):
        return compare_image.alike(a, b, wide, wide, shapes=True)
    square = [(4, 4), (20, 4), (20, 20), (4, 20), (4, 4)]
    assert of(card(CHEVRON, word=word), card(CHEVRON, word=word)) == 100
    assert of(card(CHEVRON, word=word), card(square, word=word)) < 80
    assert of(card(CHEVRON, word=word), card(word=word)) < 80
    assert compare_image.alike(card(CHEVRON), card(square), wide, wide) > 95, "the whole picture hardly changes"


def text_side(scale, text="Driving assist"):
    im = Image.new("RGB", (400 * scale, 200 * scale), (26, 28, 33))
    ImageDraw.Draw(im).text((100 * scale, 80 * scale), text, font=ImageFont.load_default(16 * scale), fill=(242, 239, 234))
    return normalize.Side(np.asarray(im), 400, 200, [])


def test_text_drawn_for_another_density_is_the_same():
    box = {"x": 98, "y": 78, "w": 112, "h": 24}
    for a, b in ((1, 2), (2, 1), (1, 3)):
        assert compare_image.alike(text_side(a), text_side(b), box, box) >= 95
    assert compare_image.alike(text_side(1), text_side(2, "Xqmmng wxxkzt"), box, box) < 90


def test_a_side_is_resized_as_a_whole():
    side = text_side(2)
    assert side.at(2) is side.image
    assert side.at(1).shape[:2] == (200, 400) and side.at(1) is side.at(1)


def test_nothing_to_compare():
    a = button()
    outside = {"x": 500, "y": 10, "w": 10, "h": 10}
    assert compare_image.alike(a, a, outside, outside) is None
    thin = {"x": 10, "y": 399.9, "w": 10, "h": 0.05}
    assert compare_image.alike(a, a, thin, thin) is None
    assert compare_image.alike(a, a, BOX, BOX, [(BOX, BOX)]) is None, "all of it belongs to other elements"


def test_values_that_one_side_does_not_have():
    assert compare_spec.parse_color(None) is None
    pairs, _ = matching.match(spec_of()["elements"], capture()["elements"])
    pair = next(p for p in pairs if p.design["id"] == "label_temp")

    def reasons(**style):
        pair.capture = {**pair.capture, **style}
        return {(x["check"], x["reason"]) for x in compare_spec.compare([pair], DEFAULT_THRESHOLDS).not_checked}
    assert ("text_color", "Độ trong suốt khác nhau, không so được màu") in reasons(text_style={"font_size_sp": 24, "font_weight": 400, "color": "#80FFFFFF"})
    assert ("font_weight", "Không lấy được từ thiết bị") in reasons(text_style={"font_size_sp": 24})
    assert ("text", "Không đọc được chữ trên thiết bị") in reasons(text=None)
    assert compare_spec.Result("spec", passed=1).as_dict()["passed"] == 1


def test_sizes_that_cannot_be_compared():
    with pytest.raises(normalize.SizeMismatch, match="Phần bù"):
        normalize.prepare(rgb(png()), spec_of(), rgb(png()), capture(), normalize.Insets(top=300, bottom=300))
    component = spec_of()
    component["frame"]["background"] = "#FFFFFF"
    with pytest.raises(normalize.SizeMismatch, match="Thành phần"):
        normalize.prepare(rgb(png()), component, rgb(png()), capture(source="uiautomator"), normalize.Insets())
    with pytest.raises(normalize.SizeMismatch, match="đơn vị của khung"):
        normalize.prepare(rgb(png()), component, rgb(png(size=(400, 240))), {**capture(), "display": {"width_px": 400, "height_px": 240, "density_dpi": 160}}, normalize.Insets())
    with pytest.raises(normalize.SizeMismatch):
        normalize.prepare(rgb(png(size=(400, 480))), None, rgb(png()), capture(), normalize.Insets())
    side = normalize.Side(rgb(png()), 800, 480, [])
    assert normalize.dominant_color(side, {"x": 1, "y": 1, "w": 1, "h": 1}) is None


# Boxes that say more about the code than about the picture, and findings with one cause ------------------------------

def picture(*shapes, size=(400, 200)):
    im = Image.new("RGB", size, (16, 20, 28))
    draw = ImageDraw.Draw(im)
    for box, color in shapes:
        draw.rectangle(box, fill=color)
    return np.asarray(im)


def side(elements, *shapes):
    return normalize.Side(picture(*shapes), 400, 200, elements)


def compare_sides(d, c, **flags):
    pairs, free = matching.match(d.elements, c.elements)
    pick = {"design": d, "device": c}
    return compare_spec.compare(pairs, DEFAULT_THRESHOLDS, {e["id"]: {"required": True, **flags} for e in d.elements},
                                seen=lambda name, e: normalize.seen_bounds(pick[name], e), free=free)


STYLE = {"font_size_sp": 14, "font_weight": 400, "color": "#FFFFFF"}


@pytest.mark.parametrize("ink,wrong", [(50, []), (30, [("w", 50, 30)])])
def test_a_text_that_fills_its_row_is_as_wide_as_its_letters(ink, wrong):
    white = (255, 255, 255)
    d = side([element("root/text_1", "Colour", 20, 40, 50, 16, text_style=STYLE)], ((20, 42, 69, 53), white))
    c = side([element("root/text_1", "Colour", 20, 40, 300, 16, text_style=STYLE)], ((20, 42, 19 + ink, 53), white))
    assert [(f.check, f.expected, f.actual) for f in compare_sides(d, c).findings] == wrong


@pytest.mark.parametrize("knob,wrong", [(30, []), (20, ["h"])])
def test_a_slider_is_as_high_as_what_is_drawn(knob, wrong):
    def shapes(size):
        return ((20, 96, 379, 103), (200, 120, 60)), ((100, 100 - size // 2, 99 + size, 99 + size // 2), (255, 255, 255))

    d = side([element("volume", None, 20, 68, 360, 64)], *shapes(30))
    c = side([element("volume", None, 20, 100 - knob // 2, 360, knob)], *shapes(knob))
    checks = [f.check for f in compare_sides(d, c).findings]
    assert "h" in checks if wrong else checks == []


def test_a_small_touch_area_of_an_icon_is_still_a_finding():
    icon = ((40, 40, 59, 59), (255, 255, 255))
    d, c = side([element("back", None, 26, 26, 48, 48)], icon), side([element("back", None, 40, 40, 20, 20)], icon)
    assert {f.check for f in compare_sides(d, c).findings} == {"x", "y", "w", "h"}


def test_what_is_seen_leaves_out_other_elements_and_needs_a_plain_background():
    white = (255, 255, 255)
    bar, chip = element("bar", None, 20, 60, 300, 40), element("chip", None, 200, 90, 40, 30)
    s = side([bar, chip, element("page", None, 0, 0, 400, 200)], ((20, 70, 319, 79), white), ((200, 90, 239, 119), white))
    assert normalize.seen_bounds(s, bar) == {"x": 20, "y": 70, "w": 300, "h": 10}
    assert normalize.seen_bounds(s, element("nothing", None, 20, 140, 100, 20)) is None
    assert normalize.seen_bounds(s, element("outside", None, 500, 10, 100, 20)) is None
    striped = side([bar], *(((x, 0, x + 9, 199), white) for x in range(0, 400, 20)))
    assert normalize.seen_bounds(striped, bar) is None


def test_an_element_without_its_tag_is_not_missing_but_still_fails():
    d = side([element("save", "Save", 100, 100, 80, 40), element("open", "Open", 200, 100, 80, 40)])
    c = side([element("root/text_1", "Save", 120, 112, 30, 16), element("root/text_2", "Open", 10, 10, 30, 16), element("root/text_3", "Open", 60, 10, 30, 16)])
    result = compare_sides(d, c)
    assert [(f.element_id, f.check, f.severity) for f in result.findings] == [("save", "tag", "high"), ("open", "presence", "high")]
    assert (result.passed, result.total) == (0, 2)
    c.elements.append(element("root/text_4", "Open", 220, 112, 30, 16))
    assert [f.check for f in compare_sides(d, c).findings] == ["tag", "tag"]


def test_the_width_of_a_dynamic_text_belongs_to_its_content():
    d = side([element("root/text_1", "12 guides", 20, 40, 60, 16, text_style=STYLE)])
    c = side([element("root/text_1", "1 guide", 20, 40, 40, 16, text_style=STYLE)])
    pairs = [matching.Pair(d.elements[0], c.elements[0], "", "sure")]
    for dynamic, checks in ((False, {"w", "text"}), (True, set())):
        found = compare_spec.compare(pairs, DEFAULT_THRESHOLDS, {"root/text_1": {"dynamic": dynamic}}).findings
        assert {f.check for f in found} == checks


def found(element_id, check, expected, actual, label=None, h=16):
    f = compare_spec.Finding(element_id, check, "low", expected, actual, "dp", {"x": 0, "y": 0, "w": 50, "h": h})
    f.label = label
    return f


def kinds(*findings):
    result = causes.group(list(findings))
    assert sorted(id(f) for c in result for f in c.findings) == sorted(map(id, findings)), "each finding is in one cause"
    return [(c.kind, c.elements) for c in result]


def test_neighbours_that_moved_together_are_one_cause():
    rail = [found(f"rail_{n}", check, 100, 100 + by) for n in "abc" for check, by in (("y", -5), ("w", -4))]
    assert kinds(*rail) == [("together", ["rail_a", "rail_b", "rail_c"])]
    assert causes.group(rail)[0].offsets == [("y", -5, -5, False), ("w", -4, -4, False)]
    # Another distance, another direction or another place on the screen has another cause.
    assert len(kinds(found("rail_a", "y", 0, 5), found("rail_b", "y", 0, 12))) == 2
    assert len(kinds(found("rail_a", "y", 0, 1), found("rail_b", "y", 0, -1))) == 2
    assert len(kinds(found("rail_a", "y", 0, 5), found("status", "y", 0, 5))) == 2


def test_texts_that_moved_with_their_card_and_inside_it():
    card = found("card_a", "x", 100, 90)
    assert kinds(card, found("card_a/text_1", "x", 110, 100)) == [("together", ["card_a", "card_a/text_1"])]
    inside = [found("card_a/text_1", "x", 110, 94), found("card_b/text_1", "x", 210, 204)]
    result = causes.group([card, *inside])
    assert [(c.kind, c.elements) for c in result] == [("single", ["card_a"]), ("together", ["card_a/text_1", "card_b/text_1"])]
    assert result[1].offsets == [("x", -6, -6, True)]


def test_font_numbers_tags_and_the_rest():
    texts = [found(f"root/text_{n}", "w", 100, 93) for n in range(3)]
    assert kinds(*texts)[0] == ("font", ["root/text_0", "root/text_1", "root/text_2"])
    assert "font" not in dict(kinds(*texts[:2], found("root/text_2", "w", 100, 107)))
    assert "font" not in dict(kinds(*texts, found("root/text_2", "font_size", 16, 14)))
    guides = [f for n, now in (("a", "2 guides"), ("b", "1 guide")) for f in (found(f"card_{n}/text_1", "text", "6 guides", now), found(f"card_{n}/text_1", "w", 50, 44))]
    assert kinds(*guides) == [("numbers", ["card_a/text_1", "card_b/text_1"])]
    assert kinds(found("a", "text", "Open", "Close"), found("b", "text", "On", "Off")) == [("single", ["a"]), ("single", ["b"])]
    assert kinds(found("a", "tag", 1, 0), found("b", "tag", 1, 0)) == [("tag", ["a", "b"])]
    assert kinds(found("a", "bg_color", "#000000", "#FFFFFF"), found("a", "h", 10, 20)) == [("element", ["a"])]
    assert kinds(found("region_1", "region", 100, 50), found("region_1", "region", 100, 60)) == [("single", ["region_1"])] * 2


@pytest.mark.parametrize("lang,together,font", [("vi", "Lệch phải 4 đến 5,5dp so với khung chứa nó, Hẹp hơn 4dp", "3 chữ cùng hẹp hơn khoảng 7%"),
                                                ("en", "4 to 5.5dp too far right inside their container, 4dp narrower", "3 texts are all about 7% narrower")])
def test_one_line_for_a_cause(lang, together, font):
    token = i18n.current.set(lang)
    try:
        view = {"check_text": "", "is_new": False, "id": 7}
        rows = [{**view, "severity": s, "expected": 100, "actual": 93} for s in ("low", "medium")]
        line = views.cause("together", rows, ["a", "b"], [("x", 4, 5.5, True), ("w", -4, -4, False)])
        assert (line["detail"], line["severity"], line["id"]) == (together, "medium", 7)
        assert views.cause("font", rows, ["a", "b", "c"], [])["title"] == font
        assert views.cause("tag", rows, ["a", "b"], [])["title"].startswith("2 ")
        assert views.cause("numbers", rows, ["a", "b"], [])["detail"]
        assert views.cause("element", rows, ["a"], [])["title"] == "a"
    finally:
        i18n.current.reset(token)


def test_a_picture_with_more_pixels_is_no_other_color_but_another_color_is():
    def side(size, ink):
        im = np.full((100 * size, 100 * size, 3), (28, 29, 33), np.uint8)
        cv2.circle(im, (50 * size, 50 * size), 30 * size, ink, 3 * size)
        return normalize.Side(im, 100, 100, [])
    whole, gold = {"x": 0, "y": 0, "w": 100, "h": 100}, (199, 139, 90)
    alike = lambda a, b: compare_image.alike(a, b, whole, whole, shapes=True)  # noqa: E731
    assert alike(side(2, gold), side(1, gold)) >= 95 and alike(side(1, gold), side(2, gold)) >= 95
    assert alike(side(1, (217, 160, 111)), side(1, gold)) < 95, "another gold"
    assert alike(side(2, (90, 160, 199)), side(1, gold)) < 95
