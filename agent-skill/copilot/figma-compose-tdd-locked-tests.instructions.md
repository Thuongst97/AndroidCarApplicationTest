---
description: Locked Compose UI tests (figma-compose-tdd). Applies to androidTest sources, TestTags.kt and tests.lock.json.
applyTo: "**/src/androidTest/**,**/TestTags.kt,**/tests.lock.json"
---
<!-- installed by figma-compose-tdd -->
# Locked Compose UI tests

If the module next to these files has a `tests.lock.json`, its tests were reviewed and approved by a
person and are the spec for the implementation.

- Do not edit, delete, rename, skip or `@Ignore` any file listed in `tests.lock.json`, and do not
  change `TestTags.kt`, to make the build or the tests pass. Change the app code instead.
- If a locked test looks wrong, stop and tell the user which test and why. Only the user changes it
  and re-locks with `test-lock.py lock --approved-by "<their name>"`. Never re-lock on your own.
- Before saying the work is done, run `python .github/skills/figma-compose-tdd/scripts/test-lock.py check --module <module>` and show its output.
