// UI Match Export: a person selects the screens, and gets one file for UI Match. It only reads the design, and sends nothing.
const KINDS = ["FRAME", "COMPONENT", "INSTANCE", "GROUP", "RECTANGLE", "SECTION"];
const MOST = 4096; // Figma makes a picture smaller when a side is longer
const memory = `screens:${figma.fileKey || figma.root.name}`;
let list = []; // {id, name, w, h}: what will be exported, also from other pages

figma.showUI(__html__, { width: 380, height: 560, themeColors: true });

const sized = (n) => ({ id: n.id, name: n.name, w: Math.round(n.width * 100) / 100, h: Math.round(n.height * 100) / 100 });
const show = () => figma.ui.postMessage({ type: "list", list, selected: figma.currentPage.selection.filter((n) => KINDS.includes(n.type)).length });
const keep = () => figma.clientStorage.setAsync(memory, list).catch(() => {});

const add = () => {
  const found = [];
  for (const n of figma.currentPage.selection) {
    // Of a section, the screens in it.
    if (n.type === "SECTION") found.push(...n.children.filter((c) => c.type !== "SECTION" && KINDS.includes(c.type) && c.width >= 200 && c.height >= 120));
    else if (KINDS.includes(n.type)) found.push(n);
  }
  const known = new Set(list.map((x) => x.id));
  // As a person reads them: from the top, then from the left.
  const place = (n) => (n.absoluteBoundingBox ? [Math.round(n.absoluteBoundingBox.y / 50), n.absoluteBoundingBox.x] : [0, 0]);
  found.sort((a, b) => place(a)[0] - place(b)[0] || place(a)[1] - place(b)[1]);
  list.push(...found.filter((n) => !known.has(n.id)).map(sized));
};

const save = async ({ names, fileKey }) => {
  const screens = [], gone = [];
  for (const [i, x] of list.entries()) {
    figma.ui.postMessage({ type: "step", done: i, total: list.length, name: names[x.id] || x.name });
    const node = await figma.getNodeByIdAsync(x.id);
    if (!node || node.removed || !("exportAsync" in node)) {
      gone.push(x.name);
      continue;
    }
    const layers = await node.exportAsync({ format: "JSON_REST_V1" });
    const scale = Math.min(2, MOST / Math.max(node.width, node.height));
    const png = await node.exportAsync({ format: "PNG", useAbsoluteBounds: true, constraint: { type: "SCALE", value: scale } });
    screens.push({ id: x.id, name: names[x.id] || x.name, document: layers.document || layers, png });
  }
  figma.ui.postMessage({ type: "file", gone, file: { format: "ui-match-figma", version: 1, file_key: figma.fileKey || fileKey, file_name: figma.root.name, screens } });
};

figma.ui.onmessage = async (m) => {
  if (m.type === "start") {
    list = (await figma.clientStorage.getAsync(memory).catch(() => null)) || [];
    figma.ui.postMessage({ type: "ready", needsLink: !figma.fileKey });
  } else if (m.type === "add") add();
  else if (m.type === "remove") list = list.filter((x) => x.id !== m.id);
  else if (m.type === "clear") list = [];
  else if (m.type === "rename") list = list.map((x) => (x.id === m.id ? Object.assign({}, x, { name: m.name }) : x));
  else if (m.type === "find") {
    const node = await figma.getNodeByIdAsync(m.id);
    if (node) figma.viewport.scrollAndZoomIntoView([node]);
    return;
  } else if (m.type === "save") {
    try {
      await save(m);
    } catch (e) {
      figma.ui.postMessage({ type: "failed", text: String((e && e.message) || e) });
    }
    return;
  }
  keep();
  show();
};
figma.on("selectionchange", show);
figma.on("currentpagechange", show);
