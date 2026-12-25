import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

import helpers  # noqa: E402
from ui_match.services import runner, token, workflow  # noqa: E402
from ui_match.store import Store, screens_of  # noqa: E402


@pytest.fixture(autouse=True)
def no_real_token(monkeypatch):
    """Tests never touch the keyring of the person who runs them."""
    saved = {}
    monkeypatch.delenv("FIGMA_TOKEN", raising=False)
    monkeypatch.setattr(token.keyring, "get_password", lambda service, user: saved.get(user))
    monkeypatch.setattr(token.keyring, "set_password", lambda service, user, value: saved.__setitem__(user, value))
    monkeypatch.setattr(token, "_memory", None)
    return saved


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "data")


class Flow:
    """A repository connected to UI Match, with a fake designer and a fake device."""

    def __init__(self, store, root):
        self.store, self.root = store, root
        self.figma, self.device, self.calls = helpers.FakeFigma(), helpers.FakeDevice(), []
        self.s = store.session()
        self.project = workflow.open_repo(store, self.s, root)
        self.s.commit()

    @property
    def screen(self):
        return screens_of(self.s, self.project.id)[0]

    def sync(self):
        workflow.sync(self.store, self.s, self.project, self.figma.client(), {"climate_default": "1:1"})
        self.s.commit()

    def gen(self):
        changed = workflow.gen(self.s, self.project)
        self.s.commit()
        return changed

    def confirm(self, masks=(), **flags):
        spec = workflow.screen_design(self.store, self.project, workflow.latest_design(self.s, self.screen.id))
        pairs = [{"design_id": e["id"], "node_id": e["node_id"], "capture_id": e["id"], "required": True, "ignored": False, "dynamic": False, **flags}
                 for e in spec["elements"]]
        workflow.confirm_mapping(self.s, self.project, self.screen, "An", pairs, list(masks))
        self.s.commit()

    def ready(self):
        self.sync()
        self.gen()
        self.confirm()
        return self

    def run(self, kind="compare", build=True, **options):
        run = runner.create_run(self.s, self.project, screens_of(self.s, self.project.id), kind=kind, source="compose", serial="fake", build=build, **options)
        runner.Execution(self.store, run.id, device_factory=self.device, process=helpers.fake_process(self.calls)).execute()
        self.s.expire_all()
        return self.s.merge(run, load=True)

    def result(self, run):
        """The first screen of a run and its findings."""
        from ui_match.services.report import run_screens
        rs = run_screens(self.s, run.id)[0]
        return rs, runner.findings_of(self.s, rs.id)

    def status(self):
        from ui_match.services import pipeline
        return pipeline.status(self.store, self.s, self.project, workflow.config_of(self.project))[0]

    def edit(self, path, old, new):
        file = self.root / path
        text = file.read_text(encoding="utf-8")
        assert old in text
        file.write_text(text.replace(old, new), encoding="utf-8")


@pytest.fixture
def flow(store, tmp_path):
    return Flow(store, helpers.make_repo(tmp_path / "repo"))
