"""Figma REST client and the conversion of a Figma frame into a design spec."""
from __future__ import annotations

import re
import time
from bisect import bisect_left, bisect_right
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import httpx

from . import progress, region
from .elements import COMPONENT, Node, flatten

API = "https://api.figma.com/v1"
MAX_WAIT_S = 60  # Figma can ask for days; longer waits are reported instead of slept through
# Layers in a large frame that can be a screen, and the smallest size to look at.
INNER, INNER_W, INNER_H = ("FRAME", "GROUP", "INSTANCE", "COMPONENT", "SECTION"), 200, 120
OVERVIEW = 4096  # pixels of the longest side of the picture of a large frame
READ, DEPTH, LARGE = 5, 12, 2_500_000  # levels of the first call and of a design that is too much for Figma; the area of a frame that is larger than nearly every display
GROUP_W, GROUP_H = 480, 240  # a group on the page itself: smaller ones are arrows and icons
TAG_NAME = re.compile(r"[a-z][A-Za-z0-9]*([_-][A-Za-z0-9]+)*")


class FigmaError(RuntimeError):
    """`str(error)` is shown to the user. It never contains the token."""

    heavy = False  # whether Figma may answer when it is asked for less

    def __init__(self, title: str, help_text: str = ""):
        super().__init__(f"{title} {help_text}".strip())
        self.title, self.help_text = title, help_text


def parse_link(link: str) -> tuple[str, str | None]:
    """File key and node id of a figma.com link. `node-id=12-34` means `12:34`."""
    url = urlparse(link.strip())
    parts = [p for p in url.path.split("/") if p]
    if not (url.hostname or "").endswith("figma.com") or len(parts) < 2 or parts[0] not in ("design", "file"):
        raise FigmaError("Liên kết này không phải tệp thiết kế Figma.", "Liên kết đúng có dạng https://www.figma.com/design/…")
    key = parts[3] if len(parts) > 3 and parts[2] == "branch" else parts[1]
    node = parse_qs(url.query).get("node-id", [None])[0]
    return key, node.replace("-", ":") if node else None


def parse_links(text: str) -> tuple[str, list[str], bool]:
    """One link or several of one file. Several name one screen each: then the last value is True."""
    links = list(dict.fromkeys(text.split())) or [""]
    if len(links) == 1:
        key, node = parse_link(links[0])
        return key, [node] if node else [], False
    found = [parse_link(x) for x in links]
    if len({key for key, _ in found}) > 1:
        raise FigmaError("Các liên kết này thuộc nhiều tệp Figma khác nhau.", "Mỗi lần chỉ dán liên kết của một tệp.")
    if at := next((n for n, (_, node) in enumerate(found, 1) if not node), None):
        raise FigmaError(f"Liên kết thứ {at} không trỏ tới màn hình nào.", "Trong Figma, bấm chuột phải vào khung của màn hình, chọn Copy link to selection.")
    return found[0][0], list(dict.fromkeys(node for _, node in found)), True


