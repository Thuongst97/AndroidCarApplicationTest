import io
import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient
from helpers import LAYERS, FakeDevice, FakeFigma, capture, figma_frame, group, layer, make_repo, png, without

from sqlmodel import select

from ui_match.main import create_app
from ui_match.models import Finding, Run, Screen
from ui_match.services import compare_spec, figma, token
from ui_match.store import screens_of


class Web(TestClient):
    def __init__(self, store):
        self.figma, self.device, self.calls = FakeFigma(), FakeDevice(), []
        self.device.capture = lambda screen, display, first, whole=False: (png(self.device.layers), capture(self.device.layers, screen, "uiautomator"))
        from helpers import fake_process
        app = create_app(store, list_devices=lambda: [self.device.info()], device_factory=self.device, figma_client=self.figma.client,
                         jobs_options={"process": fake_process(self.calls)})
        super().__init__(app, base_url="http://127.0.0.1:8000")
        self.headers["accept"] = "application/json"
        self.store, self.jobs = store, app.state.jobs

    def project(self, **data):
        r = self.post("/projects", data=data)
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def upload(self, project, screen="climate", image=None, spec=None):
        files = {"image": ("x.png", image or png(), "image/png")}
        if spec:
            files["spec"] = ("x.json", json.dumps(spec), "application/json")
        return self.post(f"/projects/{project}/designs/upload", data={"screen_id": screen}, files=files)

    def compare(self, project, **data):
        r = self.post(f"/projects/{project}/runs", data={"source": "existing", **data})
        assert r.status_code == 200, r.text
        self.jobs.wait()
        run_id = r.json()["run_ids"][0]
        return run_id, self.get(f"/runs/{run_id}/export?format=json").json()


@pytest.fixture
def web(store):
    return Web(store)


def test_image_flow_finds_a_missing_button(web):
    p = web.project(name="climate")
    assert web.upload(p).status_code == 200
    web.device.layers = without("btn_temp_up")
    assert web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"}).status_code == 200
    run, data = web.compare(p)
    assert data["result"] == "FAIL" and data["screens"][0]["findings"][0]["severity"] == "high"
    events = web.get(f"/runs/{run}/events").text
    assert "event: log" in events and "event: progress" in events and events.rstrip().endswith('event: end\ndata: {"next": null}')


def test_every_page_opens(web):
    p = web.project(name="climate")
    pages = ["", "/projects/new", *(f"/projects/{p}/{x}" for x in ("pipeline", "designs", "designs?tab=upload", "device", "mapping", "run", "reports", "settings"))]
    for url in pages:
        assert web.get(url or "/").status_code == 200, url
    web.post("/sample", follow_redirects=False)
    web.jobs.wait()
    for url in ("/projects/2/pipeline", "/projects/2/mapping", "/runs/1", "/runs/1/report", *(f"/runs/1/screens/{i}" for i in (1, 2, 3, 4)), "/run-screens/1/diff.png"):
        assert web.get(url).status_code == 200, url


def test_upload_checks(web):
    p = web.project(name="climate")
    for data in (dict(image=b"GIF89a not a png"), dict(screen="../../etc/passwd"), dict(spec={"schema_version": 1}), dict(image=b"\x89PNG\r\n\x1a\n" + b"0" * 50)):
        r = web.upload(p, **data)
        assert r.status_code == 400 and r.json()["detail"], data


