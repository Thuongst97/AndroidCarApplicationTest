"""Generates tags and capture tests from the specs. The same input always gives the same files, which
is how `verify` finds a file that somebody edited."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from ..store import UserError, spec_hash
from .repo import RepoConfig, ScreenSpec, write_if_changed

HEADER = "// Tự sinh bởi ui-match gen, không sửa tay\n"
TEMPLATE = Path(__file__).resolve().parent.parent / "kotlin" / "UiMatchCapture.kt"


def is_tag(element_id: str) -> bool:
    return "/text_" not in element_id


def read_spec(config: RepoConfig, screen_id: str) -> dict | None:
    path = config.spec_path(screen_id)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def update_lock(lock: dict, screen_id: str, spec: dict) -> dict:
    """Links every tagged layer to a tag, by node id: renaming a layer keeps its tag."""
    lock = copy.deepcopy(lock)
    old = lock["screens"].get(screen_id, {}).get("elements", {})
    layers = {e["node_id"]: e["id"] for e in spec["elements"] if is_tag(e["id"])}
    elements = {}
    used = {old[n]["tag"] for n in layers if n in old}
    for node, wanted in layers.items():
        if node in old:
            elements[node] = old[node]
            continue
        # The tag of a deleted layer may be reused: it was probably drawn again. A person confirms that.
        tag, n = wanted, 2
        while tag in used:
            tag, n = f"{wanted}_{n}", n + 1
        used.add(tag)
        elements[node] = {"tag": tag, "required": True, "confirmed": False}
    # Deleted layers stay until a person confirms, so that their constants do not vanish silently.
    elements |= {n: e for n, e in old.items() if n not in layers}
    lock["screens"][screen_id] = {"spec_hash": spec_hash(spec), "elements": elements}
    return lock


def removed_nodes(lock: dict, screen_id: str, spec: dict) -> dict[str, dict]:
    layers = {e["node_id"] for e in spec["elements"]}
    return {n: e for n, e in lock["screens"].get(screen_id, {}).get("elements", {}).items() if n not in layers}


def with_tags(spec: dict, lock: dict) -> dict:
    """The spec with element ids replaced by the tags in the lock file."""
    tags = {n: e["tag"] for n, e in lock["screens"].get(spec["screen_id"], {}).get("elements", {}).items()}
    renamed = {e["id"]: tags[e["node_id"]] for e in spec["elements"] if e.get("node_id") in tags}

    def rename(element_id: str) -> str:
        owner, sep, rest = element_id.partition("/text_")
        return renamed.get(owner, owner) + sep + rest

    return {**spec, "elements": [{**e, "id": rename(e["id"])} for e in spec["elements"]]}


def constant(tag: str) -> str:
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", tag)
    name = re.sub(r"\W+", "_", name).strip("_").upper()
    return name if name and not name[0].isdigit() else f"TAG_{name}"


def _reference(qualified: str) -> tuple[str, str]:
    """`com.a.Fixtures.default` -> import `com.a.Fixtures`, use `Fixtures.default`."""
    parts = qualified.split(".")
    i = next((i for i, p in enumerate(parts) if p[0].isupper()), len(parts) - 1)
    return ".".join(parts[: i + 1]), ".".join(parts[i:])


def tags_file(group: str, package: str, elements: dict[str, str]) -> str:
    """`elements`: node id -> tag, of all screens (states) that show the same composable."""
    nodes: dict[str, list[str]] = {}
    for node, tag in elements.items():
        nodes.setdefault(tag, []).append(node)
    names: dict[str, str] = {}
    for tag in sorted(nodes):
        name, n = constant(tag), 2
        while name in names.values():
            name, n = f"{constant(tag)}_{n}", n + 1
        names[tag] = name
    lines = [f'    const val {names[t]} = "{t}"   // Figma {", ".join(sorted(nodes[t]))}\n' for t in sorted(nodes)]
    return f"{HEADER}package {package}\n\nobject {group}Tags {{\n{''.join(lines)}}}\n"


def test_file(config: RepoConfig, group: str, screens: list[ScreenSpec]) -> str:
    imports = {"androidx.compose.foundation.layout.Box", "androidx.compose.foundation.layout.fillMaxSize",
               "androidx.compose.ui.Modifier", "androidx.compose.ui.test.junit4.createComposeRule", "androidx.test.ext.junit.runners.AndroidJUnit4",
               "org.junit.Rule", "org.junit.Test", "org.junit.runner.RunWith"}

    def use(qualified: str) -> str:
        what, name = _reference(qualified)
        if what.rpartition(".")[0] != config.test_package:
            imports.add(what)
        return name

    fixed = []  # the same picture on every device, whatever its settings are
    if config.locale:
        imports |= {"androidx.compose.ui.test.Locales", "androidx.compose.ui.text.intl.LocaleList"}
        fixed.append(f'Locales(LocaleList("{config.locale}"))')
    if config.font_scale is not None:
        imports.add("androidx.compose.ui.test.FontScale")
        fixed.append(f"FontScale({float(config.font_scale)}f)")
    if config.night is not None:
        imports.add("androidx.compose.ui.test.DarkMode")
        fixed.append(f"DarkMode({str(config.night).lower()})")
    if fixed:
        imports.add("androidx.compose.ui.test.DeviceConfigurationOverride")
    theme = use(config.theme) if config.theme else None
    tests = []
    for x in sorted(screens, key=lambda x: x.id):
        call = f"{use(x.render)}()" if x.render else f"{use(x.composable)}({use(x.fixture) if x.fixture else ''})"
        content = f"{theme} {{ {call} }}" if theme else call
        prepare = ""
        if x.prepare:  # an extension function has to be imported by its own name
            if x.prepare.rpartition(".")[0] != config.test_package:
                imports.add(x.prepare)
            prepare = f"        rule.{x.prepare.rpartition('.')[2]}()\n"
        # The Box gives an empty screen a size too: it must FAIL for its missing elements, not crash.
        lines = [f"Box(Modifier.fillMaxSize(), propagateMinConstraints = true) {{ {content} }}"]
        for setting in reversed(fixed):
            lines = [f"DeviceConfigurationOverride(DeviceConfigurationOverride.{setting}) {{", *(f"    {line}" for line in lines), "}"]
        shown = "".join(f"            {line}\n" for line in lines)
        tests.append(f"    @Test\n    fun {x.id}() {{\n        rule.setContent {{\n{shown}        }}\n{prepare}"
                     f"        rule.captureForUiMatch(\"{x.id}\")\n    }}\n")
    return (f"{HEADER}package {config.test_package}\n\n" + "".join(f"import {i}\n" for i in sorted(imports)) +
            f"\n/** Chỉ chụp và ghi dữ liệu. Việc so với Figma do UI Match làm. */\n@RunWith(AndroidJUnit4::class)\n"
            f"class {group}FigmaTest {{\n    @Suppress(\"DEPRECATION\")\n    @get:Rule val rule = createComposeRule()\n\n" + "\n".join(tests) + "}\n")


def generate(config: RepoConfig, lock: dict) -> dict[Path, str]:
    """Path -> content of every generated Kotlin file."""
    def source(base: str, package: str, name: str) -> Path:
        return config.root.joinpath(base, *package.split("."), f"{name}.kt")

    files = {source(config.test_source, config.test_package, "UiMatchCapture"):
             TEMPLATE.read_text(encoding="utf-8").replace("{{ package }}", config.test_package)}
    groups: dict[tuple[str, str], list[ScreenSpec]] = {}
    for x in config.screens:
        if x.id in lock["screens"]:
            groups.setdefault((x.group, x.package), []).append(x)
    if len({g for g, _ in groups}) != len(groups):
        raise UserError("Hai composable ở package khác nhau có cùng tên, nên không sinh được file. Đổi tên một composable.")
    for (group, package), screens in groups.items():
        elements = {n: e["tag"] for x in screens for n, e in lock["screens"][x.id]["elements"].items()}
        files[source(config.main_source, package, f"{group}Tags")] = tags_file(group, package, elements)
        files[source(config.test_source, config.test_package, f"{group}FigmaTest")] = test_file(config, group, screens)
    return files


def gen(config: RepoConfig) -> tuple[dict, list[str]]:
    """Updates the lock file and the Kotlin files. Returns the lock and the files that changed."""
    lock = config.read_lock()
    missing = []
    for x in config.screens:
        spec = read_spec(config, x.id)
        if spec is None:
            missing.append(x.id)
        else:
            lock = update_lock(lock, x.id, spec)
    lock["screens"] = {x.id: lock["screens"][x.id] for x in config.screens if x.id in lock["screens"]}
    if not lock["screens"]:
        raise UserError(f"Chưa có spec của screen nào ({', '.join(missing)}). Chạy ui-match sync trước.")
    before = config.lock_hash()
    config.write_lock(lock)
    changed = [] if config.lock_hash() == before else [config.lock_path]
    changed += [path for path, text in generate(config, lock).items() if write_if_changed(path, text)]
    return lock, [p.relative_to(config.root).as_posix() for p in changed]


def edited_files(config: RepoConfig, lock: dict) -> list[str]:
    """Generated files that no longer match their input."""
    return [p.relative_to(config.root).as_posix() for p, text in generate(config, lock).items()
            if not p.is_file() or p.read_text(encoding="utf-8") != text]