class FigmaClient:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None, sleep=time.sleep):
        self._api = httpx.Client(base_url=API, headers={"X-Figma-Token": token}, timeout=180, transport=transport)  # many large frames take Figma a while
        # Image links point to another host, which must not receive the token.
        self._files = httpx.Client(timeout=120, transport=transport, follow_redirects=True)
        self._sleep = sleep
        self.partial = False  # whether the last design was too much for Figma, and lacks its deepest layers
        self._read: dict[tuple[str, str], dict] = {}  # large designs are slow: read each only once

    def _get(self, path: str, **params) -> dict:
        for attempt in range(3):
            try:
                r = self._api.get(path, params=params)
            except httpx.HTTPError as e:
                error = FigmaError("Không kết nối được tới Figma.", f"Kiểm tra mạng hoặc proxy ({type(e).__name__}).")
                error.heavy = isinstance(e, (httpx.ReadTimeout, httpx.RemoteProtocolError))
                raise error from None
            if r.status_code != 429:
                break
            wait = _seconds(r.headers.get("Retry-After"))
            if wait > MAX_WAIT_S or attempt == 2:
                raise FigmaError("Đã hết lượt gọi Figma API.", f"Figma yêu cầu chờ {_duration(wait)}. "
                                 "Tài khoản View hoặc Collab chỉ có khoảng 20 lượt mỗi tháng.")
            progress.waiting(wait)
            self._sleep(wait)
            progress.waiting(0)
        if r.is_success:
            return r.json()
        if r.status_code in (400, 413) or r.status_code >= 500:
            error = _error(r)
            error.heavy = True
            raise error
        raise _error(r)

    def frames(self, file_key: str, node: str | None = None, deep: bool = False) -> list[dict]:
        """Top-level frames, also inside sections, each followed by what is in it and may be a screen (with `parent`).
        One call for the first levels, which also proves the token works. One more reads the linked `node`, or without one the
        large frames, down to their last layer; `deep` does that for a frame of any size. A large frame also gets `guides`: what helps a person to draw on its picture."""
        found, more, cut = [], set(), []  # `more`: frames that reach further down than this call, `cut`: sections that do

        def walk(node: dict, page: str, level: int = 2) -> None:
            for child in node.get("children", []):
                if child["type"] == "SECTION" and level >= READ and not child.get("children"):
                    cut.append((child["id"], page))
                elif child["type"] == "SECTION":
                    walk(child, page, level + 1)
                elif child["type"] == "COMPONENT_SET":  # the variants of a component: `Button / State=Pressed`
                    walk({"children": [{**c, "name": f"{child['name']} / {c['name']}"} for c in child.get("children", [])]}, page, level + 1)
                elif (child["type"] in ("FRAME", "COMPONENT", "GROUP", "INSTANCE") or _picture(child)) and (box := child.get("absoluteBoundingBox")):
                    if child["type"] not in ("FRAME", "COMPONENT") and (box["width"] < GROUP_W or box["height"] < GROUP_H or not child.get("visible", True)):
                        continue
                    found.append({"node_id": child["id"], "name": child["name"], "type": child["type"], "page": page, **_place(box)})
                    if box["width"] * box["height"] >= LARGE:
                        found[-1]["guides"] = guides(child)
                        if _ends(child, level):
                            more.add(child["id"])
                    found.extend(inner_frames(child, page))

        progress.report("read")
        for page in self._get(f"/files/{file_key}", depth=READ)["document"]["children"]:
            walk(page, page["id"])
        if cut and (not node or node in {page for _, page in cut}):
            whole = self._whole(file_key, [i for i, _ in cut])
            for i, page in cut:
                walk((whole.get(i) or {"document": {}})["document"], page, -10_000)  # nothing is left out here
        if node in {f["page"] for f in found}:
            node, first = None, [f for f in found if f["page"] == node]
        else:
            first = found
        listed = next((f for f in found if f["node_id"] == node), None)
        large = [f["node_id"] for f in ([listed] if listed else [] if node else first) if f["node_id"] in more and not f.get("parent") and f["type"] != "COMPONENT"]
        wanted = [node] if node and (deep or not listed) else large[:20]
        data = self._whole(file_key, wanted) if wanted else {}
        for node in wanted:
            listed = next((f for f in found if f["node_id"] == node), None)
            layer = data.get(node) and data[node]["document"]
            if layer and (layer["type"] in INNER or _picture(layer)) and layer.get("absoluteBoundingBox"):
                box, page = layer["absoluteBoundingBox"], listed["page"] if listed else ""
                inside = inner_frames(layer, page)
                again = {node, *(f["node_id"] for f in inside)}
                name = listed["name"] if listed else layer["name"]
                new = [{"node_id": node, "name": name, "type": layer["type"], "page": page, **_place(box), "guides": guides(layer)}, *inside]
                at = next((i for i, f in enumerate(found) if f["node_id"] == node), 0) if len(wanted) > 1 else 0
                rest = [f if f["node_id"] not in again and f.get("parent") != node else None for f in found]
                found = [*(f for f in rest[:at] if f), *new, *(f for f in rest[at:] if f)]
        return found

    def version(self, file_key: str) -> str | None:
        """Changes with every edit of the file. Has a limit of its own, per minute. None: the token may not ask for it."""
        try:
            return str(self._get(f"/files/{file_key}/meta")["file"]["version"])
        except (FigmaError, KeyError, TypeError):
            return None

    def know(self, file_key: str, layers: dict[str, dict]) -> None:
        """Layers that were read before, so that Figma is not asked again."""
        for node, layer in layers.items():
            self._read.setdefault((file_key, node), layer)

    def known(self, file_key: str) -> dict[str, dict]:
        return {node: layer for (key, node), layer in self._read.items() if key == file_key}

    def layers(self, file_key: str, node_ids: list[str]) -> dict[str, dict]:
        """Like `nodes`, but without the ones that are gone."""
        if missing := [n for n in dict.fromkeys(node_ids) if (file_key, n) not in self._read]:
            data = self._get(f"/files/{file_key}/nodes", ids=",".join(missing))["nodes"]
            self.know(file_key, {n: data[n]["document"] for n in missing if data.get(n)})
        return {n: self._read[file_key, n] for n in node_ids if (file_key, n) in self._read}

    def outline(self, file_key: str, node: str | None = None) -> list[dict]:
        """Every layer that is large enough to be a screen, at any depth, with the words that say what it is. One call, two when Figma refuses all layers at once.
        The layers themselves are then known, too."""
        progress.report("read")
        self.partial = False
        if node:
            top = (self._whole(file_key, [node]).get(node) or {}).get("document")
            if not top:
                raise FigmaError(f"Không tìm thấy khung {node} trong tệp Figma.", "Khung có thể đã bị xóa.")
            pages = [top]
        else:
            try:
                pages = self._get(f"/files/{file_key}")["document"]["children"]
            except FigmaError as e:
                if not e.heavy:
                    raise
                raise FigmaError("Tệp Figma này quá lớn để đọc một lần.", "Dùng liên kết của trang, section hoặc khung lớn chứa các màn hình cần lấy.") from None
        def remember(layer: dict) -> None:
            for child in layer.get("children", []):
                if child["type"] in INNER:
                    self._read[file_key, child["id"]] = child
                remember(child)

        found = []
        for page in pages:
            if not self.partial:
                self._read[file_key, page["id"]] = page
                remember(page)
            if (box := page.get("absoluteBoundingBox")) and page["type"] != "SECTION":
                found.append({"node_id": page["id"], "name": page["name"], "type": page["type"], "page": page["id"], **_place(box), "title": "", "path": [], "texts": texts_in(page)})
            found.extend(inner_frames(page, page["id"], words=True))
        return [f for f in found if f["type"] != "SECTION"]

    def _whole(self, file_key: str, node_ids: list[str]) -> dict:
        """With every layer in them. A design that is too much for Figma at once is read as far as is reasonable."""
        try:
            return self._get(f"/files/{file_key}/nodes", ids=",".join(node_ids))["nodes"]
        except FigmaError as e:
            if not e.heavy:
                raise
            self.partial = True
            return self._get(f"/files/{file_key}/nodes", ids=",".join(node_ids), depth=DEPTH)["nodes"]

    def nodes(self, file_key: str, node_ids: list[str]) -> dict[str, dict]:
        progress.report("read")
        wanted = [n for n in dict.fromkeys(node_ids) if (file_key, n) not in self._read]
        if wanted:
            path = f"/files/{file_key}/nodes"
            try:
                data = self._get(path, ids=",".join(wanted))["nodes"]
            except FigmaError as e:
                if not e.heavy or len(wanted) == 1:
                    raise
                data = {}
                for i, n in enumerate(wanted):  # too much for Figma at once
                    progress.report("read", i, len(wanted))
                    data |= self._get(path, ids=n)["nodes"]
            if missing := [n for n in wanted if not data.get(n)]:
                raise FigmaError(f"Không tìm thấy khung {', '.join(missing)} trong tệp Figma.", "Khung có thể đã bị xóa.")
            self._read |= {(file_key, n): data[n]["document"] for n in wanted}
        return {n: self._read[file_key, n] for n in node_ids}

    def exactly(self, file_key: str, node_ids: list[str]) -> list[dict]:
        """Like `frames`, but only these, because a person said that each is one screen."""
        found = []
        for node, layer in self.nodes(file_key, node_ids).items():
            if layer["type"] in ("SECTION", "CANVAS") or not layer.get("absoluteBoundingBox"):
                raise FigmaError(f"“{layer['name']}” không phải một màn hình.", "Đây là section hoặc cả trang. Chọn khung của màn hình bên trong nó rồi copy liên kết lại.")
            found.append({"node_id": node, "name": layer["name"], "type": layer["type"], "page": "", **_place(layer["absoluteBoundingBox"])})
        return found

    def screens(self, file_key: str, node_ids: list[str], scale: float) -> tuple[dict[str, dict], dict[str, bytes]]:
        """The layers and the picture of each. A node id can be a region that a person drew, see region.py."""
        tops = self.nodes(file_key, [region.base(n) for n in node_ids])
        cuts = {n: region.cut(tops[region.base(n)], n) for n in node_ids if region.parse(n)}
        if gone := next((n for n, c in cuts.items() if c is None), None):
            raise FigmaError(f"Khung đã kéo không còn nằm trong bản thiết kế “{tops[region.base(gone)]['name']}”.", "Bản thiết kế đã đổi. Mở trang Thiết kế và kéo lại khung.")
        plain = [n for n in node_ids if n not in cuts]
        images = self.images(file_key, plain, scale) if plain else {}
        by_scale: dict[float, dict[str, None]] = {}
        parts = {}
        for n, c in cuts.items():
            wanted = by_scale.setdefault(region.scale_of(c, scale), {})
            wanted[c.source] = None
            parts[n] = [i for i, _ in c.parts if i != c.source] if region.too_large(c, scale) and len(c.parts) <= region.PARTS else []
            wanted |= dict.fromkeys(parts[n])
        ready = {}
        for k, wanted in by_scale.items():  # several screens of one design share its picture
            needed = {c.source for c in cuts.values()}
            ready[k] = self.images(file_key, list(wanted), k, bounds=True, needed=needed)
        for n, c in cuts.items():
            have = ready[region.scale_of(c, scale)]
            images[n] = region.picture(c, have[c.source], scale, {i: have[i] for i in parts[n] if i in have})
        return {n: cuts[n].frame if n in cuts else tops[n] for n in node_ids}, images

    def images(self, file_key: str, node_ids: list[str], scale: float, bounds: bool = False, needed: set[str] | None = None) -> dict[str, bytes]:
        """`bounds`: without the shadow around a layer. `needed`: the others may be missing, Figma has no picture of an empty layer."""
        scale = min(4.0, max(0.01, scale))
        progress.report("render")
        links = {}
        for i in range(0, len(node_ids), 100):
            links |= self._get(f"/images/{file_key}", ids=",".join(node_ids[i:i + 100]), format="png", scale=f"{scale:g}", **({"use_absolute_bounds": "true"} if bounds else {}))["images"]
        if needed is not None:
            node_ids = [n for n in node_ids if links.get(n) or n in needed]
        if missing := next((n for n in node_ids if not links.get(n)), None):
            raise FigmaError(f"Figma không xuất được ảnh của khung {missing}.", "Kiểm tra khung có đang bị ẩn không.")
        images = {}
        progress.report("download", 0, len(node_ids))
        with ThreadPoolExecutor(4) as pool:
            jobs = {pool.submit(self._image, links[n]): n for n in node_ids}  # the links expire, so download them now
            for job in as_completed(jobs):
                try:
                    images[jobs[job]] = job.result()
                except httpx.HTTPError:
                    pool.shutdown(cancel_futures=True)
                    raise FigmaError(f"Không tải được ảnh của khung {jobs[job]}.", "Kiểm tra mạng rồi đồng bộ lại.") from None
                progress.report("download", len(images), len(node_ids))
        return images

    def overview(self, file_key: str, node: str, longest: float) -> bytes:
        """The picture of a large frame, small enough to look at."""
        links = self._get(f"/images/{file_key}", ids=node, format="png", scale=f"{min(2.0, max(0.02, OVERVIEW / max(longest, 1))):.3g}", use_absolute_bounds="true")["images"]
        if not links.get(node):
            raise FigmaError(f"Figma không xuất được ảnh của khung {node}.", "Kiểm tra khung có đang bị ẩn không.")
        try:
            return self._image(links[node])
        except httpx.HTTPError:
            raise FigmaError(f"Không tải được ảnh của khung {node}.", "Kiểm tra mạng rồi đồng bộ lại.") from None

    def pictures(self, file_key: str, node_ids: list[str], kind: str, scale: float) -> dict[str, bytes]:
        """Single layers as `svg` or `png`. What Figma cannot draw, such as an empty layer, is left out."""
        progress.report("render")
        links = {}
        for i in range(0, len(node_ids), 100):
            links |= self._get(f"/images/{file_key}", ids=",".join(node_ids[i:i + 100]), format=kind, scale=f"{scale:g}", **({"use_absolute_bounds": "true"} if kind == "png" else {}))["images"]
        return self._all({n: links[n] for n in node_ids if links.get(n)})

    def fills(self, file_key: str, refs: list[str]) -> dict[str, bytes]:
        """The pictures that were put into the design, as they are. Does not count against the monthly limit of a View seat."""
        links = self._get(f"/files/{file_key}/images")["meta"]["images"]
        return self._all({r: links[r] for r in dict.fromkeys(refs) if links.get(r)})

    def _all(self, links: dict[str, str]) -> dict[str, bytes]:
        def one(link: str) -> bytes | None:
            try:
                return self._image(link)
            except httpx.HTTPError:
                return None
        with ThreadPoolExecutor(4) as pool:
            return {n: data for n, data in zip(links, pool.map(one, links.values())) if data}

    def _image(self, link: str) -> bytes:
        r = self._files.get(link)
        r.raise_for_status()
        return r.content


