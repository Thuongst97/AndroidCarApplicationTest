"""Every Vietnamese text of the app has an English version."""
import ast
import re
from pathlib import Path

import pytest
from test_web import Web, spec_project

from ui_match import i18n
from ui_match.chat import guided
from ui_match.chat.tools import OLD
from helpers import without

ROOT = Path(i18n.__file__).parent
VIETNAMESE = re.compile("[À-ÖØ-öø-ưẠ-ỹ]")
NOT_SHOWN = {guided.RUN.pattern, guided.GO_ON.pattern, OLD.pattern, "mặc định", "% giống", " {} thành {}", ", dùng được nhiều lần", "đ"}  # stored as data, or part of a longer sentence


@pytest.fixture
def english():
    token = i18n.current.set("en")
    yield
    i18n.current.reset(token)


def python_messages():
    for path in ROOT.rglob("*.py"):
        if path.name in ("i18n.py", "codegen.py"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        inner = {id(v) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values}
        docs = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
        for n in ast.walk(tree):
            if id(n) in inner | docs:
                continue
            if isinstance(n, ast.JoinedStr):
                yield path.name, "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                yield path.name, n.value


def test_every_message_is_translated(english):
    missing = {(f, m) for f, m in python_messages() if VIETNAMESE.search(m) and m not in NOT_SHOWN and i18n.t(m) == m}
    assert not missing


def test_every_template_and_script_is_translated():
    for path in [*(ROOT / "templates").glob("*.html"), ROOT / "static" / "app.js"]:
        left = [line for line in i18n.translate_page(path.read_text(encoding="utf-8")).splitlines() if VIETNAMESE.search(line)]
        assert not left, path.name


# Names and terms that are the same in both languages are not here.
ENGLISH = re.compile(r"(?<![-./_:])\b(report|screens?|project|repo|app|device|design|frame|layer|link|agent|plan|flow|pipeline|verify|tests?|test case|build|file|icon|popup|plugin|run|sync|approve|reject|code)\b(?![-/_]|\.\w)", re.I)


def test_vietnamese_texts_have_no_english_words():
    texts = [vi for part in i18n.catalog().values() for vi in part if VIETNAMESE.search(vi)]
    texts = [re.sub(r"<code>.*?</code>|`.*?`|Copy link to selection|Import plugin from manifest|{{.*?}}|<[^>]*>|“[^”]*”|\w+\.yaml|git pull|task Gradle|--?[a-z-]+|ui-match \w+", " ", vi) for vi in texts]
    mixed = [vi for vi in texts if ENGLISH.search(vi)]
    assert not mixed


def test_placeholders_match():
    c = i18n.catalog()
    for vi, en in c["messages"].items():
        assert vi.count("{}") == en.count("{}"), vi
    for vi, en in c["pages"].items():
        assert sorted(re.findall(r"{{.*?}}|%d", vi)) == sorted(re.findall(r"{{.*?}}|%d", en)), vi


def test_values_and_nested_messages(english):
    assert i18n.t("Không có màn hình “a” trong dự án này.") == "There is no screen “a” in this project."
    assert i18n.t("Kiểm thử không có kết quả: không tìm thấy kiểm thử trong APK, cần biên dịch lại") == "The test gave no result: the test is not in the APK, rebuild it"
    assert i18n.t("home: PASS") == "home: PASS"


def test_switching_the_language(store):
    web = Web(store)
    p = spec_project(web)
    web.device.layers = without("btn_temp_up")
    web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"})
    run, before = web.compare(p)
    assert '<html lang="vi">' in web.get("/").text
    r = web.get("/language/en", headers={"referer": f"http://127.0.0.1:8000/projects/{p}/designs?tab=upload"}, follow_redirects=False)
    assert r.headers["location"] == f"/projects/{p}/designs?tab=upload"
    for url in ("/", "/projects/new", *(f"/projects/{p}/{x}" for x in ("pipeline", "designs", "designs?tab=upload", "designs?tab=plugin", "cases", "capture", "mapping", "run", "reports", "settings")),
                f"/runs/{run}", f"/runs/{run}/report", f"/runs/{run}/screens/1", f"/runs/{run}/export", f"/runs/{run}/events", "/app.en.js"):
        text = re.sub(r"data:[^\"')]+", "", web.get(url).text).replace("Tiếng Việt", "")
        assert not VIETNAMESE.search(text), (url, text[max(0, VIETNAMESE.search(text).start() - 60):][:150])
    assert web.get("/projects/99/pipeline").json()["detail"] == "Not found."
    assert web.get(f"/runs/{run}/export?format=json").json() == before, "the JSON for the skill does not depend on the language"


def test_text_of_the_design_is_never_translated(english):
    from ui_match import views
    f = {"check": "text", "expected": "Cài {}", "actual": "Chấp nhận", "unit": None, "status": "open", "design_bounds": None, "device_bounds": None}
    assert views.finding(f, 1, 800, 480)["actual_text"] == "“Chấp nhận”"
