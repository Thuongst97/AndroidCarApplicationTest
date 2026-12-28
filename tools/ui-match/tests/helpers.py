"""Fake Figma, fake device and a small fake Android repository: tests need no network and no device."""
from __future__ import annotations

import copy
import io
import json

import httpx
from PIL import Image, ImageDraw

from ui_match.services import device, figma
from ui_match.services.process import Done

W, H = 800, 480
BG, PANEL, WHITE = (16, 20, 28), (200, 90, 40), (255, 255, 255)

# id, bounds, text, node id
LAYERS = [
    ("panel", (24, 24, 300, 200), None, "1:2"),
    ("btn_temp_up", (400, 200, 96, 96), None, "1:3"),
    ("btn_temp_down", (560, 200, 96, 96), None, "1:4"),
    ("label_temp", (400, 40, 120, 30), "24.0°", "1:5"),
]


def png(layers=LAYERS, scale=1, size=(W, H)) -> bytes:
    im = Image.new("RGB", (round(size[0] * scale), round(size[1] * scale)), BG)
    draw = ImageDraw.Draw(im)
    for _, (x, y, w, h), text, _ in layers:
        box = [round(v * scale) for v in (x, y, x + w, y + h)]
        if text is None:
            draw.rectangle([box[0], box[1], box[2] - 1, box[3] - 1], fill=PANEL)
        else:
            draw.text((box[0], box[1]), text.encode("ascii", "replace").decode(), fill=WHITE, font_size=24 * scale)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def figma_frame(layers=LAYERS, node_id="1:1", scale=1) -> dict:
    def box(x, y, w, h):
        return {"x": 100 + x * scale, "y": 50 + y * scale, "width": w * scale, "height": h * scale}

    children = []
    for name, bounds, text, node in layers:
        solid = [{"type": "SOLID", "color": dict(zip("rgb", (v / 255 for v in (PANEL if text is None else WHITE))))}]
        layer = {"id": node, "name": f"#{name}", "type": "RECTANGLE" if text is None else "TEXT", "absoluteBoundingBox": box(*bounds), "fills": solid}
        if text is not None:
            layer |= {"characters": text, "style": {"fontSize": 24 * scale, "fontWeight": 400}}
        children.append(layer)
    return {"id": node_id, "name": "Climate", "type": "FRAME", "absoluteBoundingBox": box(0, 0, W, H), "children": children}


def layer(node, name, x, y, w, h, *children, kind="FRAME", **more):
    return {"id": node, "name": name, "type": kind, "absoluteBoundingBox": {"x": x, "y": y, "width": w, "height": h}, "children": list(children), **more}


def words(node, text, x, y, w=300, h=30):
    return layer(node, text, x, y, w, h, kind="TEXT", characters=text)


def group(node, name, title, n, x=0):
    """What the owner has: `2.1` holds the screens of one feature, each with a title above and a note beside it."""
    children = []
    for i in range(n):
        y = 100 + i * 900
        children += [words(f"{node}{i}1", f"{title} {i}", x + 100, y - 50), words(f"{node}{i}2", "Tap here to open", x + 2100, y),
                     layer(f"{node}{i}3", "Note", x + 2100, y + 100, 400, 300),
                     layer(f"{node}{i}0", f"Frame {i}", x + 100, y, 1920, 720, layer(f"{node}{i}4", "Panel", x + 200, y + 100, 600, 500))]
    return layer(node, name, x, 0, 2700, 100 + n * 900, *children)


class FakeFigma:
    """Answers like api.figma.com. Change `frames` or `images` to play the designer."""

    def __init__(self, frames=None, images=None):
        self.frames = frames or {"1:1": figma_frame()}
        self.images = images or {n: png() for n in self.frames}
        self.requests: list[httpx.Request] = []
        self.failure: httpx.Response | None = None

    def find(self, node: str, layers) -> dict | None:
        return next((x for y in layers if (x := y if y["id"] == node else self.find(node, y.get("children", [])))), None)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path, ids = request.url.path, request.url.params.get("ids", "").split(",")
        if request.url.host != "api.figma.com":
            return httpx.Response(200, content=self.images.get(path[1:]) or png(size=(1920, 720)))
        if self.failure:
            return self.failure
        if path.endswith("/nodes"):
            found = {i: self.find(i, self.frames.values()) for i in ids}
            return httpx.Response(200, json={"nodes": {i: {"document": x} if x else None for i, x in found.items()}})
        if "/images/" in path:
            return httpx.Response(200, json={"images": {i: f"https://files.example/{i}" for i in ids}})
        return httpx.Response(200, json={"document": {"children": [{"id": "0:1", "type": "CANVAS", "children": list(self.frames.values())}]}})

    def client(self, token="figd_secret") -> figma.FigmaClient:
        return figma.FigmaClient(token, transport=httpx.MockTransport(self.handle), sleep=lambda _: None)