def _place(box: dict) -> dict:
    return {"x": round(box["x"]), "y": round(box["y"]), "w": round(box["width"]), "h": round(box["height"])}


def _picture(layer: dict) -> bool:
    """A screenshot that somebody put into the design."""
    return any(f.get("type") == "IMAGE" and f.get("visible", True) for f in layer.get("fills") or [])


def nameless(name: str) -> bool:
    """`Frame 12`, `Group 3`, `1920x720`, `2.1`: a name that Figma made, or that only says the size or a number."""
    return bool(re.fullmatch(r"[\d.\s]+", name)) or bool(re.fullmatch(r"(?i)(frame|group|section|instance|component|screen|image|untitled)?[\s_-]*\d*(\s*[x×]\s*\d+)?", name.strip()))


def inner_frames(top: dict, page: str, words: bool = False) -> list[dict]:
    """What is inside a top-level frame and large enough to be a screen. Designers often draw several screens with notes and
    arrows on one large frame. A layer without a real name is called after the text above it.
    `words`: also the `title` above each, the `path` of names that lead to it, and the `texts` in it."""
    layers, texts = [], []

    def walk(node: dict, outer: dict | None, path: tuple[str, ...]) -> None:
        for child in node.get("children", []):
            box = child.get("absoluteBoundingBox")
            if not child.get("visible", True) or not box:
                continue
            if child["type"] == "TEXT":
                texts.append((box["y"] + box["height"], child.get("characters", ""), box))
            large = (child["type"] in INNER or _picture(child)) and box["width"] >= INNER_W and box["height"] >= INNER_H
            if large and box != outer:
                layers.append((child, box, path))
            walk(child, box if large else outer, (*path, child["name"].strip()) if large else path)

    walk(top, top.get("absoluteBoundingBox"), (top.get("name", ""),))
    texts.sort(key=lambda t: t[0])
    ends = [t[0] for t in texts]

    def above(box: dict) -> str | None:
        near = [(box["y"] - end, " ".join(text.split())) for end, text, b in texts[bisect_left(ends, box["y"] - box["height"] / 4):bisect_right(ends, box["y"])]
                if min(b["x"] + b["width"], box["x"] + box["width"]) > max(b["x"], box["x"])]
        return next((t for _, t in sorted(near) if 0 < len(t) <= 60), None)

    times, found = Counter(layer["name"].strip() for layer, _, _ in layers), []
    for n, (layer, box, path) in enumerate(layers, 1):
        own = layer["name"].strip()
        if nameless(own):
            name = f"{top.get('name', '')} / {above(box) or n}"
        else:
            name = f"{own} / {above(box) or n}" if times[own] > 1 else own
        found.append({"node_id": layer["id"], "name": name, "type": layer["type"], "page": page, "parent": top["id"], **_place(box)})
        if words:
            found[-1] |= {"title": above(box) or "", "path": list(path), "texts": texts_in(layer)}
    return found


