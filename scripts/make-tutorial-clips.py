#!/usr/bin/env python3
"""Build the silent, captioned tutorial clips (doc/tutorials/video/clips) from test evidence.

  python scripts/make-tutorial-clips.py --evidence <dir with evidence/*.png> --out <dir> \
      [--home-diff-before before.png] [--home-diff-after after.png] [--voice en_US-lessac-medium.onnx]

Uses the screenshots the Manual tests save themselves (`-e evidenceScreenshots true`), so it works
where screen recording does not (e.g. a headless cloud emulator). Needs Pillow and ffmpeg.
With --voice (a Piper voice model, `pip install piper-tts`), each slide gets English narration and
stays on screen as long as its narration needs.
"""
import argparse, pathlib, shutil, subprocess, tempfile, wave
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


def speak(text, voice, path):
    subprocess.run(["python3", "-m", "piper", "-m", str(voice), "-f", str(path)], input=text.encode(), check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate(), w.getparams(), w.readframes(w.getnframes())


def render(slides, out: pathlib.Path, voice=None):
    """slides: (image, min_seconds, narration). With a voice, each slide lasts its narration + a pause."""
    tmp = pathlib.Path(tempfile.mkdtemp())
    lst, pcm, params = [], [], None
    for i, (im, seconds, narration) in enumerate(slides):
        p = tmp / f"s{i:03d}.png"
        im.save(p)
        if voice and narration:
            length, params, frames = speak(narration, voice, tmp / f"n{i:03d}.wav")
            seconds = max(seconds, round(length + 1.2, 2))
            bpf = params.sampwidth * params.nchannels
            lead = int(0.4 * params.framerate) * bpf
            total = int(seconds * params.framerate) * bpf
            pcm.append((b"\0" * lead + frames).ljust(total, b"\0"))
        else:
            pcm.append(seconds)  # silence, sized once params are known
        lst += [f"file '{p}'", f"duration {seconds}"]
    lst.append(f"file '{tmp / f's{len(slides) - 1:03d}.png'}'")
    (tmp / "list.txt").write_text("\n".join(lst) + "\n")
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt")]
    if params:
        bpf = params.sampwidth * params.nchannels
        audio = b"".join(c if isinstance(c, bytes) else b"\0" * (int(c * params.framerate) * bpf) for c in pcm)
        with wave.open(str(tmp / "narration.wav"), "wb") as w:
            w.setparams(params)
            w.writeframes(audio)
        cmd += ["-i", str(tmp / "narration.wav"), "-c:a", "aac", "-b:a", "128k"]
    cmd += ["-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "23", str(out)]
    subprocess.run(cmd, check=True)
    shutil.rmtree(tmp)
    print("wrote", out)


TOUR = [
    ("NavigationTest_app_launched_startsOnHomeWithHomeRailSelected", "Home: the app starts here", "NavigationTest.app_launched_startsOnHomeWithHomeRailSelected", "The app starts on Home, and the test checks that the Home item in the rail is selected."),
    ("HomeTest_featuredPager_swipedLeft_movesActiveDotToSecondCard", "Swipe left on the carousel → second card, dot 2 active", "performTouchInput { swipeLeft() }", "A swipe left on the featured carousel. The test checks that the second card is shown and the second dot is active."),
    ("CategoryTest_category_opened_showsTitleAndGuideCount", "Category: title \"Lighting\", \"5 guides\"", "assertTextEquals(\"5 guides\")", "Opening the Lighting category. The test reads the title, Lighting, and the count, five guides."),
    ("CategoryTest_basicsFilter_selected_showsOnlyBasicsGuides", "Filter chip Basics → only Basics guides", "tap(filter_chip_basics)", "Tapping the Basics filter chip. Only the three Basics guides remain in the list."),
    ("CategoryTest_featureCard_longPressed_bookmarksAndShowsSnackbar", "Long-press → bookmarked, snackbar with Undo", "performTouchInput { longClick() } + mainClock", "A long press bookmarks the guide. The test freezes the clock so the snackbar with Undo stays on screen."),
    ("GuideTest_guide_opened_showsStepOneOfFourWithPreviousDisabled", "Guide: \"Step 1 of 4\", Previous disabled", "assertIsNotEnabled()", "The guide opens on step one of four, and the Previous button is disabled."),
    ("GuideTest_lastStep_reached_nextBecomesDone", "Last step: Next becomes Done", "assert(hasText(\"Done\"))", "After three taps on Next, the last step is shown and the button now says Done."),
    ("SimulatorTest_sunroof_opened_isClosedWithGoalAndNoSuccess", "Sunroof simulator: closed, goal shown", "assertTextEquals(\"Sunroof closed · 0%\")", "The sunroof simulator starts closed, with the goal shown."),
    ("SimulatorTest_sunroofPad_swipedDown_opensFullyAndShowsSuccess", "Swipe down on the pad → open 100 %, goal reached", "performTouchInput { swipeDown() }", "A swipe down on the touch pad opens the roof to one hundred percent, and the success banner appears."),
    ("SimulatorTest_hueBar_tappedAtIceBlue_changesColourName", "Tap the colour bar at 62 % → Ice blue", "click(percentOffset(0.62f, 0.5f))", "A tap at sixty two percent of the colour bar picks Ice blue, just like a finger would."),
    ("SimulatorTest_brightness_setToForty_changesPercentage", "Set brightness through accessibility → 40 %", "performSemanticsAction(SetProgress) { it(0.4f) }", "The brightness is set through the accessibility action, the same way TalkBack or a rotary knob would, to exactly forty percent."),
    ("SimulatorTest_massage_started_timerCountsDown", "Start massage, advance 3.5 s of virtual time → 07:57", "mainClock.advanceTimeBy(3_500)", "The massage timer starts at eight minutes. The test advances the virtual clock by three and a half seconds, and the timer shows seven fifty seven."),
    ("SearchSavedTest_search_typedLight_listsAmbientLight", "Type \"light\" → matching guides", "performTextInput(\"light\")", "Typing light in the search field lists the matching guides."),
    ("SearchSavedTest_search_typedNonsense_showsNoResults", "Type \"xyz\" → no results message", "assertIsDisplayed()", "Typing nonsense shows the no results message."),
    ("SearchSavedTest_saved_twoBookmarks_listsThemInOrder", "Saved: bookmarks, newest first", "taggedIds(\"saved_\")", "The Saved screen lists the bookmarked guides, newest first."),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--evidence", required=True, type=pathlib.Path)
    ap.add_argument("--out", required=True, type=pathlib.Path)
    ap.add_argument("--home-diff-before", type=pathlib.Path)
    ap.add_argument("--home-diff-after", type=pathlib.Path)
    ap.add_argument("--voice", type=pathlib.Path, help="Piper voice model (.onnx) for English narration")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    ev = a.evidence / "evidence"

    tour = [(title_slide("Manual app: what the tests check", "End-of-test screenshots saved by the Compose tests themselves"), 4,
             "This is a tour of the Manual app, seen through its Compose UI tests. Each slide shows the screen at the end of one test, what the test did, and the key line of test code.")]
    tour += [(image_slide(ev / f"{name}.png", cap, code), 4, narr) for name, cap, code, narr in TOUR]
    tour.append((title_slide("Your turn", "doc/tutorials/01-hands-on-manual-app.md"), 3,
                 "Every one of these checks takes a few lines of test code. The hands-on guide shows you how to write them yourself."))
    render(tour, a.out / "manual-tests-tour.mp4", a.voice)

    agent = [
        (title_slide("From Figma to a tested Compose app", "An AI agent, two human gates, and layered quality checks"), 5, "Can an AI agent turn a Figma design into a working, tested Android app? And how do we know it did a good job? Here is how our agent works, with the real numbers from the Manual app."),
        (flow_slide(), 9, "The agent follows a test first flow with two human gates. It plans, writes a contract, and writes the tests first. Then we review and lock the tests. Only then does it implement, and finally it verifies against Figma. Done means all locked tests pass, the UI matches Figma within a limit, and the owner approves."),
        (text_slide("1 · Plan: UX spec from Figma", ["9 screens, tokens, navigation, gesture table",
            "§6 test-tag contract = Figma layer names (featured_pager, sunroof_pad, …)",
            "§7 eleven numbered acceptance checks, e.g.",
            "   \"Swipe down on the sunroof pad → open 100 % + success banner\""]), 8, "Phase one. The agent reads the Figma file and writes a UX spec. Two parts matter most: a test tag contract that reuses the Figma layer names, and eleven numbered acceptance checks, such as: swipe down on the sunroof pad opens it fully."),
        (text_slide("2 · Contract and stubs", ["TestTags.kt = spec §6", "Every screen with its final signature, empty body",
            "→ tests compile, nothing works yet"]), 6, "Phase two. Every screen gets its final signature and an empty body. The tests can compile against it, but nothing works yet."),
        (text_slide("3 · Tests first: must be RED", ["47 behaviour tests (one or more per acceptance check)",
            "56 contract tests (7 per screen: themes, font, labels, 64 dp, rotary, tags)",
            "?First run on stubs: 70 fail, all AssertionError (no compile errors, no crashes)",
            "33 pass on stubs, each explained (empty screen has nothing to violate)"]), 9, "Phase three. The tests come first: forty seven behaviour tests mapped to the acceptance checks, and fifty six contract tests. On the empty screens, seventy fail, and every failure is an assertion, not a compile error or a crash. The thirty three that pass are explained."),
        (text_slide("GATE 1 · Review and lock", ["The owner reads TEST_PLAN.md and approves",
            "$ python scripts/test-lock.py lock --module manual --approved-by <owner>",
            "SHA-256 of src/androidTest/** and TestTags.kt → tests.lock.json",
            "!$ python scripts/test-lock.py check  →  OK: 22 locked files unchanged."], mono=True), 9, "Gate one. A person reads the test list and approves it. The agent locks the tests with a hash of every test file. If a single byte changes later, the lock check fails."),
        (text_slide("4 · Implement until GREEN", ["Screens built from Figma tokens and layout", "Re-run only failing classes while fixing",
            "!103 / 103 locked tests pass", "Lock check before every green claim"]), 7, "Phase four. The agent implements the screens until all one hundred and three locked tests pass, and it proves the tests were not touched before it claims green."),
        (text_slide("5 · Verify: Robot Framework report", ["One test per instrumentation, video + screenshot + logcat each",
            "?First pass 95 / 103: 8 emulator ANRs before the test started",
            "--rerunfailed, rebot --merge", "!Merged report: 103 / 103"]), 8, "Phase five. The full run through Robot Framework records a video for every test. Eight tests failed the first time because the slow emulator froze before they started. They passed on re run, and the merged report shows one hundred and three passed."),
    ]
    if a.home_diff_before:
        agent.append((image_slide(a.home_diff_before, "Tests green, but Home differs from Figma by 16 %",
                                  "python scripts/ui-diff.py → red = pixels that differ"), 8, "But tests read the semantics tree, not pixels. All tests were green, yet the Home screen differed from Figma by sixteen percent. The red blocks show that the cards were too short."))
    if a.home_diff_after:
        agent.append((image_slide(a.home_diff_after, "After spacing fixes: 7.29 %, under the 8 % limit",
                                  "python scripts/ui-diff.py --threshold 8"), 7, "After fixing the spacing, the difference is seven point three percent, under the eight percent limit. The remaining red is mostly text: real data instead of Figma placeholders, and a different font."))
    agent += [
        (text_slide("Supervising quality: the layers", ["Behaviour tests      → does the UX work as designed?",
            "Contract tests       → accessibility, 64 dp, rotary, themes, big font",
            "Test lock            → were approved tests changed?",
            "Robot videos         → what did it really look like?",
            "UI diff vs Figma     → does it look like the design?",
            "Human final review   → does it feel right in a car?"], mono=True), 10, "So quality is checked in layers. Behaviour tests check the user experience. Contract tests check accessibility and car standards. The lock protects the tests. Videos show what really happened. The diff checks the look. And a person does the final review."),
        (text_slide("GATE 2 · Final review checklist", ["[ ] lock check OK, PR does not touch tests",
            "[ ] all tests pass, every flaky test explained", "[ ] every acceptance check has a test",
            "[ ] UI diff under limit, overlays only show text", "[ ] watched videos, used the app: themes, big font, rotary"]), 9, "Gate two is the final review. The lock check passes, all tests are green, every acceptance check has a test, the diffs are under the limit, and a person has watched the videos and used the app in both themes, with big fonts and the rotary knob."),
        (title_slide("The agent does the heavy lifting.", "You keep the two decisions: what 'correct' means, and whether it ships."), 6, "The agent does the heavy lifting. You keep the two decisions that matter: what correct means, and whether it is good enough to ship."),
    ]
    render(agent, a.out / "agent-overview.mp4", a.voice)


if __name__ == "__main__":
    main()
