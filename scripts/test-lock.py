#!/usr/bin/env python3
"""Lock the reviewed Compose tests so the implementation phase cannot change them.

  python scripts/test-lock.py lock  --module manual --approved-by "<name>"   # after the human review
  python scripts/test-lock.py check --module manual                          # before every green run / in CI
  python scripts/test-lock.py diff  --module manual                          # list what changed

The lock covers <module>/src/androidTest/** and the test-tag contract (<module>/**/ui/TestTags.kt).
It is written to <module>/tests.lock.json and committed with the tests. `check` exits 1 when any
locked file was changed, added or removed: only a human may re-lock after a reviewed test change.
"""
import argparse, datetime, hashlib, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def locked_files(module: pathlib.Path):
    files = sorted(p for p in (module / "src" / "androidTest").rglob("*") if p.is_file())
    files += sorted(module.glob("src/main/**/ui/TestTags.kt"))
    return files


def digest(path: pathlib.Path) -> str:
    # Normalise line endings so Windows checkouts give the same hash.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def snapshot(module: pathlib.Path):
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in locked_files(module)}


def compare(module: pathlib.Path):
    lock_file = module / "tests.lock.json"
    if not lock_file.exists():
        sys.exit(f"No lock at {lock_file.relative_to(ROOT)}. Tests are not reviewed yet.")
    locked = json.loads(lock_file.read_text())["files"]
    now = snapshot(module)
    changed = [f for f in locked if f in now and now[f] != locked[f]]
    removed = [f for f in locked if f not in now]
    added = [f for f in now if f not in locked]
    return locked, changed, removed, added


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["lock", "check", "diff"])
    ap.add_argument("--module", default="manual")
    ap.add_argument("--approved-by", help="who reviewed the tests (required for lock)")
    args = ap.parse_args()
    module = ROOT / args.module

    if args.command == "lock":
        if not args.approved_by:
            sys.exit("lock needs --approved-by: only a human reviewer locks tests.")
        files = snapshot(module)
        data = {"approvedBy": args.approved_by,
                "lockedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                "files": files}
        (module / "tests.lock.json").write_text(json.dumps(data, indent=2) + "\n")
        print(f"Locked {len(files)} files for {args.module} (approved by {args.approved_by}).")
        return

    locked, changed, removed, added = compare(module)
    for label, items in (("changed", changed), ("removed", removed), ("added", added)):
        for f in items:
            print(f"{label:8} {f}")
    if changed or removed or added:
        print(f"FAIL: locked tests were modified ({len(changed)} changed, {len(removed)} removed, {len(added)} added).")
        sys.exit(1)
    print(f"OK: {len(locked)} locked files unchanged.")


if __name__ == "__main__":
    main()
