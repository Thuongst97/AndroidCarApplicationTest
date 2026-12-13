#!/usr/bin/env python3
"""Check that this machine can run the workflow: Python packages, adb, a device, Gradle wrapper.

  python .github/skills/figma-compose-tdd/scripts/doctor.py

Prints one line per check and exits 1 if a required one fails. Fix hints are printed inline.
"""
import importlib.util, pathlib, shutil, subprocess, sys

SKILL = pathlib.Path(__file__).resolve().parent.parent
failed = False


def check(name, ok, hint="", required=True):
    global failed
    mark = "ok  " if ok else ("FAIL" if required else "warn")
    print(f"[{mark}] {name}" + ("" if ok else f"  -> {hint}"))
    if not ok and required:
        failed = True


check("Python >= 3.9", sys.version_info >= (3, 9), "install Python 3.9+")
for module, pip in (("robot", "robotframework"), ("yaml", "PyYAML"), ("PIL", "Pillow")):
    check(f"python package {pip}", importlib.util.find_spec(module) is not None,
          f"pip install -r {SKILL / 'engine' / 'requirements.txt'} Pillow")

adb = shutil.which("adb")
check("adb on PATH", adb is not None, "add <ANDROID_HOME>/platform-tools to PATH")
if adb:
    out = subprocess.run([adb, "devices"], capture_output=True, text=True).stdout
    devices = [l.split()[0] for l in out.splitlines()[1:] if l.strip().endswith("device")]
    check("a device/emulator is connected", bool(devices), "start an emulator or connect the device (adb devices)")
    if devices:
        print(f"       devices: {', '.join(devices)} (pick one with ANDROID_SERIAL)")
check("Gradle wrapper in the current folder", pathlib.Path("gradlew").exists(), "run from the Android project root", required=False)
check("scrcpy (better test videos)", shutil.which("scrcpy") is not None, "optional; falls back to adb screenrecord", required=False)
sys.exit(1 if failed else 0)
