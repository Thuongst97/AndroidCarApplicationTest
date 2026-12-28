"""The file of the Figma plugin in figma_plugin/: the screens that a person selected, with their layers and pictures.

It stands in for the client of the REST API, so nothing asks Figma, and nobody needs a token."""
from __future__ import annotations

import base64
import binascii
import dataclasses
import io
import json
import re
from pathlib import Path

from PIL import Image

from ..store import UserError, check_png
from . import progress, region

PLUGIN = Path(__file__).resolve().parent.parent / "figma_plugin"
MAX_FILE = 300 * 1024 * 1024
WRONG = "File này không phải file export của plugin UI Match. Export lại từ Figma."


class Exported:
    def __init__(self, raw: bytes):
        if len(raw) > MAX_FILE:
            raise UserError("File export lớn hơn 300 MB. Export ít màn hình hơn mỗi lần.")
        try:
            data = json.loads(raw)
            if data["format"] != "ui-match-figma" or data["version"] != 1:
                raise ValueError
            self.key = str(data["file_key"])
            size = re.fullmatch(r"(\d{1,5})x(\d{1,5})", data.get("display") or "")
            self._found, self.frames = {}, []
            for x in data["screens"]:
                box = x["document"]["absoluteBoundingBox"]
                w, h = float(box["width"]), float(box["height"])
                node = str(x["id"])
                if not re.fullmatch(r"[\w:;-]{1,300}", node) or not x["document"]["id"] or min(w, h) <= 0:
                    raise ValueError
                if size and abs(w / h / (int(size[1]) / int(size[2])) - 1) < 0.02 and (w, h) != (int(size[1]), int(size[2])):
                    node += f"@0,0,{w:.2f},{h:.2f}={size[0]}"  # drawn smaller than the display
                    w, h = float(size[1]), float(size[2])
                self._found[node] = x["document"], base64.b64decode(x["png"], validate=True)
                self.frames.append({"node_id": node, "name": str(x["name"])[:200] or "screen", "type": str(x["document"].get("type")), "page": "", "w": round(w), "h": round(h)})
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError, binascii.Error):
            raise UserError(WRONG) from None
        if not re.fullmatch(r"[A-Za-z0-9]{1,100}", self.key) or not self.frames:
            raise UserError(WRONG)

    def know(self, *_) -> None:
        """Everything is in the file."""

    def screens(self, file_key: str, node_ids: list[str], scale: float) -> tuple[dict[str, dict], dict[str, bytes]]:
        """Like FigmaClient.screens."""
        frames, images = {}, {}
        for i, node in enumerate(node_ids):
            progress.report("download", i, len(node_ids))
            if node not in self._found:
                raise UserError(f"File export không có màn hình {node}.")
            frame, png = self._found[node]
            box = frame["absoluteBoundingBox"]
            check_png(png)
            if region.parse(node):
                c = dataclasses.replace(region.cut(frame, node), source_box=box)
                frames[node], images[node] = c.frame, region.picture(c, png, scale, {})
                continue
            with Image.open(io.BytesIO(png)) as im:
                want = round(box["width"] * scale), round(box["height"] * scale)
                if im.width > want[0]:  # the plugin does not know the device
                    out = io.BytesIO()
                    im.convert("RGBA").resize(want, Image.Resampling.LANCZOS).save(out, "PNG")
                    png = out.getvalue()
            frames[node], images[node] = frame, png
        return frames, images


def read(file) -> Exported:
    return Exported(file.read(MAX_FILE + 1))
