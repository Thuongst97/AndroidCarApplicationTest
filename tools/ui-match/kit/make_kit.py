"""Builds ui-match-kit.zip: one folder `ui-match` that goes into the root of an app's repository.

    python kit/make_kit.py [output folder] [--offline]
    python kit/make_kit.py ../../release --folder

--folder writes the release folder instead of the zip: the folder `ui-match`, and the skill next to it for reading.

--offline also packs every library, for PCs that cannot reach PyPI. They then need the same operating system
and the same Python version as the PC that runs this."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent
PARTS = ("setup.bat", "setup.sh", "ui-match.bat", "ui-match.sh", "README.md", "README.vi.md", "internal_llm.py")


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = Path(args[0]) if args else Path.cwd()
    pip = [sys.executable, "-m", "pip", "--disable-pip-version-check"]
    with tempfile.TemporaryDirectory() as folder:
        # A copy, because a build folder that is left in the source puts old files into the next wheel.
        source = Path(folder) / "source"
        for path in [TOOL / "pyproject.toml", *(TOOL / "ui_match").rglob("*")]:
            if path.is_file() and "__pycache__" not in path.parts:
                target = source / path.relative_to(TOOL)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(path.read_bytes())
        subprocess.run([*pip, "wheel", "--quiet", "--no-deps", "--wheel-dir", folder, str(source)], check=True)
        wheel = next(Path(folder).glob("*.whl"))
        libraries = Path(folder) / "wheels"
        if "--offline" in sys.argv:
            subprocess.run([*pip, "download", "--quiet", "--only-binary", ":all:", "--dest", str(libraries), str(wheel)], check=True)
        out.mkdir(parents=True, exist_ok=True)
        kit = Path(folder) / "ui-match-kit.zip" if "--folder" in sys.argv else out / "ui-match-kit.zip"
        with zipfile.ZipFile(kit, "w", zipfile.ZIP_DEFLATED) as z:
            for name in PARTS:
                text = (HERE / name).read_bytes().replace(b"\r\n", b"\n")
                z.writestr(f"ui-match/{name}", text.replace(b"\n", b"\r\n") if name.endswith(".bat") else text)
            z.write(TOOL / "docs" / "CUSTOM_LLM.md", "ui-match/CUSTOM_LLM.md")
            z.write(wheel, f"ui-match/{wheel.name}")
            for path in sorted(libraries.glob("*.whl")):
                if path.name != wheel.name:
                    z.write(path, f"ui-match/wheels/{path.name}")
        if "--folder" in sys.argv:
            for part in ("ui-match", "skills"):  # so that no wheel of an older version stays
                shutil.rmtree(out / part, ignore_errors=True)
            with zipfile.ZipFile(kit) as z:
                z.extractall(out)
            shutil.copytree(TOOL / "ui_match" / "skills", out / "skills")
    print(out if "--folder" in sys.argv else kit)


if __name__ == "__main__":
    main()
