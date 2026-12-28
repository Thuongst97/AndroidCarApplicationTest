"""Several people have the web app open at the same time."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from helpers import make_repo
from test_web import Web

from ui_match.routes.common import Shared
from ui_match.services import pipeline, workflow
from ui_match.store import Store


def test_the_code_of_the_app_is_read_once(flow, monkeypatch):
    flow.sync(), flow.gen()
    config, reads, real = workflow.config_of(flow.project), [], pipeline.Path.read_text
    pipeline._codes.clear()
    monkeypatch.setattr(pipeline.Path, "read_text", lambda self, *a, **k: (self.suffix == ".kt" and reads.append(self.name), real(self, *a, **k))[1])
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: pipeline.code_of(config), range(8)))
    assert reads and len(reads) == len(set(reads)) and len({id(c) for c in codes}) == 1
    before = codes[0].hash
    (config.root / config.main_source / "New.kt").write_text("package a", encoding="utf-8")
    assert pipeline.code_hash(config) != before, "a new file is seen at once"
    (config.root / config.main_source / "New.kt").unlink()
    assert pipeline.code_hash(config) == before


def test_more_clients_than_connections(tmp_path):
    """Every page needs two connections. With a small pool they would wait for each other for 30 seconds."""
    store, n = Store(tmp_path / "data"), 30
    web = Web(store)
    p = web.post("/projects", data={"repo_dir": str(make_repo(tmp_path / "repo"))}).json()["id"]
    together = threading.Barrier(n)

    def look(_):
        with store.session() as a:
            a.connection()
            together.wait(10)
            with store.session() as b:
                b.connection()
    begun = time.monotonic()
    with ThreadPoolExecutor(n) as pool:
        list(pool.map(look, range(n)))
        assert {r.status_code for r in pool.map(lambda _: web.get(f"/projects/{p}/cases"), range(10))} == {200}
    assert time.monotonic() - begun < 20


def test_adb_is_asked_once_for_everyone():
    asked = []

    def ask():
        asked.append(1)
        time.sleep(0.05)
        return ["A1"]
    shared = Shared(ask, 5)
    with ThreadPoolExecutor(6) as pool:
        assert list(pool.map(lambda _: shared(("A1",)), range(6))) == [["A1"]] * 6
    assert len(asked) == 1
    shared(("A1", "B2"))
    assert len(asked) == 2, "another device was connected"
    shared.forget()
    shared(("A1", "B2"))
    assert len(asked) == 3


def test_a_picture_is_sent_once(flow):
    flow.sync()
    web = Web(flow.store)
    r = web.get("/designs/1/image")
    assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
    again = web.get("/designs/1/image", headers={"if-none-match": r.headers["etag"]})
    assert again.status_code == 304 and not again.content
