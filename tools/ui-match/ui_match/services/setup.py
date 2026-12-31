"""What a new machine needs: the checks of `ui-match doctor`, and copying the skill into a repository."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from ..store import Store, UserError
from . import device, token
from .repo import find_repo, load_config

SKILLS = Path(__file__).resolve().parent.parent / "skills"
NAME = "figma-to-compose"  # the whole flow; the others are single steps of it
SKILL = SKILLS / NAME
OLD_NAME = "ui-match"  # until 0.5.2
OURS = "# UI Match"  # the title of the skill in every version
# Where each agent looks for skills in a repository. `agents` is the folder that several of them share.
AGENTS = {"agents": ".agents/skills", "claude": ".claude/skills", "codex": ".agents/skills", "copilot": ".github/skills",
          "cursor": ".cursor/skills", "gemini": ".gemini/skills"}
MARK = "<!-- ui-match skill -->"


def doctor(start: Path, serials, store: Store | None) -> list[dict]:
    rows = []

    def add(name: str, ok: bool, text: str) -> None:
        rows.append({"check": name, "ok": ok, "detail": text})

    try:
        found = serials()
        add("device", bool(found), ", ".join(found) or "Chưa có thiết bị. Chỉ cần khi muốn chạy trên thiết bị: cắm cáp hoặc mở máy ảo, rồi kiểm tra bằng adb devices.")
    except device.DeviceError as e:
        add("device", False, str(e))
    add("figma_token", bool(value := token.get(store)), token.where() if value else "Chưa có token. Chạy ui-match token.")
    java = bool(os.environ.get("JAVA_HOME") or shutil.which("java"))
    add("java", java, "Có Java để biên dịch." if java else "Không thấy Java. Cài JDK, hoặc đặt JAVA_HOME.")
    root = find_repo(start)
    if not root:
        add("repo", False, "Không thấy ui-match/screens.yaml. Chạy trong kho mã của ứng dụng, hoặc thêm --project.")
        return rows
    try:
        config = load_config(root)
    except UserError as e:
        add("repo", False, str(e))
        return rows
    wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
    if not (root / wrapper).is_file():
        add("repo", False, f"Không thấy {wrapper} ở gốc kho mã.")
    elif not config.module_dir.is_dir():
        add("repo", False, f"Không thấy thư mục của mô-đun {config.module}.")
    else:
        add("repo", True, str(root))
    return rows


def agents_in(root: Path) -> list[str]:
    """GitHub Copilot always, and the other agents that this repository is already set up for."""
    signs = {"agents": (".agents",), "claude": (".claude", "CLAUDE.md"),
             "cursor": (".cursor", ".cursorrules"), "gemini": (".gemini", "GEMINI.md")}
    return ["copilot", *(agent for agent, names in signs.items() if any((root / n).exists() for n in names))]


def is_ours(skill: Path) -> bool:
    file = skill / "SKILL.md"
    return file.is_file() and any(line.startswith(OURS) for line in file.read_text(encoding="utf-8", errors="replace").splitlines())


def remove_old(folder: Path) -> None:
    """The skill under its old name, or the agent would see it twice. Files that UI Match did not write stay."""
    old = folder / OLD_NAME
    if not is_ours(old):
        return
    for source in SKILL.rglob("*.md"):
        (old / source.relative_to(SKILL)).unlink(missing_ok=True)
    for empty in (old / "references", old):
        if empty.is_dir() and not any(empty.iterdir()):
            empty.rmdir()


def install_skill(root: Path, agents: list[str], folders: list[Path], agents_md: bool, say=lambda text: None) -> list[str]:
    """Copies the skill. Run it again after an update: it replaces the files it wrote."""
    targets = dict.fromkeys([*(root / AGENTS[a] for a in agents), *(root / f for f in folders)] or [root / AGENTS["copilot"]])
    written = []
    for folder in list(targets):
        for skill in sorted(p for p in SKILLS.iterdir() if (p / "SKILL.md").is_file()):
            if (folder / skill.name / "SKILL.md").exists() and not is_ours(folder / skill.name):
                say(f"Giữ nguyên kỹ năng {skill.name} có sẵn trong {folder}, vì UI Match không tạo ra nó.")
                if skill.name == NAME:
                    del targets[folder]
                continue
            if skill.name == NAME:
                remove_old(folder)
            for source in sorted(p for p in skill.rglob("*") if p.is_file()):
                path = folder / skill.name / source.relative_to(skill)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
                written.append(str(path))
    if agents_md and targets:
        # For an agent that has no skills, but reads the instructions file of the repository.
        path = root / "AGENTS.md"
        old = path.read_text(encoding="utf-8") if path.is_file() else ""
        skill = Path(os.path.relpath(next(iter(targets)) / NAME / "SKILL.md", root)).as_posix()
        if MARK in old:
            path.write_text(old.replace(skill.replace(f"/{NAME}/", f"/{OLD_NAME}/"), skill), encoding="utf-8", newline="\n")
        else:
            text = (f"{MARK}\n## Figma screens\n\nWhen the user gives a Figma link, or wants a screen built, tested or checked "
                    f"against Figma, read `{skill}` first and follow it.\n")
            path.write_text(f"{old.rstrip()}\n\n{text}" if old.strip() else text, encoding="utf-8", newline="\n")
            written.append(str(path))
    return written