def texts_in(layer: dict, most: int = 40) -> list[str]:
    """What can be read on it, each once."""
    found: dict[str, None] = {}

    def walk(node: dict) -> None:
        for child in node.get("children", []):
            if len(found) >= most:
                return
            if not child.get("visible", True):
                continue
            if child["type"] == "TEXT" and 0 < len(text := " ".join(child.get("characters", "").split())) <= 60:
                found[text] = None
            walk(child)

    walk(layer)
    return list(found)


def _ends(layer: dict, level: int) -> bool:
    """Whether the first call may have left something out: a frame at its last level looks empty."""
    if level >= READ:
        return layer["type"] in INNER and not layer.get("children")
    return any(_ends(c, level + 1) for c in layer.get("children", []))


def guides(top: dict) -> dict:
    """Boxes that a drawn frame can snap to and the titles to name it after, relative to the frame."""
    boxes, texts, origin = {}, [], top["absoluteBoundingBox"]

    def walk(node: dict) -> None:
        for child in node.get("children", []):
            box = child.get("absoluteBoundingBox")
            if not child.get("visible", True) or not box:
                continue
            place = [round(box["x"] - origin["x"], 2), round(box["y"] - origin["y"], 2), round(box["width"], 2), round(box["height"], 2)]
            if child["type"] == "TEXT":
                text = " ".join(child.get("characters", "").split())
                if 0 < len(text) <= 60:
                    texts.append([text, *place])
            elif min(place[2:]) >= 40:
                boxes[tuple(place)] = None
            walk(child)

    walk(top)
    return {"boxes": sorted(map(list, boxes), key=lambda b: -b[2] * b[3])[:1500], "texts": texts[:1500]}


