"""The web app in a real browser: what a person clicks, and what the page then shows.

Needs `pip install playwright` and `playwright install chromium`; without them these tests are skipped.
UI_MATCH_CHROMIUM=<path> uses another Chromium. UI_MATCH_JS_COVERAGE=<file> also writes down which parts of app.js ran."""
import asyncio
import base64
import io
import json
import os
import re
import socket
import struct
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
from helpers import LAYERS, FakeFigma, fake_process, figma_frame, group, layer, make_repo, png, without, words
from PIL import Image, ImageDraw
from test_live import FakeScreen, Phone

from ui_match.main import create_app
from ui_match.models import Finding, Run
from ui_match.services import device, token
from ui_match.store import Store

sync = pytest.importorskip("playwright.sync_api")
expect = sync.expect
WIDE = {"width": 1500, "height": 950}


class Pi(Phone):
    """Two devices. Tests take as long as `hold` says."""

    def __init__(self):
        super().__init__()
        self.hold = threading.Event()
        self.hold.set()

    def info(self):
        return device.DeviceInfo("fake", "Pi 4", 800, 480, 160, "BUILD.1", [{"id": "0", "name": "Built-in"}], "16")

    def screenshot(self, display=None):
        return png(self.layers)

    def capture(self, name, display=None, first=True, whole=False):
        from helpers import capture
        return png(self.layers), capture(self.layers, name)

    def instrument(self, *a, **k):
        self.hold.wait(20)
        return super().instrument(*a, **k)


