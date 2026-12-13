#!/usr/bin/env python3
"""Pull the screenshots the Compose tests saved on the device (evidence/, screens/, screenshots/).

  python .github/skills/figma-compose-tdd/scripts/pull-evidence.py --app-id com.acme.app --out shots/
  python .github/skills/figma-compose-tdd/scripts/pull-evidence.py --app-id com.acme.app --out shots/ --rename NavigationTest_home_opened=01-home

Tests save them with `-e evidenceScreenshots true` (passing tests) and always on failure, under
/sdcard/Android/data/<app-id>/files/test-screenshots/. They are drawn by Compose (captureToImage),
so they also work on a headless emulator where `adb screencap` is black. --rename copies a shot to
the Figma frame's file name so ui-diff.py can pair them (repeatable, OLD=NEW without .png).
"""
import argparse, os, pathlib, shutil, subprocess, sys, tempfile


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app-id", required=True)
    ap.add_argument("--out", default="shots", type=pathlib.Path)
    ap.add_argument("--serial", default=os.environ.get("ANDROID_SERIAL"))
    ap.add_argument("--rename", action="append", default=[], metavar="OLD=NEW")
    args = ap.parse_args()

    adb = ["adb"] + (["-s", args.serial] if args.serial else [])
    remote = f"/sdcard/Android/data/{args.app_id}/files/test-screenshots"
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(adb + ["pull", remote, tmp], capture_output=True, text=True)
        if result.returncode != 0:
            sys.exit(f"adb pull failed: {result.stderr.strip() or result.stdout.strip()}")
        count = 0
        for png in pathlib.Path(tmp).rglob("*.png"):
            shutil.copy2(png, args.out / png.name)
            count += 1
    print(f"Pulled {count} screenshots to {args.out}")
    for pair in args.rename:
        old, _, new = pair.partition("=")
        src = args.out / f"{old}.png"
        if not src.exists():
            sys.exit(f"--rename: {src} not found")
        shutil.copy2(src, args.out / f"{new}.png")
        print(f"copied   {src.name} -> {new}.png")


if __name__ == "__main__":
    main()