def capture(layers=LAYERS, screen="climate_default", source="compose_test", dpi=160) -> dict:
    return {
        "schema_version": 1, "screen_id": screen, "source": source, "app": {"package": "com.example.climate", "version": "1.0"},
        "display": {"width_px": W * dpi // 160, "height_px": H * dpi // 160, "density_dpi": dpi},
        "elements": [{"id": n, "text": t, "bounds_dp": dict(zip("xywh", b)),
                      "text_style": {"font_size_sp": 24, "font_weight": 400, "color": "#FFFFFF"} if t else None} for n, b, t, _ in layers],
    }


class FakeDevice:
    """Shows `layers`. `failing`: existing tests of the repository that fail. `broken`: generated tests that crash."""

    def __init__(self, layers=LAYERS):
        self.layers, self.failing, self.existing, self.broken = layers, set(), ["com.example.ClimateTest#opens"], set()
        self.installed: list[str] = []

    def __call__(self, serial, tick=None):
        return self

    def info(self):
        return device.DeviceInfo("fake", "Fake head unit", W, H, 160, "BUILD.1", [])

    def current_user(self):
        return "10"

    def install(self, apk):
        self.installed.append(apk.name)

    def clear_capture(self, *a):
        pass

    def instrument(self, package, user, timeout=300, on_test=None, **args):
        if on_test:
            on_test(0, len(self.existing), "ClimateTest.opens")
        if "class" in args:
            name = args["class"]
            return device.TestRun({name: ("FAIL", "IllegalStateException") if name.split("#")[1] in self.broken else ("PASS", "")})
        return device.TestRun({t: ("FAIL", "AssertionError") if t in self.failing else ("PASS", "") for t in self.existing})

    def pull_capture(self, package, user, screen):
        return png(self.layers), json.dumps(capture(self.layers, screen)).encode()


def fake_process(calls: list):
    def run(argv, **kw):
        calls.append(argv)
        return Done(0, b"BUILD SUCCESSFUL")
    return run


def moved(name: str, **change) -> list:
    """The layers with one of them changed: x, y, w, h (added to the value) or text."""
    layers = copy.deepcopy(LAYERS)
    for i, (n, b, text, node) in enumerate(layers):
        if n == name:
            b = tuple(v + change.get(k, 0) for k, v in zip("xywh", b))
            layers[i] = (n, b, change.get("text", text), node)
    return layers


def without(name: str) -> list:
    return [x for x in LAYERS if x[0] != name]


SCREEN_KT = """package com.example.climate.ui

@Composable
fun ClimateScreen(state: ClimateState) {
    Box(Modifier.testTag(ClimateTags.PANEL))
    Button(Modifier.testTag(ClimateTags.BTN_TEMP_UP))
    Button(Modifier.testTag(ClimateTags.BTN_TEMP_DOWN))
    Text("", Modifier.testTag(ClimateTags.LABEL_TEMP))
}
"""

YAML = """project: climate
figma_file: FILE
frame_unit: dp
android:
  module: ":app"
  package: com.example.climate
  theme: com.example.climate.ui.theme.ClimateTheme
screens:
  - id: climate_default
    figma_node: "1:1"
    composable: com.example.climate.ui.ClimateScreen
    fixture: com.example.climate.Fixtures.default
"""


def make_repo(root, implemented=True):
    (root / "ui-match").mkdir(parents=True)
    (root / "ui-match" / "screens.yaml").write_text(YAML, encoding="utf-8")
    ui = root / "app/src/main/java/com/example/climate/ui"
    ui.mkdir(parents=True)
    if implemented:
        (ui / "ClimateScreen.kt").write_text(SCREEN_KT, encoding="utf-8")
    for folder in ("debug", "androidTest/debug"):
        out = root / "app/build/outputs/apk" / folder
        out.mkdir(parents=True)
        (out / "app.apk").write_bytes(b"apk")
    return root