def serve(app, port=0):
    listener = socket.socket()
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", port))
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", timeout_graceful_shutdown=1))
    thread = threading.Thread(target=server.run, args=([listener],), daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    return SimpleNamespace(url=f"http://127.0.0.1:{listener.getsockname()[1]}", stop=lambda: (setattr(server, "should_exit", True), thread.join(10)))


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """One server with the sample project (1, run 1) and a project of a repository (2, run 2)."""
    folder = tmp_path_factory.mktemp("site")
    store, phone, figma_ = Store(folder / "data"), Pi(), FakeFigma()
    other = device.DeviceInfo("R5CT20", "Galaxy", 1080, 2400, 420, "B", [], "14")
    here = {"fake": phone.info, "R5CT20": lambda: other}
    app = create_app(store, list_devices=lambda: [f() for f in here.values()], list_serials=lambda: list(here), device_factory=phone,
                     live_screen=FakeScreen, figma_client=lambda _: figma_.client(), jobs_options={"process": fake_process([])})
    server = serve(app)
    x = SimpleNamespace(url=server.url, store=store, phone=phone, figma=figma_, jobs=app.state.jobs, chats=app.state.chats, here=here, root=make_repo(folder / "repo"), folder=folder)
    with httpx.Client(base_url=x.url, headers={"accept": "application/json"}, timeout=30) as http:
        x.http = http
        http.post("/sample")
        x.jobs.wait()
        x.repo = http.post("/projects", data={"repo_dir": str(x.root)}).json()["id"]
        http.post(f"/projects/{x.repo}/designs/figma-sync", data={"file_key": "FILE", "node": "1:1", "screen_1:1": "climate_default"}).raise_for_status()
        x.run_test = lambda **data: (http.post(f"/projects/{x.repo}/runs", data={"source": "compose", "serial": "fake", **data}).raise_for_status(), x.jobs.wait())
        phone.layers = without("btn_temp_up")
        x.run_test(build="1")
        phone.layers = LAYERS
        yield x
    phone.hold.set()
    server.stop()


@pytest.fixture(scope="module")
def chromium():
    with sync.sync_playwright() as p:
        try:
            browser = p.chromium.launch(executable_path=os.environ.get("UI_MATCH_CHROMIUM"))
        except sync.Error as e:
            pytest.skip(f"No Chromium for Playwright: {e}")
        yield browser
        browser.close()


@pytest.fixture
def tab(site, chromium):
    """A new visitor. Every message in the console of the browser is a mistake."""
    FakeScreen.script, FakeScreen.sent = [], []
    context = chromium.new_context(viewport=WIDE, base_url=site.url, reduced_motion="reduce")
    context.set_default_timeout(8000)
    # The fake device sends no real video. Without H.264 the page asks for pictures at once, as in a Chromium without codecs.
    context.add_init_script("RTCRtpReceiver.getCapabilities = () => ({ codecs: [] }); MediaSource.isTypeSupported = () => false")
    page = context.new_page()
    page.problems = []
    page.on("console", lambda m: page.problems.append(m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    file = os.environ.get("UI_MATCH_JS_COVERAGE")
    if file:
        cdp = context.new_cdp_session(page)
        cdp.send("Profiler.enable")
        cdp.send("Profiler.startPreciseCoverage", {"callCount": True, "detailed": True})

        def note():
            found = [s for s in cdp.send("Profiler.takePreciseCoverage")["result"] if "/app." in s["url"]]
            with open(file, "a", encoding="utf-8") as f:
                f.writelines(json.dumps(s) + "\n" for s in found)
        go = page.goto
        page.goto = lambda *a, **k: (note(), go(*a, **k))[1]
    yield page
    if file:
        note()
    context.close()
    assert page.problems == []


def pressed(button) -> bool:
    return button.get_attribute("aria-pressed") == "true"


def until(page, what: str) -> None:
    """Like wait_for_function(), which the Content-Security-Policy of the app forbids."""
    end = time.time() + 8
    while not page.evaluate(what):
        assert time.time() < end, what
        page.wait_for_timeout(50)


def zoom(page) -> str:
    return page.locator("[data-zoom=actual]").first.inner_text()


# Every page --------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("language", ["vi", "en"])
@pytest.mark.parametrize("width", [1500, 700])
def test_every_page_opens_without_an_error(site, tab, language, width):
    tab.set_viewport_size({"width": width, "height": 900})
    tab.goto(f"/language/{language}")
    p = site.repo
    for url in ("/", "/projects", "/projects/new", "/runs/1/report", "/runs/1/screens/4", "/runs/2", "/runs/2/report", "/projects/1/cases", "/projects/1/mapping",
                *(f"/projects/{p}/{x}" for x in ("pipeline", "designs", "designs?tab=upload", "cases", "run", "reports", "mapping", "settings", "device"))):
        assert tab.goto(url).ok, url
        assert tab.locator("html").get_attribute("lang") == language
        assert tab.locator("h1").first.is_visible(), url
        assert tab.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, f"{url} is wider than the window"
        assert tab.evaluate("[...document.images].filter(i => i.src && i.complete && !i.naturalWidth && i.offsetParent).length") == 0, f"{url}: a broken picture"


def test_menus(site, tab):
    tab.goto(f"/projects/{site.repo}/pipeline")
    project, language = tab.locator(".project-menu"), tab.locator(".language-menu")
    project.locator("summary").click()
    expect(project.locator(".sheet")).to_be_visible()
    language.locator("summary").click()
    expect(project.locator(".sheet")).to_be_hidden()
    tab.keyboard.press("Escape")
    expect(language.locator(".sheet")).to_be_hidden()
    assert language.locator("summary").evaluate("e => e === document.activeElement")
    language.locator("summary").click()
    language.get_by_text("English").click()
    expect(tab.locator("html")).to_have_attribute("lang", "en")
    expect(tab.locator("nav.pages")).to_contain_text("Run comparison")


# Projects --------------------------------------------------------------------------------------------------------------------------

def test_a_project_is_made_with_its_progress_and_deleted_after_a_question(site, tab, monkeypatch):
    monkeypatch.delenv("FIGMA_TOKEN", raising=False)
    waits = threading.Event()
    answer = site.figma.handle

    def slow(request):
        waits.wait(10)
        return answer(request)
    monkeypatch.setattr(site.figma, "handle", slow)
    tab.goto("/projects/new")
    tab.locator("input[value=figma]").check()
    form = tab.locator("form.for-figma")
    form.locator("[name=title]").fill("Made in the browser")
    form.locator("[name=link]").fill("https://www.figma.com/design/FILE/x")
    if form.locator("[name=token]").count():
        form.locator("[name=token]").fill("figd_test")
    form.locator("button").click()
    working = tab.locator("dialog[data-working]")
    expect(working.locator("li.now")).to_have_attribute("data-step", "read")
    tab.keyboard.press("Escape")
    expect(working).to_be_visible()
    waits.set()
    tab.wait_for_url("**/projects/*/**")
    tab.goto("/projects")
    card = tab.locator("article.project", has_text="Made in the browser")
    card.locator("h2 + button[data-open]").click()
    question = card.locator("dialog")
    expect(question).to_contain_text("Made in the browser")
    question.locator("[data-close]").click()
    expect(question).to_be_hidden()
    card.locator("h2 + button[data-open]").click()
    question.locator("button.danger.solid").click()
    expect(tab.locator("article.project", has_text="Made in the browser")).to_have_count(0)


def test_a_project_that_cannot_be_made_says_why(site, tab):
    tab.goto("/projects/new")
    form = tab.locator("form.for-repo")
    form.locator("[name=repo_dir]").fill(str(site.folder))
    form.locator("[name=link]").fill("https://www.figma.com/design/FILE/x")
    if form.locator("[name=token]").count():
        form.locator("[name=token]").fill("figd_test")
    form.locator("button").click()
    error = tab.locator("[data-working-error]")
    expect(error).to_contain_text("settings.gradle")
    tab.locator("[data-working-close]").click()
    expect(tab.locator("dialog[data-working]")).to_be_hidden()
    tab.route("**/projects", lambda r: r.abort())
    form.locator("button").click()
    expect(error).to_contain_text("Mất kết nối")
    assert len(tab.problems) == 2, tab.problems  # what the browser itself writes about the two failed requests
    tab.problems.clear()


def test_figma_makes_us_wait(site, tab):
    """The steps and the waiting time come from the server."""
    said = iter([{"step": "render"}, {"step": "download", "done": 1, "total": 3, "wait_s": 75}])
    last = {}
    tab.route("**/progress/*", lambda r: r.fulfill(json=last.setdefault("m", {}) or next(said, {"step": "download", "done": 1, "total": 3, "wait_s": 75})))
    tab.route("**/figma-sync", lambda r: None)  # never answers
    tab.goto(f"/projects/{site.repo}/designs?tab=figma")
    tab.locator("#figma [name=link]").fill("https://www.figma.com/design/FILE/x")
    if not token.get(site.store):
        tab.locator("#figma [name=token]").fill("figd_test")
    tab.locator("form[data-busy] button").click()
    tab.locator("form[data-progress] button.primary").click()
    expect(tab.locator("[data-working-wait]")).to_contain_text("1:15")
    expect(tab.locator("li.now [data-count]")).to_have_text("1/3")
    expect(tab.locator("li.done")).to_have_count(2)


def test_screens_inside_a_large_frame_are_chosen(site, tab):
    """A tick on the large frame takes its screens, a size takes every frame of that size."""
    before = site.figma.frames
    site.figma.frames = {"2:1": group("2:1", "2.1", "Climate", 2), "2:2": group("2:2", "2.2", "Media", 3, x=4000)}
    try:
        token.save(site.store, "figd_test")
        p = site.http.post("/projects", data={"name": "large_frames"}).json()["id"]
        tab.goto(f"/projects/{p}/designs?tab=figma")
        tab.locator("#figma [name=link]").fill("https://www.figma.com/design/FILE/x")
        tab.locator("form[data-busy] button").click()
        screens, groups = tab.locator("[data-screen] [name=node]"), tab.locator("[data-all]")
        expect(screens).to_have_count(5)
        expect(tab.locator("[name=node]:checked")).to_have_count(5)
        expect(groups.nth(1)).to_be_checked()
        groups.nth(1).uncheck()
        expect(tab.locator("[name=node]:checked")).to_have_count(2)
        screens.nth(2).check()
        assert groups.nth(1).evaluate("x => x.indeterminate")
        notes = tab.locator('[data-inside="2:1"]')
        notes.click()
        expect(tab.locator('tr[data-parent="2:1"]:visible')).to_have_count(6)
        notes.click()
        expect(tab.locator('tr[data-parent="2:1"]:visible')).to_have_count(2)
        tab.locator("[data-frame-size]").select_option("2700x1900")
        expect(tab.locator("[name=node]:checked")).to_have_count(1)
        tab.locator("[data-frame-size]").select_option("1920x720")
        expect(tab.locator("[name=node]:checked")).to_have_count(5)
        tab.get_by_role("button", name="Tìm sâu hơn").or_(tab.get_by_role("button", name="Look deeper")).first.click()
        expect(tab.locator("[name=node]:checked")).to_have_count(5)
        expect(tab.locator("[data-frame-size]")).to_have_value("1920x720")
        if shot := os.environ.get("UI_MATCH_SHOT"):
            tab.screenshot(path=shot, full_page=True)
    finally:
        site.figma.frames = before


def test_screens_are_chosen_on_the_picture(site, tab):
    """From the link of a new project to its test cases, with clicks on the picture of the design."""
    before = site.figma.frames
    site.figma.frames = {"2:1": group("2:1", "2.1", "Climate", 2), "2:2": layer("2:2", "Sketches", 4000, 0, 3000, 1500, layer("2:3", "Odd", 4100, 100, 1300, 610), layer("2:4", "Popup", 5600, 100, 800, 400))}
    try:
        token.save(site.store, "figd_test")
        tab.goto("/projects/new")
        tab.locator("[name=kind][value=figma]").check()
        form = tab.locator("form.for-figma")
        form.locator("[name=title]").fill("Picked")
        form.locator("[name=link]").fill("https://www.figma.com/design/FILE/x")
        form.locator("button.primary").click()
        first, second = tab.locator('[data-design="2:1"]'), tab.locator('[data-design="2:2"]')
        expect(first.locator(".mark.on")).to_have_count(2)
        expect(first.locator(".mark:visible")).to_have_count(4)  # the two frames beside them, but not the panels in them
        first.locator('[data-mark="2:110"]').scroll_into_view_if_needed()
        at = tab.evaluate("scrollY")
        first.locator('[data-mark="2:110"]').click()
        expect(first.locator("[data-design-count]")).to_have_text("1")
        assert tab.evaluate("scrollY") == at, "the page stays where it is"
        assert not tab.locator('[id="take-2:103"]').is_visible()
        first.locator('[data-mark="2:103"]').click()
        expect(tab.locator('[id="take-2:103"]')).to_be_visible()
        first.locator("[data-design-all='']").click()
        expect(first.locator(".mark.on")).to_have_count(0)
        first.locator("[data-design-all='1']").click()
        expect(first.locator(".mark.on")).to_have_count(2)
        first.locator('[data-mark="2:110"]').click()
        second.locator('[data-mark="2:3"]').click()
        assert not tab.locator('[id="take-2:2"]').is_checked()
        wide = second.locator(".design-paper").bounding_box()["width"]
        second.locator("[data-design-zoom]").last.click()
        assert second.locator(".design-paper").bounding_box()["width"] > wide
        second.locator("[data-design-zoom]").first.click()
        assert abs(second.locator(".design-paper").bounding_box()["width"] - wide) < 2
        expect(tab.locator("[data-chosen]")).to_have_text("(2)")
        tab.locator("form[data-progress] button.primary").click()
        tab.wait_for_url("**/cases")
        assert "odd" in tab.content()
    finally:
        site.figma.frames = before


def test_a_picture_of_a_design_that_fails(site, tab):
    before = site.figma.frames
    site.figma.frames = {"2:1": group("2:1", "2.1", "Climate", 2)}
    tab.route("**/overview?*", lambda r: r.fulfill(status=200, body="nothing", content_type="image/png"))
    try:
        token.save(site.store, "figd_test")
        tab.goto("/projects/new/choose?title=x&link=https://www.figma.com/design/FILE/x")
        expect(tab.locator("[data-design-failed]")).to_be_visible()
        expect(tab.locator(".mark.on")).to_have_count(2)
    finally:
        site.figma.frames = before


def test_a_design_is_uploaded(site, tab):
    tab.goto(f"/projects/{site.repo}/designs?tab=upload")
    file = site.folder / "drawn.png"
    file.write_bytes(png())
    drop = tab.locator("[data-drop]").first
    drop.dispatch_event("dragenter")
    expect(drop).to_have_class(re.compile("over"))
    drop.dispatch_event("dragleave")
    drop.locator("input[type=file]").set_input_files(file)
    expect(drop.locator("[data-filename]")).to_have_text("drawn.png")
    data = tab.evaluate_handle("() => { const d = new DataTransfer(); d.items.add(new File(['x'], 'dropped.png', {type: 'image/png'})); return d; }")
    drop.dispatch_event("drop", {"dataTransfer": data})
    expect(drop.locator("[data-filename]")).to_have_text("dropped.png")


# Pictures -----------------------------------------------------------------------------------------------------------------------------

def test_zoom_and_drag(site, tab):
    tab.goto("/runs/1/screens/1")
    viewer = tab.locator("[data-look]").first
    viewer.locator("[data-zoom=actual]").click()
    larger, smaller = viewer.locator("[data-zoom=in]"), viewer.locator("[data-zoom=out]")
    for want in ("150%", "200%", "300%"):
        larger.click()
        assert zoom(tab) == want
    expect(viewer).to_have_class(re.compile("zoomed"))
    image = viewer.locator(".only-side .zoom").first
    before = image.evaluate("e => e.style.transform")
    box = viewer.locator(".only-side .stage").first.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    tab.mouse.move(x, y)
    tab.mouse.down()
    tab.mouse.move(x + 80, y + 20, steps=4)
    tab.mouse.up()
    after = image.evaluate("e => e.style.transform")
    assert before != after and viewer.get_attribute("data-focus") is None, "the end of a drag is not a click"
    both = viewer.locator(".only-side .zoom").evaluate_all("all => all.map(e => e.style.transform)")
    assert both[0] == both[1], "both pictures show the same place"
    tab.mouse.wheel(60, 0)
    assert image.evaluate("e => e.style.transform") != after
    tab.keyboard.down("Control")
    tab.mouse.wheel(0, 300)
    tab.keyboard.up("Control")
    assert zoom(tab) != "300%"
    viewer.locator("[data-zoom=actual]").click()
    assert zoom(tab) == "100%"
    smaller.click()
    assert zoom(tab) == "75%"
    for _ in range(4):
        smaller.click()
    assert zoom(tab) == "25%"


def test_the_whole_window(site, tab):
    tab.goto("/runs/1/screens/1")
    viewer = tab.locator("[data-look]").first
    viewer.locator("[data-full]").click()
    until(tab, "document.fullscreenElement")
    viewer.locator("[data-full]").click()
    until(tab, "!document.fullscreenElement")


@pytest.fixture(scope="module")
def wide_project(site):
    """A display of 1920x720, as in a car."""
    p = site.http.post("/projects", data={"name": "wide", "title": "Wide"}).json()["id"]
    site.http.post(f"/projects/{p}/designs/upload", data={"screen_id": "home"}, files={"image": ("x.png", png(size=(1920, 720)), "image/png")}).raise_for_status()
    return p


def test_zones_of_a_wide_display(site, tab, wide_project):
    tab.goto(f"/projects/{wide_project}/cases")
    assert zoom(tab) == "100%"
    left, right, whole = (tab.locator(f"[data-zone='{z}']") for z in ("0 50", "50 50", ""))
    part = tab.locator("[data-mini] i")
    right.click()
    assert pressed(right) and not pressed(left) and part.evaluate("e => parseFloat(e.style.left) + parseFloat(e.style.width)") == pytest.approx(100, abs=1)
    left.click()
    assert part.evaluate("e => parseFloat(e.style.left)") == pytest.approx(0, abs=1)
    box = tab.locator("[data-mini]").bounding_box()
    tab.mouse.click(box["x"] + box["width"] - 3, box["y"] + 5)
    assert part.evaluate("e => parseFloat(e.style.left)") > 40
    whole.click()
    assert pressed(whole) and part.evaluate("e => parseFloat(e.style.width)") == pytest.approx(100, abs=1)


# Test cases ----------------------------------------------------------------------------------------------------------------------------

def test_the_list_of_test_cases(site, tab):
    tab.goto("/projects/1/cases")
    rows = tab.locator(".case-names tbody tr")
    expect(rows).to_have_count(4)
    rows.nth(1).locator("a").click()
    expect(tab.locator("tr.on")).to_have_count(1)
    assert "screen=" in tab.url and tab.locator("tr.on a").inner_text() in tab.locator(".case-picture .toolbar").inner_text()
    tab.locator("[data-list]").click()
    expect(tab.locator(".case-list")).to_be_hidden()
    tab.reload()
    expect(tab.locator(".case-list")).to_be_hidden()
    tab.locator("[data-list-show]").click()
    expect(tab.locator(".case-list")).to_be_visible()


def test_a_long_list_can_be_searched(site, tab):
    p = site.http.post("/projects", data={"name": "many"}).json()["id"]
    for i in range(9):
        site.http.post(f"/projects/{p}/designs/upload", data={"screen_id": f"screen_{i}"}, files={"image": ("x.png", png(), "image/png")}).raise_for_status()
    tab.goto(f"/projects/{p}/cases")
    tab.locator("[data-find]").fill("SCREEN_7")
    expect(tab.locator(".case-names tbody tr:visible")).to_have_count(1)


def test_an_element_of_a_test_case(site, tab):
    tab.goto("/projects/1/cases?screen=home_default")
    row, picture = tab.locator("[data-spot]").nth(3), tab.locator("[data-look]")
    n = row.get_attribute("data-spot")
    expect(row).to_be_hidden()  # a long table starts folded
    tab.locator(f"[data-box='{n}']").first.dispatch_event("click")
    expect(row).to_be_visible()
    tab.locator(f"[data-box='{n}']").first.dispatch_event("click")
    row.hover()
    expect(tab.locator(f"[data-box='{n}']")).to_have_class(re.compile(r"\bon\b"))
    row.click()
    expect(picture).to_have_attribute("data-focus", n)
    assert zoom(tab) != "100%"
    row.focus()
    tab.keyboard.press("Enter")
    assert picture.get_attribute("data-focus") is None and zoom(tab) == "100%"
    numbers = tab.locator("[data-numbers]")
    numbers.click()
    assert not pressed(numbers) and tab.locator(".box.ref").first.evaluate("e => getComputedStyle(e).opacity") == "0"


def test_certain_pairs_are_folded_and_still_confirmed(site, tab):
    tab.goto("/projects/1/mapping")
    row, more = tab.locator("[data-row][data-match=sure]").first, tab.locator("[data-show-sure]")
    expect(row).to_be_hidden()
    more.click()
    expect(row).to_be_visible()
    more.click()
    expect(row).to_be_hidden()


def test_pages_used_less_are_in_the_menu(site, tab):
    tab.goto("/projects/1/pipeline")
    menu = tab.locator(".more-menu")
    menu.locator("summary").click()
    menu.locator("a[href$=settings]").click()
    tab.wait_for_url("**/settings")
    expect(menu.locator("summary")).to_have_attribute("aria-current", "page")
    field = tab.locator("details.advanced input").first
    expect(field).to_be_hidden()
    expect(tab.locator("[name=pass_percent]")).to_be_visible()


def test_notes_and_approval_of_a_test_case(site, tab):
    root = make_repo(site.folder / "new", implemented=False)
    file = root / "ui-match/screens.yaml"
    file.write_text(file.read_text(encoding="utf-8").replace("project: climate", "project: new"), encoding="utf-8")
    p = site.http.post("/projects", data={"repo_dir": str(root)}).json()["id"]
    site.http.post(f"/projects/{p}/designs/figma-sync", data={"file_key": "FILE", "node": "1:1", "screen_1:1": "climate_default"}).raise_for_status()
    tab.goto(f"/projects/{p}/cases")
    ok, note = tab.locator("[data-ok]"), tab.locator("textarea[name=note_]")
    no = tab.locator("[data-approve] [value=no]")
    expect(ok).to_be_in_viewport()  # without scrolling
    tab.locator("[data-approve] [name=by]").fill("An")
    no.click()
    tab.locator("#reject [data-many=noted]").click()
    assert tab.locator("#reject textarea").evaluate("e => e.matches(':invalid')"), "what is wrong has to be said"
    tab.locator("#reject [data-close]").click()
    note.fill("The button is missing")
    expect(ok).to_be_disabled()
    asked = []
    tab.on("dialog", lambda d: (asked.append(d.type), d.dismiss()))
    tab.locator("nav.pages a").first.click(no_wait_after=True)
    tab.wait_for_timeout(300)
    assert asked == ["beforeunload"], "what was typed is not lost by a click"
    no.click()
    expect(tab.locator("textarea[name=note_]")).to_have_value("The button is missing")
    tab.locator("textarea[name=note_]").fill("")
    expect(tab.locator("[data-approve] [name=by]")).to_have_value("An")
    tab.locator("[data-ok]").click()
    expect(tab.locator(".case-detail .verdict.PASS")).to_contain_text("An")


# Reports -------------------------------------------------------------------------------------------------------------------------------------

def test_two_pictures_on_each_other(site, tab):
    tab.goto("/runs/1/screens/1")
    viewer = tab.locator("[data-viewer]")
    viewer.locator("[data-set-mode=overlay]").click()
    top, hide, marks = viewer.locator("[data-top]"), viewer.locator("[data-hide-device]"), viewer.locator("[data-marks]")
    expect(viewer.locator("figure.only-side").first).to_be_hidden()
    expect(top).to_be_visible()
    hide.click()
    expect(top).to_be_hidden()
    viewer.locator("[data-opacity]").fill("80")
    assert top.evaluate("e => [e.style.opacity, getComputedStyle(e).visibility]") == ["0.8", "visible"] and not pressed(hide)
    assert viewer.locator("svg.marks rect").count() > 0
    marks.click()
    expect(viewer.locator("svg.marks")).to_be_hidden()
    viewer.locator("[data-set-mode=diff]").click()
    expect(viewer.locator("figure.only-diff img")).to_be_visible()


def test_filters_of_the_report(site, tab):
    tab.goto("/runs/2/screens/5")
    for tone in ("high", "good"):
        chip, boxes = tab.locator(f"[data-tone={tone}]"), tab.locator(f".only-side .box.{tone}")
        count = int(chip.locator("b").inner_text())
        assert 0 < count and boxes.first.is_visible()
        chip.click()
        assert not pressed(chip) and not boxes.first.is_visible()
        expect(tab.locator(f"details[data-key$='-{tone}']")).to_be_hidden()
        chip.click()
        assert boxes.first.is_visible()
    green = tab.locator(".only-side .box.good i").first.evaluate("e => getComputedStyle(e).backgroundColor")
    red = tab.locator(".only-side .box.high i").first.evaluate("e => getComputedStyle(e).backgroundColor")
    assert green != red


def test_differences_with_one_cause_are_one_line(site, tab):
    tab.goto("/runs/1/screens/1")
    cause = tab.locator("details.cause:visible").first
    inside = cause.locator(".finding")
    assert inside.count() > 1 and not inside.first.is_visible()
    assert str(inside.count()) in cause.locator("summary .count").inner_text()
    # Its number in the picture opens the line, and the group that the line is in.
    id = inside.first.get_attribute("data-finding")
    tab.locator("details[data-fold=group]").evaluate_all("all => all.forEach(d => { d.open = false; })")
    tab.locator(f".only-side .box[data-focus-finding='{id}']").first.evaluate("e => e.click()")
    expect(inside.first).to_be_visible()


def test_details_of_a_difference(site, tab):
    tab.goto("/runs/1/screens/1")
    tab.locator("details.cause:visible > summary").first.click()
    finding = tab.locator(".finding:has([data-closer]):visible").first
    button = finding.locator("[data-closer]")
    button.click()
    view = finding.locator("[data-closer-view]")
    expect(view.locator("figure")).to_have_count(3)
    assert view.locator("img").evaluate_all("all => all.every(i => i.src)")
    for mark in view.locator(".mark.device, .mark.design").all():
        assert mark.evaluate("e => getComputedStyle(e).backgroundColor") == "rgba(0, 0, 0, 0)", "a frame must not cover the picture"
    view.locator("[data-hide-device]").click()
    expect(view.locator("[data-top]")).to_be_hidden()
    tab.reload()
    expect(finding.locator("[data-closer-view]")).to_be_visible()
    button.click()
    expect(finding.locator("[data-closer-view]")).to_be_hidden()
    button.click()
    expect(finding.locator("[data-closer-view]")).to_be_visible()


def test_a_number_leads_to_the_element(site, tab):
    tab.goto("/runs/2/screens/5")
    viewer = tab.locator("[data-viewer]")
    box = viewer.locator(".only-side .box.good").first
    id = box.get_attribute("data-focus-finding")
    tab.locator("details[data-key$='-good']").evaluate("e => { e.open = false; }")
    box.evaluate("e => e.click()")
    expect(viewer).to_have_attribute("data-focus", id)
    expect(tab.locator(f"#finding-{id}")).to_be_visible()
    box.evaluate("e => e.click()")
    assert viewer.get_attribute("data-focus") is None
    box.evaluate("e => e.click()")
    viewer.locator("[data-zoom=actual]").click()
    fit = viewer.locator("[data-zoom=fit]")
    if fit.count():
        fit.click()
        assert viewer.get_attribute("data-focus") is None


def test_groups_open_and_close(site, tab):
    tab.goto("/runs/1/screens/1")
    tab.locator("[data-fold-all=close]").first.click()
    kind = tab.locator("[data-fold-all=close]").first.get_attribute("data-kind")
    groups = tab.locator(f"details[data-fold='{kind}']")
    assert groups.evaluate_all("all => all.filter(d => d.open).length") == 0
    tab.reload()
    assert groups.evaluate_all("all => all.filter(d => d.open).length") == 0, "a reload keeps it"
    tab.evaluate("dispatchEvent(new Event('beforeprint'))")
    assert tab.locator("details[data-fold]:not([open])").count() == 0, "paper cannot be opened"
    tab.evaluate("dispatchEvent(new Event('afterprint'))")
    assert groups.evaluate_all("all => all.filter(d => d.open).length") == 0
    id = groups.first.get_attribute("id")
    if id:
        tab.evaluate("id => { location.hash = id; }", id)
        expect(groups.first).to_have_attribute("open", "")


def test_several_findings_at_once(site, tab):
    tab.goto("/runs/1/screens/3")
    bar, ticks, shown = tab.locator("[data-chosen]"), tab.locator("[data-tick]"), tab.locator(".finding:visible").count()
    expect(bar).to_be_hidden()
    group = tab.locator("summary [data-tick-all]").first
    group.check()
    expect(bar).to_be_visible()
    expect(tab.locator(".finding:visible")).to_have_count(shown)  # a tick does not open or close the group
    tab.locator("label [data-tick-all]").check()
    assert all(t.is_checked() for t in ticks.all()) and ticks.count() > 1
    expect(bar).to_contain_text(f"Đã chọn {ticks.count()} lỗi")
    tab.locator("[data-reviewer]").fill("An")
    with tab.expect_navigation():
        bar.locator("[data-review=bug]").click()
    expect(bar).to_be_hidden()
    assert tab.locator(".finding .reviewed").count() == ticks.count()


def test_a_decision_needs_a_name_and_a_reason(site, tab):
    tab.goto("/runs/1/screens/2")
    finding = tab.locator(".finding:visible").first
    name = "#" + finding.get_attribute("id")
    press = lambda status: tab.locator(f"{name} [data-review={status}]").click()  # noqa: E731
    press("bug")
    assert tab.locator("[data-reviewer]").evaluate("e => e.matches(':invalid')")
    tab.locator("[data-reviewer]").fill("An")
    with tab.expect_navigation():
        press("bug")
    expect(tab.locator(f"{name} .reviewed")).to_contain_text("An")
    press("accepted")
    tab.locator("dialog[open] button[value=cancel]").click()
    expect(tab.locator("dialog[open]")).to_have_count(0)
    press("accepted")
    tab.locator("dialog[open] input").fill("Agreed with the designer")
    with tab.expect_navigation():
        tab.locator("dialog[open] button[value=ok]").click()
    with site.store.session() as s:
        f = s.get(Finding, int(name.rpartition("-")[2]))
        assert (f.status, f.reviewer, f.reason) == ("accepted", "An", "Agreed with the designer")
    tab.evaluate("name => { for (let d = document.querySelector(name); d; d = d.parentElement?.closest('details')) d.open = true; }", name)
    with tab.expect_navigation():
        press("accepted")  # takes it back
    with site.store.session() as s:
        assert s.get(Finding, f.id).status == "open"
    tab.route("**/findings/*", lambda r: r.abort())
    tab.evaluate("name => { for (let d = document.querySelector(name); d; d = d.parentElement?.closest('details')) d.open = true; }", name)


# Match elements -------------------------------------------------------------------------------------------------------------------------------

def test_matched_elements(site, tab):
    tab.goto("/projects/1/mapping")
    tab.locator("select[name=screen]").select_option("sunroof_open")
    tab.wait_for_url("**screen=sunroof_open**")
    tab.goto(f"/projects/{site.repo}/mapping")
    rows, boxes = tab.locator("[data-row]"), tab.locator(".only-side [data-pair]:visible")
    all_rows = rows.count()
    fail = tab.locator("[data-filter=result][data-value=FAIL]")
    passed = tab.locator("[data-filter=result][data-value=PASS]")
    passed.click()
    assert tab.locator("[data-row]:visible").count() == int(fail.locator("b").inner_text()) < all_rows
    expect(tab.locator("[data-hidden-rows]")).to_be_visible()
    fail.click()
    assert tab.locator("[data-row]:visible").count() == all_rows, "with no result chosen the results do not filter"
    for chip in tab.locator("[data-filter=match]").all():
        chip.click()
    assert boxes.count() == 0
    for chip in tab.locator("[data-filter]").all():
        chip.click()
    assert tab.locator("[data-row]:visible").count() == all_rows
    rows.nth(2).locator("b").first.click()
    expect(tab.locator("[data-pair='2'].on").first).to_be_visible()
    assert zoom(tab) != "100%"
    tab.locator("[data-zoom=actual]").click()
    boxes.first.evaluate("e => e.click()")
    expect(tab.locator("tr.on")).to_have_count(1)
    tab.locator("[data-set-mode=overlay]").click()
    expect(tab.locator("figure.only-overlay")).to_be_visible()


def test_one_tick_for_a_whole_column(site, tab):
    tab.goto(f"/projects/{site.repo}/mapping")
    every, boxes = tab.locator("[data-column=dynamic]"), tab.locator("[data-row] [name=dynamic]")
    count = lambda: sum(b.is_checked() for b in boxes.all())  # noqa: E731
    every.check()
    assert count() == boxes.count() > 1
    boxes.first.uncheck()
    assert every.evaluate("e => e.indeterminate")
    every.check()
    every.uncheck()
    assert count() == 0


def test_a_mask_is_drawn_and_saved(site, tab):
    tab.goto(f"/projects/{site.repo}/mapping")
    draw = tab.locator("[data-draw]")

    def drag(dx, dy):
        draw.click()
        box = tab.locator("[data-mask-stage]").bounding_box()
        x, y = box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.6
        tab.mouse.move(x, y)
        tab.mouse.down()
        tab.mouse.move(x + dx, y + dy, steps=3)
        tab.mouse.up()
        assert not pressed(draw)
    drag(1, 1)
    expect(tab.locator("[data-mask]")).to_have_count(0)
    drag(60, 40)
    expect(tab.locator("[data-mask]")).to_have_count(1)
    tab.locator("[data-mask]").click()
    expect(tab.locator("[data-mask]")).to_have_count(0)
    drag(60, 40)
    tab.locator("[data-save]").click()
    assert tab.locator("[data-by]").evaluate("e => e.matches(':invalid')")
    tab.locator("[data-by]").fill("An")
    with tab.expect_navigation():
        tab.locator("[data-save]").click()
    expect(tab.locator("[data-mask]")).to_have_count(1)
    tab.route("**/mappings", lambda r: r.abort())
    tab.locator("[data-save]").click()
    expect(tab.locator("[data-status]")).to_contain_text("Không lưu được")
    tab.problems.clear()


# Runs ----------------------------------------------------------------------------------------------------------------------------------------------

def test_a_run_shows_its_progress_and_every_page_says_so(site, tab):
    site.phone.hold.clear()
    try:
        tab.goto(f"/projects/{site.repo}/run?where=device")
        tab.locator("input[name=build]").check()
        tab.locator("form .primary.large").click()
        tab.wait_for_url("**/runs/*")
        run = tab.url
        expect(tab.locator("[data-log]")).to_contain_text("chạy com.example")
        expect(tab.locator("[data-live-lock]")).to_be_visible()
        assert tab.locator("[data-live-key=home]").is_disabled()
        blue = tab.locator(".bar [data-progress]").evaluate("e => getComputedStyle(e).backgroundColor").strip("rgb()").split(", ")
        assert int(blue[2]) > int(blue[0]) + 40
        tab.goto("/")
        expect(tab.locator("[data-running]")).to_contain_text("climate", ignore_case=True)
    finally:
        site.phone.hold.set()
    tab.goto(run)
    expect(tab.locator("[data-report]")).to_be_visible()
    site.jobs.wait()
    tab.goto("/")  # the result stays there for a minute
    note = tab.locator(f"[data-running] a[href='/runs/{run.rsplit('/', 1)[1]}/report']")
    expect(note).to_be_visible()
    expect(note.locator("i")).to_have_count(0)


def test_where_a_run_works_is_chosen(site, tab):
    tab.goto(f"/projects/{site.repo}/run")
    devices = tab.locator(".on-device")
    expect(devices).to_be_hidden()
    tab.locator("[name=kind]").check()  # a last check works here too
    expect(devices).to_be_hidden()
    tab.locator("[name=where][value=device]").check()
    expect(devices).to_be_visible()


def test_a_run_is_stopped(site, tab):
    site.phone.hold.clear()
    try:
        tab.goto(f"/projects/{site.repo}/run?where=device")
        tab.locator("form .primary.large").click()
        expect(tab.locator("[data-log]")).to_contain_text("chạy com.example")
        with tab.expect_response("**/cancel"):
            tab.locator("[data-run-actions] .danger").click()
        tab.wait_for_timeout(200)
        with site.store.session() as s:
            assert s.get(Run, int(tab.url.rpartition("/")[2])).cancel
    finally:
        site.phone.hold.set()
        site.jobs.wait()


# The device ------------------------------------------------------------------------------------------------------------------------------------------

def live(site, tab):
    tab.goto(f"/projects/{site.repo}/device")
    box = tab.locator("[data-live]")
    expect(box).to_have_attribute("data-state", "live")
    until(tab, "document.querySelector('[data-live] img').naturalWidth > 0")
    return box


def sent(kind):
    end = time.time() + 5
    while time.time() < end:
        if found := [m for m in FakeScreen.sent if m[0] == kind]:
            return found
        time.sleep(0.05)
    raise AssertionError(f"no {kind} in {FakeScreen.sent}")


def test_the_device_is_controlled_from_the_page(site, tab):
    box = live(site, tab)
    stage = box.locator(".live-stage")
    r = stage.bounding_box()
    assert r["width"] / r["height"] == pytest.approx(1920 / 720, rel=0.02)
    tab.mouse.move(r["x"] + 50, r["y"] + 50)
    tab.mouse.down()
    tab.mouse.move(r["x"] + 90, r["y"] + 60, steps=3)
    tab.wait_for_timeout(100)
    tab.mouse.up()
    sent("touch")
    tab.wait_for_timeout(200)
    assert [a for t, a in FakeScreen.sent if t == "touch"][0] == 0 and [a for t, a in FakeScreen.sent if t == "touch"][-1] == 1
    stage.focus()
    tab.mouse.wheel(0, 100)
    sent("scroll")
    tab.keyboard.type("a")
    sent("text")
    tab.keyboard.press("Enter")
    sent("key")
    box.locator("[data-live-key=home]").click()
    stage.click(button="right", position={"x": 20, "y": 20})
    tab.wait_for_timeout(200)
    assert len(sent("key")) == 3
    box.locator("[data-live-full]").click()
    until(tab, "document.fullscreenElement")
    box.locator("[data-live-full]").click()
    until(tab, "!document.fullscreenElement")


def test_the_choice_of_quality_is_remembered(site, tab):
    box = live(site, tab)
    sharp, smooth = box.locator("[data-live-quality=sharp]"), box.locator("[data-live-quality=smooth]")
    other = smooth if pressed(sharp) else sharp
    expect(box.locator("[data-live-text]")).to_contain_text("ảnh")  # pictures instead of video are slow, and the page says why
    other.click()
    expect(other).to_have_attribute("aria-pressed", "true")
    tab.reload()
    expect(other).to_have_attribute("aria-pressed", "true")


def test_the_page_connects_again(site, tab):
    from ui_match.services import live as service
    FakeScreen.script = [service.NotReady("offline")]
    tab.goto(f"/projects/{site.repo}/device")
    expect(tab.locator("[data-live]")).to_have_attribute("data-state", "live", timeout=15000)


def test_the_list_of_devices(site, tab):
    live(site, tab)
    menu = tab.locator(".device-menu")
    expect(menu.locator("summary")).to_contain_text("Pi 4")
    menu.locator("summary").click()
    expect(menu.locator("#picker button")).to_have_count(2)
    tab.keyboard.press("Escape")
    expect(menu.locator("#picker")).to_be_hidden()
    menu.locator("summary").click()
    menu.locator("#picker button", has_text="Galaxy").click()
    expect(menu.locator("summary")).to_contain_text("Galaxy")
    tab.wait_for_load_state()  # the buttons do nothing before the script of the new page runs
    tab.locator("[data-open=manage]").click()
    dialog = tab.locator("#manage")
    expect(dialog).to_contain_text("1080 × 2400 px")
    dialog.locator("details[open] .sure summary").click()
    dialog.locator("details[open] .sure button.solid").click()
    expect(menu.locator("summary")).to_contain_text("Pi 4")
    tab.wait_for_load_state()
    tab.locator("[data-open=manage]").click()
    dialog.get_by_role("button", name="Thêm lại").click()
    tab.locator(".device-menu summary").click()
    expect(menu.locator("#picker button")).to_have_count(2)
    menu.locator("#picker button", has_text="Pi 4").click()
    expect(menu.locator("summary")).to_contain_text("Pi 4")


def test_a_new_device_appears_by_itself(site, tab):
    live(site, tab)
    site.here["10.0.0.9:5555"] = lambda: device.DeviceInfo("10.0.0.9:5555", "Bench", 1920, 720, 160, "B", [], "14")
    try:
        expect(tab.locator("#picker button")).to_have_count(3, timeout=9000)
    finally:
        del site.here["10.0.0.9:5555"]


def test_the_menu_of_devices_fits_a_small_window(site, tab):
    tab.set_viewport_size({"width": 420, "height": 800})
    live(site, tab)
    tab.locator(".device-menu summary").click()
    r = tab.locator("#picker").bounding_box()
    assert r["x"] >= 0 and r["x"] + r["width"] <= 420


def test_a_picture_is_taken_for_a_screen(site, tab):
    live(site, tab)
    tab.locator("form[hx-post$=captures] button").click()
    expect(tab.locator("#shot img").first).to_be_visible()


def test_the_page_says_that_ui_match_was_closed(tmp_path, chromium):
    """Both ends come back by themselves: here the server is stopped and started again."""
    def app():
        phone = Pi()
        return create_app(Store(tmp_path), list_devices=lambda: [phone.info()], list_serials=lambda: ["fake"], device_factory=phone, live_screen=FakeScreen)
    FakeScreen.script = []
    server = serve(app())
    httpx.post(f"{server.url}/projects", data={"name": "avn"})
    page = chromium.new_page()
    page.goto(f"{server.url}/projects/1/device")
    box = page.locator("[data-live]")
    expect(box).to_have_attribute("data-state", "live")
    server.stop()
    expect(box).to_have_attribute("data-state", "offline")
    expect(box.locator("[data-live-veil]")).to_contain_text("UI Match")
    server = serve(app(), int(server.url.rpartition(":")[2]))
    expect(box).to_have_attribute("data-state", "live", timeout=15000)
    page.close()
    server.stop()


# The report as a file --------------------------------------------------------------------------------------------------------------------------------

def test_the_downloaded_report_needs_no_server(site, tab, tmp_path):
    file = tmp_path / "report.html"
    file.write_bytes(site.http.get("/runs/1/export?format=html").content)
    tab.goto(file.as_uri())
    assert tab.locator("[data-viewer], details").count() > 0
    assert tab.evaluate("[...document.images].filter(i => i.src && i.complete && !i.naturalWidth && i.offsetParent).length") == 0


CLIP = base64.b64decode("""
AAAAAQkQAAAAAWdCwAymEQwv5cBEAAADAAQAAAMAUDxQqEYAAAABaMhCATSyAAABZYiCB/kxQABCRngqB1cQnEAARv/Ig/DXm6rwLEBBEQYFjfZbgSC0WewcdVIE03iJxQAY4BjgACBBPg5PiCUQAC
Fnh8UaVHsUAAQro4AAhTxwAD08PA4X4glEAAjz6v/n+k40z3rrvAoQEEFxgRDj6SOIC9sS1oTTmFecIwdLgxcGAASTwyL1UIuFoJjf//ugH78GKuW/h/gr6wJIQSQDB/EFSz3/T09PT08zD79hMLAm
Gnh7Py3fD883os0cMHGiABE/Gpe28LMjf+9/ngXWF25hKxth4iXNdQVxTDHv5rjh/9giCr8aMTTPeZy9ldPM5uyn//EMLYIhreb5eNbm+Xhqeb+NbMzr0xpKf4/H+DAmbNahmDgcBgQ2m3g25ZMy/F
qEwiUGjhAk9IZ+B7FL4rNgHicJYfBiKWUSl+VnLJmXONUf8MCgOAAagztNuHmFLDkZpfhdEDT37bf+DooRZB/hZl8WqgZxFRdLv+HwBx4cFZ+XAOAIvA9gNI5YdIcvwYlLJcv+AYPD9ffe/viIoYT5
1/Bs5f6hgH+gVUDOXvMhZl+McZ/8N07UXeuH4DiBkDZyyty/LUKp9sQgH/BZ0oNmEjLq28AONUQ9pm5f4tYHx5TT/iJhQAGNADEQAOdHBwW4hOIAAjYnTP7UwVQyBgkJQBDhp98BLaYqPf5IGUSA8a
AFDAABAaR1BwvxBKIABC2qmQ8B2YABJgwAAQQ0NACjqDgAR+IC0QAAsDzrYhmOCSZO39/+GADLCRgBEQ+PvAJ3SIK9twXD4OCnB7AwAGizoaUgnXgAAAABCTAAAAFBmhwP8kRVi8//AW3HAJFB5KfP
oi/gxK5lErn8h2H/A/Z/iKtceCHd4Iw898U5+z9nfqpV+1/9aVeqVepkqHjdUUyvq31aupU8R4qoMA8vViF/l+IiP7EcSIrGVAAAAAEJMAAAAUGaKgP8vASH/CKtwnq+I/P2d4k7496Jf1r3i+8mCb
rqX9Aoz8qmRV8+pdLv9byqNp4JqvpwwVdj9UyrwVe1Ks/Uqf+CfWDANK1/4JcsAAAAAQkwAAABQZo7A/w8fnw1rtB5Kuq6VfUy/LPMlsu/8Na9ffa+/UYp+vknCVV9c0AAAAABCTAAAAFBmkkA/w9U
Kz6oFUX58Sr0zby9f+qVdVv+pk/W7oHXVdhkflxJfbHZfqv+lLv19+cUVc2m38nCFX9/fLAAAAABCTAAAAFBmllA/wS4NP4ZDW01AYo23/L3/4c3dzIq82p/BV/UbUfoYZGXBNVKvq3503y6Xf6lT9
Sp+CTWviaT+EKrkgAAAAEJMAAAAUGaaYD/DJ+N9Amz68HlY56rl+ta8FxVKnhr+kmV4Jv+vz8/ptT/4eq80ob9QhV8kAAAAAEJMAAAAUGaecD/BLg+oFTfqlS8+pdLv/zzJLrf9dhr4e/nt8ut/1Kr
9Sp+pU1z6+Jpg37hCpO78AAAAAEJMAAAAUGaiIA7wyfjngu6Mdv0HjJQRoGt/IbU2829epUZL16l1qVfPyz/PyyeAAAAAQkwAAABQZqYkDfDx+I9AmoxRN1t4Kq1fqVX6lRfB9WSM3DE8A==
""")  # ten small pictures of H.264, made with the test pattern of ffmpeg


def test_video_over_the_websocket_when_udp_is_blocked(site, chromium, monkeypatch):
    """As in a container: WebRTC never connects. The same page then plays the video that comes over its WebSocket."""
    async def packets(self):
        yield "size", struct.pack(">ii", 192, 72)
        for i, x in enumerate(CLIP.split(b"\0\0\0\1\x09")[1:]):
            yield "delta" if i else "key", b"\0\0\0\1\x09" + x
            await asyncio.sleep(0.05)
        await asyncio.sleep(60)
    monkeypatch.setattr(FakeScreen, "packets", packets)
    page = chromium.new_page()
    if not page.evaluate("MediaSource.isTypeSupported('video/mp4; codecs=\"avc1.42E01E\"')"):
        page.close()
        pytest.skip("This Chromium has no H.264.")
    problems = []
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.add_init_script("RTCRtpReceiver.getCapabilities = () => ({ codecs: [{ mimeType: 'video/H264', clockRate: 90000, sdpFmtpLine: 'packetization-mode=1' }] });"
                         "RTCRtpTransceiver.prototype.setCodecPreferences = () => {}; RTCPeerConnection.prototype.setRemoteDescription = async () => {};")
    try:
        for wait in (8, 2):  # the second time the page knows it, and does not try WebRTC first
            page.goto(f"{site.url}/projects/{site.repo}/device")
            expect(page.locator("[data-live-text]")).to_contain_text("WebSocket", timeout=wait * 1000)
            until(page, "document.querySelector('[data-live] video').videoWidth === 192")
            until(page, "document.querySelector('[data-live] video').currentTime > 0.045")  # the last picture
            assert not page.locator("[data-live] img").is_visible()
        assert problems == []
    finally:
        page.close()


def test_a_video_that_does_not_play_becomes_pictures(site, chromium):
    """The fake device sends no real video, so nothing appears."""
    page = chromium.new_page()
    page.add_init_script("RTCRtpReceiver.getCapabilities = () => ({ codecs: [{ mimeType: 'video/H264', clockRate: 90000, sdpFmtpLine: 'packetization-mode=1' }] });"
                         "RTCRtpTransceiver.prototype.setCodecPreferences = () => {}; RTCPeerConnection.prototype.setRemoteDescription = async () => {};")
    page.goto(f"{site.url}/projects/{site.repo}/device")
    expect(page.locator("[data-live] video")).to_be_visible()
    expect(page.locator("[data-live] img")).to_be_visible(timeout=15000)
    page.close()


def test_a_device_with_two_displays(site, tab, monkeypatch):
    from ui_match.services import live as service
    monkeypatch.setattr(service, "displays", lambda _: [{"id": 0, "name": "Built-in"}, {"id": 2, "name": "Cluster"}])
    live(site, tab)
    choice = tab.locator("[data-live-display]")
    choice.select_option("2")
    expect(tab.locator("[data-live]")).to_have_attribute("data-state", "live")
    assert choice.input_value() == "2"


def test_a_box_is_drawn_around_a_screen(site, tab):
    """An item with a title and two screens that are no layers: one flat picture."""
    before, images = site.figma.frames, site.figma.images
    im = Image.new("RGB", (2600, 2000), "white")
    pen = ImageDraw.Draw(im)
    for y in (500, 1200):
        pen.rectangle((300, y, 1259, y + 359), fill="black")
        pen.rectangle((300, y, 1259, y + 40), fill="blue")  # a bar inside it has clear edges too
    out = io.BytesIO()
    im.save(out, "PNG")
    site.figma.frames = {"5:0": layer("5:0", "Seat R2.4", 0, 0, 2600, 2000, words("5:1", "Ghế sưởi", 300, 440, 300, 40))}
    site.figma.images = {"5:0": out.getvalue()}
    try:
        token.save(site.store, "figd_test")
        tab.goto("/projects/new/choose?title=Drawn&link=https://www.figma.com/design/FILE/x")
        paper = tab.locator(".design-paper")
        until(tab, "document.querySelector('[data-design-image]')?.naturalWidth > 0")
        assert not tab.locator('[id="take-5:0"]').is_checked(), "not all of it"
        for y in (500, 1200):
            tab.locator(".design-view").evaluate("(e, y) => { const p = e.firstElementChild; e.scrollTop = y / 2000 * p.offsetHeight - 40; }", y)
            at = paper.bounding_box()
            k = at["width"] / 2600
            tab.mouse.move(at["x"] + 300 * k - 4, at["y"] + y * k + 3)
            tab.mouse.down()
            tab.mouse.move(at["x"] + 700 * k, at["y"] + (y + 100) * k)
            tab.mouse.move(at["x"] + 1260 * k + 5, at["y"] + (y + 360) * k - 2)
            tab.mouse.up()
        rows = tab.locator("tr[data-drawn]")
        expect(rows).to_have_count(2)
        assert rows.first.locator("[data-of=screen]").input_value() == "ghe_suoi"
        x, y, w, h = map(float, rows.first.locator("[name=node]").input_value().split("@")[1].split("=")[0].split(","))
        assert abs(x - 300) < 1.5 and abs(y - 500) < 1.5 and abs(w - 960) < 2 and abs(h - 360) < 2, (x, y, w, h)
        rows.last.locator("[data-undraw]").click()
        expect(tab.locator(".mark.drawn")).to_have_count(1)
        tab.locator("form[data-progress] button.primary").click()
        tab.wait_for_url("**/cases")
        assert "ghe_suoi" in tab.content() and "1920 × 720" in tab.content()
        tab.goto(tab.url.replace("/cases", "/designs?tab=figma"))
        tab.locator("#figma [name=link]").fill("https://www.figma.com/design/FILE/x")
        tab.locator("#figma form[data-busy] button").click()
        expect(tab.locator(".mark.drawn.on")).to_have_count(1)  # it is still there the next time
    finally:
        site.figma.frames, site.figma.images = before, images


# ---- The Figma plugin -------------------------------------------------------------------------------------

FIGMA = """
const layers = LAYERS, all = {}, stored = {};
for (const x of layers) {
  const box = x.absoluteBoundingBox;
  all[x.id] = { id: x.id, name: x.name, type: x.type, width: box.width, height: box.height, absoluteBoundingBox: box, children: [],
    exportAsync: async (o) => o.format === "JSON_REST_V1" ? { document: x } : (window.scales = [...(window.scales || []), o.constraint.value], Uint8Array.from(atob(PNG), (c) => c.charCodeAt(0))) };
}
const heard = {};
const figma = window.figma = {
  fileKey: KEY, root: { name: "AVN / R2.4" }, currentPage: { selection: [] }, viewport: { scrollAndZoomIntoView: (n) => { window.seen = n[0].id; } },
  clientStorage: { getAsync: async (k) => stored[k], setAsync: async (k, v) => { stored[k] = v; } },
  getNodeByIdAsync: async (id) => all[id] || null, on: (what, f) => { heard[what] = f; }, showUI() {},
  ui: { postMessage: (m) => document.querySelector("iframe").contentWindow.postMessage({ pluginMessage: m }, "*") },
};
window.select = (...ids) => { figma.currentPage.selection = ids.map((i) => all[i]); heard.selectionchange(); };
window.addEventListener("message", (e) => figma.ui.onmessage(e.data.pluginMessage));
"""


@pytest.mark.parametrize("key", ["FILE", None])
def test_the_plugin_makes_a_file_that_the_app_takes(site, chromium, tmp_path, key):
    from ui_match.services import exported
    second = {**figma_frame(node_id="7:2"), "name": "Seats"}
    for x in [second, *second["children"]]:
        x["absoluteBoundingBox"] = {**x["absoluteBoundingBox"], "y": x["absoluteBoundingBox"]["y"] + 900}
    fake = FIGMA.replace("LAYERS", json.dumps([figma_frame(node_id="7:1"), second, words("7:3", "Title", 0, 0)])).replace("PNG", json.dumps(base64.b64encode(png(scale=2)).decode()))
    page = chromium.new_page(accept_downloads=True, locale="en-US")
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.goto("about:blank")
    page.evaluate("(html) => { const f = document.createElement('iframe'); f.style = 'width:380px;height:560px'; f.srcdoc = html; document.body.append(f); return new Promise((r) => { f.onload = r; }); }",
                  "<p>")
    page.add_script_tag(content=fake.replace("KEY", json.dumps(key) if key else "undefined") + "\nconst __html__ = '';\n" + (exported.PLUGIN / "code.js").read_text(encoding="utf-8"))
    page.evaluate("(html) => { document.querySelector('iframe').srcdoc = html; }", (exported.PLUGIN / "ui.html").read_text(encoding="utf-8"))
    ui = page.frame_locator("iframe")
    expect(ui.locator("#add")).to_be_disabled()
    expect(ui.locator("#save")).to_be_disabled()
    page.evaluate("select('7:3')")
    expect(ui.locator("#add")).to_be_disabled()  # a text is no screen
    page.evaluate("select('7:2', '7:1')")
    ui.locator("#add").click()
    names = ui.locator("li input")
    expect(names).to_have_count(2)
    expect(names.first).to_have_value("Climate")  # from the top of the design, not in the order of the clicks
    ui.locator("#add").click()
    expect(names).to_have_count(2)
    names.nth(1).fill("Seats / Heating")
    names.nth(1).blur()
    ui.locator("li button").nth(2).click()
    page.wait_for_function("window.seen === '7:2'")
    ui.locator("#size").select_option("1280x720")
    if not key:  # Figma gives the key only to a private plugin
        ui.locator("#save").click()
        expect(ui.locator("#note")).to_have_class("bad")
        ui.locator("#link").fill("https://www.figma.com/design/FILE/avn?node-id=1-2")
    else:
        expect(ui.locator("#link-row")).to_be_hidden()
    with page.expect_download() as got:
        ui.locator("#save").click()
    assert got.value.suggested_filename == "AVN_R2_4.uimatch.json"
    file = tmp_path / "avn.uimatch.json"
    got.value.save_as(file)
    made = exported.Exported(file.read_bytes())
    assert made.key == "FILE" and [(f["node_id"], f["name"]) for f in made.frames] == [("7:1", "Climate"), ("7:2", "Seats / Heating")]
    assert page.evaluate("scales") == [2, 2] and not problems
    page.screenshot(path=str(tmp_path / "plugin.png"))
    # And into the app.
    page.goto(f"{site.url}/projects/new")
    page.locator("input[value=figma]").check()
    form = page.locator("form.for-figma")
    form.locator("[name=title]").fill(f"From the plugin {key}")
    form.locator("[name=design]").set_input_files(file)
    form.locator("button").click()
    page.wait_for_url("**/cases")
    expect(page.locator("main")).to_contain_text("seats_heating")
    page.close()


def test_removing_a_screen_that_is_not_needed(site, tab, tmp_path):
    from test_exported import file_of, new_app
    root = new_app(tmp_path)
    (tmp_path / "x.uimatch.json").write_bytes(file_of(figma_frame(node_id="7:1"), figma_frame(node_id="7:2"), names={"7:2": "Notes"}))
    tab.goto("/projects/new")
    form = tab.locator("form.for-repo")
    form.locator("[name=repo_dir]").fill(str(root))
    form.locator("[name=design]").set_input_files(tmp_path / "x.uimatch.json")
    form.locator("button.primary").click()
    tab.wait_for_url("**/cases")
    tab.locator(".case-names a", has_text="notes").click()
    tab.wait_for_url("**/cases?screen=notes")
    no, question = tab.locator("[data-approve] [value=no]"), tab.locator("#reject")
    no.click()
    expect(question).to_contain_text("notes")
    question.locator("[data-close]").click()
    expect(question).to_be_hidden()
    no.click()
    tab.screenshot(path=str(tmp_path / "drop.png"))
    question.locator("[data-many=deleted]").click()
    expect(tab.locator(".case-names tbody tr")).to_have_count(1)


def test_the_same_decision_for_all_screens(site, tab, tmp_path):
    from test_exported import file_of, new_app
    root = new_app(tmp_path).rename(tmp_path / "every")
    (tmp_path / "x.uimatch.json").write_bytes(file_of(*(figma_frame(node_id=f"9:{i}") for i in (1, 2, 3)), names={"9:2": "Two", "9:3": "Three"}))
    tab.goto("/projects/new")
    form = tab.locator("form.for-repo")
    form.locator("[name=repo_dir]").fill(str(root))
    form.locator("[name=design]").set_input_files(tmp_path / "x.uimatch.json")
    form.locator("button.primary").click()
    tab.wait_for_url("**/cases")
    every, ticks, bar = tab.locator("[data-pick-all]"), tab.locator("[data-pick]"), tab.locator("[data-approve]")
    ticks.first.check()
    assert every.evaluate("e => e.indeterminate")
    expect(bar).to_contain_text("Đã chọn 1 màn hình")
    every.check()
    expect(bar).to_contain_text("Đã chọn 3 màn hình")
    bar.locator("[name=by]").fill("An")
    tab.screenshot(path=str(tmp_path / "all.png"))
    bar.locator("[data-ok]").click()
    expect(tab.locator(".case-names .done")).to_have_count(3)
    ticks.nth(1).check()
    ticks.nth(2).check()
    bar.locator("[value=no]").click()
    tab.locator("#reject textarea").fill("Wrong frame")
    tab.locator("#reject [data-many=noted]").click()
    expect(tab.locator(".case-names .notes")).to_have_count(2)
    ticks.nth(1).check()
    ticks.nth(2).check()
    bar.locator("[value=no]").click()
    tab.locator("#reject [data-many=deleted]").click()
    expect(tab.locator(".case-names tbody tr")).to_have_count(1)


def test_the_page_follows_the_agent(site, tab, tmp_path):
    from test_exported import file_of, new_app
    root = new_app(tmp_path).rename(tmp_path / "follow")
    (tmp_path / "x.uimatch.json").write_bytes(file_of(figma_frame(node_id="8:1"), figma_frame(node_id="8:2"), names={"8:2": "Follow me"}))
    tab.goto("/projects/new")
    form = tab.locator("form.for-repo")
    form.locator("[name=repo_dir]").fill(str(root))
    form.locator("[name=design]").set_input_files(tmp_path / "x.uimatch.json")
    form.locator("button.primary").click()
    tab.wait_for_url("**/cases")
    tab.locator(".case-names a", has_text="follow").click()
    name = tab.locator(".case-names [aria-current]").inner_text()
    behaviour = root / "ui-match/behaviour" / f"{name}.yaml"
    behaviour.parent.mkdir(exist_ok=True)
    case = '- {{id: {0}, action: "Press {0}", expected: "It works", source: assumed}}\n'
    behaviour.write_text(case.format("fan"))
    expect(tab.locator("[data-cases]")).to_contain_text("Press fan", timeout=9000)
    assert tab.locator(".case-names [aria-current]").inner_text() == name
    tab.locator("[name=note_fan]").fill("Not like this")
    behaviour.write_text(case.format("fan") + case.format("heat"))
    notice = tab.locator("[data-follow]")
    expect(notice).to_be_visible(timeout=9000)  # what was typed stays
    assert tab.locator("[name=note_fan]").input_value() == "Not like this"
    notice.locator("button").click()
    expect(tab.locator("[data-cases]")).to_contain_text("Press heat")


# The chat --------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def talk(site, tab, tmp_path, monkeypatch):
    """A new app and a large design, for the agent without a model."""
    from test_exported import new_app
    from test_pick import sheet
    from ui_match.chat.agent import Chats
    token.save(site.store, "figd_x")
    monkeypatch.setattr(site.figma, "frames", {"5:0": sheet()})
    monkeypatch.setattr(site.figma, "images", {})
    (tmp_path / "car").mkdir()
    root = new_app(tmp_path / "car")
    assert isinstance(site.chats, Chats)
    return root


def test_the_whole_way_in_the_chat(site, tab, talk):
    tab.goto("/")
    tab.locator("[data-app-menu] summary").click()
    tab.locator("[data-app-path]").fill(str(talk / "nothing"))
    tab.locator("[data-app-use]").click()
    message = tab.locator("textarea[name=text]")
    message.fill("https://www.figma.com/design/FILE/Seat-R24?node-id=5-0")
    message.press("Enter")
    expect(tab.locator("[data-composer] [data-chat-error]")).to_contain_text("settings.gradle")
    tab.problems.clear()  # the browser writes down the refused request
    tab.locator("[data-app-menu] summary").click()
    tab.locator("[data-app-path]").fill(str(talk))
    tab.locator("[data-app-path]").press("Enter")
    message.press("Enter")
    review = tab.locator("form[data-decide]")
    expect(review.locator("[name=screen]")).to_have_count(4, timeout=20000)  # the agent does five steps before
    expect(tab).to_have_url(re.compile("/chats/"))
    expect(tab.locator(".flow [aria-current]")).to_have_count(0)
    expect(tab.locator(".flow .wait b")).to_have_text("Duyệt ca kiểm thử")
    tab.locator(".flow li button").first.click()
    expect(tab.locator(".chat-items .found")).to_contain_text("Đọc bản thiết kế")
    tab.locator(".own-plan summary").click()
    expect(tab.locator(".plan .now")).to_have_text("Bạn duyệt ảnh và ca kiểm thử")
    assert message.input_value() == "" and tab.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    # A note for one screen, and the text stays while the page follows the agent.
    review.locator("[data-review-all]").uncheck()
    expect(review.locator("button.primary")).to_be_disabled()
    review.locator("[value=popup]").check()
    expect(review.locator("[data-review-count]")).to_have_text("1")
    drop = review.locator("[data-review-drop]")
    drop.click()
    drop.click()
    expect(review.locator("[name=screen]")).to_have_count(3)
    review.locator("[value=media]").check()
    review.locator("[value=seat_heating]").uncheck()
    review.locator("[value=seat_massage]").uncheck()
    review.locator("[name=by]").fill("An")
    review.locator("[data-review-note]").click()
    review.locator("[name=note]").fill("lấy nhầm bản cũ")
    review.locator("[data-review-send]").click()
    expect(review.locator("[name=screen]")).to_have_count(2)
    expect(review).to_contain_text("lấy nhầm bản cũ")
    review.locator("[data-review-all]").check()
    review.locator("button.primary").click()
    expect(tab.locator(".answer").last).to_contain_text("Có góp ý cho media")
    assert "1 cần sửa, 1 đã bỏ" in tab.locator("[data-chat-items]").inner_text()
    tab.reload()
    expect(tab.locator(".answer").last).to_contain_text("Có góp ý cho media")
    perm = tab.locator("[data-perm]")
    expect(perm.locator("summary")).to_contain_text("Hỏi tôi")
    perm.locator("summary").click()
    perm.get_by_text("Toàn quyền").last.click()
    expect(perm).not_to_have_attribute("open", "")
    expect(perm.locator("summary")).to_contain_text("Toàn quyền")
    expect(tab.locator("[data-auto]")).to_be_checked()
    tab.reload()
    expect(tab.locator("[data-auto]")).to_be_checked()
    perm.locator("summary").click()
    perm.locator("label", has_text="Hỏi tôi").click()
    expect(perm.locator("summary")).to_contain_text("Hỏi tôi")
    tab.locator("[data-chat-delete]").click()
    tab.locator("[data-chat-delete]").click()
    tab.wait_for_url(site.url + "/")


def test_copilot_is_connected(site, tab, monkeypatch):
    from ui_match.store import UserError
    from ui_match.llm import settings as llm_settings
    given = []

    def connect(store, model, token):
        given.append((model, token))
        if len(given) == 1:
            raise UserError("Chưa đăng nhập")
        llm_settings.save(store, {"provider": "copilot", "model": model or "auto", "api_key": token})
    monkeypatch.setattr(llm_settings, "connect_copilot", connect)
    tab.goto("/")
    tab.locator("[data-open=llm]").click()
    form = tab.locator("[data-llm]")
    expect(form.locator("[name=token]")).to_be_hidden()
    form.get_by_text("GitHub Copilot").click()
    expect(form.locator("[name=base_url]")).to_be_hidden()
    form.locator("[data-llm-save]").click()  # the empty address does not stop it
    expect(form.locator("[data-llm-error]")).to_contain_text("Chưa đăng nhập")
    tab.problems.clear()
    form.locator("[name=token]").fill("github_pat_x")
    form.locator("[data-llm-save]").click()
    expect(tab.locator("[data-open=llm]")).to_have_text("GitHub Copilot, auto")
    assert given == [("", ""), ("", "github_pat_x")]
    tab.locator("[data-open=llm]").click()
    expect(form.locator("[value=copilot]")).to_be_checked()
    expect(form.locator("[name=copilot_model]")).to_have_value("auto")
    assert "github_pat_x" not in tab.content()


def test_a_model_is_connected_and_can_be_stopped(site, tab, talk, monkeypatch):
    from ui_match.llm import LLM, LLMError, OpenAICompatibleLLM, Reply, ToolCall
    from ui_match.llm import settings as llm_settings
    waits, steps = threading.Event(), []

    class Slow(LLM):
        def chat(self, messages, tools):
            steps.append(len(messages))
            if len(steps) < 7:
                return Reply("", [ToolCall("list_files", {"pattern": str(len(steps))})])
            if len(steps) == 7:
                return Reply("", [ToolCall("ask_person", {"question": "Màu nào?", "options": ["Đỏ", "Xanh"]})])
            waits.wait(10)
            return Reply("ok")
    tab.goto("/")
    tab.locator("[data-open=llm]").click()
    form = tab.locator("[data-llm]")
    form.locator("[name=base_url]").fill("http://llm.example/v1")
    form.locator("[name=model]").fill("big")

    def refuse(self, body):
        raise LLMError("answered 401: no", 401)
    monkeypatch.setattr(OpenAICompatibleLLM, "post", refuse)
    form.locator("[data-llm-save]").click()
    expect(form.locator("[data-llm-error]")).to_contain_text("401")
    tab.problems.clear()
    monkeypatch.setattr(OpenAICompatibleLLM, "post", lambda self, body: {"choices": [{"message": {"tool_calls": [{"id": "1", "function": {"name": "ready", "arguments": '{"color": "red"}'}}]}}]})
    form.locator("[data-llm-save]").click()
    expect(tab.locator("[data-open=llm]")).to_have_text("big")
    monkeypatch.setattr(site.chats, "make_llm", Slow)
    message = tab.locator("textarea[name=text]")
    message.fill("hai\ndòng")
    tab.locator("[data-app-menu] summary").click()
    tab.locator("[data-app-path]").fill(str(talk))
    tab.locator("[data-app-use]").click()
    tab.locator("[data-chat-send]").click()
    expect(tab.locator("[data-say=Xanh]")).to_be_visible()
    more = tab.locator("[data-more] button")
    expect(more).to_have_text("Xem 3 bước trước")
    more.click()
    expect(tab.locator(".act", has_text="Tìm tệp: 1")).to_be_visible()
    tab.locator("[data-say=Xanh]").click()
    expect(tab.locator("[data-chat-now]")).to_contain_text("Đang nghĩ")
    expect(tab.locator(".act.running:visible")).to_have_count(0)
    expect(tab.locator("[data-chat-send]")).to_be_hidden()
    tab.locator("[data-chat-stop]").click()
    expect(tab.locator("[data-say='tiếp tục']")).to_be_visible()  # although the model has not answered yet
    waits.set()
    tab.locator("[data-open=llm]").click()
    tab.locator("[data-llm-forget]").click()
    expect(tab.locator("[data-open=llm]")).to_have_text("Kết nối LLM")
    assert not llm_settings.saved(site.store)
