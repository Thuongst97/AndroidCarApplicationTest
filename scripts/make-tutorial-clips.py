#!/usr/bin/env python3
"""Build the silent, captioned tutorial clips (doc/tutorials/video/clips) from test evidence.

  python scripts/make-tutorial-clips.py --evidence <dir with evidence/*.png> --out <dir> \
      [--home-diff-before before.png] [--home-diff-after after.png]

Uses the screenshots the Manual tests save themselves (`-e evidenceScreenshots true`), so it works
where screen recording does not (e.g. a headless cloud emulator). Needs Pillow and ffmpeg.
"""
import argparse, pathlib, shutil, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
BG, FG, MUTED, ACCENT, GREEN, RED = (14, 15, 18), (242, 239, 234), (164, 166, 173), (201, 139, 90), (111, 191, 142), (220, 80, 70)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def font(size, path=FONT):
    return ImageFont.truetype(path, size)


def canvas():
    im = Image.new("RGB", (W, H), BG)
    return im, ImageDraw.Draw(im)


def title_slide(title, subtitle=""):
    im, d = canvas()
    d.text((80, 270), title, font=font(52, BOLD), fill=FG)
    if subtitle:
        d.text((80, 350), subtitle, font=font(28), fill=MUTED)
    d.rectangle((80, 250, 200, 256), fill=ACCENT)
    return im


def text_slide(title, lines, mono=False):
    im, d = canvas()
    d.text((80, 60), title, font=font(42, BOLD), fill=ACCENT)
    y = 150
    for line in lines:
        color = FG
        if line.startswith("!"):
            color, line = GREEN, line[1:]
        elif line.startswith("?"):
            color, line = RED, line[1:]
        d.text((100, y), line, font=font(26, MONO if mono else FONT), fill=color)
        y += 46
    return im


def image_slide(img, caption, sub=""):
    im, d = canvas()
    shot = Image.open(img).convert("RGB")
    shot.thumbnail((W - 160, H - 190))
    x = (W - shot.width) // 2
    im.paste(shot, (x, 40))
    d.rectangle((x - 2, 38, x + shot.width + 1, 40 + shot.height + 1), outline=(51, 54, 62))
    d.text((80, H - 130), caption, font=font(30, BOLD), fill=FG)
    if sub:
        d.text((80, H - 80), sub, font=font(22, MONO), fill=MUTED)
    return im


def flow_slide():
    im, d = canvas()
    d.text((80, 60), "How the agent works", font=font(42, BOLD), fill=ACCENT)
    steps = [("Figma", MUTED), ("1 Plan\nUX spec", FG), ("2 Contract\n& stubs", FG), ("3 Tests\nfirst: RED", RED),
             ("GATE\nreview + lock", ACCENT), ("4 Implement\nuntil GREEN", GREEN), ("5 Verify\nRobot + diff", FG), ("GATE\nfinal review", ACCENT)]
    bw, gap, y = 132, 18, 300
    for i, (label, color) in enumerate(steps):
        x = 40 + i * (bw + gap)
        d.rounded_rectangle((x, y, x + bw, y + 110), 16, outline=color, width=3)
        for j, part in enumerate(label.split("\n")):
            d.text((x + 10, y + 24 + j * 34), part, font=font(16, BOLD if j == 0 else FONT), fill=color)
        if i < len(steps) - 1:
            d.line((x + bw + 2, y + 55, x + bw + gap - 2, y + 55), fill=MUTED, width=3)
    d.text((80, 500), "Done = all locked tests pass + UI diff under the limit + owner approves", font=font(26), fill=FG)
    return im


def render(slides, out: pathlib.Path):
    tmp = pathlib.Path(tempfile.mkdtemp())
    lst = []
    for i, (im, seconds) in enumerate(slides):
        p = tmp / f"s{i:03d}.png"
        im.save(p)
        lst += [f"file '{p}'", f"duration {seconds}"]
    lst.append(f"file '{tmp / f's{len(slides) - 1:03d}.png'}'")
    (tmp / "list.txt").write_text("\n".join(lst) + "\n")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"),
                    "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "23", str(out)], check=True)
    shutil.rmtree(tmp)
    print("wrote", out)


