"""Builds ui-match-kit.zip: one folder `ui-match` that goes into the root of an app's repository.

    python kit/make_kit.py [output folder] [--offline]

--offline also packs every library, for PCs that cannot reach PyPI. They then need the same operating system
and the same Python version as the PC that runs this."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent
PARTS = ("setup.bat", "setup.sh", "ui-match.bat", "ui-match.sh", "README.md", "README.vi.md")


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--offline"]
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
        with zipfile.ZipFile(out / "ui-match-kit.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for name in PARTS:
                text = (HERE / name).read_bytes().replace(b"\r\n", b"\n")
                z.writestr(f"ui-match/{name}", text.replace(b"\n", b"\r\n") if name.endswith(".bat") else text)
            z.write(wheel, f"ui-match/{wheel.name}")
            for path in sorted(libraries.glob("*.whl")):
                if path.name != wheel.name:
                    z.write(path, f"ui-match/wheels/{path.name}")
    print(out / "ui-match-kit.zip")


if __name__ == "__main__":
    main()
