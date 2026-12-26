# Tutorial clips

Two captioned clips used by the video scripts, with English AI narration (Piper, voice `en_US-lessac-medium`). They are built from the screenshots the
Manual tests save themselves, so they can be made on any machine (including a headless emulator
where screen recording shows a black screen):

| Clip | Length | Content |
|---|---|---|
| `manual-tests-tour.mp4` | 1:48 | 15 tests, one slide each: the end-of-test screenshot, what the test did and the key API call |
| `agent-overview.mp4` | 2:53 | The agent flow, each phase with the real numbers from the Manual run, the UI diff before/after, the quality layers and the final-review checklist |

The MP4 files are not committed (they are build outputs). To rebuild them:

```bash
# 1. run the tests with evidence screenshots and pull them
adb shell am instrument -w -e evidenceScreenshots true com.aurelia.manual.test/androidx.test.runner.AndroidJUnitRunner
adb pull /sdcard/Android/data/com.aurelia.manual/files/test-screenshots shots
# 2. Home diff images (optional): scripts/ui-diff.py output, arranged Figma | app | diff
# 3. render
python scripts/make-tutorial-clips.py --evidence shots --out doc/tutorials/video/clips \
    [--home-diff-before before.png --home-diff-after after.png] \
    [--voice en_US-lessac-medium.onnx]   # optional narration
```

Narration: `pip install piper-tts`, then download a voice (`.onnx` + `.onnx.json`) from
https://huggingface.co/rhasspy/piper-voices (e.g. `en/en_US/lessac/medium`). Without `--voice` the
clips are silent with fixed slide times. Each slide stays up for its narration plus a short pause.

For the narrated videos, record the IDE and a real device or emulator with a visible window
following the scripts, and cut these clips in where marked 🎞.