def _seconds(value: str | None) -> int:
    try:
        return max(1, int(value or 0))
    except ValueError:
        return MAX_WAIT_S


def _duration(seconds: int) -> str:
    if seconds < 120:
        return f"{seconds} giây"
    return f"{round(seconds / 60)} phút" if seconds < 7200 else f"{round(seconds / 3600)} giờ"


def _error(r: httpx.Response) -> FigmaError:
    try:
        body = r.json()
        message = str(body.get("err") or body.get("message") or "")
    except ValueError:
        message = ""
    low = message.lower()
    if r.status_code in (401, 403) and "expired" in low:
        return FigmaError("Token Figma đã hết hạn.", "Tạo token mới trong Figma: Settings, Security, Personal access tokens.")
    if r.status_code in (401, 403) and "scope" in low:
        return FigmaError("Token thiếu quyền đọc tệp.", "Tạo token mới và bật quyền file_content:read.")
    if r.status_code in (401, 403) and "token" in low:
        return FigmaError("Sai token Figma.", "Kiểm tra lại token đã dán đủ chưa.")
    if r.status_code in (403, 404):
        return FigmaError("Không có quyền đọc tệp này, hoặc tệp không tồn tại.", "Nhờ chủ tệp chia sẻ cho tài khoản đã tạo token.")
    return FigmaError(f"Figma trả về lỗi {r.status_code}.", message[:200])


