"""The folder `release/` is what a team copies into its app: it must hold the code of this folder, not of an older day."""
import re
import zipfile
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parent.parent
RELEASE = TOOL.parent.parent / "release"
pytestmark = pytest.mark.skipif(not RELEASE.is_dir(), reason="Not in the repository")


def same(a: bytes, b: bytes) -> bool:
    return a.replace(b"\r\n", b"\n") == b.replace(b"\r\n", b"\n")  # Git may change them on Windows


def test_the_wheel_is_the_code_of_this_folder():
    version = re.search(r'^version = "(.+)"', (TOOL / "pyproject.toml").read_text(encoding="utf-8"), re.M)[1]
    assert [w.name for w in (RELEASE / "ui-match").glob("*.whl")] == [f"ui_match-{version}-py3-none-any.whl"]
    files = {p.relative_to(TOOL).as_posix(): p.read_bytes() for p in (TOOL / "ui_match").rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    with zipfile.ZipFile(next((RELEASE / "ui-match").glob("*.whl"))) as z:
        packed = {n: z.read(n) for n in z.namelist() if n.startswith("ui_match/")}
    assert set(packed) == set(files)
    assert [n for n in files if not same(files[n], packed[n])] == [], "run python kit/make_kit.py ../../release --folder"


def test_the_skill_next_to_it():
    source, copy = TOOL / "ui_match/skill", RELEASE / "skills/figma-to-compose"
    names = {p.relative_to(source) for p in source.rglob("*") if p.is_file()}
    assert names == {p.relative_to(copy) for p in copy.rglob("*") if p.is_file()}
    assert all(same((source / n).read_bytes(), (copy / n).read_bytes()) for n in names)
