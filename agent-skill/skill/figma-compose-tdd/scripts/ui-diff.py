#!/usr/bin/env python3
"""Compare app screenshots with the Figma reference frames.

  python .github/skills/figma-compose-tdd/scripts/ui-diff.py --actual shots/ --reference doc/<feature>/figma/ --out ui-diff/ [--threshold 8]

Images are paired by file name (e.g. 01-home.png in both folders). Each pair is scaled to the
reference size and compared per pixel; a pixel "differs" when any channel differs by more than
--tolerance (default 24/255, absorbs anti-aliasing and font rendering). The score is the
percentage of differing pixels. Writes <out>/<name>-diff.png (differences in red over a dimmed
reference) and <out>/report.md, and exits 1 when any pair is above --threshold percent.
"""
import argparse, pathlib, sys
from PIL import Image, ImageChops


def compare(actual: Image.Image, reference: Image.Image, tolerance: int):
    actual = actual.convert("RGB").resize(reference.size, Image.LANCZOS)
    reference = reference.convert("RGB")
    diff = ImageChops.difference(actual, reference)
    mask = Image.eval(diff, lambda v: 255 if v > tolerance else 0)
    r, g, b = mask.split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b)
    differing = mask.histogram()[255]
    score = 100.0 * differing / (reference.width * reference.height)
    overlay = Image.blend(reference, Image.new("RGB", reference.size, (0, 0, 0)), 0.6)
    overlay.paste((255, 40, 40), mask=mask)
    return score, overlay


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--actual", required=True, type=pathlib.Path)
    ap.add_argument("--reference", required=True, type=pathlib.Path)
    ap.add_argument("--out", default=pathlib.Path("ui-diff"), type=pathlib.Path)
    ap.add_argument("--threshold", type=float, default=8.0, help="max %% of differing pixels per screen")
    ap.add_argument("--tolerance", type=int, default=24, help="per-channel difference treated as equal")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    rows, failed = [], 0
    for ref in sorted(args.reference.glob("*.png")):
        act = args.actual / ref.name
        if not act.exists():
            rows.append((ref.name, None, "MISSING")); failed += 1; continue
        score, overlay = compare(Image.open(act), Image.open(ref), args.tolerance)
        overlay.save(args.out / f"{ref.stem}-diff.png")
        ok = score <= args.threshold
        failed += not ok
        rows.append((ref.name, score, "PASS" if ok else "FAIL"))

    lines = [f"# UI diff vs Figma (threshold {args.threshold}%)", "", "| Screen | Differing pixels | Result |", "|---|---|---|"]
    lines += [f"| {n} | {'-' if s is None else f'{s:.2f}%'} | {r} |" for n, s, r in rows]
    (args.out / "report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    sys.exit(1 if failed or not rows else 0)


if __name__ == "__main__":
    main()
