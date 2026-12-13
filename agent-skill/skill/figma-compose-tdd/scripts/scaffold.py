#!/usr/bin/env python3
"""Add the test-first scaffolding for one feature/app to an Android project. Run from the project root.

  python .github/skills/figma-compose-tdd/scripts/scaffold.py --module app --package com.acme.app --app Acme [--app-id com.acme.app]
         [--min-touch 48] [--screen Home] [--doc doc/acme] [--force]

Writes (never overwrites an existing file unless --force):
  <module>/src/androidTest/java/<package>/testing/*.kt   generic test framework (rule, robots, UI standards, screenshots)
  <module>/src/androidTest/java/<package>/<App>TestSupport.kt   app config, contract base, Calls, TestData
  <module>/src/androidTest/java/<package>/robots/<Screen>Robot.kt, <Screen>Test.kt, ScreenContractTests.kt  (with --screen)
  <module>/src/main/java/<package>/ui/TestTags.kt         the tag contract (filled in from UX_SPEC §6)
  <module>/atr.yml, robot-tests-<module>/<module>.compose  the Robot Framework engine config
  <doc>/UX_SPEC.md, <doc>/TEST_PLAN.md, <doc>/RESULTS.md   plan, test list and report skeletons
Then prints the Gradle dependencies the tests need.
"""
import argparse, pathlib, re, sys

SKILL = pathlib.Path(__file__).resolve().parent.parent
TEMPLATES = SKILL / "templates"

GRADLE_HINT = """
Gradle (module build.gradle.kts), if not already there:
  android { defaultConfig { testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner" } }
  dependencies {
      androidTestImplementation(platform("androidx.compose:compose-bom:<same BOM as the app>"))
      androidTestImplementation("androidx.compose.ui:ui-test-junit4")
      androidTestImplementation("androidx.test.ext:junit:<latest>")
      androidTestImplementation("androidx.test:runner:<latest>")
      androidTestImplementation("androidx.test.services:storage:<latest>")
      androidTestUtil("androidx.test.services:test-services:<same as storage>")
      debugImplementation("androidx.compose.ui:ui-test-manifest")
  }
"""


def render(text, values):
    for key, value in values.items():
        text = text.replace(key, value)
    return text


def write(path: pathlib.Path, text: str, force: bool, made: list):
    if path.exists() and not force:
        print(f"skip     {path} (exists)")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    made.append(path)
    print(f"write    {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", default="app", help="Gradle module folder (default: app)")
    ap.add_argument("--package", required=True, help="Kotlin package of the app code, e.g. com.acme.app")
    ap.add_argument("--app", required=True, help="PascalCase app/feature name used in class names, e.g. Acme")
    ap.add_argument("--app-id", help="applicationId (default: --package)")
    ap.add_argument("--min-touch", type=int, default=48, help="minimum touch target in dp (48 phone, 64 automotive)")
    ap.add_argument("--screen", action="append", default=[], help="PascalCase screen name to stub (repeatable)")
    ap.add_argument("--doc", help="folder for UX_SPEC/TEST_PLAN/RESULTS (default: doc/<app lower>)")
    ap.add_argument("--force", action="store_true", help="overwrite existing files")
    args = ap.parse_args()

    if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", args.package):
        sys.exit(f"--package looks wrong: {args.package}")
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]*", args.app):
        sys.exit("--app must be PascalCase, e.g. Acme")

    module = pathlib.Path(args.module)
    if not module.is_dir():
        sys.exit(f"Module folder not found: {module.resolve()} (run from the project root)")
    pkg_path = pathlib.Path(*args.package.split("."))
    test_root = module / "src" / "androidTest" / "java" / pkg_path
    main_root = module / "src" / "main" / "java" / pkg_path
    doc = pathlib.Path(args.doc or f"doc/{args.app.lower()}")
    module_name = module.name
    values = {
        "__PACKAGE__": args.package,
        "__APP_ID__": args.app_id or args.package,
        "__APP__": args.app,
        "__app__": args.app[0].lower() + args.app[1:],
        "__MIN_TOUCH__": str(args.min_touch),
        "__MODULE__": module_name,
        "__DOC__": doc.as_posix(),
    }
    made = []

    for tmpl in sorted((TEMPLATES / "testing").glob("*.kt.tmpl")):
        write(test_root / "testing" / tmpl.name.removesuffix(".tmpl"), render(tmpl.read_text(), values), args.force, made)

    app_t = TEMPLATES / "app"
    write(test_root / f"{args.app}TestSupport.kt", render((app_t / "AppTestSupport.kt.tmpl").read_text(), values), args.force, made)
    write(module / "atr.yml", render((app_t / "atr.yml.tmpl").read_text(), values), args.force, made)
    write(pathlib.Path(f"robot-tests-{module_name}") / f"{module_name}.compose",
          render((app_t / "suite.compose.tmpl").read_text(), values), args.force, made)

    tags = main_root / "ui" / "TestTags.kt"
    screens = args.screen or []
    if screens:
        screen_tags = "\n".join(f'    const val {snake(s).upper()}_SCREEN = "{snake(s)}_screen"' for s in screens)
        write(tags, render((app_t / "TestTags.kt.tmpl").read_text(), dict(values, __SCREEN_TAGS__=screen_tags)), args.force, made)
        contracts = []
        for screen in screens:
            sv = dict(values, __Screen__=screen, __screen__=screen[0].lower() + screen[1:], __SCREEN__=snake(screen).upper())
            write(test_root / "robots" / f"{screen}Robot.kt", render((app_t / "ScreenRobot.kt.tmpl").read_text(), sv), args.force, made)
            write(test_root / f"{screen}Test.kt", render((app_t / "ScreenTest.kt.tmpl").read_text(), sv), args.force, made)
            contracts.append(render((app_t / "ScreenContractTests.kt.tmpl").read_text(), sv))
        # Keep the imports/comment of the first file once, then every screen's class.
        header = contracts[0].split("\nclass ", 1)[0]
        body = "\n".join("class " + c.split("\nclass ", 1)[1] for c in contracts)
        write(test_root / "ScreenContractTests.kt", header + "\n" + body, args.force, made)

    refs = SKILL / "references"
    for name in ("UX_SPEC", "TEST_PLAN", "RESULTS"):
        write(doc / f"{name}.md", render((refs / f"{name}.template.md").read_text(), values), args.force, made)

    print(f"\n{len(made)} files written.")
    print(GRADLE_HINT)


def snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


if __name__ == "__main__":
    main()
