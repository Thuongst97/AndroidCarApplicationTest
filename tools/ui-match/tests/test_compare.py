import numpy as np
import pytest
from helpers import LAYERS, capture, figma_frame, moved, png, without
from PIL import Image

from ui_match.services import compare_image, compare_spec, figma, matching, normalize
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
    with pytest.raises(normalize.SizeMismatch):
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
    assert 98 < compare_image.alike(look) < 99
    assert compare_image.alike(look, {"x": 26, "y": 22, "w": 10, "h": 5}) == 0
    assert compare_image.alike(compare_image.likeness(a, a, 800, DEFAULT_THRESHOLDS)) == 100
    assert compare_image.likeness(a, b, 800, DEFAULT_THRESHOLDS, [{"x": 190, "y": 90, "w": 120, "h": 60}])["marks"] == []
