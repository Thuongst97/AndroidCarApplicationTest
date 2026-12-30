import pytest
from fakes import FakeApp, node
from PIL import Image

from AgentRobot.device import Screen, parse_tree


def tree(body):
    return f"<hierarchy>{body}</hierarchy>"


def test_button_takes_the_texts_inside_and_not_those_of_other_buttons():
    inner = node("TextView", "Climate", (10, 10, 50, 20)) + node("Button", "Info", (60, 10, 90, 20), click=True)
    row, text, info = parse_tree(tree(node("View", "", (0, 0, 100, 50), click=True, inner=inner)), 100, 100)
    assert (row.label, text.label, info.label) == ("Climate", "Climate", "Info")


def test_hidden_and_outside_elements_are_left_out():
    body = (node("Button", "off", (200, 0, 300, 50), click=True) + node("Button", "flat", (0, 0, 0, 50), click=True)
            + node("Button", "hidden", (0, 0, 50, 50), click=True, visible_to_user="false")
            + node("Button", "half", (80, 0, 160, 50), click=True))
    (half,) = parse_tree(tree(body), 100, 100)
    assert half.center == (90, 25)


def test_windows_format_uses_the_right_display():
    def display(number, text):
        return (f'<display id="{number}"><window title="W{number}" bounds="[0,0][100,100]"><hierarchy>'
                f'{node("TextView", text, (0, 0, 50, 50))}</hierarchy></window></display>')
    xml = f"<displays>{display(0, 'main')}{display(2, 'cluster')}</displays>"
    assert [(e.text, e.window) for e in parse_tree(xml, 100, 100, 2)] == [("cluster", "W2")]
    assert parse_tree(xml, 100, 100, 5) == []


def test_appium_format_and_forbidden_characters():
    xml = ('<?xml version="1.0"?><hierarchy width="100" height="100"><android.widget.Button class="android.widget.Button" text="A&#1;C\x02" '
           'clickable="true" enabled="false" resource-id="car:id/ac" bounds="[0,0][50,50]" displayed="true"/></hierarchy>')
    (e,) = parse_tree(xml, 100, 100)
    assert (str(e), e.flags) == ('Button "AC" id=ac', ("clickable", "disabled"))
    with pytest.raises(ValueError):
        parse_tree("<broken", 1, 1)


def test_coordinates():
    wide = Image.new("RGB", (1920, 720))
    assert Screen(wide).size == (1280, 480)
    assert Screen(wide).to_device(640, 240) == (960, 360)
    assert Screen(wide, coordinates="1000").to_device(500, 1000) == (960, 719)
    with pytest.raises(ValueError):
        Screen(wide).to_device(1500, 10)


def test_describe_and_picture():
    app = FakeApp()
    screen = Screen(app.screenshot(), parse_tree(app.xml(), 800, 480))
    assert '2: Button "Climate" [clickable] at 300,50' in screen.describe()
    assert screen.jpeg() != screen.jpeg(marks=False)
    assert screen.shows("climate") and not screen.shows("radio") and not screen.shows(" ")


def test_icons_without_names_are_told_apart_by_their_row():
    body = ""
    for i, name in enumerate(("Jazz", "Rock", "Pop")):
        y = 100 * i
        body += (node("TextView", name, (0, y + 20, 200, y + 80)) + node("ImageButton", "", (300, y, 400, y + 100), click=True)
                 + node("ImageButton", "", (400, y, 500, y + 100), click=True))
    elements = parse_tree(tree(body), 500, 300)
    icons = [e for e in elements if e.cls.endswith("ImageButton")]
    assert [(e.near, e.alike) for e in icons] == [
        (n, f"{i} of 3 in this column") for i, n in enumerate(("Jazz", "Rock", "Pop"), 1) for _ in range(2)]
    assert str(icons[3]) == 'ImageButton beside "Rock" (2 of 3 in this column)'
    assert icons[3].is_called("the delete button of Rock") and not icons[3].is_called("Rock2")
    assert icons[3].is_called("Rock") and not icons[3].is_called("Jazz")


def test_a_button_with_its_own_name_needs_no_help():
    (text, button) = parse_tree(tree(node("TextView", "Title", (0, 0, 50, 50)) + node("Button", "OK", (50, 0, 99, 50), click=True)), 100, 100)
    assert str(button) == 'Button "OK"'


def test_icon_in_a_row_that_is_itself_a_button():
    inner = node("TextView", "Jazz", (0, 0, 50, 40)) + node("ImageButton", "", (60, 0, 90, 40), click=True)
    icon = parse_tree(tree(node("View", "", (0, 0, 100, 40), click=True, inner=inner)), 100, 100)[-1]
    assert (icon.near, icon.alike) == ("Jazz", "")


def test_same_pictures_get_the_same_letter():
    from PIL import ImageDraw
    image, body = Image.new("RGB", (500, 300)), ""
    draw = ImageDraw.Draw(image)
    for y in (0, 100, 200):
        draw.line((310, y + 10, 330, y + 30), fill="white", width=3)
        draw.rectangle((410, y + 10, 430, y + 30), fill="white")
        body += (node("ImageButton", "", (300, y, 340, y + 40), click=True) + node("ImageButton", "", (400, y, 440, y + 40), click=True))
    screen = Screen(image, parse_tree(tree(body), 500, 300))
    assert [e.icon for e in screen.elements] == ["A", "B"] * 3
    assert "ImageButton icon B" in screen.describe() and screen.icon_sheet()
    assert Screen(FakeApp().screenshot(), parse_tree(FakeApp().xml(), 800, 480)).icon_sheet() is None
