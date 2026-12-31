"""Database tables. Images and the JSON of the data contract are files under data/ (see store.py)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, UniqueConstraint
from sqlmodel import Column, Field, SQLModel


def now() -> datetime:
    return datetime.now(timezone.utc)


def json_field(default=dict) -> Any:
    return Field(default_factory=default, sa_column=Column(JSON, nullable=False))


class Setting(SQLModel, table=True):
    """Of UI Match itself, for all projects."""
    key: str = Field(primary_key=True)
    value: str = Field(repr=False)


class Project(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True)
    title: str
    package: str | None = None
    frame_unit: str = "dp"
    density_dpi: int | None = None  # only for frames drawn in px
    insets: dict = json_field()
    thresholds: dict = json_field()
    figma_file: str | None = None
    # A repository with ui-match/screens.yaml: turns on gen, status, verify and Compose test runs.
    repo_dir: str | None = None
    device: str | None = None  # serial of the device that runs use when nobody names one
    lock_hash: str | None = None
    # Hash of each part of the configuration, as a person last confirmed it.
    approved: dict = json_field()
    known_tests: list = json_field(list)


class Screen(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("project_id", "name"),)
    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    name: str
    figma_node: str | None = None
    # design element id -> {capture_id, required, ignored, dynamic}, as confirmed on the Mapping page
    mapping: dict = json_field()
    masks: list = json_field(list)  # dp, in the compared area
    verified: dict = json_field()  # {spec_hash, by, at, build, version, run_id}


class Design(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    screen_id: int = Field(foreign_key="screen.id", index=True)
    version: int
    source: str  # upload | figma
    has_spec: bool = False
    spec_hash: str | None = None
    created: datetime = Field(default_factory=now)


class Capture(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    screen_id: int = Field(foreign_key="screen.id", index=True)
    source: str  # compose_test | uiautomator
    device: str | None = None
    build: str | None = None
    app: str | None = None
    width_px: int
    height_px: int
    density_dpi: int
    elements: int
    code_hash: str | None = None  # app sources at that moment, to know whether it is still current
    created: datetime = Field(default_factory=now)


class Run(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    kind: str = "compare"  # compare | verify
    source: str = "existing"  # compose | existing
    build: bool = False
    fix_round: int = 0
    # Runs started together on several devices share the id of the first one.
    batch: int | None = Field(default=None, index=True)
    serial: str | None = None
    device: str | None = None
    device_build: str | None = None
    status: str = "QUEUED"  # QUEUED | RUNNING | PASS | FAIL | ERROR | CANCELLED
    cancel: bool = False
    heartbeat: float = 0
    # verify: how far the existing tests of the app are, None before they start
    tests_done: int | None = None
    tests_total: int | None = None
    test_now: str | None = None
    violations: list = json_field(list)  # verify: what must not have changed, but did
    evidence: dict = json_field()  # see services/evidence.py
    created: datetime = Field(default_factory=now)
    finished: datetime | None = None


class RunScreen(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="run.id", index=True)
    screen_id: int = Field(foreign_key="screen.id", index=True)
    name: str
    design_id: int | None = None
    capture_id: int | None = None
    status: str = "QUEUED"
    error: str | None = None
    kind: str | None = None  # spec | image
    passed: int = 0
    total: int = 0
    not_checked: list = json_field(list)
    width: float = 0  # dp, of the compared area
    height: float = 0
    pass_percent: float = 95
    code_hash: str | None = None


class Finding(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    run_screen_id: int = Field(foreign_key="runscreen.id", index=True)
    project_id: int = Field(index=True)
    screen: str = Field(index=True)
    element_id: str
    check: str
    severity: str
    expected: Any = Field(default=None, sa_column=Column(JSON))
    actual: Any = Field(default=None, sa_column=Column(JSON))
    unit: str | None = None
    label: str | None = None  # the element's text, to recognise it
    design_bounds: Any = Field(default=None, sa_column=Column(JSON))
    device_bounds: Any = Field(default=None, sa_column=Column(JSON))
    weight: int = 1
    is_new: bool = False
    note: str | None = None
    status: str = "open"  # open | bug | accepted | false_positive
    reviewer: str | None = None
    reason: str | None = None
    reviewed_at: datetime | None = None
    # The values a person looked at. Later runs compare with these, so small steps cannot add up.
    reviewed_values: Any = Field(default=None, sa_column=Column(JSON))


class Chat(SQLModel, table=True):
    """A conversation that builds and checks screens. Everyone who opens the web app sees all of them."""
    id: int | None = Field(default=None, primary_key=True)
    title: str = ""
    repo_dir: str | None = None
    link: str | None = None  # of the design, as the person gave it last
    auto: bool = False  # a person lets the agent approve its own test cases, so it does not stop before the report
    state: str = "idle"  # idle | working | waiting (for the person, see the last item) | stopped
    plan: list = json_field(list)  # [{text, state: todo | now | done}]
    options: dict = json_field()  # what the person chose on the way: module, size
    rev: int = 0  # counts every change, so that a page asks only for what is new
    created: datetime = Field(default_factory=now)
    updated: datetime = Field(default_factory=now)


class ChatItem(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    chat_id: int = Field(foreign_key="chat.id", index=True)
    rev: int = 0
    role: str  # user | assistant | tool | note (from UI Match to the model, see chat/harness.py)
    text: str = ""  # tool: the result, as the model reads it
    name: str = ""  # tool: which one
    call_id: str = ""
    args: dict = json_field()
    status: str = "done"  # running | waiting | done | failed
    note: str = ""  # what a running tool does right now
    images: list = json_field(list)  # files that the model should look at
    view: dict = json_field()  # what the page shows of a result
    meta: dict = json_field()  # seconds, and the tokens of an answer
    created: datetime = Field(default_factory=now)


class RunEvent(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="run.id", index=True)
    at: datetime = Field(default_factory=now)
    level: str = "info"
    message: str
