"""The files of the app, for the agent: it can look at all of the code, but writes only tests, and not what decides about PASS."""
from __future__ import annotations

import difflib
import os
import re
from pathlib import Path

from ..services import codegen
from ..services.repo import load_config
from ..store import UserError

TEST_CODE = re.compile(r"(^|/)src/(test|androidTest|sharedTest)[A-Za-z]*/")
SETTINGS = re.compile(r"(^|/)(build\.gradle(\.kts)?|libs\.versions\.toml)$")  # a test library has to get into the app somehow
OURS = ("ui-match/behaviour/", "ui-match/screens.yaml")
SKIP = {".git", ".gradle", ".idea", ".kotlin", "build", "node_modules", ".cxx"}
SECRET = re.compile(r"(?i)(^local\.properties|^\.env.*|\.(jks|keystore|p12|pem|key)|^google-services\.json|^secrets?\..*)$")
OWNED = ("ui-match/specs/", "ui-match/cases/", "ui-match/assets/", "ui-match/ui-match.lock.json", "ui-match/approvals.json", "ui-match/design.json")
TESTS = re.compile(r"/(androidTest|test|sharedTest|uiMatch)/")
MOST, LONGEST = 400_000, 400  # bytes of a file, characters of a line in a search


def place(root: Path, path: str) -> Path:
    root = root.resolve()
    found = (root / str(path).replace("\\", "/").removeprefix("/")).resolve()
    if not found.is_relative_to(root) or found == root:
        raise UserError(f"“{path}” nằm ngoài thư mục ứng dụng.")
    if SKIP & set(found.relative_to(root).parts) or SECRET.search(found.name):
        raise UserError(f"Trợ lý không được đọc hay sửa “{path}”.")
    return found


def every(root: Path):
    for folder, names, files in os.walk(root):
        names[:] = sorted(n for n in names if n not in SKIP)
        for name in sorted(files):
            if not SECRET.search(name):
                yield Path(folder, name).relative_to(root).as_posix()


def listing(root: Path, pattern: str = "", most: int = 300) -> dict:
    """`pattern`: a part of the path, or with `*`."""
    wanted = re.compile(".*".join(re.escape(p) for p in pattern.strip().split("*")), re.I)
    found = [p for p in every(root) if wanted.search(p)]
    return {"files": found[:most], **({"more": len(found) - most} if len(found) > most else {})}


def search(root: Path, text: str, pattern: str = "", most: int = 60) -> dict:
    try:
        wanted = re.compile(text)
    except re.error:
        wanted = re.compile(re.escape(text))
    inside, found = re.compile(".*".join(re.escape(p) for p in (pattern or "").strip().split("*")), re.I), []
    for p in every(root):
        file = root / p
        if not inside.search(p) or file.stat().st_size > MOST:
            continue
        try:
            lines = file.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(lines, 1):
            if wanted.search(line):
                found.append(f"{p}:{n}: {line.strip()[:LONGEST]}")
                if len(found) == most:
                    return {"found": found, "more": True}
    return {"found": found}


def read(root: Path, path: str, start: int = 1, lines: int = 400) -> dict:
    file = place(root, path)
    if not file.is_file():
        raise UserError(f"Không có tệp “{path}”.")
    try:
        text = file.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        raise UserError(f"“{path}” không phải tệp chữ.") from None
    start = max(1, start)
    part = text[start - 1:start - 1 + max(1, lines)]
    return {"path": path, "from": start, "lines": len(text), "text": "\n".join(part)}


def protect(root: Path, file: Path, old: str | None, new: str) -> None:
    """The same rules as in the skill, but checked: the agent must not make its own exam easier."""
    path = file.relative_to(root.resolve()).as_posix()
    if path.startswith(OWNED):
        raise UserError(f"“{path}” do UI Match quản lý, trợ lý không được sửa.")
    if not (TEST_CODE.search(path) or SETTINGS.search(path) or path.startswith(OURS)):
        raise UserError(f"“{path}” là mã của ứng dụng. Trợ lý chỉ viết kiểm thử; phần giao diện thì gọi hand_over để người dùng đưa cho trợ lý lập trình.")
    if (root / "ui-match" / "screens.yaml").is_file():
        config = load_config(root)
        if file in codegen.generate(config, config.read_lock()):
            raise UserError(f"“{path}” là tệp được sinh, trợ lý không được sửa.")
    if TESTS.search(f"/{path}"):
        def count(text, word):
            return len(re.findall(rf"@(?:[\w.]+\.)?{word}\b", text or ""))
        if count(new, "Test") < count(old, "Test") or any(count(new, w) > count(old, w) for w in ("Ignore", "Disabled")):
            raise UserError("Trợ lý không được xóa hay tắt kiểm thử có sẵn.")


def write(root: Path, path: str, text: str) -> dict:
    file = place(root, path)
    old = file.read_text(encoding="utf-8") if file.is_file() else None
    protect(root, file, old, text)
    keep = "\r\n" if old is not None and b"\r\n" in file.read_bytes() else "\n"  # a Windows checkout stays as it is
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8", newline=keep)
    lines = list(difflib.unified_diff((old or "").splitlines(), text.splitlines(), lineterm="", n=2))[2:]
    return {"path": file.relative_to(root.resolve()).as_posix(), "new": old is None, "added": sum(x.startswith("+") for x in lines),
            "removed": sum(x.startswith("-") for x in lines), "diff": "\n".join(lines[:400])}


def edit(root: Path, path: str, old: str, new: str) -> dict:
    file = place(root, path)
    if not file.is_file():
        raise UserError(f"Không có tệp “{path}”.")
    text, times = file.read_text(encoding="utf-8"), 0
    if not old or (times := text.count(old)) != 1:
        raise UserError(f"Đoạn cần thay phải có đúng một lần trong “{path}”, hiện có {times} lần. Đọc lại tệp rồi thử lại.")
    return write(root, path, text.replace(old, new))
