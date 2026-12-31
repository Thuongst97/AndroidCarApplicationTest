"""The little Markdown that models write, as safe HTML: everything is escaped first."""
from __future__ import annotations

import re

from markupsafe import Markup, escape

_FENCE = re.compile(r"```[\w-]*\n(.*?)(?:\n```|\Z)", re.S)


def _inline(text: str) -> str:
    kept: list[str] = []

    def keep(html: str) -> str:
        kept.append(html)
        return f"\0{len(kept) - 1}\0"

    text = str(escape(text.replace("\0", "")))
    text = re.sub(r"`([^`]+)`", lambda m: keep(f"<code>{m[1]}</code>"), text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+|/[^\s/)][^\s)]*)\)", lambda m: keep(f'<a href="{m[2]}" target="_blank" rel="noopener">{m[1]}</a>'), text)
    text = re.sub(r"https?://[^\s<]+?(?=[.,;:!?)]*(?:\s|$))", lambda m: keep(f'<a href="{m[0]}" target="_blank" rel="noopener">{m[0]}</a>'), text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    while "\0" in text:
        text = re.sub(r"\0(\d+)\0", lambda m: kept[int(m[1])], text)
    return text


def html(text: str) -> Markup:
    out, at = [], 0
    for m in _FENCE.finditer(text):
        out += [_blocks(text[at:m.start()]), f"<pre><code>{escape(m[1])}</code></pre>"]
        at = m.end()
    return Markup("".join([*out, _blocks(text[at:])]))


def _blocks(text: str) -> str:
    out: list[str] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines, para, items = block.splitlines(), [], []

        def flush():
            if para:
                out.append(f"<p>{'<br>'.join(map(_inline, para))}</p>")
            if items:
                out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>")
            para.clear(), items.clear()

        for line in lines:
            if m := re.match(r"\s*(?:[-*•]|\d+[.)])\s+(.*)", line):
                if para:
                    flush()
                items.append(m[1])
            elif m := re.match(r"\s*#{1,6}\s+(.*)", line):
                flush()
                out.append(f"<h3>{_inline(m[1])}</h3>")
            elif line.strip():
                if items:
                    flush()
                para.append(line.strip())
        flush()
    return "".join(out)
