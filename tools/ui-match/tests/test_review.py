"""The agent opens the page for the person, waits, and goes on after the approval."""
import json
import subprocess
import sys
import threading
import time

import pytest
from test_design import LINK, SVG, app, icon  # noqa: F401
from test_exported import web_with

from ui_match import cli
from ui_match.services import cases, review
from ui_match.store import Store, UserError


@pytest.fixture
def desk(app, monkeypatch):  # noqa: F811
    """A web app without a port, a browser that only writes down what it opens, and a person."""
    web, opened, started = web_with(Store(app.data), app.fake), [], []

    def ask(store, port, project_id, waiting=False):
        if not started:
            return None
        return web.get("/health", params={"project": project_id, "waiting": int(waiting)}).json()
    monkeypatch.setattr(review, "ask", ask)
    monkeypatch.setattr(review, "start_server", lambda store, port: started.append(port))
    monkeypatch.setattr(review, "can_open_browser", lambda: True)
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    real = review.wait
    monkeypatch.setattr(review, "wait", lambda *a, **k: real(*a, every=0.05, **k))
    app.web, app.opened, app.started = web, opened, started
    app.decide = lambda screen, **notes: web.post(f"/projects/1/cases/{screen}", data={"by": "An", "seen": cases.content_hash([]), **notes})
    return app


def later(*steps):
    def go():
        for step in steps:
            time.sleep(0.25)
            step()
    t = threading.Thread(target=go)
    t.start()
    return t


def test_the_agent_goes_on_after_the_approval(desk):
    person = later(lambda: desk.decide("seat_heating"), lambda: desk.decide("seat_massage"))
    done = desk("review", "--wait", "0.2")
    person.join()
    assert done["done"] and [r["screen_id"] for r in done["ready"]] == ["seat_heating", "seat_massage"] and {r["next_step"] for r in done["ready"]} == {"implement"}
    assert desk.started == [8000] and desk.opened == [done["url"]] == ["http://127.0.0.1:8000/projects/1/cases?screen=seat_heating"]
    again = desk("review")
    assert again["done"] and again["url"] is None and len(desk.opened) == 1, "nothing waits: no page is opened"


def test_notes_and_removed_screens_come_back(desk):
    person = later(lambda: desk.decide("seat_heating", note_="Wrong icon"), lambda: desk.web.post("/projects/1/cases/seat_massage/drop"))
    done = desk("review", "--wait", "0.2")
    person.join()
    assert done["done"] and done["edit"] == [{"screen_id": "seat_heating", "notes": {"": "Wrong icon"}}] and done["removed"] == ["seat_massage"] and not done["ready"]


def test_nobody_answers(desk):
    done = desk("review", "--wait", "0")
    assert not done["done"] and done["waiting"] == ["seat_heating", "seat_massage"]
    desk.web.get("/projects/1/cases/state")
    desk("review", "--wait", "0")
    assert len(desk.opened) == 1, "the page is open already"
    desk("review", "--wait", "0", "--screen", "seat_massage", "--no-open")
    assert desk.started == [8000]


def test_the_page_says_that_an_agent_waits_and_shows_the_icons(desk):
    html = {"accept": "text/html"}
    text = desk.web.get("/projects/1/cases", headers=html).text
    assert "Trợ lý đang chờ" not in text and "Biểu tượng và ảnh" not in text
    state = desk.web.get("/projects/1/cases/state").json()
    assert state["state"] in text and not state["agent"]
    desk("assets")
    desk.web.get("/health", params={"project": 1, "waiting": 1})
    assert desk.web.get("/projects/1/cases/state").json()["state"] != state["state"]
    text = desk.web.get("/projects/1/cases", headers=html).text
    assert "Trợ lý đang chờ" in text and "/projects/1/assets/ic_heat.svg" in text
    shown = desk.web.get("/projects/1/assets/ic_heat.svg")
    assert shown.content == SVG and shown.headers["content-type"].startswith("image/svg")
    for bad in ("index.json", "ic_heat.xml", "ic_nope.svg", "..%2Fscreens.yaml"):
        assert desk.web.get(f"/projects/1/assets/{bad}").status_code == 404
    desk.decide("seat_massage", note_="x")
    assert "rồi trợ lý sửa" in desk.web.get("/projects/1/cases?sent=notes:seat_massage", headers=html).text
    desk.decide("seat_heating")
    assert "Trợ lý tự làm tiếp" in desk.web.get("/projects/1/cases?sent=ok:seat_heating", headers=html).text


def test_an_icon_that_left_the_design_leaves_the_page(desk):
    desk("assets")
    desk.fake.edit(lambda s: s[0]["children"].pop())
    desk("updates")
    desk("updates", "--apply", "seat_heating")
    desk("assets")
    index = json.loads((desk.root / "ui-match/assets/index.json").read_text())["assets"]
    assert [(a["name"], a["screens"]) for a in index] == [("ic_heat", ["seat_massage"])]


def test_another_program_on_the_port(store, monkeypatch):
    answers = {8000: [{}], 8001: [{}], 8002: [None, None, {"watched": False}]}
    monkeypatch.setattr(review, "ask", lambda store, port, project: answers[port].pop(0) if port in answers and answers[port] else {})
    started = []
    assert review.server(store, 1, 8000, lambda store, port: started.append(port)) == (8002, True) and started == [8002]
    monkeypatch.setattr(review, "ask", lambda *a: {})
    with pytest.raises(UserError, match="port"):
        review.server(store, 1, 8000)


def test_a_real_server(tmp_path, monkeypatch):
    """Started as its own process, found again, and not mistaken for the one of another data folder."""
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setenv("PYTHONPATH", str(cli.Path(cli.__file__).parents[1]))
    real, made = subprocess.Popen, []
    monkeypatch.setattr(review.subprocess, "Popen", lambda *a, **k: made.append(real(*a, **k)) or made[-1])
    mine = Store(tmp_path / "a")
    try:
        assert review.server(mine, 1, port) == (port, True)
        assert review.server(mine, 1, port) == (port, False)
        assert review.ask(Store(tmp_path / "b"), port, 1) == {}
    finally:
        for p in made:
            p.terminate()
            p.wait(10)
    assert len(made) == 1 and sys.executable == made[0].args[0]
