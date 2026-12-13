#!/usr/bin/env python3
"""Lock the reviewed Compose tests so the implementation phase cannot change them.

  python .github/skills/figma-compose-tdd/scripts/test-lock.py lock  --module app --approved-by "<reviewer>"   # after the human review
  python .github/skills/figma-compose-tdd/scripts/test-lock.py check --module app                              # before every green run / in CI
  python .github/skills/figma-compose-tdd/scripts/test-lock.py diff  --module app                              # list what changed

Run it from the project root (or pass --root). The lock covers <module>/src/androidTest/** and the
test-tag contract (<module>/src/main/**/TestTags.kt), plus any --extra glob. It is written to
<module>/tests.lock.json and committed with the tests. `check` exits 1 when any locked file was
changed, added or removed: only a human may re-lock after a reviewed test change.
"""
import argparse, datetime, hashlib, json, pathlib, subprocess, sys


def project_root(given):
    if given:
        return pathlib.Path(given).resolve()
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True)
        return pathlib.Path(out.stdout.strip()).resolve()
    except (OSError, subprocess.CalledProcessError):
        return pathlib.Path.cwd().resolve()


def locked_files(module: pathlib.Path, extra):
    files = sorted(p for p in (module / "src" / "androidTest").rglob("*") if p.is_file())
    files += sorted(module.glob("src/main/**/TestTags.kt"))
    for pattern in extra:
        files += sorted(p for p in module.glob(pattern) if p.is_file())
    return sorted(set(files))


def digest(path: pathlib.Path) -> str:
    # Normalise line endings so Windows checkouts give the same hash.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def snapshot(root, module, extra):
    return {p.relative_to(root).as_posix(): digest(p) for p in locked_files(module, extra)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["lock", "check", "diff"])
    ap.add_argument("--module", default="app", help="Gradle module folder, relative to the root (default: app)")
    ap.add_argument("--root", help="project root (default: git top level, else the current folder)")
    ap.add_argument("--approved-by", help="who reviewed the tests (required for lock)")
    ap.add_argument("--extra", action="append", default=[], help="extra glob inside the module to lock (repeatable)")
    args = ap.parse_args()
    root = project_root(args.root)
    module = (root / args.module).resolve()
    if not module.is_dir():
        sys.exit(f"Module folder not found: {module}")
    lock_file = module / "tests.lock.json"

    if args.command == "lock":
        if not args.approved_by:
            sys.exit("lock needs --approved-by: only a human reviewer locks tests.")
        files = snapshot(root, module, args.extra)
        if not files:
            sys.exit(f"Nothing to lock under {module}/src/androidTest.")
        data = {"approvedBy": args.approved_by,
                "lockedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                "extra": args.extra,
                "files": files}
        lock_file.write_text(json.dumps(data, indent=2) + "\n")
        print(f"Locked {len(files)} files for {args.module} (approved by {args.approved_by}).")
        return

    if not lock_file.exists():
        sys.exit(f"No lock at {lock_file}. Tests are not reviewed yet.")
    data = json.loads(lock_file.read_text())
    locked = data["files"]
    now = snapshot(root, module, data.get("extra", []) + args.extra)
    changed = [f for f in locked if f in now and now[f] != locked[f]]
    removed = [f for f in locked if f not in now]
    added = [f for f in now if f not in locked]
    for label, items in (("changed", changed), ("removed", removed), ("added", added)):
        for f in items:
            print(f"{label:8} {f}")
    if changed or removed or added:
        print(f"FAIL: locked tests were modified ({len(changed)} changed, {len(removed)} removed, {len(added)} added).")
        sys.exit(1)
    print(f"OK: {len(locked)} locked files unchanged (approved by {data.get('approvedBy', '?')}).")


if __name__ == "__main__":
    main()
