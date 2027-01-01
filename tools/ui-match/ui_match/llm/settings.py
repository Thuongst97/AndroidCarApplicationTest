"""Which model the chat uses. Everyone who opens the same web app shares it, like the Figma token.

`internal_llm.py` wins: a class `InternalLLM` there replaces what the web app saved. It comes with the kit and is off until its URL is filled in."""
from __future__ import annotations

import importlib.util
import inspect
import io
import json
import os
from pathlib import Path

from PIL import Image

from ..models import Setting
from ..store import Store, UserError
from .base import LLM, LLMError, Message
from . import copilot
from .openai_compatible import OpenAICompatibleLLM

KEY = "llm"
FILE = "internal_llm.py"
READY = {"name": "ready", "description": "Say that you are ready. Call it now.",
         "parameters": {"type": "object", "properties": {"color": {"type": "string", "description": "The color of the picture, one word"}}, "required": ["color"]}}


def saved(store: Store) -> dict:
    with store.session() as s:
        row = s.get(Setting, KEY)
        return json.loads(row.value) if row else {}


def save(store: Store, options: dict) -> None:
    with store.session() as s:
        s.merge(Setting(key=KEY, value=json.dumps(options)))
        s.commit()


def forget(store: Store) -> None:
    with store.session() as s:
        if row := s.get(Setting, KEY):
            s.delete(row)
            s.commit()


def own_file(store: Store) -> Path | None:
    """The file with the internal model, when it is switched on."""
    source = Path(__file__).resolve().parents[2] / "kit" / FILE  # when UI Match runs from its source
    for path in (store.dir / FILE, Path(os.environ.get("UI_MATCH_LLM") or source)):
        if path.is_file():
            try:
                if getattr(_load(path), "URL", True):
                    return path
            except Exception:  # noqa: BLE001  the chat says what is wrong with it
                return path
    return None


def shown(store: Store) -> dict:
    """For the page. The key itself never leaves the server."""
    options = saved(store)
    own = own_file(store)
    return {"ready": bool(own or options), "own": bool(own), "file": str(own or ""), "name": FILE if own else name_of(options), "base_url": options.get("base_url", ""),
            "model": options.get("model", ""), "copilot": options.get("provider") == "copilot", "has_key": bool(options.get("api_key"))}


def create(store: Store) -> LLM | None:
    """None: no model is connected."""
    options, path = saved(store), own_file(store)
    if not path:
        return make_saved(options) if options else None
    return _own(path, {} if options.get("provider") else options)


def make_saved(options: dict) -> LLM:
    return copilot.CopilotLLM(**{k: v for k, v in options.items() if k != "provider"}) if options.get("provider") == "copilot" else OpenAICompatibleLLM(**options)


def name_of(options: dict) -> str:
    return f"GitHub Copilot, {options['model']}" if options.get("provider") == "copilot" else options.get("model", "")


def _load(path: Path):
    spec = importlib.util.spec_from_file_location("ui_match_internal_llm", path)
    module = importlib.util.module_from_spec(spec)
    module.__cached__ = None
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), module.__dict__)  # not from __pycache__: a quick change must count
    return module


def _own(path: Path, options: dict) -> LLM:
    try:
        cls = _load(path).InternalLLM
        wanted = inspect.signature(cls).parameters
        return cls(**{k: v for k, v in options.items() if k in wanted})
    except Exception as e:  # any mistake in that file
        raise LLMError(f"{path}: {type(e).__name__}: {e}") from e