# ---- Frame -> spec ---------------------------------------------------------------------------------

def tag_of(layer: dict, hash_only: bool) -> str | None:
    """`#btn_temp_up` is a tag. Without any `#` layer in the frame, names that look like a tag count."""
    name = layer["name"].strip()
    if name.startswith("#"):
        return re.sub(r"[^A-Za-z0-9_]+", "_", name[1:]).strip("_") or None
    if hash_only or name == (layer.get("characters") or "").strip() or len(name) < 2:
        return None
    return name if TAG_NAME.fullmatch(name) else None


def _color(paints: list[dict], opacity: float) -> str | None:
    visible = [p for p in paints if p.get("visible", True)]
    if len(visible) != 1 or visible[0]["type"] != "SOLID":
        return None
    c = visible[0]["color"]
    alpha = c.get("a", 1) * visible[0].get("opacity", 1) * opacity
    rgb = "%02X%02X%02X" % tuple(round(c[k] * 255) for k in "rgb")
    return f"#{rgb}" if alpha > 0.995 else f"#{round(alpha * 255):02X}{rgb}"


def _has_hash(layer: dict) -> bool:
    return layer["name"].strip().startswith("#") or any(_has_hash(c) for c in layer.get("children", []))


def _radii(layer: dict) -> list[float] | None:
    """Corner radii of what is drawn: the layer, or a background in it that is as large. None when Figma does not say."""
    if any(p.get("visible", True) for p in [*layer.get("fills", []), *layer.get("strokes", [])]):
        if "rectangleCornerRadii" in layer:
            return layer["rectangleCornerRadii"]
        if layer["type"] == "ELLIPSE":
            return [float("inf")] * 4
        return [layer.get("cornerRadius", 0)] * 4 if layer["type"] in ("FRAME", "RECTANGLE", "COMPONENT", "INSTANCE") else None
    box = layer.get("absoluteBoundingBox") or {}
    for child in layer.get("children", []):
        if child.get("visible", True) and child.get("absoluteBoundingBox") == box and (found := _radii(child)):
            return found
    return None


