"""ui-match: the same steps as the web app, for the skill and the terminal.

Exit codes of run and verify: 0 PASS, 1 FAIL, 2 ERROR. The other commands: 0 done, 2 failed.
There is deliberately no command that changes a threshold, a mask, a mapping or a finding, or that
sets VERIFIED: a person does that in the web app.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import socket
import sys
import threading
import webbrowser
from collections import Counter
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import quote

from .i18n import t
from .llm import settings as llm_settings
from .services import assets, codegen, design, device, exported, figma, pick, pipeline, region, report, review, robolectric, runner, setup, start, token, workflow
from .services.repo import SETTINGS, find_repo, load_config
from .store import Store, UserError, default_data_dir, project_by_name, screens_of, text_of

NO_TOKEN = "Chưa có token Figma. Chạy ui-match token, hoặc lưu token ở trang Thiết kế của ứng dụng web."
EXIT = {"PASS": 0, "FAIL": 1}


heard: ContextVar = ContextVar("heard", default=None)  # the chat of the web app listens to the notes of its own commands


def note(message: str) -> None:
    """Progress goes to stderr, so that stdout is only JSON with --json."""
    if listener := heard.get():
        return listener(message)
    print(t(message), file=sys.stderr, flush=True)


def here(a) -> Path:
    """The folder to work in. The chat names the one of its app, because all threads of the web app share the current folder."""
    return getattr(a, "folder", None) or Path.cwd()


def store_of(a) -> Store:
    return getattr(a, "store", None) or Store(a.data)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ui-match", description=t("So giao diện của ứng dụng Android với thiết kế Figma."))
    commands = p.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help=t("mở ứng dụng web, máy khác trong mạng cũng mở được"))
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--local", action="store_true", help=t("chỉ cho máy này mở ứng dụng web"))
    serve.add_argument("--share", action="store_true", help=argparse.SUPPRESS)  # the default since 1.3.0
    serve.add_argument("--data", help=t("thư mục dữ liệu, mặc định là UI_MATCH_DATA hoặc .ui-match trong thư mục người dùng"))

    c = commands.add_parser("setup", help=t("cài đặt cho một kho mã ứng dụng: kiểm tra máy, token, kỹ năng cho trợ lý, rồi mở ứng dụng web"))
    c.add_argument("--repo", type=Path, default=Path("."), help=t("thư mục kho mã của ứng dụng, mặc định là thư mục hiện tại"))
    c.add_argument("--agent", action="append", choices=sorted(setup.AGENTS), default=[], help=t("trợ lý đang dùng, mặc định là tự nhận ra"))
    c.add_argument("--no-serve", action="store_true", help=t("không mở ứng dụng web sau khi cài"))
    c.add_argument("--local", action="store_true", help=t("chỉ cho máy này mở ứng dụng web"))
    c.add_argument("--share", action="store_true", help=argparse.SUPPRESS)
    c.add_argument("--port", type=int, default=8000)
    c.add_argument("--data", help=argparse.SUPPRESS)

    c = commands.add_parser("doctor", help=t("kiểm tra máy đã đủ thiết bị, token và kho mã chưa"))
    c.add_argument("--json", action="store_true", help=t("in JSON ra màn hình"))
    c.add_argument("--data", help=argparse.SUPPRESS)
    c = commands.add_parser("llm", help=t("thử LLM đang kết nối: trả lời, gọi công cụ, xem ảnh"))
    c.add_argument("--data", help=argparse.SUPPRESS)
    c = commands.add_parser("token", help=t("lưu token Figma vào cơ sở dữ liệu của UI Match"))
    c.add_argument("link", nargs="?", help=t("liên kết tệp Figma để thử token trước khi lưu"))
    c.add_argument("--data", help=argparse.SUPPRESS)
    c = commands.add_parser("frames", help=t("liệt kê các khung trong một tệp Figma"))
    c.add_argument("link", help=t("liên kết tệp Figma"))
    c.add_argument("--size", help=t("cỡ màn hình trong Figma, ví dụ 1920x720, khi nhiều màn hình nằm trong một khung lớn"))
    c.add_argument("--json", action="store_true", help=t("in JSON ra màn hình"))
    c.add_argument("--data", help=argparse.SUPPRESS)
    c = commands.add_parser("cases", help=t("sinh ca kiểm thử kèm ảnh mẫu từ liên kết Figma, chưa cần có giao diện"))
    c.add_argument("link", nargs="+", help=t("liên kết tệp Figma; liên kết của một khung thì chỉ lấy khung đó, hoặc các màn hình bên trong nó. Nhiều liên kết: mỗi liên kết là một màn hình. Hoặc tệp từ tiện ích UI Match trong Figma"))
    c.add_argument("--all", action="store_true", help=t("lấy mọi màn hình trong tệp"))
    c.add_argument("--frame", action="append", default=[], help=t("node id của khung cần lấy, dùng được nhiều lần"))
    c.add_argument("--size", help=t("cỡ màn hình trong Figma, ví dụ 1920x720, khi nhiều màn hình nằm trong một khung lớn"))
    c.add_argument("--module", help=t("mô-đun của ứng dụng, cần khi kho mã có nhiều ứng dụng"))
    c.add_argument("--json", action="store_true", help=t("in JSON ra màn hình"))
    c.add_argument("--data", help=argparse.SUPPRESS)
    c = commands.add_parser("pick", help=t("từ một liên kết chung: liệt kê các màn hình trong bản thiết kế lớn, và lấy những màn hình đã chọn"))
    c.add_argument("link", help=t("liên kết của tệp, trang hoặc khung lớn chứa các màn hình"))
    c.add_argument("take", nargs="*", metavar="name=node", help=t("lấy khung này và đặt tên, ví dụ \"Seat / Heating=12:34\". Bỏ trống để xem bản thiết kế có gì"))
    c.add_argument("--size", help=t("cỡ màn hình thật của xe, ví dụ 1920x720. Bản thiết kế vẽ nhỏ hơn được đưa về cỡ này"))
    c.add_argument("--find", action="append", default=[], help=t("tìm khung theo từ, dùng được nhiều lần"))
    c.add_argument("--picture", metavar="NODE", help=t("lưu ảnh của một khung để xem"))
    c.add_argument("--fresh", action="store_true", help=t("đọc lại Figma, khi bản thiết kế đã đổi"))
    c.add_argument("--module", help=t("mô-đun của ứng dụng, cần khi kho mã có nhiều ứng dụng"))
    c.add_argument("--json", action="store_true", help=t("in JSON ra màn hình"))
    c.add_argument("--data", help=argparse.SUPPRESS)
    c = commands.add_parser("install-skill", help=t("chép kỹ năng cho trợ lý lập trình vào kho mã hiện tại"))
    c.add_argument("--agent", action="append", choices=sorted(setup.AGENTS), default=[], help=t("trợ lý đang dùng, mặc định là copilot (.github/skills)"))
    c.add_argument("--dir", action="append", type=Path, default=[], help=t("thư mục kỹ năng riêng của trợ lý"))
    c.add_argument("--agents-md", action="store_true", help=t("thêm chỉ dẫn vào AGENTS.md, cho trợ lý không đọc thư mục kỹ năng"))

    def command(name: str, text: str, many=True):
        c = commands.add_parser(name, help=t(text))
        c.add_argument("--project", help=t("tên dự án, mặc định lấy từ ui-match/screens.yaml của kho mã hiện tại"))
        c.add_argument("--screen", action="append" if many else "store", required=not many, help=t("chỉ làm màn hình này" + (", dùng được nhiều lần" if many else "")))
        c.add_argument("--json", action="store_true", help=t("in JSON ra màn hình"))
        c.add_argument("--data", help=argparse.SUPPRESS)
        return c

    command("sync", "tải thiết kế từ Figma và ghi thông số vào kho mã")
    command("gen", "sinh tệp thẻ và kiểm thử Compose từ thông số")
    command("status", "trạng thái và bước tiếp theo của từng màn hình")
    c = command("review", "mở trang để người dùng duyệt ca kiểm thử và ảnh, rồi chờ duyệt xong")
    c.add_argument("--wait", type=float, default=9, metavar="MINUTES", help=t("chờ tối đa bao nhiêu phút, 0 là chỉ mở trang"))
    c.add_argument("--port", type=int, default=8000, help=t("port của ứng dụng web; đang bận thì dùng port trống kế tiếp"))
    c.add_argument("--no-open", action="store_true", help=t("không mở trình duyệt, chỉ in địa chỉ"))
    c = commands.add_parser("updates", help=t("so bản thiết kế mới trong Figma với bản đang dùng: màn hình nào cần viết kiểm thử, sửa kiểm thử hay sửa giao diện"))
    c.add_argument("link", nargs="?", help=t("liên kết chứa các màn hình, mặc định là liên kết đã dùng với ui-match pick"))
    c.add_argument("--apply", nargs="+", metavar="screen[=node]", help=t("lấy bản thiết kế mới cho các màn hình này; =node khi màn hình nằm ở khung khác"))
    c.add_argument("--seen", action="store_true", help=t("đã xem hết các khung mới, lần sau không báo lại"))
    c.add_argument("--project", help=t("tên dự án, mặc định lấy từ ui-match/screens.yaml của kho mã hiện tại"))
    c.add_argument("--json", action="store_true", help=t("in JSON ra màn hình"))
    c.add_argument("--data", help=argparse.SUPPRESS)
    c = command("assets", "xuất biểu tượng và ảnh của các element trong Figma vào ui-match/assets")
    c.add_argument("--only", action="append", default=[], help=t("chỉ lấy biểu tượng hay ảnh này: tên, tên lớp hoặc node id, dùng được nhiều lần"))
    c.add_argument("--scale", type=float, choices=tuple(assets.DENSITY), default=2, help=t("độ phân giải của ảnh PNG, 2 là xhdpi"))
    c.add_argument("--png", action="store_true", help=t("xuất thêm biểu tượng thành PNG, cho biểu tượng không đổi được thành vector drawable"))
    c.add_argument("--list", action="store_true", help=t("chỉ liệt kê, không tải về"))
    command("changes", "người thiết kế đã đổi gì so với bản đã nghiệm thu", many=False)
    for name, text in (("run", "chạy kiểm thử Compose, so với Figma, tạo báo cáo"),
                       ("verify", "biên dịch sạch, chạy lại tất cả, kiểm tra không ai sửa tệp được sinh, ngưỡng hay vùng che")):
        c = command(name, text)
        c.add_argument("--device", action="append", help=t("số sê-ri của thiết bị, cần khi có nhiều thiết bị, dùng được nhiều lần"))
        c.add_argument("--all-devices", action="store_true", help=t("chạy cùng lúc trên mọi thiết bị đang kết nối"))
        c.add_argument("--out", type=Path, help=t("ghi báo cáo HTML và JSON vào thư mục này"))
        if name == "verify":
            c.add_argument("--robolectric", action="store_true", help=t("không cần thiết bị: vẽ trên máy này, báo cáo sẽ ghi là chưa kiểm tra trên thiết bị"))
        if name == "run":
            c.add_argument("--build", action="store_true", help=t("biên dịch lại APK trước khi chạy"))
            c.add_argument("--robolectric", action="store_true", help=t("vẽ màn hình ngay trên máy này bằng Robolectric, không cần thiết bị; đây là mặc định"))
            c.add_argument("--on-device", action="store_true", help=t("chạy trên thiết bị đang kết nối, thay cho Robolectric"))
            c.add_argument("--open", action="store_true", help=t("mở kết quả trong ứng dụng web khi chạy xong"))
            c.add_argument("--port", type=int, default=8000, help=t("port của ứng dụng web; đang bận thì dùng port trống kế tiếp"))
            c.add_argument("--source", choices=("compose", "existing"), help=t("existing: dùng ảnh đã chụp, không cần thiết bị"))
            c.add_argument("--fix-round", type=int, choices=range(0, 4), default=0, metavar="0..3", help=t("vòng sửa thứ mấy của kỹ năng"))
    return p


def open_project(store: Store, s, name: str | None):
    root = find_repo(Path.cwd())
    if root and name in (None, load_config(root).project):
        project = workflow.open_repo(store, s, root)
        s.commit()
        return project
    project = project_by_name(s, name) if name else None
    if not project:
        raise UserError(f"Không tìm thấy dự án “{name}”." if name else "Không thấy ui-match/screens.yaml. Chạy trong kho mã của ứng dụng, hoặc thêm --project.")
    return project


def chosen(s, project, names: list[str] | None) -> list:
    screens = screens_of(s, project.id)
    if unknown := set(names or ()) - {x.name for x in screens}:
        raise UserError(f"Không có màn hình “{sorted(unknown)[0]}” trong dự án {project.name}.")
    return [x for x in screens if not names or x.name in names]


def kept(a) -> Store | None:
    """The data of this machine, if there is any: only looking must not make a data folder."""
    folder = Path(a.data) if a.data else default_data_dir()
    return Store(folder) if (folder / "ui-match.db").is_file() else None


def figma_of(store: Store | None, tools):
    value = token.get(store)
    if not value and tools["figma"] is figma.FigmaClient:
        raise UserError(NO_TOKEN)
    return tools["figma"](value or "")


def do_sync(a, store, s, project, tools):
    config = workflow.config_of(project)
    nodes = {x.name: x.figma_node for x in chosen(s, project, a.screen) if x.figma_node and (not config or config.screen(x.name))}
    client = figma_of(store, tools)
    done = workflow.sync(store, s, project, client, nodes)
    s.commit()
    rows = [{"screen_id": n, "version": d.version} for n, d in zip(nodes, done)]
    return {"schema_version": 1, "designs": rows}, [f"{r['screen_id']}: version {r['version']}" for r in rows]


def do_gen(a, store, s, project, tools):
    changed = workflow.gen(s, project)
    s.commit()
    return {"schema_version": 1, "changed_files": changed}, changed or ["Không có gì thay đổi."]


def do_status(a, store, s, project, tools):
    config = workflow.config_of(project)
    if not config:
        raise UserError("Dự án này chưa gắn với kho mã có ui-match/screens.yaml.")
    rows = pipeline.status(store, s, project, config, [x.name for x in chosen(s, project, a.screen)])
    for r in rows:
        if problem := r.pop("problem", None):
            note(f"{r['screen_id']}: {problem}")
    lines = [f"{r['screen_id']:<28}{r['state']:<13}{r['next_step']:<16}{', '.join(r['missing_tags'])}" for r in rows]
    return {"schema_version": 1, "screens": rows}, lines


def do_review(a, store, s, project, tools):
    if not workflow.config_of(project):
        raise UserError("Dự án này chưa gắn với kho mã có ui-match/screens.yaml.")
    names, pid = [x.name for x in chosen(s, project, a.screen)], project.id
    s.commit()  # the web app writes while this waits
    found = review.look(store, pid, names)
    if found["done"]:
        return {"schema_version": 1, "url": None, **found}, ["Không có màn hình nào chờ duyệt."]
    port, _ = review.server(store, pid, a.port, tools.get("server") or review.start_server)
    page = review.path_for(store, pid, names)
    url = f"{report.BASE_URL}{page}" if "UI_MATCH_URL" in os.environ else f"http://127.0.0.1:{port}{page}"
    urls = [url, *(f"http://{x}:{port}{page}" for x in own_addresses())]
    note(f"Duyệt tại: {url}")
    if not a.no_open and review.can_open_browser() and not (review.ask(store, port, pid) or {}).get("watched"):
        webbrowser.open(url)
    found = review.wait(store, pid, names, port, a.wait * 60)
    lines = [f"Còn {len(found['waiting'])} màn hình chờ duyệt: {url}"] if found["waiting"] else ["Đã duyệt xong."]
    return {"schema_version": 1, "url": url, "other_urls": urls[1:], **found}, lines


DO_TEXT = {"write_tests": "viết kiểm thử", "implement": "viết giao diện", "update_tests": "sửa kiểm thử", "update_implementation": "sửa giao diện", "ask_person": "hỏi người dùng"}


def do_updates(a, store, s, project, tools):
    client = figma_of(store, tools)
    if a.apply:
        chosen_ = {name: node.replace("-", ":") if node and "@" not in node else node or None for name, _, node in (x.partition("=") for x in a.apply)}
        done = design.update(store, s, project, client, chosen_, a.link)
        s.commit()
        return done, [f"{n}: ui-match/specs/{n}.png" for n in done["updated"]]
    if a.seen:
        waiting = design.seen(store, project, client, a.link)
        return {"schema_version": 1, "still_waiting": waiting}, waiting or ["Mọi màn hình đang dùng bản thiết kế mới nhất."]
    report = design.save_report(store, project, design.check(store, project, client, a.link))
    if not report["quick_check"]:
        note("Token chưa có quyền file_metadata:read, nên mỗi lần kiểm tra phải đọc cả bản thiết kế và tốn lượt gọi Figma.")
    lines = [f"{r['screen_id']}: " + ", ".join(t(DO_TEXT[x]) for x in r["do"]) for r in report["screens"] if r["do"]]
    lines += [f"{f['node_id']} {f['name']}: " + ", ".join(t(DO_TEXT[x]) for x in f["do"]) for f in report["new"]]
    return report, lines or ["Mọi màn hình đang dùng bản thiết kế mới nhất."]


def do_assets(a, store, s, project, tools):
    config = workflow.config_of(project)
    if not config:
        raise UserError("Dự án này chưa gắn với kho mã có ui-match/screens.yaml.")
    names = [x.name for x in chosen(s, project, a.screen) if config.screen(x.name)]
    done = assets.export(store, config, figma_of(store, tools), names, a.only, a.scale, a.list, a.png)
    return done, [f"{x['name']}: {x['state']}, " + ", ".join(dict.fromkeys(u["screen_id"] for u in x["used_in"])) for x in done["assets"]] or ["Không có biểu tượng hay ảnh nào trong các màn hình này."]


def do_changes(a, store, s, project, tools):
    screen = chosen(s, project, [a.screen])[0]
    config = workflow.config_of(project)
    spec = codegen.read_spec(config, screen.name) if config else None
    if not spec:
        raise UserError("Màn hình này chưa có thông số.")
    found = pipeline.changes(store, s, screen, spec, config.read_lock())
    lines = [f"{c['element_id']}: {c['change']}" + (f" {c['from']} thành {c['to']}" if "to" in c else "") for c in found]
    return {"schema_version": 1, "screen_id": screen.name, "changes": found}, lines or ["Không có thay đổi so với bản đã nghiệm thu."]


def own_addresses() -> list[str]:
    from aioice.ice import get_host_addresses  # the addresses that the live screen uses, too
    found = [x for x in get_host_addresses(use_ipv4=True, use_ipv6=False) if not x.startswith("169.254.")]  # those lead nowhere
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # sends nothing, only asks which address leads out of this computer
            main = s.getsockname()[0]
        except OSError:
            main = None
    return sorted(found, key=lambda x: x != main)


def person_at_keyboard() -> bool:
    """A coding agent on Windows may start this with NUL as input, which isatty() takes for a console."""
    if not sys.stdin or not sys.stdin.isatty():
        return False
    if sys.platform != "win32":
        return True
    import ctypes
    import msvcrt
    mode = ctypes.c_ulong()
    return bool(ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdin.fileno())), ctypes.byref(mode)))


def pick_devices(wanted: list[str] | None, everything: bool, serials: list[str], preferred: str | None = None) -> list[str]:
    for serial in wanted or ():
        if serial not in serials:
            raise UserError(f"Không thấy thiết bị {serial}. Đang có: {', '.join(serials) or 'không có thiết bị nào'}.")
    if wanted and not everything:
        return list(dict.fromkeys(wanted))
    if not serials:
        raise UserError("Không có thiết bị nào đang kết nối.")
    if len(serials) > 1 and not everything and preferred in serials:
        return [preferred]  # chosen on the Device page
    if len(serials) > 1 and not everything:
        raise UserError(f"Có nhiều thiết bị, thêm --device hoặc --all-devices: {', '.join(serials)}.")
    return serials


def do_run(a, store, s, project, tools):
    config = workflow.config_of(project)
    verify = a.command == "verify"
    source = "compose" if verify else a.source or ("compose" if config else "existing")
    if verify and not config:
        raise UserError("nghiệm thu cần kho mã có ui-match/screens.yaml.")
    screens = chosen(s, project, a.screen)
    if source == "compose" and config:
        screens = [x for x in screens if config.screen(x.name)]
    wants_device = verify and not getattr(a, "robolectric", False) or getattr(a, "on_device", False) or a.device or a.all_devices
    if a.robolectric and (source != "compose" or getattr(a, "on_device", False) or a.device or a.all_devices):
        raise UserError("--robolectric không dùng chung với --device, --on-device, --all-devices hoặc ảnh đã chụp.")
    preview = source == "compose" and not wants_device
    if preview and not heard.get():  # a hint for who types commands
        note("Chạy trên máy này bằng Robolectric. Muốn chạy trên thiết bị thì thêm --on-device.")
    serials = [robolectric.SERIAL] if preview else pick_devices(a.device, a.all_devices, tools["serials"](), project.device) if source == "compose" else [None]
    runs = runner.create_batch(s, project, screens, serials, kind="verify" if verify else "compare", source=source,
                               build=getattr(a, "build", False), fix_round=getattr(a, "fix_round", 0))
    s.commit()
    tools.get("started", lambda ids: None)([r.id for r in runs])
    status = runner.execute_all(store, runs, echo=heard.get() or note, **tools["execution"])
    s.expire_all()
    results = [report.run_json(s, run) for run in runs]
    if getattr(a, "fix_round", 0) and len(runs) == 1:
        for x in screens:
            rounds = pipeline.fix_rounds(s, x)
            if len(rounds) > 1 and rounds[-1] >= rounds[-2] and rounds[-1]:
                note(f"{x.name}: vòng {a.fix_round} không giảm lỗi ({rounds[-2]} thành {rounds[-1]}). Dừng sửa và để người xem.")
    lines = []
    for run, data in zip(runs, results):
        name = f"[{run.serial}] " if len(runs) > 1 else ""
        lines += [f"{name}{x['screen_id']}: {x['result']} {x['checks']['passed']}/{x['checks']['total']}" for x in data["screens"]]
        if a.out:
            folder = a.out / "".join(c if c.isalnum() or c in "-." else "_" for c in run.serial) if len(runs) > 1 else a.out
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "report.html").write_text(report.standalone_html(store, s, run), encoding="utf-8")
            (folder / "report.json").write_text(text_of(data), encoding="utf-8")
    address = report.BASE_URL
    if getattr(a, "open", False):
        port, _ = review.server(store, project.id, a.port, tools.get("server") or review.start_server)
        address = report.BASE_URL if "UI_MATCH_URL" in os.environ else f"http://127.0.0.1:{port}"
        results = [report.run_json(s, run, address) for run in runs]
    data = results[0] if len(runs) == 1 else {
        "schema_version": 1, "result": status, "report_url": f"{address}/batches/{runs[0].id}",
        "runs": [{"device": run.serial, **x} for run, x in zip(runs, results)]}
    if getattr(a, "open", False):
        page = data["report_url"]
        if len(runs) == 1 and len(rows := report.run_screens(s, runs[0].id)) == 1 and rows[0].status in ("PASS", "FAIL") and not runs[0].violations:
            page = f"{address}/runs/{runs[0].id}/screens/{rows[0].id}"
        note(f"Kết quả: {page}")
        if review.can_open_browser():
            webbrowser.open(page)
    lines += [t(v) for run in runs for v in run.violations]
    return data, [*lines, f"Kết quả: {status}", f"Báo cáo: {data['report_url']}"], EXIT.get(status, 2)


def do_doctor(a, tools):
    rows = setup.doctor(here(a), tools["serials"], kept(a))
    rows = [{**r, "detail": t(r["detail"])} for r in rows]
    ok = all(r["ok"] for r in rows if r["check"] != "device")  # only verify needs one
    return {"schema_version": 1, "ok": ok, "checks": rows}, [f"{'OK ' if r['ok'] else '!! '} {r['check']:<12} {r['detail']}" for r in rows], 0 if ok else 2


def do_setup(a, tools) -> str:
    """Everything a new PC or a new repository needs. Safe to run again. Returns the page to open."""
    root = next((p for p in (a.repo.resolve(), *a.repo.resolve().parents) if any((p / n).is_file() for n in SETTINGS)), None)
    if not root:
        raise UserError("Không thấy settings.gradle. Đặt thư mục ui-match vào gốc kho mã của ứng dụng Android rồi chạy lại.")
    note(f"Kho mã: {root}")
    store = store_of(a)
    if not token.get(store) and person_at_keyboard():
        note("Token Figma: trong Figma vào Settings, Security, Personal access tokens, chọn quyền file_content:read và file_metadata:read.")
        value = getpass.getpass(t("Dán token rồi Enter, hoặc chỉ Enter để làm sau (không hiện khi gõ): ")).strip()
        if value:
            token.save(store, value)
    folders = dict.fromkeys(str(Path(f).relative_to(root).parent.as_posix()) for f in setup.install_skill(root, a.agent or setup.agents_in(root), [], False, note) if f.endswith("SKILL.md"))
    note(f"Kỹ năng cho trợ lý: {', '.join(folders)}")
    for r in setup.doctor(root, tools["serials"], store):
        if r["check"] != "repo" or find_repo(root):
            note(f"{'OK ' if r['ok'] else '!! '} {r['check']:<12} {t(r['detail'])}")
    if not find_repo(root):
        note("Kho mã chưa có màn hình nào: dán liên kết Figma vào khung trò chuyện của ứng dụng web.")
        return f"/?repo={quote(str(root))}"
    with store.session() as s:
        project = workflow.open_repo(store, s, root)
        s.commit()
        return f"/?repo={quote(str(root))}"


def serve(a, first_page: str | None = None) -> int:
    if first_page and review.ask(store_of(a), a.port, 0):  # a second double click
        webbrowser.open(f"http://127.0.0.1:{a.port}{first_page}")
        return 0
    import uvicorn

    from .main import create_app
    if not a.local:
        for address in own_addresses():
            note(f"Máy khác trong mạng mở: http://{address}:{a.port}")
        if sys.platform == "win32":
            note("Máy khác không mở được thì cho phép Python trong Windows Firewall, cả với mạng Public.")
        note("Ai trong mạng cũng xem và điều khiển được thiết bị, sửa cài đặt và duyệt màn hình.")
    if first_page:
        url = f"http://127.0.0.1:{a.port}{first_page}"
        note(f"Ứng dụng web: {url} (Ctrl+C để dừng)")
        threading.Timer(1.5, webbrowser.open, [url]).start()
    uvicorn.run(create_app(store_of(a), shared=not a.local), host="127.0.0.1" if a.local else "0.0.0.0", port=a.port,
                ws_per_message_deflate=False,  # H.264 does not get smaller, only later
                log_level="warning" if first_page else None)
    return 0


def do_llm(a, tools):
    rows = llm_settings.check(store_of(a))
    return {}, [f"{'OK ' if ok else '!! '} {t(text)}" for ok, text in rows], 0 if all(ok for ok, _ in rows) else 2


def do_token(a, tools):
    value = getpass.getpass(t("Dán token Figma (không hiện khi gõ): ")).strip()
    if not value:
        raise UserError("Chưa có token.")
    if a.link:
        tools["figma"](value).frames(figma.parse_link(a.link)[0])
    token.save(store_of(a), value)
    return {}, ["Đã lưu token."], 0


def sizes_of(a) -> list[tuple[int, int]]:
    if not a.size:
        return []
    found = re.fullmatch(r"(\d+)\s*[x×]\s*(\d+)", a.size.strip())
    if not found:
        raise UserError("--size phải có dạng 1920x720.")
    return [(int(found[1]), int(found[2]))]


def do_frames(a, tools):
    client = figma_of(kept(a), tools)
    key, node = figma.parse_link(a.link)
    frames = client.frames(key, node)
    start.arrange(frames, sizes_of(a))
    for f in frames:
        f.pop("guides", None)
    return ({"schema_version": 1, "figma_file": key, "linked_node": node, "frames": frames},
            [f"{'  ' if f.get('parent') else ''}{f['node_id']:<12}{f['w']} × {f['h']:<8}{f['name']}" for f in frames
             if not f.get("parent") or f.get("screen")], 0)


def do_cases(a, tools):
    if len(a.link) == 1 and Path(a.link[0]).is_file():
        with open(a.link[0], "rb") as file:
            client = exported.read(file)
        key, listed, frames, skipped = client.key, [], start.exact(client.frames), []
    else:
        client = figma_of(kept(a), tools)
        key, nodes, several = figma.parse_links(" ".join(a.link))
        if several:
            listed, frames, skipped = [], start.exact(client.exactly(key, nodes)), []
        else:
            node = nodes[0] if nodes else None
            listed = client.frames(key, node)
            frames, skipped = start.choose(listed, node, a.frame, a.all, sizes_of(a))
            frames = [{**f, "component": start.is_component(f, listed)} for f in frames]
    store = store_of(a)
    with store.session() as s:
        made = start.from_frames(store, s, here(a), client, key, frames, a.module)
        s.commit()
    config, ids = made["config"], made["ids"]
    for f in skipped:
        note(f"Bỏ qua khung “{f['name']}” ({f['w']} × {f['h']}) vì khác cỡ các màn hình. Muốn lấy thì thêm --frame {f['node_id']}.")
    unclear = {f["node_id"] for f in start.designs(listed, sizes_of(a)) if not f.get("board")}
    for f in frames:
        if f["node_id"] in unclear:
            note(f"Khung “{f['name']}” ({f['w']} × {f['h']}) lớn hơn một màn hình. Nếu nó chứa nhiều màn hình, hãy chọn trên ảnh ở trang Thiết kế của ứng dụng web.")
    for h in made["hints"]:
        note(h)
    rows = [{"screen_id": i, "frame": f["name"], "case": f"ui-match/cases/{i}.md", "image": f"ui-match/specs/{i}.png",
             "test": f"{config.test_class(config.screen(i))}#{i}", "checked_elements": len(codegen.read_spec(config, i)["elements"])}
            for i, f in zip(ids, frames)]
    data = {"schema_version": 1, "cases": rows, "changed_files": made["changed"], "empty_screens": made["empty"], "todo": [t(h) for h in made["hints"]],
            "skipped_frames": [f["node_id"] for f in skipped]}
    lines = [f"{r['screen_id']}: {r['case']}, {r['checked_elements']} thành phần" for r in rows]
    return data, [*lines, "Xem và duyệt: chạy ui-match serve, mở dự án rồi vào trang Ca kiểm thử."], 0


def do_pick(a, tools):
    store, key, size = store_of(a), figma.parse_link(a.link)[0], pick.size_of(a.size)
    made = []

    def client():
        made.append(made[0] if made else figma_of(store, tools))
        return made[0]

    frames = (design := pick.outline(store, client, a.link, a.fresh))["frames"]
    size = size or pick.display_of(frames)
    if a.take:
        pairs = [(name.strip(), node if "@" in node else node.replace("-", ":")) for name, _, node in (x.partition("=") for x in a.take)]
        if (bad := next((name for name, node in pairs if not name or not node), None)) is not None:
            raise UserError(f"“{bad}” phải có dạng tên=node, ví dụ \"Seat / Heating=12:34\".")
        if len({start.screen_id(name, set()) for name, _ in pairs}) < len(pairs):
            raise UserError("Hai màn hình không được cùng tên.")
        with store.session() as s:
            config, _ = start.declare(here(a), key, [], a.module, start.repositories(s))
            done = pick.take(store, s, config, client(), key, dict(pairs), size, a.link)
            s.commit()
        for h in done["hints"]:
            note(h)
        config = done["config"]
        rows = [{"screen_id": i, "figma_node": config.screen(i).figma_node, "case": f"ui-match/cases/{i}.md", "image": f"ui-match/specs/{i}.png",
                 "test": f"{config.test_class(config.screen(i))}#{i}", "checked_elements": len(codegen.read_spec(config, i)["elements"])} for i in done["ids"]]
        return ({"schema_version": 1, "cases": rows, "changed_files": done["changed"], "empty_screens": done["empty"], "todo": [t(h) for h in done["hints"]]},
                [f"{r['screen_id']}: {r['image']}" for r in rows], 0)
    if a.picture:
        file = store.overview_file(key, a.picture)
        if a.fresh or not file.is_file():
            f = next((f for f in frames if f["node_id"] == a.picture), None)
            if not f:
                raise UserError(f"Không có khung {a.picture} trong bản thiết kế này.")
            file.write_bytes(client().overview(key, a.picture, max(f["w"], f["h"])))
        return {"schema_version": 1, "node_id": a.picture, "image": str(file)}, [str(file)], 0
    root = find_repo(here(a))
    taken = {region.base(x.figma_node): x.id for x in load_config(root).screens} if root else {}
    data = {"schema_version": 1, "display": f"{size[0]}x{size[1]}" if size else None, "read_at": design["read"]}
    if a.find:
        data["found"] = [{"find": text, "frames": pick.candidates(frames, text, size)} for text in a.find]
        shown = [f for x in data["found"] for f in x["frames"]]
    else:
        screens, beside = pick.split(frames, size)
        data["screens"], data["beside"] = ([pick.brief(f) | {"screen_id": taken.get(f["node_id"])} for f in x] for x in (screens, beside[:150]))
        data["parts"] = [pick.brief(f) | {"on_screen": f["on"], "screen_id": taken.get(f["node_id"])} for f in pick.parts(frames, screens, beside)[:150]]
        data["sizes"] = [{"size": f"{w}x{h}", "frames": n} for (w, h), n in Counter((f["w"], f["h"]) for f in frames).most_common(15)]
        shown = data["screens"]
    return data, [f"{f['node_id']:<12}{f['size']:<12}{f['name']}" for f in shown], 0


def do_install_skill(a, tools):
    return {}, setup.install_skill(here(a), a.agent, a.dir, a.agents_md, note), 0


# These work without a project.
SETUP = {"doctor": do_doctor, "token": do_token, "llm": do_llm, "frames": do_frames, "cases": do_cases, "pick": do_pick, "install-skill": do_install_skill}
DO = {"sync": do_sync, "gen": do_gen, "status": do_status, "changes": do_changes, "review": do_review, "updates": do_updates, "assets": do_assets, "run": do_run, "verify": do_run}


def main(argv: list[str] | None = None, *, figma_client=figma.FigmaClient, serials=device.list_serials, execution: dict | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # Vietnamese on a Windows console
    given = sys.argv[1:] if argv is None else argv
    a = parser().parse_args(given or ["serve"])
    tools = {"figma": figma_client, "serials": serials, "execution": execution or {}}
    if a.command == "serve":
        return serve(a, None if given else "/")  # without a command, as on a double click: open the browser too
    try:
        if a.command == "setup":
            first_page = do_setup(a, tools)
            return 0 if a.no_serve else serve(a, first_page)
        if a.command in SETUP:
            data, lines, *code = SETUP[a.command](a, tools)
        else:
            store = store_of(a)
            with store.session() as s:
                data, lines, *code = DO[a.command](a, store, s, open_project(store, s, a.project), tools)
    except figma.FigmaError as e:
        note(f"{e.title} {e.help_text}".strip())
        return 2
    except runner.EXPECTED as e:
        note(str(e))
        return 2
    print(json.dumps(data, indent=2, ensure_ascii=False) if getattr(a, "json", False) else "\n".join(map(t, lines)))
    return code[0] if code else 0


if __name__ == "__main__":
    sys.exit(main())