def test_other_websites_are_refused(web):
    assert web.get("/", headers={"host": "evil.example"}).status_code == 403
    assert web.post("/projects", data={"name": "x"}, headers={"origin": "https://evil.example"}).status_code == 403
    assert web.post("/projects", data={"name": "x"}, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert web.post("/projects", data={"name": "x"}, headers={"origin": "http://127.0.0.1:8000"}).status_code == 200


def test_token_is_only_in_the_database(web, store, caplog):
    caplog.set_level("DEBUG")
    p = web.project(name="climate")
    r = web.post(f"/projects/{p}/designs/figma-check", data={"token": "figd_verysecret", "link": "https://www.figma.com/design/FILE/x"})
    assert "climate" in r.text.lower() and "figd_verysecret" not in r.text
    assert token.get(store) == "figd_verysecret"
    assert web.post(f"/projects/{p}/designs/figma-sync", data={"file_key": "FILE", "node": "1:1", "screen_1:1": "climate"}).status_code == 200
    for file in store.dir.rglob("*"):
        assert not file.is_file() or file.name.startswith("ui-match.db") or b"figd_verysecret" not in file.read_bytes(), file
    assert "figd_verysecret" not in caplog.text
    web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"})
    run, _ = web.compare(p)
    for page in ("/", "/projects/new", f"/projects/{p}/designs?tab=figma", f"/projects/{p}/settings", f"/runs/{run}/export?format=json", f"/runs/{run}/export"):
        r = web.get(page)
        assert r.status_code == 200 and "figd_" not in r.text.replace("figd_…", ""), page


def test_wrong_token_is_explained_and_not_saved(web, store):
    import httpx
    p = web.project(name="climate")
    web.figma.failure = httpx.Response(403, json={"err": "Invalid token"})
    r = web.post(f"/projects/{p}/designs/figma-check", data={"token": "bad", "link": "https://www.figma.com/design/FILE/x"})
    assert "Sai token Figma" in r.text and token.get(store) is None


def spec_project(web):
    p = web.project(name="climate")
    web.upload(p, spec=figma.to_spec(figma_frame(LAYERS), "climate", "FILE", "dp", None))
    web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"})
    return p


def test_mapping_masks_are_percent_of_the_picture(web, store):
    p = spec_project(web)
    pairs = [{"design_id": "panel", "capture_id": "panel", "required": True}]
    r = web.put(f"/projects/{p}/mappings", json={"screen_id": "climate", "by": "An", "pairs": pairs, "masks": [{"x": 50, "y": 50, "w": 10, "h": 10}]})
    assert r.status_code == 200, r.text
    from ui_match.models import Screen
    with store.session() as s:
        assert s.get(Screen, 1).masks == [{"x": 400, "y": 240, "w": 80, "h": 48}]
    assert web.put(f"/projects/{p}/mappings", json={"screen_id": "climate", "by": " ", "pairs": pairs}).status_code == 400
    twice = [pairs[0], {**pairs[0], "design_id": "btn_temp_up"}]
    assert "hai lớp" in web.put(f"/projects/{p}/mappings", json={"screen_id": "climate", "by": "An", "pairs": twice}).json()["detail"]


def test_review_needs_a_name_and_a_reason(web):
    p = spec_project(web)
    web.device.layers = without("btn_temp_up")
    web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"})
    web.compare(p)
    assert web.patch("/findings/1", json={"status": "accepted", "by": "An"}).status_code == 400
    r = web.patch("/findings/1", json={"status": "accepted", "by": "An", "reason": "Đã hỏi người thiết kế"})
    assert r.json() == {"status": "accepted", "screen_result": "PASS"}
    many = lambda ids, **more: web.patch("/findings", json={"ids": ids, "status": "false_positive", "by": "An", **more})  # noqa: E731
    assert many([1], reason=" ").status_code == 400 and many([1, 99], reason="x").status_code == 404
    assert many([1, 1], reason="Demo data").json() == {"reviewed": 1}
    with web.app.state.store.session() as s:
        assert s.get(Finding, 1).reason == "Demo data"


def test_the_pairs_of_every_screen_are_confirmed_at_once(web):
    p = spec_project(web)
    web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"})
    assert web.post(f"/projects/{p}/mappings/all", json={"by": " "}).status_code == 400
    assert web.post(f"/projects/{p}/mappings/all", json={"by": "An"}).json()["screens"] == ["climate"]
    assert web.post(f"/projects/{p}/mappings/all", json={"by": "An"}).json()["screens"] == [], "nothing waits"
    with web.app.state.store.session() as s:
        assert s.get(Screen, 1).mapping["btn_temp_up"]["capture_id"] == "btn_temp_up"
    web.compare(p)
    assert "screen=climate" not in web.post(f"/projects/{p}/cases", data={"action": "deleted", "screen": "climate"}).text
    with web.app.state.store.session() as s:
        assert s.get(Screen, 1) is None and s.get(Run, 1) is None, "with its results"


def test_repo_flow_and_verify_button(web, store, tmp_path):
    p = web.project(repo_dir=str(make_repo(tmp_path / "repo")))
    r = web.post(f"/projects/{p}/designs/figma-sync", data={"node": "1:1", "screen_1:1": "climate_default"})
    assert r.status_code == 200, r.text
    # Not implemented and never captured: the page still lists the layers to confirm.
    page = web.get(f"/projects/{p}/mapping").text
    rows = re.findall(r'data-design="([^"]+)"', page)
    assert "btn_temp_up" in page and "Mới, cần xác nhận" in page
    pairs = [{"design_id": n, "node_id": i, "capture_id": None, "required": True} for n, _, _, i in LAYERS]
    assert web.put(f"/projects/{p}/mappings", json={"screen_id": "climate_default", "by": "An", "pairs": pairs}).status_code == 200, rows

    run, data = web.compare(p, source="compose", serial="fake", build="1")
    assert data["result"] == "PASS", data
    assert web.post("/screen-runs/1/verify", data={"by": "An"}).status_code == 400, "a normal run is not enough"
    run, data = web.compare(p, kind="verify", source="compose", serial="fake")
    assert data["result"] == "PASS"
    assert web.post("/screen-runs/2/verify", data={"by": " "}).status_code == 400
    assert "Nghiệm thu tất cả" in web.get("/runs/2/report").text
    assert web.post("/runs/2/verify", data={"by": "An"}, follow_redirects=False).status_code == 303
    assert "Nghiệm thu tất cả" not in web.get("/runs/2/report").text
    assert "VERIFIED" in web.get(f"/projects/{p}/pipeline").text

    # Loosening a threshold in the settings is noticed until a person confirms it.
    settings = {k: v for k, v in __import__("ui_match.services.compare_spec", fromlist=["x"]).DEFAULT_THRESHOLDS.items()}
    web.post(f"/projects/{p}/settings", data={**settings, "position_dp": "50", "frame_unit": "dp"})
    assert web.compare(p, kind="verify", source="compose", serial="fake")[1]["result"] == "FAIL"
    assert "Ngưỡng" in web.get(f"/projects/{p}/pipeline").text
    web.post(f"/projects/{p}/approve-config", data={"by": "An"})
    assert web.compare(p, kind="verify", source="compose", serial="fake")[1]["result"] == "PASS"


def test_several_devices_are_compared_in_one_table(web, tmp_path):
    p = web.project(repo_dir=str(make_repo(tmp_path / "repo")))
    web.post(f"/projects/{p}/designs/figma-sync", data={"node": "1:1", "screen_1:1": "climate_default"})
    r = web.post(f"/projects/{p}/runs", data={"source": "compose", "build": "1", "serial": ["A1", "B2"]})
    ids = r.json()["run_ids"]
    web.jobs.wait()
    page = web.get(f"/batches/{ids[0]}").text
    assert "A1" in page and "B2" in page and page.count("/screens/") == 2 and "hx-trigger" not in page
    assert f"/batches/{ids[0]}" in web.get(f"/projects/{p}/reports").text
    assert len(web.calls) == 1
    assert web.get("/batches/999").status_code == 404


def test_a_database_of_an_older_version_opens(tmp_path):
    import sqlite3

    from ui_match.store import Store
    Store(tmp_path / "old")
    with sqlite3.connect(tmp_path / "old/ui-match.db") as c:
        c.execute("DROP INDEX ix_run_batch")
        c.execute("ALTER TABLE run DROP COLUMN batch")
    with Store(tmp_path / "old").session() as s:
        assert s.get(Run, 1) is None


def test_bad_settings_are_refused(web):
    p = web.project(name="climate")
    assert web.post(f"/projects/{p}/settings", data={"position_dp": "abc"}).status_code == 400
    assert web.post(f"/projects/{p}/settings", data={"position_dp": "nan"}).status_code == 400


def test_a_wide_display_gets_the_wide_layout(store):
    from ui_match import views
    assert [views.shape(*x) for x in ((800, 480), (1080, 1920), (1920, 720), (3840, 720), (7680, 660), (1, 0))] == ["", "", "wide", "strip", "strip", ""]
    web = Web(store)
    p = web.post("/projects", data={"name": "avn"}).json()["id"]
    for name, size in (("normal", (800, 480)), ("wide", (1920, 720)), ("strip", (3840, 720))):
        web.post(f"/projects/{p}/designs/upload", data={"screen_id": name}, files={"image": ("a.png", png(size=size), "image/png")})
        page = web.get(f"/projects/{p}/cases?screen={name}").text
        zones = re.findall(r'data-zone="([^"]*)"', page)
        assert zones == {"normal": [], "wide": ["", "0 50", "25.0 50", "50 50"], "strip": ["", "0 33.4", "33.3 33.4", "66.6 33.4"]}[name]
    page = web.get(f"/projects/{p}/pipeline").text
    assert 'class="screen wide"' in page and 'class="screen strip"' in page


def test_the_menu_switches_between_projects(store):
    web = Web(store)
    a, b = (web.post("/projects", data={"name": n}).json()["id"] for n in ("aa", "bb"))
    page = web.get(f"/projects/{a}/pipeline").text
    assert f'href="/projects/{b}/pipeline"' in page and 'href="/language/en"' in page


def test_a_slow_form_tells_what_it_is_doing(web, monkeypatch):
    from ui_match.services import figma, progress
    p, seen = web.project(name="climate"), []
    write = progress.report
    monkeypatch.setattr(progress, "report", lambda *a, **k: (write(*a, **k), seen.append(progress.of("page-key-1"))))
    form = {"file_key": "FILE", "node": "1:1", "screen_1:1": "climate", "progress": "page-key-1"}
    r = web.post(f"/projects/{p}/designs/figma-sync", data=form)
    assert r.json()["url"] == f"/projects/{p}/cases"
    assert [(m["step"], m["done"], m["total"]) for m in seen] == [("read", 0, 0), ("render", 0, 0), ("download", 0, 1), ("download", 1, 1), ("write", 0, 1)]
    assert web.get("/progress/page-key-1").json() == {}, "nothing is left when the work is done"
    monkeypatch.setattr(figma.FigmaClient, "nodes", lambda *a: (_ for _ in ()).throw(figma.FigmaError("Sai token Figma.")))
    r = web.post(f"/projects/{p}/designs/figma-sync", data=form)
    assert r.status_code == 400 and "token" in r.json()["detail"] and progress.of("page-key-1") == {}
    page = web.get(f"/projects/{p}/designs").text
    assert all(f'data-step="{x}"' in page for x in progress.STEPS)


def test_a_run_without_captures_says_so_before_it_starts(web):
    p = web.project(name="climate")
    web.post(f"/projects/{p}/designs/figma-sync", data={"file_key": "FILE", "node": "1:1", "screen_1:1": "climate"})
    page = web.get(f"/projects/{p}/run").text
    assert "Chưa chạy được" in page and f"/projects/{p}/device" in page and '<button class="primary large" disabled>' in page
    r = web.post(f"/projects/{p}/runs", data={"source": "existing"})
    assert r.status_code == 400 and "climate" in r.json()["detail"]


def test_report_shows_the_details_of_each_difference(web, monkeypatch):
    monkeypatch.setitem(compare_spec.DEFAULT_THRESHOLDS, "alike_percent", 50)  # so that the sample has an element that passes
    web.post("/sample", follow_redirects=False)
    web.jobs.wait()
    page = web.get("/runs/1/screens/1").text
    assert page.count("data-closer aria-expanded") == page.count("data-area=") > 2
    assert 'class="box good' in page and 'data-tone="good"' in page and "<rect " in page
    # Runs of older versions did not keep this, so the page makes it again.
    file = web.store.dir / "runs/1/1-look.json"
    before = file.read_text()
    file.unlink()
    assert web.get("/runs/1/screens/1").text == page and file.read_text() == before


def test_match_page_has_numbers_and_the_last_result(web):
    web.post("/sample", follow_redirects=False)
    web.jobs.wait()
    page = web.get("/projects/1/mapping?screen=ambient_default").text
    assert page.count("data-row=") > 5 and 'data-filter="result" data-value="FAIL"' in page and 'data-filter="match" data-value="sure"' in page
    assert page.count('class="badge ') == page.count("data-row=")
    assert "Có thể ứng dụng chưa gắn testTag" in page


def test_deleting_says_that_the_repository_stays(web, tmp_path):
    p = web.project(repo_dir=str(make_repo(tmp_path)))
    for page in ("/projects", f"/projects/{p}/settings"):
        assert "Kho mã của ứng dụng, tệp Figma" in web.get(page).text


def test_a_project_can_be_deleted_with_all_that_belongs_to_it(web):
    keep, gone = web.project(name="keep"), web.project(name="gone")
    for p in (keep, gone):
        web.upload(p)
        web.post(f"/projects/{p}/captures", data={"serial": "fake", "screen_id": "climate"})
    kept_run, _ = web.compare(keep)
    run, _ = web.compare(gone)
    assert f'action="/projects/{gone}/delete"' in web.get("/projects").text and f'action="/projects/{gone}/delete"' in web.get(f"/projects/{gone}/settings").text
    files = {f for f in web.store.dir.rglob("*") if f.is_file() and "ui-match.db" not in f.name}

    assert web.post(f"/projects/{gone}/delete").status_code == 400  # not confirmed
    with web.store.session() as s:
        s.add(waiting := Run(project_id=gone))
        s.commit()
        assert web.post(f"/projects/{gone}/delete", data={"confirm": "gone"}).status_code == 400  # a run is waiting
        s.delete(waiting)
        s.commit()

    assert web.post(f"/projects/{gone}/delete", data={"confirm": "gone"}).status_code == 200
    assert web.get(f"/projects/{gone}/pipeline").status_code == 404 and web.get(f"/runs/{run}").status_code == 404
    left = {f for f in web.store.dir.rglob("*") if f.is_file() and "ui-match.db" not in f.name}
    assert len(left) == len(files) / 2 and not (web.store.dir / "runs" / str(run)).exists()
    assert web.get(f"/runs/{kept_run}/export?format=json").status_code == 200
    with web.store.session() as s:
        assert {f.project_id for f in s.exec(select(Finding))} <= {keep}
    assert web.project(name="gone")  # the name is free again


def test_screens_inside_a_large_frame_become_test_cases(web, store):
    p = web.project(name="car")
    web.figma.frames = {"2:1": group("2:1", "2.1", "Climate", 2), "2:2": group("2:2", "2.2", "Media", 3, x=4000)}
    link = "https://www.figma.com/design/FILE/x"
    r = web.post(f"/projects/{p}/designs/figma-check", data={"token": "figd_x", "link": link})
    assert r.text.count("data-screen") == 5 and r.text.count("data-all") == 2 and "1920 × 720 (5 khung)" in r.text
    assert not re.search(r'name="node" value="2:1"', r.text)
    r = web.post(f"/projects/{p}/designs/figma-check", data={"link": link, "inside": "2:2"})
    assert len(re.findall(r'name="node" value="2:2\d0" checked', r.text)) == 3
    nodes = ["2:100", "2:110", "2:200"]
    r = web.post(f"/projects/{p}/designs/figma-sync", data={"file_key": "FILE", "node": nodes, **{f"screen_{n}": f"s{i}" for i, n in enumerate(nodes)}})
    assert r.status_code == 200
    with store.session() as s:
        assert [x.figma_node for x in screens_of(s, p)] == nodes


def test_a_person_chooses_from_the_picture_of_a_design(web, store):
    """Before the project exists: nothing is made from a design that nobody looked at."""
    token.save(store, "figd_x")
    web.figma.frames = {"2:1": group("2:1", "2.1", "Climate", 2), "2:2": layer("2:2", "Sketches", 4000, 0, 3000, 1500, layer("2:3", "Odd", 4100, 100, 1300, 610), layer("2:4", "Popup", 5600, 100, 800, 400))}
    form = {"title": "Car", "link": "https://www.figma.com/design/FILE/x", "review": "1"}
    url = web.post("/projects", data=form).json()["url"]
    assert url.startswith("/projects/new/choose?") and "/projects/new/frames" in web.get(url).text
    r = web.post("/projects/new/frames", data=form)
    assert r.text.count("data-design-image") == 2 and r.text.count("data-mark=") == 8 and 'data-unclear="2:2"' in r.text
    shown = web.get("/figma/FILE/overview?node=2:1&longest=2700")
    assert shown.headers["content-type"] == "image/png" and len(store.overviews("FILE")) == 1
    asked = len(web.figma.requests)
    web.get("/figma/FILE/overview?node=2:1&longest=2700")
    assert len(web.figma.requests) == asked, "kept until the design is read again"
    web.post("/projects/new/frames", data=form)
    assert not store.overviews("FILE")
    assert web.get("/figma/FILE/overview?node=../x&longest=1").status_code == 400
    p = web.post("/projects", data={**form, "review": "", "node": ["2:100", "2:3"], "screen_2:100": "climate", "screen_2:3": "odd"}).json()["id"]
    with store.session() as s:
        assert [(x.name, x.figma_node) for x in screens_of(s, p)] == [("climate", "2:100"), ("odd", "2:3")]
    # The link of one screen needs no choice.
    assert "id" in web.post("/projects", data={**form, "title": "One", "link": form["link"] + "?node-id=2-110"}).json()
    web.figma.failure = httpx.Response(403, json={"err": "Invalid token"})
    assert "Sai token Figma" in web.post("/projects/new/frames", data=form).text


def test_the_chosen_items_become_screens_of_the_app(web, store, tmp_path):
    from test_cases import GRADLE
    token.save(store, "figd_x")
    web.figma.frames = {"2:1": group("2:1", "2.1", "Climate", 2)}
    root = tmp_path / "app"
    (root / "app/src/main/java").mkdir(parents=True)
    (root / "settings.gradle.kts").touch()
    (root / "app/build.gradle.kts").write_text(GRADLE + "// ui-test-junit4", encoding="utf-8")
    r = web.post("/projects", data={"repo_dir": str(root), "link": "https://www.figma.com/design/FILE/x", "node": ["2:100", "2:104"],
                                    "screen_2:100": "climate_on", "name_2:100": "2.1 / Climate 0", "screen_2:104": "panel", "name_2:104": "Panel", "part_2:104": "on"})
    assert r.status_code == 200, r.text
    text = (root / "ui-match" / "screens.yaml").read_text(encoding="utf-8")
    assert "climate_on" in text and "component: true" in text