def connect(store: Store, base_url: str, model: str, api_key: str = "", make=OpenAICompatibleLLM) -> dict:
    """Tries the model, finds out what it can do, and saves it only when it answers."""
    base_url, model, before = base_url.strip().rstrip("/").removesuffix("/chat/completions"), model.strip(), saved(store)
    if not base_url.startswith(("http://", "https://")) or not model:
        raise UserError("Điền địa chỉ (bắt đầu bằng http:// hoặc https://) và tên mô hình.")
    if not api_key.strip() and before.get("base_url") == base_url:  # never sent to another address
        api_key = before.get("api_key", "")
    options = {"base_url": base_url, "model": model, "api_key": api_key.strip()}
    problem: LLMError | None = None
    for more in ({}, {"images": False}, {"tools": "prompt"}, {"tools": "prompt", "images": False}):
        try:
            if works(make(**options, **more, retries=0, timeout=60)):
                save(store, options | more)
                return options | more
        except LLMError as e:
            problem = problem or e
            if e.status is None or e.status in (401, 403, 404):
                break
    raise UserError(f"Không dùng được LLM này. {problem}" if problem else "LLM có trả lời nhưng không gọi được công cụ. Thử một mô hình khác, lớn hơn.")


def connect_copilot(store: Store, model: str = "", token: str = "", make=copilot.CopilotLLM) -> dict:
    """Without a token: the account that is signed in on this computer."""
    model, token, before = model.strip() or "auto", token.strip(), saved(store)
    if not token and before.get("provider") == "copilot":
        token = before.get("api_key", "")
    if token.startswith("ghp_"):
        raise UserError("Copilot không nhận token loại cũ (ghp_). Tạo fine-grained token (github_pat_) của tài khoản cá nhân, có quyền Copilot Requests.")
    options, problem = {"provider": "copilot", "model": model, "api_key": token}, None
    for more in ({}, {"images": False}):
        llm = make(model, token, **more)
        try:
            if works(llm):
                save(store, options | more)
                return options | more
        except LLMError as e:
            problem = problem or e
            if e.status in (401, 403):
                break
        finally:
            llm.close()
    if problem and "model" in str(problem).lower():
        try:
            names = ", ".join(copilot.models(token))
        except Exception:  # noqa: BLE001  the first problem says more
            names = ""
        if names:
            raise UserError(f"Không dùng được GitHub Copilot. {problem}\n\nMô hình dùng được: {names}")
    raise UserError(f"Không dùng được GitHub Copilot. {problem}" if problem else "LLM có trả lời nhưng không gọi được công cụ. Thử một mô hình khác, lớn hơn.")


def check(store: Store) -> list[tuple[bool, str]]:
    """For `ui-match llm`: what works with the model that is connected, one line each."""
    path = own_file(store)
    try:
        llm = create(store)
    except LLMError as e:
        return [(False, str(e))]
    if not llm:
        return [(False, "Chưa kết nối LLM. Điền URL và MODEL trong internal_llm.py, hoặc bấm “Kết nối LLM” trong ứng dụng web.")]
    found = [(True, f"Đang dùng: {path or name_of(saved(store))}")]
    try:
        words = llm.chat([Message("system", "Answer in one short sentence."), Message("user", "Say hello.")], []).text.strip()
        found.append((bool(words), f"Trả lời: {words[:200]}" if words else "LLM trả lời rỗng. Xem lại read_answer."))
        found.append((works(llm), "Gọi công cụ và xem ảnh" if llm.supports_images else "Gọi công cụ"))
        if not found[-1][0] and not isinstance(llm, copilot.CopilotLLM):
            found.append((False, "Thử TOOLS = \"text\", hoặc IMAGES = False nếu LLM không xem được ảnh."))
    except LLMError as e:
        found.append((False, str(e)))
    finally:
        getattr(llm, "close", lambda: None)()
    return found


def works(llm: LLM) -> bool:
    picture = io.BytesIO()
    Image.new("RGB", (64, 64), "#e02020").save(picture, "JPEG")
    images = [picture.getvalue()] if llm.supports_images else []
    text = "Which color does this picture have? Answer with the tool `ready`." if images else "Call the tool `ready` with the color red."
    reply = llm.chat([Message("system", "You use tools."), Message("user", text, images)], [READY])
    return any(c.name == "ready" and "red" in str(c.args.get("color", "")).lower() for c in reply.tool_calls)
