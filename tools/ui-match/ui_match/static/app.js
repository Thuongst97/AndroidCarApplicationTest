"use strict";
(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  // Names typed once (reviewer) are remembered in this browser.
  for (const input of $$("[data-remember]")) {
    const key = "ui-match." + input.dataset.remember;
    try { input.value ||= localStorage.getItem(key) || ""; } catch { /* storage is blocked */ }
    input.addEventListener("change", () => {
      try { localStorage.setItem(key, input.value.trim()); } catch { /* storage is blocked */ }
    });
  }

  // The page Test case follows what the agent writes, but never throws away a note that is being typed.
  const follow = $("[data-follow]");
  if (follow) {
    const again = () => location.replace(`${location.pathname}${follow.dataset.current ? `?screen=${encodeURIComponent(follow.dataset.current)}` : ""}`);
    $("[data-reload]", follow).addEventListener("click", again);
    const look = async () => {
      try {
        const now = await (await fetch(follow.dataset.followUrl)).json();
        if (now.state && now.state !== follow.dataset.follow) {
          const typed = $$("[data-cases] [name^=note_]").some((n) => n.value !== n.defaultValue);
          if (!typed && !$("dialog[open]")) return again();
          follow.hidden = false;
        }
      } catch { /* the server restarts */ }
      setTimeout(look, 4000);
    };
    look();
  }

  // Menus in the top bar: one open at a time, closed by a click elsewhere or Escape.
  const menus = $$("[data-menu]");
  document.addEventListener("click", (e) => { for (const m of menus) if (!m.contains(e.target)) m.open = false; });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    for (const m of menus) if (m.open) { m.open = false; $("summary", m).focus(); }
  });

  // ---- Looking at screens ------------------------------------------------------------------------
  // Displays in cars are wide, so two pictures stand above each other, as large as the window allows.
  // Zoomed in, a wide one (8:3) uses the room better side by side; a strip (4:1 and more) stays stacked.
  // All pictures of one viewer always show the same area.
  const lookers = new Map();
  const LEVELS = [0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8];
  for (const viewer of $$("[data-look]")) {
    const view = { width: 0, x: 0.5, y: 0.5, start: true }; // width of the whole picture on the page in px, 0 = fit
    const stages = $$(".stage", viewer);
    const picture = $("img", viewer);
    const measure = (zoomed) => {
      viewer.classList.toggle("zoomed", zoomed);
      for (const stage of stages) stage.style.width = "";
      const seen = stages.filter((el) => el.clientWidth);
      const full = seen[0]?.clientWidth || 0;
      const ratio = picture.naturalWidth / picture.naturalHeight;
      const rows = new Set(seen.map((el) => Math.round(el.parentElement.getBoundingClientRect().top))).size || 1;
      const room = (document.fullscreenElement === viewer ? innerHeight - 90 : innerHeight * (rows > 1 ? 0.96 : 0.84)) / rows - 34;
      const w = Math.min(full, room * ratio);
      return { full, room, w, h: w / ratio, ratio };
    };
    // 100% is one dp of the design on one px of the page, whatever size Figma exported the image in.
    const actual = () => Number(viewer.dataset.width) || picture.naturalWidth;
    const apply = () => {
      if (!picture.naturalWidth) return;
      let m = measure(false);
      if (!m.w) return;
      if (view.start) {
        // Pages open at 100%, from the left. Two pictures that are too large for that are shown whole, to compare them.
        const whole = actual() > m.w && !("actual" in viewer.dataset);
        Object.assign(view, whole ? { width: 0, x: 0.5, y: 0.5 } : { width: actual(), x: 0, y: 0 });
      }
      if (Math.abs(view.width - m.w) <= 1) view.width = 0;
      if (view.start) for (const b of $$("[data-zone]", viewer)) b.setAttribute("aria-pressed", b.dataset.zone === "" && view.width <= m.w);
      const zoomed = view.width > m.w; // larger than what fits: it can be dragged
      if (zoomed) m = measure(true);
      const w = zoomed ? Math.min(view.width, Math.max(8 * m.w, 8 * actual())) : view.width ? Math.min(m.w, Math.max(view.width, LEVELS[0] * actual())) : m.w;
      const h = w / m.ratio, wide = Math.min(m.full, w), tall = Math.min(h, m.room), scale = w / m.w;
      const shift = (centre, size, all) => Math.min(0, Math.max(size - all, size / 2 - centre * all));
      const x = shift(view.x, wide, w), y = shift(view.y, tall, h);
      if (zoomed) Object.assign(view, { width: w, x: (wide / 2 - x) / w, y: (tall / 2 - y) / h });
      else if (view.width) view.width = w;
      for (const stage of stages) {
        stage.style.width = `${wide}px`;
        stage.style.height = `${tall}px`;
        const z = $(".zoom", stage);
        z.style.width = `${m.w}px`;
        z.style.setProperty("--z", scale);
        z.style.transform = `translate(${x}px, ${y}px) scale(${scale})`;
      }
      const mini = $("[data-mini]", viewer);
      if (mini) {
        const part = (v) => `${100 * v}%`;
        mini.style.backgroundImage = `url("${picture.src}")`;
        mini.style.aspectRatio = m.ratio;
        Object.assign(mini.firstElementChild.style, { left: part(-x / w), top: part(-y / h), width: part(wide / w), height: part(tall / h) });
      }
      const label = $("[data-zoom=actual]", viewer);
      if (label) label.textContent = `${Math.round((100 * w) / actual())}%`;
    };
    const go = (width, x = view.x, y = view.y, zone = null) => {
      Object.assign(view, { width, x, y, start: false });
      apply();
      for (const b of $$("[data-zone]", viewer)) b.setAttribute("aria-pressed", zone ? b.dataset.zone === zone : b.dataset.zone === "" && !view.width);
    };
    const fit = () => go(0, 0.5, 0.5);
    const home = () => { view.start = true; apply(); };
    const current = () => view.width || measure(false).w;
    // A box in percent of the picture, with some of what is around it.
    const show = (box, fill = 0.45, zone = null) => {
      if (!box) return home();
      const least = measure(false).w;
      const m = measure(true);
      const width = Math.min((fill * m.full * 100) / box.w, (fill * m.room * m.ratio * 100) / box.h);
      go(zone ? width : Math.max(1.4 * least, Math.min(width, 1.6 * picture.naturalWidth)), (box.x + box.w / 2) / 100, (box.y + box.h / 2) / 100, zone);
    };
    lookers.set(viewer, { show, apply });
    for (const b of $$("[data-zone]", viewer)) b.addEventListener("click", () => {
      if (!b.dataset.zone) return fit();
      const [x, w] = b.dataset.zone.split(" ").map(Number);
      show({ x, w, y: 0, h: 100 }, 1, b.dataset.zone);
    });
    $("[data-mini]", viewer)?.addEventListener("click", (e) => {
      const r = e.currentTarget.getBoundingClientRect();
      go(view.width, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
    });
    for (const b of $$("[data-zoom]", viewer)) b.addEventListener("click", () => {
      const now = current() / actual();
      if (b.dataset.zoom === "fit") fit();
      else if (b.dataset.zoom === "actual") go(actual());
      else if (b.dataset.zoom === "in") go(actual() * (LEVELS.find((v) => v > now * 1.01) || LEVELS.at(-1)));
      else go(actual() * (LEVELS.findLast((v) => v < now * 0.99) || LEVELS[0]));
    });
    $("[data-full]", viewer)?.addEventListener("click", () => {
      if (document.fullscreenElement) document.exitFullscreen(); else viewer.requestFullscreen?.();
    });
    for (const stage of stages) {
      let from = null;
      stage.addEventListener("pointerdown", (e) => {
        if (!viewer.classList.contains("zoomed") || e.button || viewer.closest(".drawing")) return;
        from = { px: e.clientX, py: e.clientY, x: view.x, y: view.y, moved: false };
      });
      stage.addEventListener("pointermove", (e) => {
        if (!from) return;
        const dx = e.clientX - from.px, dy = e.clientY - from.py;
        if (!from.moved && Math.hypot(dx, dy) < 5) return;
        if (!from.moved) { from.moved = true; stage.setPointerCapture(e.pointerId); viewer.classList.add("moving"); }
        const height = (view.width * picture.naturalHeight) / picture.naturalWidth;
        go(view.width, from.x - dx / view.width, from.y - dy / height);
      });
      stage.addEventListener("pointerup", () => {
        // The click that ends a drag must not select what is under it.
        if (from?.moved) {
          const swallow = (e) => { e.stopPropagation(); e.preventDefault(); };
          stage.addEventListener("click", swallow, { capture: true, once: true });
          setTimeout(() => stage.removeEventListener("click", swallow, { capture: true }));
        }
        from = null;
        viewer.classList.remove("moving");
      });
      stage.addEventListener("pointercancel", () => { from = null; viewer.classList.remove("moving"); });
      stage.addEventListener("dragstart", (e) => e.preventDefault());
      stage.addEventListener("wheel", (e) => {
        if (e.ctrlKey || e.metaKey) { e.preventDefault(); go(current() * Math.exp(-e.deltaY / 200)); }
        else if (viewer.classList.contains("zoomed") && Math.abs(e.deltaX) > Math.abs(e.deltaY)) { e.preventDefault(); go(view.width, view.x + e.deltaX / view.width); }
      }, { passive: false });
    }
    addEventListener("resize", apply);
    viewer.addEventListener("fullscreenchange", apply);
    for (let d = viewer.closest("details"); d; d = d.parentElement.closest("details")) d.addEventListener("toggle", apply);
    if (picture.complete) apply(); else picture.addEventListener("load", apply, { once: true });
  }

  // A form that takes a while says so, and cannot be sent twice.
  // Both listeners are on the document, because htmx puts new forms into the page.
  document.addEventListener("submit", (e) => {
    const button = e.target.matches("form[data-busy]") && $("button", e.target);
    if (!button) return;
    const text = button.textContent;
    button.disabled = true;
    button.textContent = e.target.dataset.busy;
    e.target.addEventListener("htmx:afterRequest", () => { button.disabled = false; button.textContent = text; }, { once: true });
  });

  // ---- Forms that wait for Figma: a window shows each step -------------------------------------------
  // data-progress="link design": only when one of these fields is filled in, because without it nothing is slow.
  document.addEventListener("submit", async (e) => {
    const form = e.target, box = $("[data-working]");
    if (!form.matches("form[data-progress]") || !box?.showModal || (form.dataset.progress && !form.dataset.progress.split(" ").some((n) => form.elements[n].value.trim()))) return;
    e.preventDefault();
    const data = new FormData(form), begun = Date.now(), steps = $$("[data-step]", box);
    const key = Array.from(crypto.getRandomValues(new Uint8Array(12)), (x) => x.toString(16).padStart(2, "0")).join("");
    data.append("progress", key);
    const note = $("[data-working-note]", box), wait = $("[data-working-wait]", box), error = $("[data-working-error]", box), close = $("[data-working-close]", box);
    const minutes = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
    const show = (m) => {
      const at = steps.findIndex((x) => x.dataset.step === m.step);
      steps.forEach((x, i) => {
        x.className = i < at ? "done" : i === at ? "now" : "";
        $("[data-count]", x).textContent = i === at && m.total ? `${m.done}/${m.total}` : "";
      });
      wait.hidden = !m.wait_s;
      if (m.wait_s) $("b", wait).textContent = minutes(m.wait_s);
    };
    const stop = (e) => e.preventDefault(); // Escape would only hide the work, not end it
    show({ step: "read" });
    note.hidden = false; error.hidden = close.hidden = true;
    box.classList.remove("failed");
    box.addEventListener("cancel", stop);
    box.showModal();
    let working = true;
    const clock = setInterval(() => { $("[data-working-time]", box).textContent = minutes((Date.now() - begun) / 1000); }, 500);
    (async () => {
      while (working) {
        await new Promise((r) => setTimeout(r, 400));
        const m = await fetch(`/progress/${key}`).then((r) => r.json()).catch(() => ({}));
        if (working && m.step) show(m);
      }
    })();
    let problem;
    try {
      const r = await fetch(form.action, { method: "POST", body: data, headers: { accept: "application/json" } });
      const said = await r.json().catch(() => ({}));
      if (r.ok && said.url) {
        working = false; clearInterval(clock);
        steps.forEach((x) => { x.className = "done"; $("[data-count]", x).textContent = ""; });
        location.assign(said.url);
        return;
      }
      problem = typeof said.detail === "string" ? said.detail : "UI Match gặp lỗi. Xem cửa sổ đang chạy UI Match để biết lý do.";
    } catch { problem = "Mất kết nối với UI Match. Kiểm tra UI Match còn chạy không."; }
    working = false; clearInterval(clock);
    box.removeEventListener("cancel", stop);
    box.classList.add("failed");
    note.hidden = wait.hidden = true; error.hidden = close.hidden = false;
    $("p", error).textContent = problem;
    close.onclick = () => box.close();
    close.focus();
  });

  // ---- Test cases: approve, or say what is wrong -------------------------------------------------
  for (const form of $$("[data-cases]")) {
    const bar = $("[data-approve]");
    const update = () => {
      const noted = $$("[name^=note_]", form).some((el) => el.value.trim());
      $("[data-ok]", bar).disabled = noted && !$("[data-pick]:checked");
      $("[data-noted]", bar).hidden = !noted;
    };
    form.addEventListener("input", update);
    update();
    // What was typed is not lost by a click on another test case.
    const written = () => $$("[name^=note_]", form).some((el) => el.value !== el.defaultValue);
    let sending = false;
    // Ticked in the list: the same decision for all of them. Nothing ticked: only the screen on the page.
    const many = $("#many"), picks = $$("[data-pick]"), all_ = $("[data-pick-all]"), by = $("[name=by]", bar);
    const picked = () => picks.filter((p) => p.checked);
    const shown = () => picks.filter((p) => !p.closest("tr").hidden);
    const count = () => {
      const n = picked().length;
      $("[data-one]", bar).hidden = n > 0;
      $("[data-picked]", bar).hidden = !n;
      $("[data-picked] span", bar).textContent = n;
      all_.checked = n > 0 && shown().every((p) => p.checked);
      all_.indeterminate = n > 0 && !all_.checked;
      $("[data-ok]", bar).disabled = !n && written() && $$("[name^=note_]", form).some((el) => el.value.trim());
    };
    all_.addEventListener("change", () => { for (const p of shown()) p.checked = all_.checked; count(); });
    for (const p of picks) p.addEventListener("change", count);
    count(); // the browser keeps ticks when the page is loaded again
    const decide = (action) => {
      if (action !== "deleted" && !by.reportValidity()) return;
      many.elements.by.value = by.value;
      many.elements.action.value = action;
      $("[data-current-screen]", many).disabled = picked().length > 0;
      if (!picked().length) sending = true;
      many.submit();
    };
    for (const b of $$("[data-many]", many)) b.addEventListener("click", () => {
      const note = many.elements.note;
      if (b.dataset.many === "noted") {
        note.required = true;
        if (!note.reportValidity()) return;
        if (!by.value.trim()) $("#reject").close(); // the name is asked for in the bar
      }
      decide(b.dataset.many);
    });
    form.addEventListener("submit", (e) => {
      const no = e.submitter?.value === "no";
      if (picked().length || no && !$$("[name^=note_]", form).some((el) => el.value.trim())) {
        e.preventDefault();
        if (!no) return decide("approved");
        $("[data-reject-name]").textContent = picked().map((p) => p.value).join(", ") || $("[data-one]", bar).textContent;
        $("#reject").showModal();
        return;
      }
      if (no && !by.reportValidity()) return e.preventDefault();
      sending = true;
    });
    addEventListener("beforeunload", (e) => { if (!sending && written()) e.preventDefault(); });

    const picture = $("[data-look]");
    const all = [...$$("[data-spot]", form), ...$$("[data-box]", picture)];
    const same = (n) => all.filter((el) => (el.dataset.spot || el.dataset.box) === n);
    const unpick = () => {
      delete picture.dataset.focus;
      for (const el of all) el.classList.remove("focus");
    };
    const pick = (n) => {
      const again = picture.dataset.focus === n;
      unpick();
      const box = same(n).find((el) => el.dataset.box);
      if (again || !box) { lookers.get(picture).show(null); return; }
      const num = (p) => parseFloat(box.style[p]);
      picture.dataset.focus = n;
      for (const el of same(n)) el.classList.add("focus");
      const fold = $(`[data-spot="${CSS.escape(n)}"]`, form)?.closest("details");
      if (fold) fold.open = true;
      lookers.get(picture).show({ x: num("left"), y: num("top"), w: num("width"), h: num("height") });
    };
    const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
    for (const el of all) {
      const n = el.dataset.spot || el.dataset.box;
      el.addEventListener("click", () => {
        pick(n);
        if (el.dataset.spot && picture.dataset.focus && picture.getBoundingClientRect().top < 0) picture.scrollIntoView({ block: "start", behavior });
      });
      el.addEventListener("mouseenter", () => { for (const x of same(n)) x.classList.add("on"); });
      el.addEventListener("mouseleave", () => { for (const x of same(n)) x.classList.remove("on"); });
      if (el.dataset.spot) el.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); el.click(); } });
    }
    for (const b of $$("[data-zoom=fit], [data-zone]", picture)) b.addEventListener("click", unpick);
    $("[data-numbers]", picture)?.addEventListener("click", (e) => {
      const on = !picture.classList.toggle("no-numbers");
      e.currentTarget.setAttribute("aria-pressed", on);
    });
  }

  // The list of test cases: hide it for a long display, find a name in it.
  const caseArea = $("[data-case]");
  if (caseArea) {
    const showList = (on) => {
      caseArea.classList.toggle("alone", !on);
      $("[data-list-show]", caseArea).hidden = on;
      try { localStorage.setItem("ui-match.case-list", on ? "" : "hidden"); } catch { /* storage is blocked */ }
      lookers.get($("[data-look]", caseArea)).apply();
    };
    $("[data-list]", caseArea).addEventListener("click", () => showList(false));
    $("[data-list-show]", caseArea).addEventListener("click", () => showList(true));
    try { if (localStorage.getItem("ui-match.case-list")) showList(false); } catch { /* storage is blocked */ }
    $("[data-find]", caseArea)?.addEventListener("input", (e) => {
      for (const row of $$("[data-name]", caseArea)) row.hidden = !row.dataset.name.includes(e.target.value.trim().toLowerCase());
    });
    const names = $(".case-names", caseArea), now = $("tr.on", names);
    if (now) names.scrollTop = now.offsetTop - names.clientHeight / 2;
  }

  document.addEventListener("change", (e) => { if (e.target.closest("[data-autosubmit]")) e.target.form.submit(); });

  // ---- Designs: screens that are inside a large frame. The list comes from the server later, so the page listens ------
  const tick = (row) => $("[name=node], [data-all]", row);
  const inner = (all) => $$(`tr[data-parent="${all.value}"]`, all.closest("table"));
  const markGroups = () => {
    for (const all of $$("[data-all]")) {
      const shown = inner(all).filter((row) => !row.hidden), on = shown.filter((row) => tick(row).checked).length;
      all.checked = on > 0 && on === shown.length;
      all.indeterminate = on > 0 && on < shown.length;
    }
    for (const mark of $$("[data-mark]")) { // the frames on the picture are the same choice as the list
      const box = document.getElementById(`take-${mark.dataset.mark}`);
      mark.classList.toggle("on", box.checked);
      mark.hidden = box.closest("tr").hidden && !("beside" in mark.dataset);
    }
    for (const design of $$("[data-design]")) $("[data-design-count]", design).textContent = `${$$(".mark.on", design).length}`;
    for (const count of $$("[data-chosen]")) count.textContent = `(${$$("[name=node]:checked", count.closest("form")).length})`;
  };
  // A screen that is no layer of its own: the person draws a box around it on the picture.
  const drawing = { from: null, box: null, done: false };
  const shapeOf = (design) => {
    const size = $("[data-draw-size]", design).value;
    return size ? size.split("x").map(Number) : null;
  };
  const near = (a, b, by) => a.every((v, i) => Math.abs(v - b[i]) <= by);
  const snapped = (design, box, by) => { // to a layer, or else to the edges that can be seen in the picture
    const [x, y, w, h] = box, corners = (b) => [b[0], b[1], b[0] + b[2], b[1] + b[3]];
    const off = (b) => Math.max(...corners(b).map((v, i) => Math.abs(v - corners(box)[i])));
    const layer = JSON.parse(design.dataset.guides).boxes.filter((b) => near(corners(b), corners(box), by)).sort((a, b) => off(a) - off(b))[0];
    if (layer) return layer;
    const image = $("[data-design-image]", design);
    if (image.hidden || !image.naturalWidth) return box;
    const k = image.naturalWidth / design.dataset.w, pad = Math.max(2, Math.ceil(by * k));
    const left = Math.max(0, Math.floor(x * k) - pad), top = Math.max(0, Math.floor(y * k) - pad);
    const wide = Math.min(image.naturalWidth, Math.ceil((x + w) * k) + pad) - left, high = Math.min(image.naturalHeight, Math.ceil((y + h) * k) + pad) - top;
    if (wide < 8 || high < 8) return box;
    const canvas = Object.assign(document.createElement("canvas"), { width: wide, height: high }), pen = canvas.getContext("2d", { willReadFrequently: true });
    pen.drawImage(image, left, top, wide, high, 0, 0, wide, high);
    const data = pen.getImageData(0, 0, wide, high).data;
    const jump = (a, b) => Math.abs(data[a] - data[b]) + Math.abs(data[a + 1] - data[b + 1]) + Math.abs(data[a + 2] - data[b + 2]);
    const edges = (at, across, length) => { // lines near `at` where the color changes along most of the side, best first
      const found = [{ p: at, cost: 0.5 }];
      for (let p = Math.max(1, Math.round(at) - pad); p <= Math.min((across ? wide : high) - 1, Math.round(at) + pad); p += 1) {
        let hits = 0, n = 0;
        for (let q = Math.round(length * 0.1); q < length * 0.9; q += 2) {
          const i = across ? (q * wide + p) * 4 : (p * wide + q) * 4;
          hits += jump(i, i - (across ? 4 : wide * 4)) > 24;
          n += 1;
        }
        if (hits / n > 0.6) found.push({ p, cost: 0.2 * (1 - hits / n) + (0.1 * Math.abs(p - at)) / pad });
      }
      return found.sort((a, b) => a.cost - b.cost).slice(0, 8);
    };
    // A bar inside the screen has clear edges too: the four sides that have the shape of the display win.
    const shape = shapeOf(design), ratio = shape && shape[0] / shape[1];
    const rights = edges((x + w) * k - left, true, high), tops = edges(y * k - top, false, wide), bottoms = edges((y + h) * k - top, false, wide);
    let best = null;
    for (const l of edges(x * k - left, true, high)) for (const r of rights) for (const u of tops) for (const d of bottoms) {
      if (r.p <= l.p || d.p <= u.p) continue;
      const cost = l.cost + r.cost + u.cost + d.cost + (ratio ? 10 * Math.abs((r.p - l.p) / (d.p - u.p) / ratio - 1) : 0);
      if (!best || cost < best.cost) best = { cost, box: [(left + l.p) / k, (top + u.p) / k, (r.p - l.p) / k, (d.p - u.p) / k] };
    }
    return best ? best.box : box;
  };
  const titleOf = (design, [x, y, w, h]) => {
    const above = JSON.parse(design.dataset.guides).texts.map(([text, tx, ty, tw, th]) => ({ text, gap: y - ty - th, beside: tx > x + w || tx + tw < x }))
      .filter((t) => !t.beside && t.gap >= -2 && t.gap <= h / 4).sort((a, b) => a.gap - b.gap)[0];
    return above ? above.text : `${design.dataset.name} ${$$(".mark.drawn", design).length + 1}`;
  };
  const addDrawn = (design, box) => {
    const form = design.closest("form"), shape = shapeOf(design), whole = [design.dataset.w, design.dataset.h].map(Number);
    const round = (v) => Math.round(v * 100) / 100;
    const x = round(Math.max(0, box[0])), y = round(Math.max(0, box[1])), w = round(Math.min(box[2], whole[0] - x)), h = round(Math.min(box[3], whole[1] - y));
    const id = `${design.dataset.design}@${x},${y},${w},${h}${shape ? `=${shape.join("x")}` : ""}`;
    if (document.getElementById(`take-${id}`)) return;
    const title = titleOf(design, [x, y, w, h]), row = $("[data-drawn-row]", form).content.firstElementChild.cloneNode(true);
    const plain = title.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\u0111/gi, "d").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 60);
    const start = /^[a-z]/.test(plain) ? plain : `screen_${plain}`.replace(/_$/, ""), used = new Set($$("[name^=screen_]", form).map((el) => el.value));
    let name = start;
    for (let n = 2; used.has(name); n += 1) name = `${start}_${n}`;
    const take = $("[name=node]", row);
    take.id = `take-${id}`;
    take.value = id;
    take.setAttribute("aria-label", title);
    for (const el of $$("[data-of]", row)) el.name = `${el.dataset.of}_${id}`;
    $("[data-of=name]", row).value = title;
    $("[data-of=screen]", row).value = name;
    if ($("[data-of=part]", row)) $("[data-of=part]", row).checked = !shape;
    $("[data-title]", row).textContent = title;
    $("[data-size]", row).textContent = (shape || [Math.round(w), Math.round(h)]).join(" × ");
    const top = document.getElementById(`take-${design.dataset.design}`).closest("tr");
    top.before(row);
    if (tick(top).name === "node") tick(top).checked = false; // its screens instead of all of it
    const mark = Object.assign(document.createElement("label"), { className: "mark drawn", title });
    mark.htmlFor = take.id;
    mark.dataset.mark = id;
    mark.style.cssText = `left:${(x / whole[0]) * 100}%;top:${(y / whole[1]) * 100}%;width:${(w / whole[0]) * 100}%;height:${(h / whole[1]) * 100}%`;
    mark.append(Object.assign(document.createElement("span"), { textContent: title }));
    $(".design-paper", design).append(mark);
    markGroups();
  };
  document.addEventListener("pointerdown", (e) => {
    const paper = e.target.closest(".design-paper");
    drawing.done = false;
    if (!paper || e.button || e.pointerType === "touch") return; // a finger scrolls
    drawing.from = { paper, x: e.clientX, y: e.clientY };
  });
  document.addEventListener("dragstart", (e) => { if (e.target.closest(".design-paper")) e.preventDefault(); });
  document.addEventListener("pointermove", (e) => {
    const from = drawing.from;
    if (!from || (!drawing.box && Math.hypot(e.clientX - from.x, e.clientY - from.y) < 8)) return;
    e.preventDefault();
    const design = from.paper.closest("[data-design]"), shape = shapeOf(design), all = from.paper.getBoundingClientRect();
    let w = e.clientX - from.x, h = e.clientY - from.y;
    if (shape) {
      const k = Math.max(Math.abs(w) / shape[0], Math.abs(h) / shape[1]);
      w = Math.sign(w || 1) * k * shape[0];
      h = Math.sign(h || 1) * k * shape[1];
    }
    if (!drawing.box) {
      drawing.box = Object.assign(document.createElement("div"), { className: "draw-box" });
      from.paper.append(drawing.box);
    }
    const k = design.dataset.w / all.width;
    drawing.at = [(Math.min(from.x, from.x + w) - all.left) * k, (Math.min(from.y, from.y + h) - all.top) * k, Math.abs(w) * k, Math.abs(h) * k];
    drawing.box.style.cssText = `left:${(drawing.at[0] / design.dataset.w) * 100}%;top:${(drawing.at[1] / design.dataset.h) * 100}%;width:${(drawing.at[2] / design.dataset.w) * 100}%;height:${(drawing.at[3] / design.dataset.h) * 100}%`;
  });
  const stopDrawing = (keep) => {
    const { from, box, at } = drawing;
    drawing.from = drawing.box = null;
    if (!box) return;
    box.remove();
    drawing.done = true; // the click that follows is not a choice
    const design = from.paper.closest("[data-design]"), k = design.dataset.w / from.paper.getBoundingClientRect().width;
    if (keep && at[2] >= 12 * k && at[3] >= 12 * k) addDrawn(design, snapped(design, at, 24 * k));
  };
  document.addEventListener("pointerup", () => stopDrawing(true));
  document.addEventListener("pointercancel", () => stopDrawing(false));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") stopDrawing(false); });
  document.addEventListener("click", (e) => {
    const button = e.target.closest("[data-undraw]");
    if (!button) return;
    const row = button.closest("tr"), id = $("[name=node]", row).value;
    for (const mark of $$(".mark.drawn")) if (mark.dataset.mark === id) mark.remove();
    row.remove();
    markGroups();
  });
  document.addEventListener("click", (e) => { // a label would also scroll the page to its checkbox in the list
    const mark = e.target.closest("[data-mark]");
    if (!mark) return;
    e.preventDefault();
    if (drawing.done) return;
    const box = document.getElementById(`take-${mark.dataset.mark}`);
    box.checked = !box.checked;
    if (box.checked) box.closest("tr").hidden = false;
    box.dispatchEvent(new Event("change", { bubbles: true }));
  });
  document.addEventListener("error", (e) => {
    if (!e.target.matches?.("[data-design-image]")) return;
    e.target.hidden = true;
    $("[data-design-failed]", e.target.parentElement).hidden = false;
  }, true);
  document.addEventListener("click", (e) => { // only how large the picture is on the page
    const zoom = e.target.closest("[data-design-zoom]");
    if (!zoom) return;
    const paper = $(".design-paper", zoom.closest("[data-design]")), now = parseFloat(getComputedStyle(paper).getPropertyValue("--screen")) || 360;
    paper.style.setProperty("--screen", `${Math.min(1920, Math.max(120, now * zoom.dataset.designZoom))}px`);
  });
  document.addEventListener("click", (e) => {
    const all = e.target.closest("[data-design-all]");
    if (!all) return;
    for (const mark of $$(".mark:not([hidden])", all.closest("[data-design]"))) {
      const box = document.getElementById(`take-${mark.dataset.mark}`);
      box.checked = !!all.dataset.designAll && (box.checked || !("beside" in mark.dataset));
    }
    const whole = $(`[data-unclear="${all.closest("[data-design]").dataset.design}"]`);
    if (whole) tick(whole).checked = false;
    markGroups();
  });
  document.addEventListener("htmx:afterSettle", markGroups);
  document.addEventListener("change", (e) => {
    const table = e.target.closest("form")?.querySelector("tr[data-size]")?.closest("table");
    if (!table) return;
    const size = e.target.closest("[data-frame-size]")?.value;
    if (size) for (const row of $$("tr[data-size]", table)) {
      const box = tick(row), on = row.dataset.size === size;
      if (on && "all" in box.dataset) { // someone says that the large frame itself is the screen
        box.removeAttribute("data-all");
        box.name = "node";
        $("[type=text]", row).hidden = false;
        box.indeterminate = false;
      }
      box.checked = on;
      if (row.dataset.parent) row.hidden = !on;
    }
    const whole = e.target.name === "node" && e.target.checked && $(`[data-unclear="${e.target.closest("tr").dataset.parent}"]`, table);
    if (whole) tick(whole).checked = false; // its items instead of the whole design
    if (e.target.matches("[data-all]")) for (const row of inner(e.target)) if (!row.hidden) tick(row).checked = e.target.checked;
    markGroups();
  });
  document.addEventListener("click", (e) => {
    const button = e.target.closest("[data-inside]");
    if (!button) return;
    const open = button.getAttribute("aria-expanded") !== "true";
    button.setAttribute("aria-expanded", open);
    for (const row of $$(`tr[data-parent="${button.dataset.inside}"]`, button.closest("table"))) row.hidden = !open && !("screen" in row.dataset) && !tick(row).checked;
    markGroups();
  });

  // ---- Report: groups that open and close ------------------------------------------------------
  const folds = $$("details[data-fold]");
  for (const d of folds) {
    // Reviewing a finding reloads the page: keep what the reader had open.
    const key = `ui-match.fold.${location.pathname}.${d.dataset.key}`;
    try { const seen = sessionStorage.getItem(key); if (seen) d.open = seen === "open"; } catch { /* storage is blocked */ }
    d.addEventListener("toggle", () => {
      try { sessionStorage.setItem(key, d.open ? "open" : "closed"); } catch { /* storage is blocked */ }
    });
  }
  for (const b of $$("[data-fold-all]")) b.addEventListener("click", () => {
    for (const d of $$(`details[data-fold="${b.dataset.kind}"]`, b.closest("[data-fold-scope]"))) d.open = b.dataset.foldAll === "open";
  });
  const openTarget = () => {
    const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (target?.matches("details")) { target.open = true; target.scrollIntoView(); }
  };
  addEventListener("hashchange", openTarget);
  openTarget();
  let closed = [];
  addEventListener("beforeprint", () => { closed = folds.filter((d) => !d.open); for (const d of closed) d.open = true; });
  addEventListener("afterprint", () => { for (const d of closed) d.open = false; });

  // ---- Report: one image on the other, in the viewer and in the details of a finding --------------
  function overlay(root) {
    const top = $("[data-top]", root), slider = $("[data-opacity]", root), hide = $("[data-hide-device]", root), marks = $("[data-marks]", root);
    const press = (b, on) => b.setAttribute("aria-pressed", on);
    const hidden = (on) => { press(hide, on); top.style.visibility = on ? "hidden" : ""; };
    slider.addEventListener("input", () => { hidden(false); top.style.opacity = slider.value / 100; });
    hide.addEventListener("click", () => hidden(hide.getAttribute("aria-pressed") !== "true"));
    marks.addEventListener("click", () => {
      const on = marks.getAttribute("aria-pressed") !== "true";
      press(marks, on);
      $(".marks", root).style.display = on ? "" : "none";
    });
  }

  // The details of a finding: the same part of both images. Reviewing reloads the page, so what is open is kept.
  const openKey = `ui-match.details.${location.pathname}`;
  const opened = () => { try { return JSON.parse(sessionStorage.getItem(openKey)) || []; } catch { return []; } };
  const setDetails = (finding, open) => {
    const id = finding.dataset.finding, button = $("[data-closer]", finding);
    button.setAttribute("aria-expanded", open);
    try { sessionStorage.setItem(openKey, JSON.stringify([...opened().filter((x) => x !== id), ...(open ? [id] : [])])); } catch { /* storage is blocked */ }
    let view = $("[data-closer-view]", finding);
    if (view) { view.hidden = !open; return; }
    const section = finding.closest("[data-fold-scope]:has([data-viewer])");
    view = $("[data-closer-template]", section).content.firstElementChild.cloneNode(true);
    const area = JSON.parse(finding.dataset.area);
    for (const crop of $$(".crop", view)) {
      crop.style.aspectRatio = area.ratio;
      Object.assign($(".whole", crop).style, { width: `${10000 / area.w}%`, height: `${10000 / area.h}%`, left: `${(-100 * area.x) / area.w}%`, top: `${(-100 * area.y) / area.h}%` });
    }
    const [design, device] = $$("[data-viewer] .only-side img", section);
    for (const img of $$("[data-design]", view)) img.src = design.src;
    for (const img of $$("[data-device]", view)) img.src = device.src;
    for (const side of ["design", "device"]) {
      const box = JSON.parse(finding.dataset[`${side}Box`]), mark = $(`.mark.${side}`, view);
      if (box) Object.assign(mark.style, { left: `${box.x}%`, top: `${box.y}%`, width: `${box.w}%`, height: `${box.h}%` });
      else mark.remove();
    }
    if (finding.dataset.alike) { const same = $("[data-alike]", view); same.hidden = false; $("b", same).textContent = `${finding.dataset.alike}%`; }
    finding.append(view);
    overlay(view);
  };
  for (const b of $$("[data-closer]")) b.addEventListener("click", () => setDetails(b.closest(".finding"), b.getAttribute("aria-expanded") !== "true"));
  for (const id of opened()) { const finding = document.getElementById(`finding-${id}`); if (finding?.dataset.area) setDetails(finding, true); }

  // Also on the page Match elements.
  for (const viewer of $$("[data-look][data-mode]")) {
    const setMode = (mode) => {
      viewer.dataset.mode = mode;
      for (const b of $$("[data-set-mode]", viewer)) b.setAttribute("aria-pressed", b.dataset.setMode === mode);
      lookers.get(viewer).apply();
    };
    for (const b of $$("[data-set-mode]", viewer)) b.addEventListener("click", () => setMode(b.dataset.setMode));
    overlay(viewer);
  }

  // ---- Report: numbers in the pictures, synchronised zoom -----------------------------------------------------
  for (const viewer of $$("[data-viewer]")) {
    const section = viewer.parentElement;

    for (const b of $$("[data-tone]", viewer)) b.addEventListener("click", () => {
      const off = viewer.classList.toggle(`no-${b.dataset.tone}`);
      b.setAttribute("aria-pressed", !off);
      for (const d of $$(`details[data-key$="-${b.dataset.tone}"]`, section)) d.hidden = off; // the same group in the list below
    });

    const unfocus = () => {
      delete viewer.dataset.focus;
      for (const el of $$(".focus", section)) el.classList.remove("focus");
    };
    for (const b of $$("[data-zoom=fit], [data-zone]", viewer)) b.addEventListener("click", unfocus);

    section.addEventListener("click", (e) => {
      const id = e.target.closest("[data-focus-finding]")?.dataset.focusFinding;
      if (!id) return;
      if (viewer.dataset.focus === id) { unfocus(); return lookers.get(viewer).show(null); }
      unfocus();
      const boxes = $$(`.box[data-focus-finding="${id}"]`, viewer);
      if (!boxes.length) return;
      // Both images show the same area: the one that contains the element on either side.
      const num = (b, p) => parseFloat(b.style[p]);
      const x0 = Math.min(...boxes.map((b) => num(b, "left")));
      const y0 = Math.min(...boxes.map((b) => num(b, "top")));
      const x1 = Math.max(...boxes.map((b) => num(b, "left") + num(b, "width")));
      const y1 = Math.max(...boxes.map((b) => num(b, "top") + num(b, "height")));
      viewer.dataset.focus = id;
      for (const b of boxes) b.classList.add("focus");
      const row = $("#finding-" + id);
      if (row) {
        row.classList.add("focus");
        for (let d = row.closest("details"); d; d = d.parentElement.closest("details")) d.open = true;
      }
      lookers.get(viewer).show({ x: x0, y: y0, w: x1 - x0, h: y1 - y0 });
      viewer.scrollIntoView({ block: "nearest" });
    });
  }

  // ---- Report: review a finding -----------------------------------------------------------------
  const chosen = $("[data-chosen]");
  if (chosen) {
    const ticks = $$("[data-tick]");
    const update = () => {
      const on = ticks.filter((x) => x.checked);
      chosen.hidden = !on.length;
      $("[data-count]", chosen).textContent = on.length;
      for (const all of $$("[data-tick-all]")) {
        const inside = $$("[data-tick]", all.closest("details") || document), n = inside.filter((x) => x.checked).length;
        all.checked = n > 0 && n === inside.length;
        all.indeterminate = n > 0 && !all.checked;
      }
    };
    document.addEventListener("change", (e) => {
      if (e.target.matches("[data-tick-all]")) for (const x of $$("[data-tick]", e.target.closest("details") || document)) x.checked = e.target.checked;
      if (e.target.matches("[data-tick], [data-tick-all]")) update();
    });
    update();
  }
  document.addEventListener("click", async (e) => {
    const button = e.target.closest("[data-review]");
    if (!button) return;
    const several = button.closest("[data-chosen]");
    const by = $("[data-reviewer]");
    if (!by.value.trim()) {
      by.setCustomValidity("Nhập tên người duyệt trước");
      by.reportValidity();
      by.addEventListener("input", () => by.setCustomValidity(""), { once: true });
      return;
    }
    const undo = button.getAttribute("aria-pressed") === "true";
    let reason = "";
    if (!undo && button.dataset.review !== "bug") {
      reason = await askReason(button.textContent);
      if (reason === null) return;
    }
    const response = await fetch(several ? "/findings" : `/findings/${button.dataset.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: undo ? "open" : button.dataset.review, by: by.value.trim(), reason,
        ...(several && { ids: $$("[data-tick]:checked").map((x) => +x.dataset.tick) }) }),
    });
    if (response.ok) {
      for (const x of $$("[data-tick], [data-tick-all]")) x.checked = false;
      location.reload();
    } else (several || button.closest(".finding")).insertAdjacentHTML("beforeend", '<p class="notice bad" role="alert">Không lưu được. Kiểm tra UI Match còn chạy không rồi thử lại.</p>');
  });

  document.addEventListener("click", (e) => {
    const open = e.target.closest("[data-open]");
    if (open) document.getElementById(open.dataset.open).showModal();
    else if (e.target.closest("[data-close]")) e.target.closest("dialog").close();
  });

  function askReason(title) {
    const dialog = document.createElement("dialog");
    dialog.innerHTML = '<form method="dialog" class="stack" style="gap:14px;min-width:min(360px,80vw)"><h2></h2><label class="field">Lý do<input type="text" name="reason" required maxlength="300"></label><div class="row"><button class="primary" value="ok">Lưu</button><button value="cancel" formnovalidate>Đóng</button></div></form>';
    $("h2", dialog).textContent = title;
    document.body.append(dialog);
    dialog.showModal();
    return new Promise((resolve) => dialog.addEventListener("close", () => {
      resolve(dialog.returnValue === "ok" ? $("input", dialog).value.trim() : null);
      dialog.remove();
    }));
  }

  // ---- Copy for another agent ----------------------------------------------------------------------
  document.addEventListener("click", async (e) => {
    const button = e.target.closest("[data-copy]");
    if (!button) return;
    const text = $("[data-text]", button.closest("[data-handoff]")).textContent;
    let done = false;
    try { await navigator.clipboard.writeText(text); done = true; } catch {  // a browser has no clipboard for http://<address in the network>
      const area = document.createElement("textarea");
      area.value = text;
      area.style.cssText = "position:fixed;top:0;opacity:0";
      document.body.append(area);
      area.select();
      done = document.execCommand("copy");
      area.remove();
    }
    const old = button.textContent;
    button.textContent = done ? "Đã sao chép" : "Không sao chép được, mở nội dung để chọn";
    if (!done) $("details", button.closest("[data-handoff]")).open = true;
    setTimeout(() => { button.textContent = old; }, 2000);
  });

  // ---- Upload: drag and drop ---------------------------------------------------------------------
  for (const drop of $$("[data-drop]")) {
    const input = $("input[type=file]", drop);
    const show = () => { if (input.files[0]) $("[data-filename]", drop).textContent = input.files[0].name; };
    input.addEventListener("change", show);
    for (const type of ["dragenter", "dragover"]) drop.addEventListener(type, (e) => { e.preventDefault(); drop.classList.add("over"); });
    for (const type of ["dragleave", "drop"]) drop.addEventListener(type, () => drop.classList.remove("over"));
    drop.addEventListener("drop", (e) => { e.preventDefault(); input.files = e.dataTransfer.files; show(); });
  }

  // ---- Run: live progress --------------------------------------------------------------------------
  const run = $("[data-run]");
  if (run?.dataset.active === "1") {
    const log = $("[data-log]");
    log.scrollTop = log.scrollHeight;
    const last = $$("div", log).length;
    const events = new EventSource(`/runs/${run.dataset.run}/events?skip=${last}`);
    events.addEventListener("log", (e) => {
      const { time, level, message } = JSON.parse(e.data);
      const line = document.createElement("div");
      const stamp = document.createElement("time");
      line.className = level;
      stamp.textContent = time;
      line.append(stamp, " " + message);
      const follow = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
      log.append(line);
      if (follow) log.scrollTop = log.scrollHeight;
    });
    events.addEventListener("progress", (e) => {
      const { percent, text, now, rows } = JSON.parse(e.data);
      $("[data-progress]").style.width = `${percent}%`;
      $("[data-progress-text]").textContent = text;
      $("[data-progress-now]").textContent = now;
      $("[data-screens]").innerHTML = rows; // rendered and escaped by the server
    });
    events.addEventListener("end", (e) => {
      events.close();
      const { next } = JSON.parse(e.data);
      if (next) location.replace(next);
      else location.reload();
    });
  }

  // ---- A test runs somewhere: said on every page ---------------------------------------------------
  const running = $("[data-running]");
  const repeat = (ms, work) => { // only while someone looks at the page
    const step = async () => {
      if (!document.hidden) { try { await work(); } catch { /* the server restarts */ } }
      setTimeout(step, ms);
    };
    step();
  };
  repeat(2500, async () => {
    const answer = await fetch(`/running?skip=${running.dataset.running}`);
    const html = answer.ok ? await answer.text() : "";
    if (running.innerHTML !== html) running.innerHTML = html; // rendered and escaped by the server
  });

  // ---- Device page: a device that was just connected appears by itself ------------------------------
  if ($("#picker")) {
    repeat(4000, async () => {
      const { serials } = await (await fetch("/devices")).json();
      const picker = $("#picker");
      if (serials.sort().join(" ") === picker.dataset.serials) return;
      if (!$("[data-live]")) return location.reload();
      if ($("#manage").open || $(".device-menu").open) return; // someone reads it
      const fresh = new DOMParser().parseFromString(await (await fetch(location.pathname)).text(), "text/html");
      for (const id of ["#picker-now", "#picker", "#manage-list"]) $(id).replaceWith($(id, fresh));
    });
  }

  // ---- The live screen of a device ------------------------------------------------------------------
  // Video comes over WebRTC, touches go over a WebSocket. Both the page and the server connect again by themselves.
  // [movie] H.264 in MP4 pieces, played as they come. Used when the network lets no WebRTC through.
  const movie = (video, failed) => {
    const Source = window.MediaSource || window.ManagedMediaSource; // an iPhone only has the second one
    let source = null, buffer = null, type = "", waiting = [];
    const next = () => {
      if (!buffer || buffer.updating || source.readyState !== "open") return;
      const ranges = video.buffered;
      if (ranges.length) {
        const end = ranges.end(ranges.length - 1), late = end - video.currentTime;
        if (late > 0.3 || late < 0) video.currentTime = Math.max(0, end - 0.05);
        video.playbackRate = late > 0.12 ? 1.25 : 1;
        if (!waiting.length && ranges.start(0) < video.currentTime - 30) return buffer.remove(0, video.currentTime - 10);
      }
      if (!waiting.length) return;
      const all = new Uint8Array(waiting.reduce((n, x) => n + x.byteLength, 0));
      let at = 0;
      for (const x of waiting) { all.set(new Uint8Array(x), at); at += x.byteLength; }
      waiting = [];
      try { buffer.appendBuffer(all); } catch { failed(); }
    };
    return {
      start(codec) {
        const wanted = `video/mp4; codecs="${codec}"`;
        if (!Source?.isTypeSupported(wanted)) return failed();
        if (buffer) { if (wanted !== type) buffer.changeType(type = wanted); return; }
        type = wanted;
        source = new Source();
        source.addEventListener("sourceopen", () => {
          buffer = source.addSourceBuffer(type);
          buffer.addEventListener("updateend", next);
          buffer.addEventListener("error", failed);
          next();
        }, { once: true });
        video.disableRemotePlayback = true;
        video.srcObject = null;
        video.src = URL.createObjectURL(source);
        video.play().catch(() => {});
      },
      add(data) { waiting.push(data); next(); },
      stop() { waiting = []; buffer = null; if (video.src) URL.revokeObjectURL(video.src); video.removeAttribute("src"); },
    };
  };
  // [/movie]
  const WAITING = { starting: "Đang kết nối", offline: "Mất kết nối với thiết bị, đang chờ để nối lại", booting: "Thiết bị đang khởi động, sẽ tự nối lại" };
  const BUSY = "Thiết bị đang bận cài ứng dụng hoặc chạy kiểm thử, hình sẽ tự hiện lại";
  for (const box of $$("[data-live]")) {
    const stage = $(".live-stage", box), video = $("video", box), image = $("img", box), pick = $("[data-live-display]", box);
    let socket = null, peer = null, size = null, locked = null, away = 0, noVideo = false, noDirect = false, film = null, quality = "";
    const directKey = "ui-match.live-blocked"; // when WebRTC last failed: the page then does not wait for it again for a day
    try { noDirect = Date.now() - Number(localStorage.getItem(directKey)) < 86_400_000; } catch { /* storage is blocked */ }
    const qualityKey = `ui-match.live-quality.${box.dataset.live}`;
    try { quality = localStorage.getItem(qualityKey) || ""; } catch { /* storage is blocked */ }
    const send = (m) => { if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(m)); };
    const say = (state, text) => {
      box.dataset.state = state;
      $("[data-live-text]", box).textContent = state !== "live" ? text : noVideo ? "Xem bằng ảnh nên chậm: trình duyệt không phát được video H.264" : film ? "Trực tiếp qua WebSocket" : "Trực tiếp";
      $("[data-live-veil]", box).textContent = text || "";
      for (const b of $$("[data-live-key]", box)) b.disabled = state !== "live" || !!locked;
    };

    const waiting = (state) => (locked?.run && state !== "booting" ? BUSY : WAITING[state]);

    const pictures = () => { film?.stop(); film = null; noVideo = true; video.hidden = true; image.hidden = false; send({ t: "pictures" }); if (box.dataset.state === "live") say("live"); };
    const judge = () => { // a browser that cannot play it after all
      const mine = film;
      if (mine) setTimeout(() => { if (film === mine && box.dataset.state === "live" && video.readyState < 2) pictures(); }, 6000);
    };
    const overSocket = () => { // the connection that the page has already
      if (noVideo || film) return;
      if (!(window.MediaSource || window.ManagedMediaSource)?.isTypeSupported('video/mp4; codecs="avc1.42E01E"')) return pictures();
      const old = peer;
      peer = null;
      old?.close();
      const mine = film = movie(video, () => { if (film === mine) pictures(); });
      send({ t: "movie" });
      if (box.dataset.state !== "live") return;
      say("live");
      judge();
    };
    const blocked = () => {
      noDirect = true;
      try { localStorage.setItem(directKey, Date.now()); } catch { /* storage is blocked */ }
      overSocket();
    };
    const call = async () => {
      if (noVideo) return pictures();
      if (noDirect || !window.RTCPeerConnection) return overSocket();
      // The device sends H.264; the others are helpers, such as repeated packets.
      const codecs = window.RTCRtpReceiver?.getCapabilities("video").codecs.filter((c) => /h264|rtx$/i.test(c.mimeType)) || [];
      if (!codecs.some((c) => /h264/i.test(c.mimeType))) return overSocket();
      const mine = peer = new RTCPeerConnection();
      const line = mine.addTransceiver("video", { direction: "recvonly" });
      line.setCodecPreferences(codecs);
      if ("jitterBufferTarget" in line.receiver) line.receiver.jitterBufferTarget = 0;
      mine.addEventListener("track", (e) => { video.srcObject = new MediaStream([e.track]); });
      await mine.setLocalDescription(await mine.createOffer());
      if (mine.iceGatheringState !== "complete") await new Promise((done) => {
        mine.addEventListener("icegatheringstatechange", () => mine.iceGatheringState === "complete" && done());
        setTimeout(done, 1500);
      });
      send({ t: "offer", sdp: mine.localDescription.sdp });
      // A container or a firewall can block UDP.
      setTimeout(() => { if (mine === peer && mine.connectionState !== "connected") blocked(); }, 2500);
      mine.addEventListener("connectionstatechange", () => { if (mine === peer && mine.connectionState === "failed") blocked(); });
    };
    const hang = () => {
      const [s, p] = [socket, peer];
      socket = peer = null;
      film?.stop();
      film = null;
      s?.close();
      p?.close();
    };
    const connect = () => {
      const mine = socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/live?serial=${encodeURIComponent(box.dataset.live)}&display=${pick.value || 0}&quality=${quality}`);
      mine.binaryType = "arraybuffer";
      mine.addEventListener("open", () => call().catch(overSocket));
      mine.addEventListener("message", async (e) => {
        if (mine !== socket) return;
        if (e.data instanceof ArrayBuffer) {
          if (film) {
            send({ t: "got" });
            return film.add(e.data);
          }
          if (!noVideo) return;
          const old = image.src;
          image.src = URL.createObjectURL(new Blob([e.data], { type: "image/jpeg" }));
          if (old) URL.revokeObjectURL(old);
          return;
        }
        const m = JSON.parse(e.data);
        if (m.codec) return film?.start(m.codec);
        if (m.answer) return peer?.setRemoteDescription({ type: "answer", sdp: m.answer });
        if (m.quality) for (const b of $$("[data-live-quality]", box)) b.setAttribute("aria-pressed", b.dataset.liveQuality === m.quality);
        if ("locked" in m) {
          locked = m.locked;
          const run = $("[data-live-run]", box);
          $("[data-live-lock]", box).hidden = !locked;
          run.hidden = !locked?.run || location.pathname === `/runs/${locked.run}`;
          run.href = `/runs/${locked?.run}`;
          box.classList.toggle("locked", !!locked);
          if (!m.state) say(box.dataset.state, box.dataset.state in WAITING ? waiting(box.dataset.state) : $("[data-live-veil]", box).textContent);
        }
        if (m.displays?.length > 1 && pick.options.length !== m.displays.length) {
          pick.replaceChildren(...m.displays.map((d) => new Option(d.name, d.id)));
          pick.hidden = false;
        }
        if (m.w) {
          size = m;
          stage.style.setProperty("--ratio", m.w / m.h);
        }
        if (m.state === "live") judge();
        if (m.state) say(m.state, m.message || (m.state in WAITING ? waiting(m.state) : ""));
      });
      mine.addEventListener("close", () => {
        if (mine !== socket) return;
        hang();
        say("offline", "Mất kết nối với UI Match, đang nối lại");
        setTimeout(() => { if (!socket && !document.hidden) connect(); }, 2000);
      });
    };
    connect();
    const again = () => { hang(); say("starting", WAITING.starting); connect(); };
    pick.addEventListener("change", again);
    for (const b of $$("[data-live-quality]", box)) b.addEventListener("click", () => {
      if (b.getAttribute("aria-pressed") === "true") return;
      quality = b.dataset.liveQuality;
      try { localStorage.setItem(qualityKey, quality); } catch { /* storage is blocked */ }
      again();
    });
    document.addEventListener("visibilitychange", () => { // a hidden page must not keep the device busy
      clearTimeout(away);
      if (document.hidden) away = setTimeout(hang, 20000);
      else if (!socket) connect();
    });

    // Touch: every finger or the left mouse button. Moves are sent once per frame.
    const fingers = new Map();
    let moved = false;
    const at = (e) => {
      const r = stage.getBoundingClientRect(), part = (v, from, length) => Math.min(1, Math.max(0, (v - from) / length));
      return { x: Math.min(size.w - 1, Math.round(part(e.clientX, r.left, r.width) * size.w)), y: Math.min(size.h - 1, Math.round(part(e.clientY, r.top, r.height) * size.h)), w: size.w, h: size.h };
    };
    const flush = () => {
      moved = false;
      for (const [id, p] of fingers) if (p.moved) { p.moved = false; send({ t: "touch", a: 2, id, ...p.at }); }
    };
    stage.addEventListener("pointerdown", (e) => {
      if (!size || locked || box.dataset.state !== "live" || e.button !== 0) return;
      stage.setPointerCapture(e.pointerId);
      fingers.set(e.pointerId, { at: at(e) });
      send({ t: "touch", a: 0, id: e.pointerId, ...at(e) });
    });
    stage.addEventListener("pointermove", (e) => {
      const p = fingers.get(e.pointerId);
      if (!p) return;
      Object.assign(p, { at: at(e), moved: true });
      if (!moved) { moved = true; requestAnimationFrame(flush); }
    });
    for (const type of ["pointerup", "pointercancel"]) stage.addEventListener(type, (e) => {
      if (!fingers.has(e.pointerId)) return;
      flush();
      fingers.delete(e.pointerId);
      send({ t: "touch", a: 1, id: e.pointerId, ...at(e) });
    });
    stage.addEventListener("wheel", (e) => {
      if (!size || locked || e.ctrlKey || document.activeElement !== stage) return; // the page scrolls until someone clicks the screen
      e.preventDefault();
      send({ t: "scroll", dx: -Math.sign(e.deltaX), dy: -Math.sign(e.deltaY), ...at(e) });
    }, { passive: false });
    stage.addEventListener("contextmenu", (e) => { e.preventDefault(); send({ t: "key", key: "back" }); });
    stage.addEventListener("keydown", (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.key === "Tab" || e.key === "Escape") return;
      if (e.key.length === 1) send({ t: "text", text: e.key });
      else send({ t: "key", key: e.key });
      e.preventDefault();
    });
    box.addEventListener("click", (e) => {
      const key = e.target.closest("[data-live-key]");
      if (key) send({ t: "key", key: key.dataset.liveKey });
      if (e.target.closest("[data-live-full]")) document.fullscreenElement ? document.exitFullscreen() : box.requestFullscreen();
    });
  }

  // ---- Mapping --------------------------------------------------------------------------------------
  const mapping = $("[data-mapping]");
  // On a phone the tabs are wider than the screen: show the one that is open.
  const tabs = $(".pages"), open = tabs && $("[aria-current]", tabs);
  if (open) tabs.scrollLeft = open.offsetLeft - tabs.offsetLeft - 16;
  if (mapping) {
    // The pairs that need no look are folded; a click on one in the picture opens them.
    const sure = $("[data-show-sure]", mapping);
    const showSure = (on) => { if (!sure) return; sure.setAttribute("aria-pressed", on); $("[data-row]", mapping).closest(".panel").classList.toggle("only-open", !on); };
    sure?.addEventListener("click", () => showSure(sure.getAttribute("aria-pressed") !== "true"));
    const select = (i, scroll) => {
      for (const el of $$(".on", mapping)) el.classList.remove("on");
      for (const el of $$(`[data-pair="${i}"], [data-row="${i}"]`, mapping)) el.classList.add("on");
      const row = $(`[data-row="${i}"]`, mapping);
      if (scroll && row.dataset.match === "sure") showSure(true);
      if (scroll) row.scrollIntoView({ block: "center", behavior: "smooth" });
    };
    mapping.addEventListener("click", (e) => {
      const box = e.target.closest("[data-pair]");
      if (box) return select(box.dataset.pair, true);
      const row = e.target.closest("[data-row]");
      if (row) {
        select(row.dataset.row, false);
        const pair = $(`[data-pair="${row.dataset.row}"]`, mapping);
        const num = (p) => parseFloat(pair.style[p]);
        if (pair && !e.target.closest("input, select, label")) lookers.get($("[data-look]", mapping)).show({ x: num("left"), y: num("top"), w: num("width"), h: num("height") });
        return;
      }
      e.target.closest("[data-mask]")?.remove();
    });

    const filters = $$("[data-filter]", mapping);
    for (const b of filters) b.addEventListener("click", () => {
      b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") !== "true");
      const off = filters.filter((f) => f.getAttribute("aria-pressed") !== "true");
      // Only "Certain" on, and no result: the results do not filter then. With everything off, the pictures are bare.
      const unused = (kind) => off.length < filters.length && filters.every((f) => f.dataset.filter !== kind || off.includes(f));
      const hides = (el) => off.some((f) => !unused(f.dataset.filter) && el.dataset[f.dataset.filter] === f.dataset.value);
      for (const f of filters) f.classList.toggle("unused", unused(f.dataset.filter));
      for (const el of $$("[data-pair], [data-row]", mapping)) el.hidden = hides(el);
      $("[data-hidden-rows]", mapping).hidden = !$("[data-row][hidden]", mapping);
    });

    // Masks are drawn on the device image and stored in percent; the server turns them into dp.
    const draw = $("[data-draw]", mapping);
    const stage = $("[data-mask-stage]", mapping);
    draw?.addEventListener("click", () => {
      const on = draw.getAttribute("aria-pressed") !== "true";
      draw.setAttribute("aria-pressed", on);
      draw.textContent = on ? "Kéo trên ảnh thiết bị để che" : "Vẽ vùng che";
      mapping.classList.toggle("drawing", on);
    });
    const percent = (e) => {
      const r = $(".zoom", stage).getBoundingClientRect();
      const clamp = (v) => Math.min(100, Math.max(0, v));
      return [clamp((100 * (e.clientX - r.left)) / r.width), clamp((100 * (e.clientY - r.top)) / r.height)];
    };
    stage?.addEventListener("pointerdown", (e) => {
      if (!mapping.classList.contains("drawing")) return;
      e.preventDefault();
      const [x0, y0] = percent(e);
      const mask = document.createElement("button");
      mask.type = "button";
      mask.className = "mask";
      mask.dataset.mask = "new";
      mask.title = "Vùng che. Bấm để xóa";
      $(".over", stage).append(mask);
      const move = (ev) => {
        const [x, y] = percent(ev);
        Object.assign(mask.style, { left: `${Math.min(x, x0)}%`, top: `${Math.min(y, y0)}%`, width: `${Math.abs(x - x0)}%`, height: `${Math.abs(y - y0)}%` });
      };
      move(e);
      stage.setPointerCapture(e.pointerId);
      stage.addEventListener("pointermove", move);
      stage.addEventListener("pointerup", () => {
        stage.removeEventListener("pointermove", move);
        if (parseFloat(mask.style.width) < 0.5 || parseFloat(mask.style.height) < 0.5) mask.remove();
        draw.click();
      }, { once: true });
    });

    // One tick for a whole column, only for the rows that are shown.
    for (const all of $$("[data-column]", mapping)) {
      const boxes = () => $$("[data-row]:not([hidden])", mapping).map((row) => $(`[name=${all.dataset.column}]`, row));
      const update = () => {
        const list = boxes(), n = list.filter((x) => x.checked).length;
        all.checked = n > 0 && n === list.length;
        all.indeterminate = n > 0 && n < list.length;
      };
      all.addEventListener("change", () => { for (const x of boxes()) x.checked = all.checked; });
      mapping.addEventListener("change", update);
      for (const f of filters) f.addEventListener("click", update);
      update();
    }

    $("[data-save-all]", mapping)?.addEventListener("click", async (e) => {
      const by = $("[data-by]", mapping), status = $("[data-status]", mapping);
      if (!by.reportValidity()) return;
      e.target.disabled = true;
      const response = await fetch(`${mapping.dataset.url}/all`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ by: by.value.trim() }),
      }).catch(() => null);
      const body = await response?.json().catch(() => null);
      status.textContent = response?.ok ? body.message : body?.detail || "Không lưu được. Kiểm tra UI Match còn chạy không rồi thử lại.";
      if (response?.ok) setTimeout(() => location.reload(), 1200);
      else e.target.disabled = false;
    });

    $("[data-save]", mapping).addEventListener("click", async (e) => {
      const by = $("[data-by]", mapping);
      if (!by.reportValidity()) return;
      const status = $("[data-status]", mapping);
      const pairs = $$("[data-row]", mapping).map((row) => ({
        design_id: row.dataset.design,
        node_id: row.dataset.node || null,
        capture_id: $("[name=capture]", row).value || null,
        required: $("[name=required]", row).checked,
        dynamic: $("[name=dynamic]", row).checked,
        ignored: $("[name=ignored]", row).checked,
      }));
      const masks = $$("[data-mask]", mapping).map((m) => ({
        x: parseFloat(m.style.left), y: parseFloat(m.style.top), w: parseFloat(m.style.width), h: parseFloat(m.style.height),
      }));
      e.target.disabled = true;
      const response = await fetch(mapping.dataset.url, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ screen_id: mapping.dataset.screen, by: by.value.trim(), pairs, masks }),
      }).catch(() => null);
      e.target.disabled = false;
      const body = await response?.json().catch(() => null);
      status.textContent = response?.ok ? body.message : body?.detail || "Không lưu được. Kiểm tra UI Match còn chạy không rồi thử lại.";
      if (response?.ok) setTimeout(() => location.reload(), 600);
    });
  }

  // ---- The chat -----------------------------------------------------------------------------------
  const chat = $("[data-chat]");
  if (chat) {
    const composer = $("[data-composer]", chat), input = $("textarea", composer), list = $("[data-chat-items]", chat), scroll = $("[data-chat-scroll]", chat);
    const send = $("[data-chat-send]", chat), stop = $("[data-chat-stop]", chat), problem = $("[data-chat-error]", composer), nowLine = $("[data-chat-now]", chat);
    let id = chat.dataset.chat, rev = -1, state = "", timer = 0, asked = 0;
    const post = async (url, data = {}) => {
      const body = data instanceof FormData ? data : new URLSearchParams(data);
      const r = await fetch(url, { method: "POST", body, headers: { accept: "application/json" } }).catch(() => null);
      const said = await r?.json().catch(() => ({}));
      if (!r?.ok) throw new Error(typeof said?.detail === "string" ? said.detail : "Mất kết nối với UI Match. Kiểm tra UI Match còn chạy không.");
      return said;
    };
    const say = (el, text) => { el.textContent = text; el.hidden = !text; };
    const grow = () => { input.style.height = "auto"; input.style.height = `${Math.min(input.scrollHeight, innerHeight * 0.35)}px`; };
    const atEnd = () => scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 120;

    // Many small steps in a row, such as reading files, take the room of the last few.
    const fold = () => {
      for (const b of $$("[data-more]", list)) b.remove();
      let row = [];
      const close = () => {
        const old = row.slice(0, -3);
        const open = old.some((li) => "open" in li.dataset);
        for (const li of row) li.hidden = !open && old.includes(li) && old.length > 1;
        if (old.length > 1 && !open) {
          const li = document.createElement("li"), b = document.createElement("button");
          li.dataset.more = "";
          b.type = "button"; b.className = "ghost";
          b.textContent = `Xem ${old.length} bước trước`;
          b.addEventListener("click", () => { for (const x of old) x.dataset.open = ""; fold(); });
          li.append(b);
          row[0].before(li);
        }
        row = [];
      };
      for (const li of $$(":scope > li", list)) { if ("light" in li.dataset) row.push(li); else close(); }
      close();
    };
    let dropping = 0; // when "remove" was pressed once; the card can be drawn again in between
    const sure = (b) => { b.textContent = dropping ? "Bấm lần nữa để bỏ" : "Bỏ đã chọn"; b.classList.toggle("solid", !!dropping); };
    const put = (item) => {
      const old = $(`[data-item="${item.id}"]`, list), li = document.createElement("li");
      if (item.gone) return old?.remove();
      li.dataset.item = item.id;
      if (item.light) li.dataset.light = "";
      li.innerHTML = item.html;
      if (old) {
        for (const el of $$("textarea, input", old)) { // what is being typed or was unticked stays
          const now = $$("textarea, input", li).find((x) => x.name === el.name && (x.type !== "checkbox" || x.value === el.value));
          if (now && el.type === "checkbox") now.checked = el.checked;
          else if (now && el.type !== "hidden") now.value = el.value;
        }
        const note = $(".review-note", li);
        if (note) note.hidden = $(".review-note", old)?.hidden ?? true;
        if ("open" in old.dataset) li.dataset.open = "";
        old.replaceWith(li);
      } else list.append(li);
      for (const el of $$("[data-remember]", li)) {
        const key = "ui-match." + el.dataset.remember;
        try { el.value ||= localStorage.getItem(key) || ""; } catch { /* storage is blocked */ }
        el.addEventListener("change", () => { try { localStorage.setItem(key, el.value.trim()); } catch { /* storage is blocked */ } });
      }
      const review = $("[data-decide]", li);
      if (review) { counted(review); const drop = $("[data-review-drop]", review); if (drop) sure(drop); }
    };
    const look = async () => {
      clearTimeout(timer);
      if (!id) return;
      const mine = ++asked;
      let now = null;
      try {
        const r = await fetch(`/chats/${id}/updates?rev=${rev}`);
        if (r.status === 404) return location.replace("/");
        now = r.ok ? await r.json() : null;
      } catch { /* the server restarts */ }
      if (mine !== asked) return;
      if (now) {
        const end = rev < 0 || atEnd();
        for (const item of now.items) put(item);
        if (now.items.length) fold();
        if (now.plan !== null) {
          const plan = $("[data-chat-plan]", chat);
          const open = $("[data-own-plan]", plan)?.open;
          plan.innerHTML = now.plan;
          if (open) $("[data-own-plan]", plan)?.setAttribute("open", "");
          const doing = $("[data-now]", plan).textContent.trim();
          plan.hidden = !$(".plan, .flow", plan);
          const flow = $(".flow", plan), here = $(".now, .wait", plan); // in one row on a small window
          if (here && flow.scrollWidth > flow.clientWidth) flow.scrollLeft = here.offsetLeft - flow.offsetLeft - 40;
          $("span", nowLine).textContent = doing || "Đang nghĩ";
        }
        rev = now.rev; state = chat.dataset.state = now.state;
        nowLine.hidden = state !== "working";
        const changed = $("[data-chat-changed]", chat);
        changed.hidden = !now.changed;
        $("[data-count]", changed).textContent = now.changed;
        stop.hidden = state !== "working";
        send.hidden = state === "working";
        if (end) scroll.scrollTop = scroll.scrollHeight;
        for (const img of $$("img:not([data-seen])", list)) { // pictures make the page longer after they came
          img.dataset.seen = "";
          if (!img.complete) img.addEventListener("load", () => { if (end || atEnd()) scroll.scrollTop = scroll.scrollHeight; }, { once: true });
        }
      }
      timer = setTimeout(look, state === "working" ? 800 : state === "waiting" ? 1500 : 5000);
    };

    const start = async (text) => {
      if (!text.trim()) return;
      say(problem, "");
      send.disabled = true;
      try {
        if (id) await post(`/chats/${id}/messages`, { text });
        else {
          const made = await post("/chats", { text, repo_dir: composer.elements.repo_dir.value, auto: $("[data-auto]", composer).checked });
          return location.assign(made.url);
        }
        input.value = "";
        grow();
        scroll.scrollTop = scroll.scrollHeight;
        await look();
      } catch (e) { say(problem, e.message); }
      send.disabled = false;
    };
    composer.addEventListener("submit", (e) => { e.preventDefault(); start(input.value); });
    input.addEventListener("input", grow);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (state !== "working") start(input.value); } });
    stop.addEventListener("click", async () => {
      stop.disabled = true;
      await post(`/chats/${id}/stop`).catch((e) => say(problem, e.message));
      stop.disabled = false;
      look();
    });

    const perm = $("[data-perm]", composer), bypass = $("[data-auto]", perm), grant = $("[value=grant]", perm);
    const named = () => { $("[data-perm-name]", perm).textContent = $("input:checked + b", perm).textContent; };
    perm.addEventListener("change", async () => {
      named();
      if (!id) return;
      const on = bypass.checked;
      try { await post(`/chats/${id}/auto`, { on }); say(problem, ""); look(); } catch (x) { (on ? grant : bypass).checked = true; named(); say(problem, x.message); }
    });
    perm.addEventListener("click", (e) => { if (e.detail && e.target.matches("input")) perm.open = false; }); // the arrow keys only move the choice
    named(); // the browser may keep the choice of before a reload
    if (location.hash === "#llm") $("#llm").showModal();

    // The app that the agent works in.
    const useApp = async (folder) => {
      try {
        if (id) folder = (await post(`/chats/${id}/app`, { repo_dir: folder })).folder;
        composer.elements.repo_dir.value = folder;
        $("[data-app-name]", chat).textContent = folder.replace(/[\\/]+$/, "").split(/[\\/]/).pop();
        $("[data-app-menu]", chat).open = false;
        say(problem, "");
        look();
      } catch (e) { say(problem, e.message); }
    };
    for (const b of $$("[data-app]", chat)) b.addEventListener("click", () => useApp(b.dataset.app));
    const path = $("[data-app-path]", chat);
    $("[data-app-use]", chat).addEventListener("click", () => { if (path.value.trim()) useApp(path.value.trim()); });
    path.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("[data-app-use]", chat).click(); } });

    // Review: the same decisions as on the page Test case.
    const counted = (form) => {
      const picks = $$("[name=screen]", form), n = picks.filter((p) => p.checked).length, all = $("[data-review-all]", form);
      if (!all) return;
      all.checked = n === picks.length; all.indeterminate = n > 0 && n < picks.length;
      $("[data-review-count]", form).textContent = n;
      for (const b of $$(".review-bar button, [data-review-send]", form)) b.disabled = !n;
    };
    const decide = async (form, action) => {
      const by = form.elements.by, data = new FormData(form), error = $(".chat-error", form);
      if (action !== "deleted" && !by.reportValidity()) return;
      if (action !== "noted") data.delete("note");
      data.append("action", action);
      for (const b of $$("button", form)) b.disabled = true;
      try { await post(`/projects/${form.dataset.decide}/cases`, data); say(error, ""); } catch (e) { say(error, e.message); }
      for (const b of $$("button", form)) b.disabled = false;
      counted(form);
      setTimeout(look, 300);
    };
    list.addEventListener("change", (e) => {
      const form = e.target.closest("[data-decide]");
      if (!form) return;
      if (e.target.matches("[data-review-all]")) for (const p of $$("[name=screen]", form)) p.checked = e.target.checked;
      counted(form);
    });
    list.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.target;
      if (form.matches("[data-decide]")) return decide(form, "approved");
      const error = $(".chat-error", form), button = $("button", form);
      button.disabled = true;
      try { await post(`/chats/${id}/${form.dataset.chatForm}`, new FormData(form)); look(); } catch (x) { say(error, x.message); }
      button.disabled = false;
    });
    chat.addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      const form = b.closest("[data-decide]");
      if (b.dataset.say) { if (id) start(b.dataset.say); else { input.value = b.dataset.say; start(input.value); } }
      else if ("reviewNote" in b.dataset) { const note = $(".review-note", form); note.hidden = !note.hidden; if (!note.hidden) $("textarea", note).focus(); }
      else if ("reviewSend" in b.dataset) { const note = form.elements.note; note.required = true; if (note.reportValidity()) decide(form, "noted"); note.required = false; }
      else if ("reviewDrop" in b.dataset) {
        if (dropping) { dropping = 0; return decide(form, "deleted"); }
        const mine = dropping = Date.now();
        sure(b);
        setTimeout(() => { if (dropping === mine) { dropping = 0; const x = $("[data-review-drop]", list); if (x) sure(x); } }, 4000);
      } else if (b.dataset.go) {
        const li = $(`[data-item="${b.dataset.go}"]`, list);
        if (!li) return;
        if (li.hidden) { for (const x of $$(":scope > li[data-light]", list)) x.dataset.open = ""; fold(); }
        li.scrollIntoView({ block: "center", behavior: "smooth" });
        li.classList.add("found"); setTimeout(() => li.classList.remove("found"), 1600);
      } else if ("chatUndo" in b.dataset) {
        if (!b.dataset.sure) {
          b.dataset.sure = "1"; b.textContent = "Bấm lần nữa để hoàn tác"; b.classList.add("danger", "solid");
          setTimeout(() => { delete b.dataset.sure; b.textContent = "Hoàn tác"; b.classList.remove("danger", "solid"); }, 4000);
          return;
        }
        try { await post(`/chats/${id}/undo`); look(); } catch (x) { say(problem, x.message); }
      } else if ("chatDelete" in b.dataset) {
        if (!b.dataset.sure) { b.dataset.sure = "1"; b.classList.add("danger", "solid"); b.title = "Bấm lần nữa để xóa"; return; }
        try { location.assign((await post(`/chats/${id}/delete`)).url); } catch (x) { say(problem, x.message); }
      }
    });

    const llm = $("[data-llm]");
    llm.addEventListener("change", (e) => {
      if (e.target.name !== "provider") return;
      llm.querySelectorAll("[data-llm-kind]").forEach((x) => { x.hidden = x.disabled = x.dataset.llmKind !== e.target.value; });
      say($("[data-llm-error]", llm), "");
    });
    llm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const save = $("[data-llm-save]", llm), text = save.textContent, error = $("[data-llm-error]", llm);
      save.disabled = true; save.textContent = "Đang thử"; say(error, "");
      try { await post("/llm", new FormData(llm)); location.reload(); return; } catch (x) { say(error, x.message); }
      save.disabled = false; save.textContent = text;
    });
    $("[data-llm-forget]", llm)?.addEventListener("click", async () => { await post("/llm/delete").catch(() => {}); location.reload(); });
    look();
  }
})();
