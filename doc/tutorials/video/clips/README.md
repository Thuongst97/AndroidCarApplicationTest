# Tutorial clips

Two silent, captioned clips used by the video scripts. They are built from the screenshots the
Manual tests save themselves, so they can be made on any machine (including a headless emulator
where screen recording shows a black screen):

| Clip | Length | Content |
|---|---|---|
| `manual-tests-tour.mp4` | 1:04 | 15 tests, one slide each: the end-of-test screenshot, what the test did and the key API call |
| `agent-overview.mp4` | 1:41 | The agent flow, each phase with the real numbers from the Manual run, the UI diff before/after, the quality layers and the final-review checklist |

The MP4 files are not committed (they are build outputs). To rebuild them:

```bash
# 1. run the tests with evidence screenshots and pull them
adb shell am instrument -w -e evidenceScreenshots true com.aurelia.manual.test/androidx.test.runner.AndroidJUnitRunner
adb pull /sdcard/Android/data/com.aurelia.manual/files/test-screenshots shots
# 2. Home diff images (optional): scripts/ui-diff.py output, arranged Figma | app | diff
# 3. render
python scripts/make-tutorial-clips.py --evidence shots --out doc/tutorials/video/clips \
    [--home-diff-before before.png --home-diff-after after.png]
```

For the narrated videos, record the IDE and a real device or emulator with a visible window
following the scripts, and cut these clips in where marked 🎞.