def to_spec(frame: dict, screen_id: str, file_key: str, unit: str, density_dpi: float | None,
            synced_at: str | None = None, background: str | None = None) -> dict:
    """`background`: only for a component, the color behind its image. The frame itself is then compared too."""
    if unit == "px" and not density_dpi:
        raise FigmaError("Khung vẽ theo px thì cần mật độ điểm ảnh của thiết bị.", "Điền mật độ điểm ảnh trong Cài đặt rồi đồng bộ lại.")
    divide = density_dpi / 160 if unit == "px" else 1
    origin = frame["absoluteBoundingBox"]
    hash_only = _has_hash(frame)

    def r(v: float) -> float:
        v = round(v / divide, 2)
        return int(v) if v == int(v) else v

    def build(layer: dict, clip: tuple, opacity: float) -> Node | None:
        box = layer.get("absoluteBoundingBox")
        opacity *= layer.get("opacity", 1)
        if not layer.get("visible", True) or not box or opacity == 0:
            return None
        x0, y0, x1, y1 = box["x"], box["y"], box["x"] + box["width"], box["y"] + box["height"]
        inside = min(x1, clip[2]) - max(x0, clip[0]) > 0 and min(y1, clip[3]) - max(y0, clip[1]) > 0
        node = Node({"x": r(x0 - origin["x"]), "y": r(y0 - origin["y"]), "w": r(box["width"]), "h": r(box["height"])},
                    tag=(COMPONENT if background else None) if layer is frame else tag_of(layer, hash_only), visible=inside, extra={"node_id": layer["id"]})
        if layer["type"] == "TEXT":
            style = layer.get("style", {})
            text = layer["characters"]
            node.text = {"UPPER": text.upper(), "LOWER": text.lower()}.get(style.get("textCase"), text)
            node.text_style = {"font_size_sp": r(style["fontSize"]) if style.get("fontSize") else None,
                               "font_weight": style.get("fontWeight"), "color": _color(layer.get("fills", []), opacity)}
        if layer.get("clipsContent"):
            clip = (max(x0, clip[0]), max(y0, clip[1]), min(x1, clip[2]), min(y1, clip[3]))
        if node.tag and layer["type"] != "TEXT" and (radii := _radii(layer)):
            node.extra["radius_dp"] = [r(min(v, box["width"] / 2, box["height"] / 2)) for v in radii]
        node.children = [n for c in layer.get("children", []) if (n := build(c, clip, opacity))]
        return node

    root = build(frame, (origin["x"], origin["y"], origin["x"] + origin["width"], origin["y"] + origin["height"]), 1)
    if root is None:
        raise FigmaError(f"Khung của {screen_id} đang bị ẩn.")
    repeated = Counter(e["id"].split("#")[0] for e in flatten(root) if "/text_" not in e["id"])

    def numbered(tag: str, seen: Counter) -> str:
        """Repeated layers (a list) get a number: item_seat_0, item_seat_1."""
        seen[tag] += 1
        return f"{tag}_{seen[tag] - 1}" if repeated[tag] > 1 else tag

    return {
        "schema_version": 1,
        "screen_id": screen_id,
        "figma": {"file_key": file_key, "node_id": frame["id"],
                  "synced_at": synced_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
        "frame": {"w": round(origin["width"], 2), "h": round(origin["height"], 2), "unit": unit, **({"background": background} if background else {})},
        "elements": flatten(root, numbered),
    }
