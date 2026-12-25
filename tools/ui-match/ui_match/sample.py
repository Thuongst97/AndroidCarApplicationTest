"""A project to look around in without a device or a Figma token: the Manual app of this repository,
with its real Figma frames and real captures from an emulator."""
from __future__ import annotations

import json
from pathlib import Path

from sqlmodel import Session

from .i18n import t
from .models import Project, Run
from .services import figma, runner
from .store import Store, add_capture, add_design, create_project, parse_capture, project_by_name, screen_named, screens_of

HERE = Path(__file__).resolve().parent / "sample_data"
NAME, FILE_KEY = "manual-sample", "K5tY0ymejS7gSqbPCgGnpr"
SCREENS = {"home_default": "4:146", "sunroof_open": "5:277", "ambient_default": "5:319"}


def load_sample(store: Store, s: Session) -> tuple[Project, Run | None]:
    """The project, and a run that still has to be started. None when the sample already exists."""
    if found := project_by_name(s, NAME):
        return found, None
    nodes = json.loads((HERE / "nodes.json").read_text(encoding="utf-8"))["nodes"]
    project = create_project(s, NAME, t("Manual (dữ liệu mẫu)"), package="com.aurelia.manual", figma_file=FILE_KEY)
    # The last one has no spec: it shows what comparing with only an image looks like.
    for name, source in [*((n, n) for n in SCREENS), ("ambient_image_only", "ambient_default")]:
        screen = screen_named(s, project.id, name, create=True)
        spec = figma.to_spec(nodes[SCREENS[source]]["document"], name, FILE_KEY, "dp", None) if name in SCREENS else None
        if spec:
            screen.figma_node = SCREENS[name]
        add_design(store, s, screen, (HERE / f"{source}.figma.png").read_bytes(), spec, "figma" if spec else "upload")
        capture = parse_capture((HERE / f"{source}.capture.json").read_bytes(), source)
        add_capture(store, s, screen, (HERE / f"{source}.capture.png").read_bytes(), {**capture, "screen_id": name}, device="Emulator 800×480")
    return project, runner.create_run(s, project, screens_of(s, project.id))