TOUR = [
    ("NavigationTest_app_launched_startsOnHomeWithHomeRailSelected", "Home: the app starts here", "NavigationTest.app_launched_startsOnHomeWithHomeRailSelected"),
    ("HomeTest_featuredPager_swipedLeft_movesActiveDotToSecondCard", "Swipe left on the carousel → second card, dot 2 active", "performTouchInput { swipeLeft() }"),
    ("CategoryTest_category_opened_showsTitleAndGuideCount", "Category: title \"Lighting\", \"5 guides\"", "assertTextEquals(\"5 guides\")"),
    ("CategoryTest_basicsFilter_selected_showsOnlyBasicsGuides", "Filter chip Basics → only Basics guides", "tap(filter_chip_basics)"),
    ("CategoryTest_featureCard_longPressed_bookmarksAndShowsSnackbar", "Long-press → bookmarked, snackbar with Undo", "performTouchInput { longClick() } + mainClock"),
    ("GuideTest_guide_opened_showsStepOneOfFourWithPreviousDisabled", "Guide: \"Step 1 of 4\", Previous disabled", "assertIsNotEnabled()"),
    ("GuideTest_lastStep_reached_nextBecomesDone", "Last step: Next becomes Done", "assert(hasText(\"Done\"))"),
    ("SimulatorTest_sunroof_opened_isClosedWithGoalAndNoSuccess", "Sunroof simulator: closed, goal shown", "assertTextEquals(\"Sunroof closed · 0%\")"),
    ("SimulatorTest_sunroofPad_swipedDown_opensFullyAndShowsSuccess", "Swipe down on the pad → open 100 %, goal reached", "performTouchInput { swipeDown() }"),
    ("SimulatorTest_hueBar_tappedAtIceBlue_changesColourName", "Tap the colour bar at 62 % → Ice blue", "click(percentOffset(0.62f, 0.5f))"),
    ("SimulatorTest_brightness_setToForty_changesPercentage", "Set brightness through accessibility → 40 %", "performSemanticsAction(SetProgress) { it(0.4f) }"),
    ("SimulatorTest_massage_started_timerCountsDown", "Start massage, advance 3.5 s of virtual time → 07:57", "mainClock.advanceTimeBy(3_500)"),
    ("SearchSavedTest_search_typedLight_listsAmbientLight", "Type \"light\" → matching guides", "performTextInput(\"light\")"),
    ("SearchSavedTest_search_typedNonsense_showsNoResults", "Type \"xyz\" → no results message", "assertIsDisplayed()"),
    ("SearchSavedTest_saved_twoBookmarks_listsThemInOrder", "Saved: bookmarks, newest first", "taggedIds(\"saved_\")"),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--evidence", required=True, type=pathlib.Path)
    ap.add_argument("--out", required=True, type=pathlib.Path)
    ap.add_argument("--home-diff-before", type=pathlib.Path)
    ap.add_argument("--home-diff-after", type=pathlib.Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    ev = a.evidence / "evidence"

    tour = [(title_slide("Manual app: what the tests check", "End-of-test screenshots saved by the Compose tests themselves"), 4)]
    tour += [(image_slide(ev / f"{name}.png", cap, code), 4) for name, cap, code in TOUR]
    render(tour, a.out / "manual-tests-tour.mp4")

    agent = [
        (title_slide("From Figma to a tested Compose app", "An AI agent, two human gates, and layered quality checks"), 5),
        (flow_slide(), 9),
        (text_slide("1 · Plan: UX spec from Figma", ["9 screens, tokens, navigation, gesture table",
            "§6 test-tag contract = Figma layer names (featured_pager, sunroof_pad, …)",
            "§7 eleven numbered acceptance checks, e.g.",
            "   \"Swipe down on the sunroof pad → open 100 % + success banner\""]), 8),
        (text_slide("2 · Contract and stubs", ["TestTags.kt = spec §6", "Every screen with its final signature, empty body",
            "→ tests compile, nothing works yet"]), 6),
        (text_slide("3 · Tests first: must be RED", ["47 behaviour tests (one or more per acceptance check)",
            "56 contract tests (7 per screen: themes, font, labels, 64 dp, rotary, tags)",
            "?First run on stubs: 70 fail, all AssertionError (no compile errors, no crashes)",
            "33 pass on stubs, each explained (empty screen has nothing to violate)"]), 9),
        (text_slide("GATE 1 · Review and lock", ["The owner reads TEST_PLAN.md and approves",
            "$ python scripts/test-lock.py lock --module manual --approved-by <owner>",
            "SHA-256 of src/androidTest/** and TestTags.kt → tests.lock.json",
            "!$ python scripts/test-lock.py check  →  OK: 22 locked files unchanged."], mono=True), 9),
        (text_slide("4 · Implement until GREEN", ["Screens built from Figma tokens and layout", "Re-run only failing classes while fixing",
            "!103 / 103 locked tests pass", "Lock check before every green claim"]), 7),
        (text_slide("5 · Verify: Robot Framework report", ["One test per instrumentation, video + screenshot + logcat each",
            "?First pass 95 / 103: 8 emulator ANRs before the test started",
            "--rerunfailed, rebot --merge", "!Merged report: 103 / 103"]), 8),
    ]
    if a.home_diff_before:
        agent.append((image_slide(a.home_diff_before, "Tests green, but Home differs from Figma by 16 %",
                                  "python scripts/ui-diff.py → red = pixels that differ"), 8))
    if a.home_diff_after:
        agent.append((image_slide(a.home_diff_after, "After spacing fixes: 7.29 %, under the 8 % limit",
                                  "python scripts/ui-diff.py --threshold 8"), 7))
    agent += [
        (text_slide("Supervising quality: the layers", ["Behaviour tests      → does the UX work as designed?",
            "Contract tests       → accessibility, 64 dp, rotary, themes, big font",
            "Test lock            → were approved tests changed?",
            "Robot videos         → what did it really look like?",
            "UI diff vs Figma     → does it look like the design?",
            "Human final review   → does it feel right in a car?"], mono=True), 10),
        (text_slide("GATE 2 · Final review checklist", ["[ ] lock check OK, PR does not touch tests",
            "[ ] all tests pass, every flaky test explained", "[ ] every acceptance check has a test",
            "[ ] UI diff under limit, overlays only show text", "[ ] watched videos, used the app: themes, big font, rotary"]), 9),
        (title_slide("The agent does the heavy lifting.", "You keep the two decisions: what 'correct' means, and whether it ships."), 6),
    ]
    render(agent, a.out / "agent-overview.mp4")


if __name__ == "__main__":
    main()
