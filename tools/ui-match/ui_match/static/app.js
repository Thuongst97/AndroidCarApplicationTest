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

  // A form that takes a while says so, and cannot be sent twice.
  for (const form of $$("form[data-busy]")) form.addEventListener("submit", () => {
    const button = $("button", form);
    button.disabled = true;
    button.textContent = form.dataset.busy;
  });

  // ---- Test cases: one button, which sends notes as soon as there is one ------------------------
  for (const form of $$("[data-cases]")) {
    const button = $("[data-ok]", form);
    const update = () => {
      const noted = $$("[name^=note_]", form).some((el) => el.value.trim());
      if (button) button.textContent = noted ? button.dataset.notes : button.dataset.ok;
    };
    form.addEventListener("input", update);
    update();
    for (const row of $$("[data-spot]", form)) {
      const spot = document.getElementById(row.dataset.spot);
      row.addEventListener("mouseenter", () => spot?.classList.add("on"));
      row.addEventListener("mouseleave", () => spot?.classList.remove("on"));
    }
  }

  for (const el of $$("[data-autosubmit]")) el.addEventListener("change", () => el.form.submit());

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

  // ---- Report: view modes, opacity, synchronised zoom ----------------------------------------
  for (const viewer of $$("[data-viewer]")) {
    const reset = $("[data-reset]", viewer);
    const section = viewer.parentElement;

    const setMode = (mode) => {
      viewer.dataset.mode = mode;
      for (const b of $$("[data-set-mode]", viewer)) b.setAttribute("aria-pressed", b.dataset.setMode === mode);
    };
    for (const b of $$("[data-set-mode]", viewer)) b.addEventListener("click", () => setMode(b.dataset.setMode));
    $("[data-opacity]", viewer).addEventListener("input", (e) => {
      $("[data-top]", viewer).style.opacity = e.target.value / 100;
    });

    const zoomTo = (box) => {
      const scale = box ? Math.min(6, Math.max(1.4, 55 / Math.max(box.w, box.h))) : 1;
      // Keep the finding centred, without showing anything outside the image.
      const shift = (centre) => Math.min(0, Math.max(100 - 100 * scale, 50 - centre * scale));
      const x = box ? shift(box.x + box.w / 2) : 0;
      const y = box ? shift(box.y + box.h / 2) : 0;
      for (const z of $$(".zoom", viewer)) {
        z.style.setProperty("--z", scale);
        z.style.transform = `translate(${x}%, ${y}%) scale(${scale})`;
      }
    };
    const unfocus = () => {
      zoomTo(null);
      delete viewer.dataset.focus;
      reset.hidden = true;
      for (const el of $$(".focus", section)) el.classList.remove("focus");
    };
    reset.addEventListener("click", unfocus);

    section.addEventListener("click", (e) => {
      const id = e.target.closest("[data-focus-finding]")?.dataset.focusFinding;
      if (!id) return;
      if (viewer.dataset.focus === id) return unfocus();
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
      reset.hidden = false;
      for (const b of boxes) b.classList.add("focus");
      const row = $("#finding-" + id);
      if (row) {
        row.classList.add("focus");
        row.closest("details").open = true;
      }
      zoomTo({ x: x0, y: y0, w: x1 - x0, h: y1 - y0 });
      viewer.scrollIntoView({ block: "nearest" });
    });
  }

  // ---- Report: review a finding -----------------------------------------------------------------
  document.addEventListener("click", async (e) => {
    const button = e.target.closest("[data-review]");
    if (!button) return;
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
    const response = await fetch(`/findings/${button.dataset.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: undo ? "open" : button.dataset.review, by: by.value.trim(), reason }),
    });
    if (response.ok) location.reload();
    else button.closest(".finding").insertAdjacentHTML("beforeend", '<p class="notice bad" role="alert">Không lưu được. Kiểm tra UI Match còn chạy không rồi thử lại.</p>');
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
      const { done, total, rows } = JSON.parse(e.data);
      $("[data-progress]").style.width = `${total ? (100 * done) / total : 0}%`;
      $("[data-progress-text]").textContent = `Xong ${done}/${total} screen`;
      $("[data-screens]").innerHTML = rows; // rendered and escaped by the server
    });
    events.addEventListener("end", () => { events.close(); location.reload(); });
  }

  // ---- Mapping --------------------------------------------------------------------------------------
  const mapping = $("[data-mapping]");
  if (mapping) {
    const select = (i, scroll) => {
      for (const el of $$(".on", mapping)) el.classList.remove("on");
      for (const el of $$(`[data-pair="${i}"], [data-row="${i}"]`, mapping)) el.classList.add("on");
      if (scroll) $(`[data-row="${i}"]`, mapping).scrollIntoView({ block: "center", behavior: "smooth" });
    };
    mapping.addEventListener("click", (e) => {
      const box = e.target.closest("[data-pair]");
      if (box) return select(box.dataset.pair, true);
      const row = e.target.closest("[data-row]");
      if (row) return select(row.dataset.row, false);
      e.target.closest("[data-mask]")?.remove();
    });

    // Masks are drawn on the device image and stored in percent; the server turns them into dp.
    const draw = $("[data-draw]", mapping);
    const stage = $("[data-mask-stage]", mapping);
    draw?.addEventListener("click", () => {
      const on = draw.getAttribute("aria-pressed") !== "true";
      draw.setAttribute("aria-pressed", on);
      draw.textContent = on ? "Kéo trên ảnh device để che" : "Vẽ vùng che";
      mapping.classList.toggle("drawing", on);
    });
    const percent = (e) => {
      const r = stage.getBoundingClientRect();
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
})();
