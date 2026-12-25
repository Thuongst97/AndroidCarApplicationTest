"""Vietnamese and English. The source text is Vietnamese; locales/en.json holds the English for it.

`pages` are pieces of the templates and app.js, translated once when they are loaded. `messages` are
sentences from Python, with `{}` where a value goes. They are translated when shown, not when made,
so that a stored run or error can be read in either language."""
from __future__ import annotations

import json
import os
import re
from contextvars import ContextVar
from functools import cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

HERE = Path(__file__).resolve().parent
LANGUAGES = {"vi": "Tiếng Việt", "en": "English"}


def default() -> str:
    value = os.environ.get("UI_MATCH_LANG", "vi")
    return value if value in LANGUAGES else "vi"


current: ContextVar[str | None] = ContextVar("language", default=None)


def language() -> str:
    return current.get() or default()


@cache
def catalog() -> dict:
    return json.loads((HERE / "locales" / "en.json").read_text(encoding="utf-8"))


@cache
def _patterns() -> list[tuple[re.Pattern, str]]:
    keys = sorted((k for k in catalog()["messages"] if "{}" in k), key=lambda k: -len(k))
    return [(re.compile("(.*?)".join(re.escape(p) for p in k.split("{}")), re.S), catalog()["messages"][k]) for k in keys]


def t(text):
    """A message of UI Match in the current language. Never call it on what people or designs say."""
    if not isinstance(text, str) or language() == "vi":
        return text
    if found := catalog()["messages"].get(text):
        return found
    for pattern, english in _patterns():
        if m := pattern.fullmatch(text):
            return english.format(*(t(v) for v in m.groups()))
    return text


def translate_page(source: str) -> str:
    """English for the text in a template or script; the longest piece wins."""
    pages = catalog()["pages"]
    # Whole words only: "Lưu" must not match inside another word.
    keys = "|".join((r"\b" if k[0].isalnum() else "") + re.escape(k) + (r"\b" if k[-1].isalnum() else "")
                    for k in sorted(pages, key=len, reverse=True))
    return re.sub(keys, lambda m: pages[m[0]], source)


class _EnglishLoader(FileSystemLoader):
    def get_source(self, environment, template):
        source, name, fresh = super().get_source(environment, template)
        return translate_page(source), name, fresh


@cache
def environment(lang: str) -> Environment:
    env = Environment(loader=(_EnglishLoader if lang == "en" else FileSystemLoader)(HERE / "templates"), autoescape=True)
    env.filters["t"] = t
    env.globals |= {"lang": lang, "languages": LANGUAGES}
    return env


@cache
def script(lang: str) -> str:
    text = (HERE / "static" / "app.js").read_text(encoding="utf-8")
    return translate_page(text) if lang == "en" else text
