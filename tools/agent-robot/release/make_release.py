"""Makes a release of agent-robot that a team can install without this repository.

    python tools/agent-robot/release/make_release.py
    python tools/agent-robot/release/make_release.py --offline --platform win_amd64 --python 3.13

1. Runs the tests.
2. Builds the package from a clean copy.
3. Installs it with the setup of the release into an empty environment and tries it there.
4. Writes the folder release/agent-robot (commit it) and release-zip/agent-robot-<version>.zip.

--offline packs every library into the zip, for PCs that cannot reach PyPI.
Nothing is uploaded and nothing is committed.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import venv
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent
REPO = TOOL.parent.parent
KIT = "agent-robot"
SETUP = ("setup.bat", "setup.sh", "install.py")
DOCS = ("README.md", "README.vi.md", "CHANGELOG.md", "docs/CUSTOM_LLM.md")


class ReleaseError(Exception):
    pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", type=Path, default=REPO / "release", help="where the folder agent-robot is written")
    parser.add_argument("--zip-folder", type=Path, default=REPO / "release-zip", help="where the zip is written")
    parser.add_argument("--offline", action="store_true", help="pack all libraries into the zip")
    parser.add_argument("--platform", default="", help="for --offline: platform of the PCs, such as win_amd64")
    parser.add_argument("--python", default="", help="for --offline: Python version of the PCs, such as 3.13")
    parser.add_argument("--skip-tests", action="store_true")
    args = parser.parse_args(argv)
    if (args.platform or args.python) and not args.offline:
        parser.error("--platform and --python only work with --offline")
    if bool(args.platform) != bool(args.python):
        parser.error("give both --platform and --python, or none")
    try:
        make(args)
    except ReleaseError as e:
        print(f"\nNo release was made: {e}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as e:
        print(f"\nNo release was made, this failed: {' '.join(map(str, e.cmd))}", file=sys.stderr)
        return 1
    return 0


def make(args) -> None:
    version = read_version()
    print(f"agent-robot {version}")
    if not re.search(rf"^## {re.escape(version)}\s*$", (TOOL / "CHANGELOG.md").read_text(encoding="utf-8"), re.M):
        raise ReleaseError(f"CHANGELOG.md has no part '## {version}'")
    if not args.skip_tests:
        step("Tests")
        run(sys.executable, "-m", "pytest", "-q", cwd=TOOL)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        temp = Path(folder)
        step("Package")
        wheel = build_wheel(temp)
        old = args.folder / KIT / wheel.name
        if old.is_file() and content(old) != content(wheel):
            raise ReleaseError(f"{version} is already released with other code. Raise __version__ in "
                               "AgentRobot/__init__.py and describe the changes in CHANGELOG.md.")
        kit = temp / "kit" / KIT
        fill_kit(kit, wheel)
        step("Try the setup in an empty environment")
        try_kit(kit, temp / "try", version)

        target = args.folder / KIT
        shutil.rmtree(target, ignore_errors=True)  # so that no package of an older version stays
        shutil.copytree(kit, target)

        name = f"{KIT}-{version}"
        if args.offline:
            step("Libraries")
            download(wheel, kit / "wheels", args)
            name += f"-offline-{args.platform or sys.platform}-py{args.python or '%d.%d' % sys.version_info[:2]}"
            if not args.platform:
                step("Try the offline setup")
                try_kit(kit, temp / "try-offline", version)
        file = write_zip(kit, args.zip_folder / f"{name}.zip")
    print(f"\nFolder  {target}\nZip     {file} ({file.stat().st_size / 1e6:.1f} MB)")
    if args.platform:
        print(f"The offline part is for {args.platform} and Python {args.python}. It was not tried here, only downloaded.")


def step(text: str) -> None:
    print(f"\n== {text}", flush=True)


def run(*command, **options) -> None:
    subprocess.run([str(c) for c in command], check=True, **options)


def read_version() -> str:
    match = re.search(r'^__version__ = "(\d+\.\d+\.\d+)"$', (TOOL / "AgentRobot" / "__init__.py").read_text(encoding="utf-8"), re.M)
    if not match:
        raise ReleaseError('AgentRobot/__init__.py must have a line like __version__ = "1.2.3"')
    return match[1]


def build_wheel(temp: Path) -> Path:
    # A copy, because a build folder that is left in the source puts old files into the next package.
    source = temp / "source"
    shutil.copytree(TOOL / "AgentRobot", source / "AgentRobot", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(TOOL / "pyproject.toml", source)
    run(sys.executable, "-m", "pip", "wheel", "--quiet", "--disable-pip-version-check", "--no-deps",
        "--wheel-dir", temp / "wheel", source)
    return next((temp / "wheel").glob("*.whl"))


def content(wheel: Path) -> dict:
    """File names and checksums. The zip file itself also holds times, so it differs with every build."""
    with zipfile.ZipFile(wheel) as z:
        # RECORD lists the others, and WHEEL names the version of the build tool.
        return {i.filename: i.CRC for i in z.infolist() if not i.filename.endswith(("/RECORD", "/WHEEL"))}


def fill_kit(kit: Path, wheel: Path) -> None:
    (kit / "docs").mkdir(parents=True)
    shutil.copy(wheel, kit)
    for source, names in ((HERE, SETUP), (TOOL, DOCS)):
        for name in names:
            text = (source / name).read_bytes().replace(b"\r\n", b"\n")
            # cmd.exe can misread a .bat with Unix line ends, and sh a script with Windows line ends.
            (kit / name).write_bytes(text.replace(b"\n", b"\r\n") if name.endswith(".bat") else text)


def try_kit(kit: Path, folder: Path, version: str) -> None:
    venv.create(folder / "env", with_pip=True)
    windows = sys.platform == "win32"
    python = folder / "env" / ("Scripts/python.exe" if windows else "bin/python")
    run(*(("cmd", "/c", kit / "setup.bat") if windows else ("sh", kit / "setup.sh")), python)
    tests = folder / "tests"
    tests.mkdir()
    # In another folder, so that the installed package is used and not the source.
    run(python, "-c", f"import AgentRobot; assert AgentRobot.__version__ == '{version}', AgentRobot.__version__", cwd=tests)
    run(python, "-m", "AgentRobot", "init", cwd=tests, stdout=subprocess.DEVNULL)
    run(python, "-m", "robot", "--dryrun", "--output", "NONE", "--log", "NONE", "--report", "NONE", "climate.robot", cwd=tests)


def download(wheel: Path, folder: Path, args) -> None:
    command = [sys.executable, "-m", "pip", "download", "--quiet", "--disable-pip-version-check",
               "--only-binary", ":all:", "--dest", folder]
    if args.platform:
        command += ["--platform", args.platform, "--python-version", args.python, "--implementation", "cp"]
    run(*command, wheel)
    (folder / wheel.name).unlink(missing_ok=True)  # it is already next to the setup


def write_zip(kit: Path, file: Path) -> Path:
    file.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(kit.rglob("*")):
            if path.is_file():
                z.write(path, f"{KIT}/{path.relative_to(kit).as_posix()}")
    return file


if __name__ == "__main__":
    sys.exit(main())
