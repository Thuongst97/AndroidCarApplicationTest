"""What a new machine needs: the checks of `ui-match doctor`, and copying the skill into a repository."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from ..store import Store, UserError
from . import device, token
from .repo import find_repo, load_config

SKILL = Path(__file__).resolve().parent.parent / "skill"
NAME = "ui-match"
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
        add("device", bool(found), ", ".join(found) or "Chưa có device. Cắm cáp hoặc mở emulator, rồi kiểm tra bằng adb devices.")
    except device.DeviceError as e:
        add("device", False, str(e))
    add("figma_token", bool(value := token.get(store)), token.where() if value else "Chưa có token. Chạy ui-match token.")
    java = bool(os.environ.get("JAVA_HOME") or shutil.which("java"))
    add("java", java, "Có Java để build." if java else "Không thấy Java. Cài JDK, hoặc đặt JAVA_HOME.")
    root = find_repo(start)
    if not root:
        add("repo", False, "Không thấy ui-match/screens.yaml. Chạy trong repo của app, hoặc thêm --project.")
        return rows
    try:
        config = load_config(root)
    except UserError as e:
        add("repo", False, str(e))
        return rows
    wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
    if not (root / wrapper).is_file():
        add("repo", False, f"Không thấy {wrapper} ở gốc repo.")
    elif not config.module_dir.is_dir():
        add("repo", False, f"Không thấy thư mục của module {config.module}.")
    else:
        add("repo", True, str(root))
    return rows


def agents_in(root: Path) -> list[str]:
    """The agents that this repository is already set up for. `.agents/skills` is there for all the others."""
    signs = {"claude": (".claude", "CLAUDE.md"), "copilot": (".github/copilot-instructions.md", ".github/instructions", ".github/skills"),
             "cursor": (".cursor", ".cursorrules"), "gemini": (".gemini", "GEMINI.md")}
    return ["agents", *(agent for agent, names in signs.items() if any((root / n).exists() for n in names))]


def install_skill(root: Path, agents: list[str], folders: list[Path], agents_md: bool) -> list[str]:
    """Copies the skill. Run it again after an update: it replaces the files it wrote."""
    targets = dict.fromkeys([*(root / AGENTS[a] for a in agents), *(root / f for f in folders)] or [root / AGENTS["agents"]])
    written = []
    for folder in targets:
        for source in sorted(p for p in SKILL.rglob("*") if p.is_file()):
            path = folder / NAME / source.relative_to(SKILL)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
            written.append(str(path))
    if agents_md:
        # For an agent that has no skills, but reads the instructions file of the repository.
        path = root / "AGENTS.md"
        old = path.read_text(encoding="utf-8") if path.is_file() else ""
        if MARK not in old:
            skill = Path(os.path.relpath(next(iter(targets)) / NAME / "SKILL.md", root)).as_posix()
            text = (f"{MARK}\n## Figma screens\n\nWhen the user gives a Figma link, or wants a screen built, tested or checked "
                    f"against Figma, read `{skill}` first and follow it.\n")
            path.write_text(f"{old.rstrip()}\n\n{text}" if old.strip() else text, encoding="utf-8", newline="\n")
            written.append(str(path))
    return written
