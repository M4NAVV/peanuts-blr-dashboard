// Peanuts Brand Studio — editor. Everything runs in the browser; nothing is sent anywhere. Saved designs and the
// details form live in this browser's localStorage only.
/* global fabric, PDFLib, fontkit, qrcode, KIT, RECIPES, recipesFor, drawRecipe, ASSETS, FONTS_B64 */
"use strict";
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const MM2PT = 72 / 25.4, PT2PX_DIGITAL = 25.4 * 10 / 72;
const COL = Object.fromEntries(KIT.colours.map(c => [c.id, c.hex]));
const FREE = new Set(["#FFFFFF", "#FBF8F2", "#D9D1C1"]); // paper, white and hairline cost nothing in the colour count
const FESTIVE_PATTERNS = new Set(["border-temple", "border-paisley", "dots"]);
const hexU = h => (h || "").toUpperCase();
const b64bytes = b => Uint8Array.from(atob(b), c => c.charCodeAt(0));

// ---------------------------------------------------------------- state
const S = {
  F: null, recipe: null, pages: [], cur: 0, zoom: 1, guides: true, data: {}, hist: [], future: [],
  lastPrintReady: false, designId: null, busy: false, snapLines: [],
};
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem("pbs." + k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("pbs." + k, JSON.stringify(v)); return true; } catch { toast("This browser is out of space for saved designs — delete an old one."); return false; } },
};

// ---------------------------------------------------------------- units for the current format
function U() { return S.F.unit === "mm" ? MM2PT : KIT.PX_PER_VMM; }            // canvas units per (virtual) mm
function TYPE() { return (S.F.unit === "mm" ? 1 : PT2PX_DIGITAL) * (S.F.typeK || 1); } // canvas units per pt
function bleedMM() { return S.F.unit === "mm" ? (S.F.bleed || 0) : 0; }
function safeMM() { return S.F.unit === "mm" ? S.F.safe : S.F.safe / KIT.PX_PER_VMM; }
function pageSizeU() { const b = bleedMM(); return { w: (S.F.W + 2 * b) * U(), h: (S.F.H + 2 * b) * U() }; }
function trimU() { const b = bleedMM() * U(); return { x: b, y: b, w: S.F.W * U(), h: S.F.H * U() }; }
function safeU() { const t = trimU(), s = safeMM() * U(); return { x: t.x + s, y: t.y + s, w: t.w - 2 * s, h: t.h - 2 * s }; }

function setFormat(id) {
  const f = KIT.formats.find(x => x.id === id);
  S.F = { ...f, W: f.unit === "mm" ? f.w : f.w / KIT.PX_PER_VMM, H: f.unit === "mm" ? f.h : f.h / KIT.PX_PER_VMM,
          typeK: f.family === "signature" ? 0.5 : 1, pxPerPt: f.id === "signature" ? 2 : 4 };
}

// ---------------------------------------------------------------- assets (preloaded so building is synchronous)
const IMG = {};   // key -> HTMLImageElement
function svgSized(svg, px) {
  return svg.replace(/<svg([^>]*?)>/, (m, a) => {
    a = a.replace(/\swidth='[^']*'|\swidth="[^"]*"|\sheight='[^']*'|\sheight="[^"]*"/g, "");
    const vb = /viewBox=['"]([\d.\s-]+)['"]/.exec(a); let r = 1;
    if (vb) { const p = vb[1].trim().split(/\s+/).map(Number); r = p[3] / p[2]; }
    return `<svg${a} width='${px}' height='${Math.round(px * r)}'>`;
  });
}
function recolour(svg, hex) { return svg.replace(/#(14532d|16130e)/gi, hex); }
function loadImg(key, src) {
  return new Promise(res => { const im = new Image(); im.onload = () => { IMG[key] = im; res(); }; im.onerror = () => res(); im.src = src; });
}
const svgURL = s => "data:image/svg+xml;charset=utf-8," + encodeURIComponent(s);
async function preload() {
  const FF = [["Newsreader", "300", "normal", "news-300"], ["Newsreader", "400", "normal", "news-400"], ["Newsreader", "300", "italic", "news-300i"], ["Newsreader", "400", "italic", "news-400i"],
    ["Hanken Grotesk", "400", "normal", "hanken-400"], ["Hanken Grotesk", "500", "normal", "hanken-500"], ["Hanken Grotesk", "600", "normal", "hanken-600"], ["Hanken Grotesk", "700", "normal", "hanken-700"]];
  for (const [fam, w, st, k] of FF) { const f = new FontFace(fam, b64bytes(FONTS_B64[k]).buffer, { weight: w, style: st }); await f.load(); document.fonts.add(f); }
  const jobs = [];
  for (const [k, b64] of Object.entries(ASSETS.lockup)) jobs.push(loadImg("lockup:" + k, "data:image/png;base64," + b64));
  for (const [k, s] of Object.entries(ASSETS.symbol)) jobs.push(loadImg("symbol:" + k, svgURL(svgSized(s, 600))));
  for (const [k, s] of Object.entries(ASSETS.icons)) for (const c of KIT.colours) jobs.push(loadImg(`icon:${k}:${c.hex}`, svgURL(svgSized(recolour(s, c.hex), 300))));
  for (const [k, s] of Object.entries(ASSETS.patterns)) for (const c of ["#14532D", "#7FC796", "#B3261E", "#E8A33D", "#16130E", "#F6F1E7"]) jobs.push(loadImg(`pattern:${k}:${c}`, svgURL(svgSized(recolour(s, c), 400))));
  for (const [k, s] of Object.entries(ASSETS.motifs || {})) for (const c of KIT.colours) jobs.push(loadImg(`motif:${k}:${c.hex}`, svgURL(svgSized(s.replace(/#14532d/gi, c.hex), 600))));
  await Promise.all(jobs);
  const fams = ["400 10px 'Newsreader'", "300 10px 'Newsreader'", "italic 300 10px 'Newsreader'", "400 10px 'Hanken Grotesk'", "500 10px 'Hanken Grotesk'", "600 10px 'Hanken Grotesk'", "700 10px 'Hanken Grotesk'", "italic 400 10px 'Newsreader'"];
  await Promise.all(fams.map(f => document.fonts.load(f, "Aa₹")));
}
const symbolKey = v => ASSETS.symbol["symbol-" + v] ? "symbol-" + v : Object.keys(ASSETS.symbol)[0];
const lockupKey = v => ASSETS.lockup["peanuts-horizontal-" + v] ? "peanuts-horizontal-" + v : Object.keys(ASSETS.lockup)[0];

// ---------------------------------------------------------------- object factory (spec <-> fabric)
const PROPS = ["kind", "field", "styleId", "variant", "asset", "colour", "pat", "qrMode", "locked2"];
function fieldText(field) {
  const f = KIT.fields.find(x => x.id === field);
  const v = (S.data[field] || "").trim();
  return v || (f ? f.ph : "");
}
function makeText(text, styleId, opts) {
  const st = KIT.styles[styleId] || KIT.styles.body;
  const t = new fabric.Textbox(st.upper ? text.toUpperCase() : text, {
    fontFamily: st.font, fontWeight: st.weight, fontStyle: st.italic ? "italic" : "normal",
    fontSize: opts.abs ?? (opts.size ?? st.size) * TYPE(), charSpacing: opts.track ?? st.track, lineHeight: opts.lh ?? st.lh,
    fill: opts.colour || st.colour, textAlign: opts.align || "left", width: opts.w, left: opts.x, top: opts.y,
    splitByGrapheme: false, editable: true, objectCaching: false,
  });
  t.kind = "text"; t.styleId = styleId; t.field = opts.field || null;
  t.setControlsVisibility({ mt: false, mb: false });
  return t;
}
function makeImage(key, kind, x, y, w, extra = {}) {
  const im = IMG[key]; if (!im) return null;
  const o = new fabric.Image(im, { left: x, top: y });
  o.scaleToWidth(w); o.kind = kind; Object.assign(o, extra);
  o.lockSkewingX = o.lockSkewingY = true;
  o.setControlsVisibility({ mt: false, mb: false, ml: false, mr: false }); // keep the aspect ratio — always
  return o;
}
function makePattern(name, colour, x, y, w, h, scale, opacity) {
  const im = IMG[`pattern:${name}:${colour}`]; if (!im) return null;
  const tileU = 20 * scale * U();
  const sc = tileU / im.width;
  const r = new fabric.Rect({ left: x, top: y, width: w, height: h, opacity, objectCaching: false,
    fill: new fabric.Pattern({ source: im, repeat: "repeat", patternTransform: [sc, 0, 0, sc, 0, 0] }) });
  r.kind = "pattern"; r.pat = { name, colour, scale }; return r;
}
function qrMatrix(objMode) {
  const d = S.data, q = qrcode(0, "M");
  const mode = objMode || S.qrMode || "vcard";
  if (mode === "url") q.addData("https://" + (fieldText("website").replace(/^https?:\/\//, "")));
  else {
    const n = fieldText("name");
    q.addData(["BEGIN:VCARD", "VERSION:3.0", `FN:${n}`, `N:${n.split(" ").slice(-1)[0]};${n.split(" ").slice(0, -1).join(" ")}`,
      `ORG:${fieldText("office")}`, `TITLE:${fieldText("title")}`, `TEL;TYPE=CELL:${fieldText("phone")}`, `EMAIL:${fieldText("email")}`,
      `URL:https://${fieldText("website").replace(/^https?:\/\//, "")}`, `ADR:;;${fieldText("address").replace(/\n/g, ", ")};;;;`, "END:VCARD"].join("\n"));
  }
  q.make(); const n = q.getModuleCount(), m = [];
  for (let r = 0; r < n; r++) { m.push([]); for (let c = 0; c < n; c++) m[r].push(q.isDark(r, c)); }
  return m;
}
function qrCanvas(dark, mode) {
  const m = qrMatrix(mode), n = m.length, px = 12, quiet = 0, cv = document.createElement("canvas");
  cv.width = cv.height = (n + quiet * 2) * px; const g = cv.getContext("2d");
  g.fillStyle = dark ? COL.ivory : "#FFFFFF"; g.fillRect(0, 0, cv.width, cv.height);
  g.fillStyle = dark ? COL.deep : COL.ink;
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (m[r][c]) g.fillRect((c + quiet) * px, (r + quiet) * px, px, px);
  return cv;
}
function makeQR(x, y, size, dark, mode) {
  const o = new fabric.Image(qrCanvas(dark, mode), { left: x, top: y, imageSmoothing: false });
  o.scaleToWidth(size); o.kind = "qr"; o.variant = dark ? "dark" : "light"; o.qrMode = mode || null;
  o.setControlsVisibility({ mt: false, mb: false, ml: false, mr: false }); return o;
}

// ---------------------------------------------------------------- the T builder used by templates
function builder(canvases) {
  const b = bleedMM(), u = U();
  const X = v => (v + b) * u;
  let cv = null;
  const add = o => { if (o) cv.add(o); return o; };
  const T = {
    page(i) { cv = canvases[i]; },
    bg(hex) { cv.backgroundColor = hex; },
    gap(mm) { return mm; },
    text(field, style, x, y, w, o = {}) { const t = add(makeText(fieldText(field), style, { ...o, field, x: X(x), y: X(y), w: w * u })); return t.height / u; },
    textRaw(text, style, x, y, w, o = {}) { const t = add(makeText(text, style, { ...o, x: X(x), y: X(y), w: w * u })); return t.height / u; },
    measure(text, style, w, o = {}) { const t = makeText(text, style, { ...o, x: 0, y: 0, w: w * u }); return t.height / u; },
    line(x1, y1, x2, y2, colour, sw) {
      const l = new fabric.Line([X(x1), X(y1), X(x2), X(y2)], { stroke: colour, strokeWidth: sw * u, strokeLineCap: "butt" });
      l.kind = "line"; add(l);
    },
    rect(x, y, w, h, o = {}) {
      const r = new fabric.Rect({ left: X(x), top: X(y), width: w * u, height: h * u, fill: o.fill || "transparent",
        stroke: o.stroke || null, strokeWidth: (o.sw || 0) * u, rx: (o.rx || 0) * u, ry: (o.rx || 0) * u, strokeUniform: true });
      r.kind = o.kind || "shape"; add(r);
    },
    logo(v, x, y, w) { add(makeImage("lockup:" + lockupKey(v), "logo", X(x), X(y), w * u, { variant: v, asset: lockupKey(v) })); },
    symbol(v, x, y, size) { add(makeImage("symbol:" + symbolKey(v), "symbol", X(x), X(y), size * u, { variant: v, asset: symbolKey(v) })); },
    icon(name, x, y, size, colour) { add(makeImage(`icon:${name}:${colour}`, "icon", X(x), X(y), size * u, { asset: name, colour })); },
    pattern(name, x, y, w, h, o = {}) { add(makePattern(name, o.colour || "#14532D", X(x), X(y), w * u, h * u, o.scale || 1, o.opacity ?? 0.1)); },
    qr(x, y, size, o = {}) { add(makeQR(X(x), X(y), size * u, o.dark)); },
  };
  return T;
}

// ---------------------------------------------------------------- canvases
function buildCanvases() {
  const host = $("#pages"); host.innerHTML = "";
  S.pages.forEach(c => c.dispose && c.dispose());
  S.pages = S.F.pages.map((name, i) => {
    const wrap = document.createElement("div"); wrap.className = "pagewrap"; wrap.dataset.i = i;
    const el = document.createElement("canvas"); wrap.appendChild(el); host.appendChild(wrap);
    const c = new fabric.Canvas(el, { preserveObjectStacking: true, backgroundColor: "#FFFFFF", selectionColor: "rgba(20,83,45,.08)",
      selectionBorderColor: "#14532D", controlsAboveOverlay: true, enableRetinaScaling: true });
    c.pageName = name;
    wire(c); return c;
  });
  fit(); showPage(0);
}
function fit() {
  const area = $("#stage"), p = pageSizeU();
  const two = S.pages.length > 1;
  const availW = area.clientWidth - 64, availH = area.clientHeight - 90;
  S.zoom = Math.min(availW / p.w, availH / p.h) * (S.zoomMul || 1);
  S.pages.forEach(c => { c.setDimensions({ width: Math.round(p.w * S.zoom), height: Math.round(p.h * S.zoom) }); c.setZoom(S.zoom); c.requestRenderAll(); });
  $("#zoomv").textContent = Math.round(S.zoom / (S.F.unit === "mm" ? 96 / 72 : 1) * 100) + "%";
}
function cv() { return S.pages[S.cur]; }
function showPage(i) {
  S.cur = i;
  $$(".pagewrap").forEach(w => w.classList.toggle("on", +w.dataset.i === i));
  $("#pagetabs").innerHTML = S.F.pages.map((n, j) => `<button class="${j === i ? "on" : ""}" data-p="${j}">${n}</button>`).join("");
  $$("#pagetabs button").forEach(b => b.onclick = () => showPage(+b.dataset.p));
  refreshProps(); score();
}

// guides + snapping
function wire(c) {
  c.on("after:render", e => { if (!S.guides || c._exporting) return; drawGuides(c, e.ctx || c.contextContainer); });
  c.on("object:moving", e => snap(c, e.target));
  c.on("mouse:up", () => { if (S.snapLines.length) { S.snapLines = []; c.requestRenderAll(); } });
  c.on("object:modified", () => { S.touched = true; pushHist(); score(); });
  c.on("text:changed", () => { score(); });
  c.on("selection:created", refreshProps); c.on("selection:updated", refreshProps); c.on("selection:cleared", refreshProps);
  c.on("object:scaling", e => { const o = e.target; if (o.kind === "text" && o.type === "textbox") { /* keep type size: change width, not scale */
    const w = o.width * o.scaleX; o.set({ width: w, scaleX: 1, scaleY: 1 }); } });
}
function drawGuides(c, ctx) {
  const t = trimU(), s = safeU(), p = pageSizeU(), r = c.getRetinaScaling(), v = c.viewportTransform;
  ctx.save(); ctx.setTransform(v[0] * r, 0, 0, v[3] * r, v[4] * r, v[5] * r);
  const px = 1 / S.zoom;
  if (bleedMM()) { // bleed band
    ctx.fillStyle = "rgba(179,38,30,.10)";
    ctx.beginPath(); ctx.rect(0, 0, p.w, p.h); ctx.rect(t.x, t.y, t.w, t.h); ctx.fill("evenodd");
    ctx.strokeStyle = "rgba(22,19,14,.55)"; ctx.lineWidth = px; ctx.strokeRect(t.x, t.y, t.w, t.h);
  }
  ctx.setLineDash([4 * px, 3 * px]); ctx.strokeStyle = "rgba(20,83,45,.55)"; ctx.lineWidth = px; ctx.strokeRect(s.x, s.y, s.w, s.h);
  ctx.setLineDash([]);
  ctx.strokeStyle = "#E8A33D"; ctx.lineWidth = 1.2 * px;
  for (const L of S.snapLines) { ctx.beginPath(); if (L.x != null) { ctx.moveTo(L.x, 0); ctx.lineTo(L.x, p.h); } else { ctx.moveTo(0, L.y); ctx.lineTo(p.w, L.y); } ctx.stroke(); }
  ctx.restore();
}
function edges(o) {
  if (o.type === "textbox" && !o.angle && o._textLines) { // the words' own extent, not the text box
    let l = Infinity, r = -Infinity; o._textLines.forEach((_, i) => { const lo = o._getLineLeftOffset(i), lw = o.getLineWidth(i); if (lw > 0) { l = Math.min(l, lo); r = Math.max(r, lo + lw); } });
    if (l < Infinity) { const sx = o.scaleX || 1, x0 = o.left + l * sx, w = (r - l) * sx, h = o.height * (o.scaleY || 1);
      return { l: x0, c: x0 + w / 2, r: x0 + w, t: o.top, m: o.top + h / 2, b: o.top + h, w, h }; } }
  const b = o.getBoundingRect(true, true); return { l: b.left, c: b.left + b.width / 2, r: b.left + b.width, t: b.top, m: b.top + b.height / 2, b: b.top + b.height, w: b.width, h: b.height }; }
function snap(c, o) {
  const th = 6 / S.zoom, t = trimU(), s = safeU();
  const xs = [t.x + t.w / 2, s.x, s.x + s.w], ys = [t.y + t.h / 2, s.y, s.y + s.h];
  c.getObjects().forEach(x => { if (x === o || x.kind === "pattern") return; const e = edges(x); xs.push(e.l, e.c, e.r); ys.push(e.t, e.m, e.b); });
  const e = edges(o); S.snapLines = [];
  let best = null; for (const [k, v] of [["l", e.l], ["c", e.c], ["r", e.r]]) for (const x of xs) { const d = x - v; if (Math.abs(d) < th && (!best || Math.abs(d) < Math.abs(best.d))) best = { d, x }; }
  if (best) { o.left += best.d; S.snapLines.push({ x: best.x }); }
  best = null; for (const [k, v] of [["t", e.t], ["m", e.m], ["b", e.b]]) for (const y of ys) { const d = y - v; if (Math.abs(d) < th && (!best || Math.abs(d) < Math.abs(best.d))) best = { d, y }; }
  if (best) { o.top += best.d; S.snapLines.push({ y: best.y }); }
  o.setCoords();
}

// ---------------------------------------------------------------- serialise (our own light spec, so saved designs stay small)
function specOf(o) {
  const base = { locked: !!o.locked2, kind: o.kind, left: o.left, top: o.top, scaleX: o.scaleX, scaleY: o.scaleY, angle: o.angle, opacity: o.opacity,
    homeTop: o.homeTop, _fitTop: o._fitTop, baseH: o.baseH, baseSize: o.baseSize, baseLines: o.baseLines, _fitSize: o._fitSize, _fitW: o._fitW, _fitSY: o._fitSY };
  if (o.kind === "text") return { ...base, text: o.text, field: o.field, styleId: o.styleId, fontFamily: o.fontFamily, fontWeight: o.fontWeight,
    fontStyle: o.fontStyle, fontSize: o.fontSize, charSpacing: o.charSpacing, lineHeight: o.lineHeight, fill: o.fill, textAlign: o.textAlign, width: o.width };
  if (o.kind === "line") return { ...base, x1: o.x1, y1: o.y1, x2: o.x2, y2: o.y2, stroke: o.stroke, strokeWidth: o.strokeWidth, width: o.width, height: o.height };
  if (o.kind === "shape" || o.kind === "photoframe" || o.kind === "photo") return { ...base, type: o.type, width: o.width, height: o.height, fill: o.fill, stroke: o.stroke, strokeWidth: o.strokeWidth, rx: o.rx, ry: o.ry, radius: o.radius };
  if (o.kind === "pattern") return { ...base, width: o.width, height: o.height, pat: o.pat };
  if (o.kind === "logo" || o.kind === "symbol") return { ...base, variant: o.variant, asset: o.asset };
  if (o.kind === "icon" || o.kind === "motif") return { ...base, asset: o.asset, colour: o.colour, locked2: o.locked2 };
  if (o.kind === "qr") return { ...base, variant: o.variant, qrMode: o.qrMode };
  if (o.kind === "upload") return { ...base, src: o.getSrc() };
  return base;
}
async function objOf(sp) {
  let o = null; const pos = { left: sp.left, top: sp.top, scaleX: sp.scaleX, scaleY: sp.scaleY, angle: sp.angle, opacity: sp.opacity };
  if (sp.kind === "text") { o = new fabric.Textbox(sp.text, { ...sp, kind: undefined, objectCaching: false }); o.kind = "text"; o.field = sp.field; o.styleId = sp.styleId; o.setControlsVisibility({ mt: false, mb: false }); }
  else if (sp.kind === "line") { o = new fabric.Line([sp.x1, sp.y1, sp.x2, sp.y2], { stroke: sp.stroke, strokeWidth: sp.strokeWidth }); o.set({ left: sp.left, top: sp.top }); o.kind = "line"; }
  else if (sp.kind === "shape" || sp.kind === "photo") { o = sp.type === "circle" ? new fabric.Circle({ radius: sp.radius, fill: sp.fill, stroke: sp.stroke, strokeWidth: sp.strokeWidth })
      : new fabric.Rect({ width: sp.width, height: sp.height, fill: sp.fill, stroke: sp.stroke, strokeWidth: sp.strokeWidth, rx: sp.rx, ry: sp.ry, strokeUniform: true }); o.kind = sp.kind; }
  else if (sp.kind === "pattern") { o = makePattern(sp.pat.name, sp.pat.colour, 0, 0, sp.width, sp.height, sp.pat.scale, sp.opacity); }
  else if (sp.kind === "logo") o = makeImage("lockup:" + sp.asset, "logo", 0, 0, 10, { variant: sp.variant, asset: sp.asset });
  else if (sp.kind === "symbol") o = makeImage("symbol:" + sp.asset, "symbol", 0, 0, 10, { variant: sp.variant, asset: sp.asset });
  else if (sp.kind === "icon") o = makeImage(`icon:${sp.asset}:${sp.colour}`, "icon", 0, 0, 10, { asset: sp.asset, colour: sp.colour });
  else if (sp.kind === "motif") o = makeImage(`motif:${sp.asset}:${sp.colour || "#14532D"}`, "motif", 0, 0, 10, { asset: sp.asset, colour: sp.colour || "#14532D" });
  else if (sp.kind === "qr") o = makeQR(0, 0, 10, sp.variant === "dark", sp.qrMode);
  else if (sp.kind === "upload") { o = await new Promise(r => fabric.Image.fromURL(sp.src, i => r(i))); o.kind = "upload"; }
  if (o) { o.set(pos); if (sp.locked) lockObj(o, true); for (const k of FIT_KEYS) if (sp[k] != null) o[k] = sp[k]; }
  return o;
}
function snapshot() {
  return { format: S.F.id, recipe: S.recipe, pages: S.pages.map(c => ({ bg: c.backgroundColor, objs: c.getObjects().map(specOf) })) };
}
async function restore(snap, keepHist) {
  if (snap.format !== S.F.id) { setFormat(snap.format); $("#format").value = snap.format; buildCanvases(); }
  for (let i = 0; i < S.pages.length; i++) {
    const c = S.pages[i], p = snap.pages[i] || { bg: "#FFFFFF", objs: [] };
    c.clear(); c.backgroundColor = p.bg;
    for (const sp of p.objs) { const o = await objOf(sp); if (o) c.add(o); }
    c.requestRenderAll();
  }
  S.recipe = snap.recipe;
  if (!keepHist) pushHist();
  refreshProps(); score();
}
function pushHist() { S.hist.push(JSON.stringify(snapshot())); if (S.hist.length > 60) S.hist.shift(); S.future = []; autosave(); }
async function undo() { if (S.hist.length < 2) return; S.future.push(S.hist.pop()); await restore(JSON.parse(S.hist[S.hist.length - 1]), true); }
async function redo() { if (!S.future.length) return; const s = S.future.pop(); S.hist.push(s); await restore(JSON.parse(s), true); }
let saveT = null;
function autosave() { clearTimeout(saveT); saveT = setTimeout(() => store.set("last", { snap: snapshot(), id: S.designId }), 400); }

// ---------------------------------------------------------------- templates: Brand's (templates.json) first, then our starters
const COLHEX = id => (BRAND.colours[id] || id || "#16130E").toUpperCase();
function drawBrand(canvases, F, tpl) {
  const mm = F.unit === "mm", b = bleedMM();
  const P = v => mm ? (v + b) * MM2PT : v;          // a position, from the trim's top-left
  const L = v => mm ? v * MM2PT : v;                // a length
  F.pageKeys.forEach((key, i) => {
    const c = canvases[i], pg = (tpl.pages || {})[key]; if (!c || !pg) return;
    c.backgroundColor = COLHEX(pg.background || "paper");
    for (const e of pg.els || []) {
      let o = null;
      if (e.type === "text") {
        const st = KIT.styles[e.style] || KIT.styles.body;
        const size = mm ? (e.size ?? st.size) : (e.size ?? st.size * F.pxPerPt);
        const txt = e.field ? fieldText(e.field) : (e.text || "");
        o = makeText(txt, e.style, { abs: size, x: P(e.x), y: 0, w: L(e.w), align: e.align || "left", colour: e.color ? COLHEX(e.color) : st.colour, field: e.field || null });
        if (e.italic != null) o.set("fontStyle", e.italic ? "italic" : "normal");
        // Brand's (x, y) is where the first line's baseline starts. Upright: y is the baseline. Turned a quarter
        // (rot ±90, turned about its top-left corner): the text starts at y and the baseline is the line x.
        if (e.rot === -90) o.set({ angle: -90, top: P(e.y), left: P(e.x) - 0.879 * size });
        else if (e.rot === 90) o.set({ angle: 90, top: P(e.y), left: P(e.x) + 0.879 * size });
        else { o.set("top", P(e.y) - 0.879 * size); if (e.rot) o.set("angle", e.rot); }
      } else if (e.type === "symbol") {
        const key = "symbol-" + (e.mode || "colour-on-light");
        o = makeImage("symbol:" + key, "symbol", P(e.x), P(e.y), L(e.w), { variant: e.mode, asset: key });
      } else if (e.type === "lockup") {
        const key = "peanuts-horizontal-" + (e.mode || "colour-on-light");
        o = makeImage("lockup:" + key, "logo", P(e.x), P(e.y), L(e.h) * KIT.LOCK_AR, { variant: e.mode, asset: key });
      } else if (e.type === "rule") {
        o = new fabric.Line([P(e.x1), P(e.y1), P(e.x2), P(e.y2)], { stroke: COLHEX(e.color || "hair"), strokeWidth: L(e.w || 0.15), strokeLineCap: "butt" }); o.kind = "line";
      } else if (e.type === "rect") {
        o = new fabric.Rect({ left: P(e.x), top: P(e.y), width: L(e.w), height: L(e.h), fill: COLHEX(e.fill), strokeWidth: 0 }); o.kind = "shape";
      } else if (e.type === "photo") {
        o = new fabric.Rect({ left: P(e.x), top: P(e.y), width: L(e.w), height: L(e.h), fill: COLHEX("ivory"), stroke: COLHEX("hair"), strokeWidth: L(mm ? 0.2 : 2), strokeUniform: true }); o.kind = "photo";
      } else if (e.type === "pattern") {
        const name = (e.src || "").split("/").pop().replace(".svg", "");
        const tileVmm = mm ? (e.tile || 20) : (e.tile || 200) / KIT.PX_PER_VMM;
        o = makePattern(name, "#14532D", P(e.x), P(e.y), L(e.w), L(e.h), tileVmm / 20, e.opacity ?? 0.12);
      } else if (e.type === "qr") {
        o = makeQR(P(e.x), P(e.y), L(e.w), false, e.data === "url" ? "url" : "vcard");
      } else if (e.type === "icon") {
        o = makeImage(`icon:${e.name}:#16130E`, "icon", P(e.x), P(e.y), L(e.w), { asset: e.name, colour: "#16130E" });
      } else if (e.type === "motif") {
        const mc = (e.color && COLHEX(e.color)) || "#14532D";
        o = makeImage(`motif:${e.name}:${mc}`, "motif", P(e.x), P(e.y), L(e.w), { asset: e.name, colour: mc });
      }
      if (!o) continue;
      if (e.opacity != null && e.type !== "pattern") o.set("opacity", e.opacity);
      c.add(o);
    }
  });
}
const HIDDEN_TPL = new Set([]); // templates under 90 go here until Brand fixes them
// ★ 19 Dec 2026 — my starters that fail the long-name / safe-line / overlap test on that format, hidden until fixed
const HIDE_OURS = { card: ["Left rule"], envelope: ["Left rule"], letterhead: ["Left rule"], signature: ["Deep front", "Quiet lockup", "Sindoor note"],
  idcard: ["Centred", "Deep front", "Green front", "Jaali whisper", "Left rule", "Quiet lockup", "Sindoor note", "With QR"],
  ig: ["Now open (QR)"], status: ["Now open (QR)"] };
function templatesFor(F) {
  const brand = KIT.templates.filter(t => t.format === F.id && !HIDDEN_TPL.has(t.id)).map(t => ({ label: t.name, brand: true, tpl: t, festive: (t.tags || []).includes("festive") }));
  const ours = recipesFor(F).filter(r => !(HIDE_OURS[F.id] || []).includes(r.label)).map(r => ({ label: r.label, recipe: r, festive: r.kind === "display" && /temple|paisley|dots|festive|deep/i.test(r.label) }));
  return [...brand, ...ours];
}
function drawTemplate(canvases, item) {
  // laid out with the SAMPLE details (the layout the template was designed for), then the real details go in and
  // reflow makes room — so a template that measures its own text never makes room twice
  const keep = S.data; S.data = {};
  try { if (item.brand) drawBrand(canvases, S.F, item.tpl); else drawRecipe(builder(canvases), S.F, dataResolved(), item.recipe); }
  finally { S.data = keep; }
  const d = dataResolved();
  canvases.forEach(c => { if (!c.getObjects) return; settle(c);
    c.getObjects().forEach(o => { if (o.kind === "text" && o.field) { const v = fieldValue(o, d); if (v != null && o.text !== v) o.set("text", v); } });
    reflow(c); });
}
function applyRecipe(idx) {
  const list = templatesFor(S.F), it = list[((idx % list.length) + list.length) % list.length];
  S.pages.forEach(c => { c.clear(); c.backgroundColor = "#FFFFFF"; });
  drawTemplate(S.pages, it);
  S.recipe = it.label; S.festive = it.festive;
  S.pages.forEach(c => c.requestRenderAll());
  S.designId = null; S.lastPrintReady = false; S.touched = false;
  pushHist(); refreshProps(); score();
}
function dataResolved() { const d = {}; for (const f of KIT.fields) d[f.id] = fieldText(f.id); return d; }
function renderTemplateList() {
  const list = templatesFor(S.F), nb = list.filter(x => x.brand).length;
  $("#tpls").innerHTML = list.map((r, i) => (i === 0 && nb ? `<h4 class="span">From Brand · ${nb}</h4>` : "") + (i === nb ? `<h4 class="span">More starters · ${list.length - nb}</h4>` : "")
    + `<button class="tpl" data-i="${i}"><canvas width="120" height="150"></canvas><span>${r.label}</span></button>`).join("");
  $$("#tpls .tpl").forEach(b => b.onclick = () => applyRecipe(+b.dataset.i));
  requestAnimationFrame(() => list.forEach((r, i) => {
    const p = pageSizeU(), sc = Math.min(120 / p.w, 150 / p.h);
    const el = document.createElement("canvas"); const st = new fabric.StaticCanvas(el, { width: p.w * sc, height: p.h * sc, enableRetinaScaling: true });
    st.setZoom(sc);
    const two = S.F.pages.length === 2, want = two && !(r.brand ? r.tpl.pages[S.F.pageKeys[0]]?.els?.some(e => e.type === "text") : r.recipe.kind === "display") ? 1 : 0;
    const sink = new fabric.StaticCanvas(null, { width: 10, height: 10 });
    drawTemplate(S.F.pages.map((_, j) => j === want ? st : sink), r);
    st.renderAll();
    const t = $(`#tpls .tpl[data-i="${i}"] canvas`); if (!t) return;
    t.width = Math.round(p.w * sc * 2); t.height = Math.round(p.h * sc * 2); t.style.width = (p.w * sc) + "px"; t.style.height = (p.h * sc) + "px";
    t.getContext("2d").drawImage(st.lowerCanvasEl, 0, 0, t.width, t.height);
    st.dispose(); sink.dispose();
  }));
}

// ---------------------------------------------------------------- form -> live fields
function renderForm() {
  S.data = store.get("form", {});
  $("#form").innerHTML = KIT.fields.map(f => `<label>${f.label}${f.area ? `<textarea data-f="${f.id}" rows="2" placeholder="${f.ph}"></textarea>` : `<input data-f="${f.id}" placeholder="${f.ph}">`}</label>`).join("")
    + `<label>QR code holds<select id="qrmode"><option value="vcard">My contact card (vCard)</option><option value="url">The website</option></select></label>
       <p class="hint">Saved in this browser only. Nothing is uploaded.</p>`;
  $$("#form [data-f]").forEach(i => { i.value = S.data[i.dataset.f] || ""; i.oninput = () => { S.data[i.dataset.f] = i.value; store.set("form", S.data); liveFields(); }; });
  $("#qrmode").value = S.qrMode = store.get("qrmode", "vcard");
  $("#qrmode").onchange = e => { S.qrMode = e.target.value; store.set("qrmode", S.qrMode); liveFields(); };
}
// ★ 19 Dec 2026 (Chief's hands-on test): a long name wrapped onto the title below it. Every page now keeps each piece's
// HOME position (where the template put it). A field text that needs more lines than the template's own sample first
// shrinks — down to 80 % of its size, never under the floor — and if it still needs more room, everything below it in
// its column moves down by exactly the extra height. Shorter text puts everything back home.
function fieldValue(o, d) {
  const st = KIT.styles[o.styleId] || {};
  let v = o.field === "contacts" ? [d.phone, d.email, d.website].filter(Boolean).join(o.text.includes("·") ? (o.text.includes("   ·   ") ? "   ·   " : "  ·  ") : "\n")
    : o.field === "addressblock" ? [d.office, d.address].filter(Boolean).join("\n")
    : o.field === "footline" ? [d.office, d.address].filter(Boolean).join(" · ").replace(/,?\s*\n\s*/g, ", ")
    : o.field === "initial" ? (d.name || "P").trim().charAt(0).toUpperCase()
    : d[o.field];
  if (v == null) return null;
  return st.upper ? v.toUpperCase() : v;
}
const FIT_KEYS = ["homeTop", "_fitTop", "baseH", "baseSize", "baseLines", "_fitSize", "_fitW", "_fitSY"];
function textName(o) {
  const f = o.field && KIT.fields.find(x => x.id === o.field);
  if (f) return `the ${f.label.toLowerCase()}`;
  const t = (o.text || "").trim().split("\n")[0];
  return `"${t.length > 24 ? t.slice(0, 23) + "…" : t}"`;
}
function placeholders() { const d = {}; for (const f of KIT.fields) d[f.id] = f.ph || ""; return d; }
function textFloor() { return S.F.unit === "mm" ? 6 : (S.F.id === "signature" ? 11 : 28); }
function settle(c) {   // record home positions and each field text's template size (from the sample text)
  const ph = placeholders();
  c.getObjects().forEach(o => {
    if (o.homeTop == null) o.homeTop = o.top;
    if (o.kind === "text" && o.field && o.baseH == null) {
      const now = o.text, v = fieldValue(o, ph);
      if (v != null) { o.set("text", v); o.initDimensions(); }
      o.baseSize = o.fontSize; o.baseLines = (o._textLines || [1]).length; o.baseH = o.height * (o.scaleY || 1);
      o.set("text", now); o.initDimensions();
    }
  });
}
function reflow(c) {
  if (c.discardActiveObject && c.getActiveObject && c.getActiveObject() && c.getActiveObject().type === "activeSelection") c.discardActiveObject();
  c.getObjects().forEach(o => {
    if (o._fitTop != null && Math.abs(o.top - o._fitTop) > 0.01) o.homeTop = o.top;           // the user moved it: its new home
    if (o.kind === "text" && o._fitSize != null && (Math.abs(o.fontSize - o._fitSize) > 0.01 || Math.abs(o.width - o._fitW) > 0.01
        || (o.scaleY || 1) !== o._fitSY)) o.baseH = null;                                      // the user resized it: measure again
  });
  settle(c);
  const objs = c.getObjects();
  objs.forEach(o => { o.top = o.homeTop; });
  const fl = textFloor();
  const texts = objs.filter(o => o.kind === "text" && o.field && o.baseH != null).sort((a, b) => a.homeTop - b.homeTop);
  for (const t of texts) {
    t.set("fontSize", t.baseSize); t.initDimensions();
    const least = Math.max(fl, t.baseSize * 0.8);
    const tooBig = () => t._textLines.length > t.baseLines || (t.dynamicMinWidth || 0) > t.width + 0.1;   // more lines, or a word wider than the box
    while (tooBig() && t.fontSize - 0.25 >= least) { t.set("fontSize", +(t.fontSize - 0.25).toFixed(2)); t.initDimensions(); }
    const grow = t.height * (t.scaleY || 1) - t.baseH;
    if (grow <= 0.5) continue;
    // only what would now COLLIDE moves, and only as far as it must: each piece keeps its own gap to the piece above
    // (at most GAPMAX), so a footer anchored at the bottom stays where it is unless the text truly reaches it
    const GAPMAX = S.F.unit === "mm" ? 1.5 * MM2PT : 12;
    const l = t.left, r = t.left + t.width * (t.scaleX || 1), below = t.homeTop + t.baseH - 0.5;
    const col = objs.filter(x => { if (x === t || x.homeTop < below || isBackdrop(x)) return false;
      const xb = x.getBoundingRect(true, true); return !(xb.left >= r || xb.left + xb.width <= l); }).sort((a, b) => a.homeTop - b.homeTop);
    let prevHomeB = t.homeTop + t.baseH, prevB = t.top + t.height * (t.scaleY || 1);
    for (const x of col) {
      const h = x.getBoundingRect(true, true).height;
      const need = prevB + Math.max(0, Math.min(x.homeTop - prevHomeB, GAPMAX));
      if (x.top < need) x.top = need;
      prevHomeB = Math.max(prevHomeB, x.homeTop + h); prevB = Math.max(prevB, x.top + h);
    }
  }
  objs.forEach(o => { o.setCoords(); o._fitTop = o.top; if (o.kind === "text") { o._fitSize = o.fontSize; o._fitW = o.width; o._fitSY = o.scaleY || 1; } });
}

let liveT = null;
function liveFields() {
  clearTimeout(liveT); liveT = setTimeout(() => {
    const d = dataResolved();
    S.pages.forEach(c => { c.getObjects().forEach(o => {
      if (o.kind === "text" && o.field) {
        const v = fieldValue(o, d);
        if (v == null) return;
        if (o.text !== v) o.set("text", v);
      }
      if (o.kind === "qr") { const w = o.getScaledWidth(); o.setElement(qrCanvas(o.variant === "dark", o.qrMode)); o.scaleToWidth(w); }
    }); reflow(c); c.requestRenderAll(); });
    $("#tpls").dataset.stale = "1"; score(); autosave();
  }, 120);
}

// ---------------------------------------------------------------- elements panel
function renderElements() {
  const sec = (title, items) => `<h4>${title}</h4><div class="grid">${items}</div>`;
  const lock = Object.keys(ASSETS.lockup).map(k => `<button class="el" data-add="logo" data-k="${k}" title="${k}"><img src="data:image/png;base64,${ASSETS.lockup[k]}" style="${/white|dark/.test(k) ? "background:#14532D" : ""}"></button>`).join("");
  const sym = Object.keys(ASSETS.symbol).map(k => `<button class="el" data-add="symbol" data-k="${k}" title="${k}"><img src="${svgURL(svgSized(ASSETS.symbol[k], 80))}" style="${/white|dark/.test(k) ? "background:#14532D" : ""}"></button>`).join("");
  const ic = Object.keys(ASSETS.icons).map(k => `<button class="el" data-add="icon" data-k="${k}" title="${k}"><img src="${svgURL(svgSized(ASSETS.icons[k], 40))}"></button>`).join("");
  const pt = Object.keys(ASSETS.patterns).map(k => `<button class="el wide" data-add="pattern" data-k="${k}" title="${k}"><span style="background-image:url('${svgURL(svgSized(ASSETS.patterns[k], 60))}')"></span><em>${k.replace(/-/g, " ")}</em></button>`).join("");
  const mo = Object.keys(ASSETS.motifs || {}).map(k => `<button class="el" data-add="motif" data-k="${k}" title="${k}"><img src="${svgURL(svgSized(ASSETS.motifs[k], 80))}"></button>`).join("");
  const shapes = [["rule", "Hairline rule"], ["vrule", "Vertical rule"], ["frame", "Frame"], ["dframe", "Double frame"], ["panel", "Panel"], ["dot", "Dot"], ["circle", "Ring"], ["band", "Colour band"], ["photo", "Photo frame"]]
    .map(([k, l]) => `<button class="el wide" data-add="shape" data-k="${k}"><em>${l}</em></button>`).join("");
  const txt = Object.entries(KIT.styles).map(([k, s]) => `<button class="el wide txt" data-add="text" data-k="${k}"><em style="font-family:'${s.font}';font-weight:${s.weight};font-style:${s.italic ? "italic" : "normal"};${s.upper ? "text-transform:uppercase;letter-spacing:.15em;font-size:11px" : ""}">${s.label}</em></button>`).join("");
  $("#elements").innerHTML = sec("Text styles", txt) + sec("Logo lockups", lock) + sec("The symbol", sym) + sec("Icons", ic) + sec("Patterns & borders", pt)
    + (mo ? sec("Motifs", mo) : "") + sec("Shapes & rules", shapes)
    + `<h4>Your photo</h4><label class="upload">Add a photo…<input type="file" id="upl" accept="image/png,image/jpeg"></label><p class="hint">Stays on this computer.</p>`
    + `<h4>QR code</h4><div class="grid"><button class="el wide" data-add="qr"><em>QR (from your details)</em></button></div>`;
  $$("#elements [data-add]").forEach(b => b.onclick = () => addElement(b.dataset.add, b.dataset.k));
  $("#upl").onchange = e => { const f = e.target.files[0]; if (!f) return; const rd = new FileReader();
    rd.onload = () => fabric.Image.fromURL(rd.result, im => { const t = trimU(); im.scaleToWidth(t.w * 0.4); im.set({ left: t.x + t.w * 0.3, top: t.y + t.h * 0.3 }); im.kind = "upload"; place(im); }); rd.readAsDataURL(f); };
}
function place(o) { const c = cv(); c.add(o); c.setActiveObject(o); c.requestRenderAll(); pushHist(); score(); }
function addElement(kind, k) {
  const t = trimU(), s = safeU(), u = U(), mid = (w, h) => ({ x: t.x + (t.w - w) / 2, y: t.y + (t.h - h) / 2 });
  let o = null;
  if (kind === "text") { const w = s.w * 0.8, p = mid(w, 0); o = makeText(KIT.styles[k].label === "Name" ? fieldText("name") : "Your text", k, { x: p.x, y: p.y, w, align: "center", size: KIT.styles[k].size * (S.F.family === "display" ? Math.min(S.F.W, S.F.H) / 105 : 1) }); o.field = KIT.styles[k].label === "Name" ? "name" : null; }
  if (kind === "logo") { const w = Math.min(t.w * 0.5, 40 * u); const p = mid(w, w * 0.2); o = makeImage("lockup:" + k, "logo", p.x, p.y, w, { variant: k.replace("peanuts-horizontal-", ""), asset: k }); }
  if (kind === "symbol") { const w = Math.min(t.w * 0.2, 14 * u); const p = mid(w, w); o = makeImage("symbol:" + k, "symbol", p.x, p.y, w, { variant: k.replace("symbol-", ""), asset: k }); }
  if (kind === "icon") { const w = Math.min(t.w * 0.08, 5 * u); const p = mid(w, w); o = makeImage(`icon:${k}:#14532D`, "icon", p.x, p.y, w, { asset: k, colour: "#14532D" }); }
  if (kind === "motif") { const w = Math.min(t.w * 0.3, 30 * u); const p = mid(w, w); o = makeImage(`motif:${k}:#14532D`, "motif", p.x, p.y, w, { asset: k, colour: "#14532D" }); }
  if (kind === "pattern") { const strip = /border/.test(k); const b = bleedMM() * u; o = strip ? makePattern(k, "#14532D", 0, t.y + t.h * 0.05, t.w + 2 * b, 9 * u * Math.max(1, S.F.W / 105), 0.36 * Math.max(1, S.F.W / 105), 0.9)
      : makePattern(k, "#14532D", 0, 0, t.w + 2 * b, t.h + 2 * b, Math.max(0.5, S.F.W / 105), 0.08); }
  if (kind === "qr") { const w = Math.min(t.w * 0.3, 16 * u); const p = mid(w, w); o = makeQR(p.x, p.y, w, false); }
  if (kind === "shape") {
    const sw = 0.2 * u;
    if (k === "rule") { o = new fabric.Line([s.x, t.y + t.h / 2, s.x + s.w, t.y + t.h / 2], { stroke: COL.hair, strokeWidth: sw }); o.kind = "line"; }
    if (k === "vrule") { o = new fabric.Line([s.x, s.y, s.x, s.y + s.h], { stroke: COL.green, strokeWidth: 0.35 * u }); o.kind = "line"; }
    if (k === "frame" || k === "dframe") { o = new fabric.Rect({ left: s.x - 0.5 * u, top: s.y - 0.5 * u, width: s.w + u, height: s.h + u, fill: "transparent", stroke: COL.green, strokeWidth: sw * 1.2, strokeUniform: true }); o.kind = "shape";
      if (k === "dframe") { const o2 = new fabric.Rect({ left: s.x + 1.2 * u, top: s.y + 1.2 * u, width: s.w - 2.4 * u, height: s.h - 2.4 * u, fill: "transparent", stroke: COL.green, strokeWidth: sw * 0.7, strokeUniform: true }); o2.kind = "shape"; cv().add(o2); } }
    if (k === "panel") { o = new fabric.Rect({ left: s.x + s.w * 0.1, top: s.y + s.h * 0.3, width: s.w * 0.8, height: s.h * 0.4, fill: COL.paper, stroke: COL.hair, strokeWidth: sw, strokeUniform: true }); o.kind = "shape"; }
    if (k === "band") { const b = bleedMM() * u; o = new fabric.Rect({ left: 0, top: t.y + t.h * 0.8, width: t.w + 2 * b, height: t.h * 0.2 + b, fill: COL.green, strokeWidth: 0 }); o.kind = "shape"; }
    if (k === "dot") { o = new fabric.Circle({ left: t.x + t.w / 2 - u, top: t.y + t.h / 2 - u, radius: u, fill: COL.amber, strokeWidth: 0 }); o.kind = "shape"; }
    if (k === "circle") { o = new fabric.Circle({ left: t.x + t.w / 2 - 8 * u, top: t.y + t.h / 2 - 8 * u, radius: 8 * u, fill: "transparent", stroke: COL.green, strokeWidth: sw, strokeUniform: true }); o.kind = "shape"; }
    if (k === "photo") { const w = Math.min(26 * u, s.w * 0.5); o = new fabric.Rect({ left: t.x + (t.w - w) / 2, top: s.y, width: w, height: w * 1.15, fill: COL.ivory, stroke: COL.hair, strokeWidth: sw, strokeUniform: true }); o.kind = "photo"; }
  }
  if (o) place(o);
}

// ---------------------------------------------------------------- properties of the selection
function refreshProps() {
  const o = cv() && cv().getActiveObject(), P = $("#props");
  if (!o) { P.innerHTML = `<p class="hint">Click anything on the page to change it. Drag to move — it snaps to the centre, the safe line and other pieces. <b>Delete</b> removes, <b>Ctrl+Z</b> undoes.</p>
      <h4>Page colour</h4><div class="sw">${swatches(cv() ? cv().backgroundColor : "", "bg")}</div>`; bindSw(); return; }
  const k = o.kind || o.type;
  let h = `<div class="kind">${({ text: "Text", logo: "Logo — keeps its shape and colours", symbol: "Symbol — keeps its shape", icon: "Icon", pattern: "Pattern", qr: "QR code", line: "Rule", shape: "Shape", photo: "Photo frame", upload: "Your photo", motif: "Motif" })[k] || k}</div>`;
  if (k === "text") {
    h += `<h4>Style</h4><div class="chips">${Object.entries(KIT.styles).map(([id, s]) => `<button data-style="${id}" class="${o.styleId === id ? "on" : ""}">${s.label}</button>`).join("")}</div>`;
    h += `<h4>Size</h4><div class="row"><button data-sz="-1">A−</button><span>${(o.fontSize / TYPE()).toFixed(1)} pt</span><button data-sz="1">A+</button>
          <span class="sp"></span><button data-al="left" class="${o.textAlign === "left" ? "on" : ""}">⟸</button><button data-al="center" class="${o.textAlign === "center" ? "on" : ""}">≡</button><button data-al="right" class="${o.textAlign === "right" ? "on" : ""}">⟹</button></div>`;
    h += `<h4>Colour</h4><div class="sw">${swatches(o.fill, "fill")}</div>`;
    if (o.field) h += `<p class="hint">Filled from <b>${o.field}</b> in Your details.</p>`;
  }
  if (k === "line" || k === "shape" || k === "photo") {
    if (k !== "line") h += `<h4>Fill</h4><div class="sw">${swatches(o.fill, "fill", true)}</div>`;
    h += `<h4>${k === "line" ? "Colour" : "Outline"}</h4><div class="sw">${swatches(o.stroke, "stroke", k !== "line")}</div>`;
  }
  if (k === "icon") h += `<h4>Colour</h4><div class="sw">${swatches(o.colour, "icon")}</div>`;
  if (k === "motif") h += `<h4>Colour</h4><div class="sw">${swatches(o.colour, "motif")}</div><p class="hint">Motifs are for stationery and cards — not for social posts.</p>`;
  if (k === "symbol") h += `<h4>Version</h4><div class="chips">${Object.keys(ASSETS.symbol).map(s => `<button data-sym="${s}" class="${o.asset === s ? "on" : ""}">${s.replace("symbol-", "")}</button>`).join("")}</div>`;
  if (k === "logo") h += `<h4>Version</h4><div class="chips">${Object.keys(ASSETS.lockup).map(s => `<button data-lk="${s}" class="${o.asset === s ? "on" : ""}">${s.replace("peanuts-horizontal-", "")}</button>`).join("")}</div>`;
  if (k === "pattern") h += `<h4>Colour</h4><div class="sw">${["#14532D", "#7FC796", "#B3261E", "#E8A33D", "#16130E", "#F6F1E7"].map(x => `<button class="s ${hexU(o.pat.colour) === x ? "on" : ""}" data-pc="${x}" style="background:${x}" title="${x}"></button>`).join("")}</div>`;
  if (k === "qr") h += `<p class="hint">Holds ${S.qrMode === "url" ? "the website" : "your contact card"} — change it in Your details. Test it with a phone before printing.</p>`;
  h += `<h4>Opacity</h4><input type="range" min="5" max="100" value="${Math.round((o.opacity ?? 1) * 100)}" id="op">`;
  h += `<h4>Arrange</h4><div class="row"><button data-z="up">Forward</button><button data-z="down">Back</button><button data-z="dup">Duplicate</button><button data-z="centre">Centre</button><button data-z="lock">${o.locked2 ? "Unlock" : "Lock"}</button><button data-z="del" class="warn">Delete</button></div>`;
  P.innerHTML = h; bindSw();
  $$("#props [data-style]").forEach(b => b.onclick = () => { const st = KIT.styles[b.dataset.style]; const ratio = o.fontSize / ((KIT.styles[o.styleId] || st).size * TYPE());
    o.set({ styleId: b.dataset.style, fontFamily: st.font, fontWeight: st.weight, fontStyle: st.italic ? "italic" : "normal", charSpacing: st.track, lineHeight: st.lh, fill: st.colour, fontSize: st.size * TYPE() * ratio, text: st.upper ? o.text.toUpperCase() : o.text }); commit(); });
  $$("#props [data-sz]").forEach(b => b.onclick = () => { const pt = o.fontSize / TYPE(), step = pt < 10 ? 0.5 : pt < 24 ? 1 : 2; o.set("fontSize", Math.max(4, pt + step * +b.dataset.sz) * TYPE()); commit(); });
  $$("#props [data-al]").forEach(b => b.onclick = () => { o.set("textAlign", b.dataset.al); commit(); });
  $$("#props [data-sym]").forEach(b => b.onclick = () => { o.setElement(IMG["symbol:" + b.dataset.sym]); o.asset = b.dataset.sym; o.variant = b.dataset.sym.replace("symbol-", ""); commit(); });
  $$("#props [data-lk]").forEach(b => b.onclick = () => { const w = o.getScaledWidth(); o.setElement(IMG["lockup:" + b.dataset.lk]); o.scaleToWidth(w); o.asset = b.dataset.lk; o.variant = b.dataset.lk.replace("peanuts-horizontal-", ""); commit(); });
  $$("#props [data-pc]").forEach(b => b.onclick = () => { const n = makePattern(o.pat.name, b.dataset.pc, o.left, o.top, o.width, o.height, o.pat.scale, o.opacity); n.set({ scaleX: o.scaleX, scaleY: o.scaleY, angle: o.angle }); const c = cv(), i = c.getObjects().indexOf(o); c.remove(o); c.insertAt(n, i); c.setActiveObject(n); commit(); });
  const op = $("#op"); if (op) op.oninput = () => { o.set("opacity", op.value / 100); cv().requestRenderAll(); }, op && (op.onchange = commit);
  $$("#props [data-z]").forEach(b => b.onclick = () => {
    const c = cv(), z = b.dataset.z;
    if (z === "lock") { lockObj(o, !o.locked2); }
    if (z === "up") c.bringForward(o); if (z === "down") c.sendBackwards(o);
    if (z === "del") { c.remove(o); c.discardActiveObject(); }
    if (z === "centre") { const t = trimU(); const e = edges(o); o.left += t.x + t.w / 2 - e.c; o.setCoords(); }
    if (z === "dup") { objOf(specOf(o)).then(n => { n.left += 3 * U(); n.top += 3 * U(); if (o.field) n.field = o.field; place(n); }); return; }
    commit();
  });
}
function lockObj(o, on) { o.locked2 = on; o.set({ lockMovementX: on, lockMovementY: on, lockScalingX: on, lockScalingY: on, lockRotation: on, hasControls: !on, borderDashArray: on ? [4, 3] : null }); }
function swatches(cur, target, allowNone) {
  return (allowNone ? `<button class="s none ${!cur || cur === "transparent" ? "on" : ""}" data-sw="transparent" data-t="${target}" title="None">⌀</button>` : "")
    + KIT.colours.map(c => `<button class="s ${hexU(cur) === c.hex ? "on" : ""}" data-sw="${c.hex}" data-t="${target}" style="background:${c.hex}" title="${c.name}"></button>`).join("");
}
function bindSw() {
  $$("#props [data-sw]").forEach(b => b.onclick = () => {
    const c = cv(), o = c.getActiveObject(), v = b.dataset.sw, t = b.dataset.t;
    if (t === "bg") c.backgroundColor = v;
    else if (t === "icon") { o.setElement(IMG[`icon:${o.asset}:${v}`]); o.colour = v; }
    else if (t === "motif") { const w = o.getScaledWidth(); o.setElement(IMG[`motif:${o.asset}:${v}`]); o.scaleToWidth(w); o.colour = v; }
    else o.set(t, v);
    commit();
  });
}
function commit() { S.touched = true; cv().requestRenderAll(); pushHist(); refreshProps(); score(); }

// ---------------------------------------------------------------- the game: Brand score
function luminance(hex) { const c = hex.replace("#", "").match(/../g).map(x => parseInt(x, 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; }
function contrast(a, b) { const x = luminance(a), y = luminance(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
function bgUnder(c, o) {
  const e = edges(o), objs = c.getObjects(), i = objs.indexOf(o);
  for (let j = i - 1; j >= 0; j--) { const r = objs[j]; if ((r.type === "rect" || r.type === "circle") && r.fill && typeof r.fill === "string" && r.fill !== "transparent") {
    const b = edges(r); if (e.c >= b.l && e.c <= b.r && e.m >= b.t && e.m <= b.b) return r.fill; } }
  return c.backgroundColor || "#FFFFFF";
}
function edgeBand(o, t, e) { // a rule/band printed off the edge: runs the full side AND reaches out to the bleed edge
  if (o.type !== "rect" || !(bleedMM() > 0)) return false; const sl = 0.3 * U(), W = t.w + 2 * t.x, H = t.h + 2 * t.y;
  return (e.w >= t.w * 0.95 && (e.t <= sl || e.b >= H - sl)) || (e.h >= t.h * 0.95 && (e.l <= sl || e.r >= W - sl)); }
function isBackdrop(o) { const t = trimU(); const e = edges(o); return o.kind === "pattern" || edgeBand(o, t, e) || ((o.type === "rect") && e.w >= t.w * 0.95 && e.h >= t.h * 0.95) || (o.kind === "shape" && o.type === "rect" && (!o.fill || o.fill === "transparent") && e.w > t.w * 0.8); }
function score() {
  clearTimeout(score.t); score.t = setTimeout(score.now, 60);
}
score.now = function () { // Brand's table (SPEC.md): safe 20 · logo 20 · contrast 15 · fonts+colours 15 · text floor 10 · alignment 10 · breathing room 10
  if (!S.pages.length) return;
  const s = safeU(), t = trimU(), u = U(), digital = S.F.unit === "px";
  const floor = digital ? (S.F.id === "signature" ? 11 : 28) : 6; // px on screens, pt on paper (Brand 19 Dec: 6 pt everywhere, cards too)
  const logoMin = digital ? 40 : 4 * MM2PT;                                                      // logo / symbol height
  let n = 0, inSafe = 0, small = 0, lowC = 0, textN = 0, fonts = new Set(), colours = new Set(), logoN = 0, logoMinOK = 0, clearOK = true,
      aligned = 0, alignN = 0, maxEls = 0, festive = !!S.festive, coverage = 0, used = new Set(), websiteBeside = false;
  const warns = [];
  const website = (fieldText("website") || "").toLowerCase();
  const perSide = [], overlaps = []; let printBreak = 0;
  S.pages.forEach((c, pi) => {
    const colours = new Set(); perSide.push(colours);   // colours count per side (Brand 19 Dec: "each side has 2 colours")
    const objs = c.getObjects(); const ed = objs.map(edges); let els = 0, area = 0;
    // ★ 19 Dec 2026 (Chief's test): two pieces of text that touch can never score as print-ready
    const tx = objs.map((o, i) => [o, ed[i]]).filter(([o]) => o.kind === "text" && (o.text || "").trim());
    for (let a = 0; a < tx.length; a++) for (let b = a + 1; b < tx.length; b++) {
      const [oa, A] = tx[a], [ob, B] = tx[b], tol = S.F.unit === "mm" ? 0.3 * MM2PT : 3;
      if (A.l < B.r - tol && B.l < A.r - tol && A.t < B.b - tol && B.t < A.b - tol)
        overlaps.push(`${S.F.pages[pi]}: ${textName(oa)} runs into ${textName(ob)} — move one or shorten it`);
    }
    if (/#B3261E/i.test(c.backgroundColor || "")) festive = true;
    const bgHex = hexU(c.backgroundColor || "#FFFFFF"); if (!FREE.has(bgHex)) colours.add(bgHex);
    objs.forEach((o, i) => {
      used.add(o.kind === "logo" ? "lockup" : o.kind);
      if (o.kind === "pattern" && FESTIVE_PATTERNS.has(o.pat.name)) festive = true;
      if (o.kind === "motif") festive = true;
      if (o.kind !== "logo" && o.kind !== "symbol" && o.kind !== "upload") [o.fill, o.stroke, o.colour].filter(x => typeof x === "string" && x.startsWith("#")).map(hexU).forEach(x => { if (!FREE.has(x)) colours.add(x); });
      if (o.kind === "pattern" && o.pat) colours.add(hexU(o.pat.colour));
      if (isBackdrop(o)) return;
      const e = ed[i]; n++; els++; area += e.w * e.h;
      const inside = e.l >= s.x - 0.3 * u && e.r <= s.x + s.w + 0.3 * u && e.t >= s.y - 0.3 * u && e.b <= s.y + s.h + 0.3 * u;
      if (inside) inSafe++; else if (o.kind === "text" || o.kind === "logo" || o.kind === "symbol" || o.kind === "qr") printBreak++;
      if (!inside) warns.push(`${S.F.pages[pi]}: ${o.kind === "text" ? textName(o) : (o.kind === "logo" ? "the logo" : o.kind === "symbol" ? "the symbol" : "a " + o.kind)} sits outside the safe line — the printer may trim it`);
      if (o.kind === "text") {
        textN++; const sz = o.fontSize * (o.scaleY || 1);
        fonts.add(o.fontFamily);
        if (sz < floor - 0.01) small++;
        const big = digital ? sz >= 24 * (S.F.id === "signature" ? 0.5 : 1) : sz >= 18;
        const cr = contrast(hexU(o.fill), hexU(bgUnder(c, o)));
        if (cr < (big ? 3 : 4.5)) lowC++;
        if (website && o.text && o.text.toLowerCase().includes(website)) objs.forEach((x, j) => { if (x.kind !== "logo") return; const f = ed[j];
          const vOver = e.t < f.b && e.b > f.t, gap = Math.min(Math.abs(e.l - f.r), Math.abs(f.l - e.r)); if (vOver && gap < f.h * 2) websiteBeside = true; });
      }
      if (o.kind === "logo" || o.kind === "symbol") {
        logoN++;
        if (e.h >= logoMin - (digital ? 0.5 : 0.05)) logoMinOK++; else warns.push(`${S.F.pages[pi]}: the ${o.kind === "logo" ? "logo" : "symbol"} is too small (keep it ${digital ? "40 px" : "4 mm"} tall or more)`);
        const pad = o.kind === "logo" ? e.h : e.h * 0.25;   // lockup: clear space = the symbol's height
        objs.forEach((x, j) => { if (j === i || isBackdrop(x)) return; const f = ed[j];
          if (f.l <= e.l && f.r >= e.r && f.t <= e.t && f.b >= e.b) return;            // a panel it sits on
          if (f.l < e.r + pad && f.r > e.l - pad && f.t < e.b + pad && f.b > e.t - pad) clearOK = false; });
      }
      alignN++;
      const lines = [t.x + t.w / 2, s.x, s.x + s.w];
      const ok = [e.l, e.c, e.r].some(v => lines.some(L => Math.abs(L - v) < 0.6 * u)) || ed.some((f, j) => j !== i && !isBackdrop(objs[j]) && [["l", "l"], ["c", "c"], ["r", "r"]].some(([a, b]) => Math.abs(e[a] - f[b]) < 0.6 * u));
      if (ok) aligned++;
    });
    maxEls = Math.max(maxEls, els); coverage = Math.max(coverage, area / (t.w * t.h));
  });
  // ★ 20 Dec 2026 (Chief): an empty page scored 100 and "Print-ready" — the first thing a director saw. No score
  // until something is on the page; every badge but the gallery one stays off.
  if (!n) {
    const cards = gallery().filter(g => g.snap && g.snap.format === "card").length;
    $("#scoreNum").textContent = "–"; $("#ring").style.setProperty("--p", 0); $("#ring").classList.remove("ready");
    $("#stars").innerHTML = [1, 2, 3, 4, 5].map(() => `<i>★</i>`).join("");
    $("#parts").innerHTML = "";
    $("#warns").innerHTML = `<li class="empty">Nothing on the page yet — pick a template or add a piece to get a score.</li>`;
    const B = [["Print-ready!", "90+, bleed filled, nothing to fix"], ["Minimalist", "five pieces or fewer"], ["Festive", "a festive template, border or motif"],
      ["Clean lines", "every piece lined up, nothing overlapping"], ["Card shark", "five visiting cards saved"], ["Full kit", "used the lockup, symbol, a pattern and an icon"]];
    S.badgesOn = {};
    $("#badges").innerHTML = B.map(([l, why]) => { const on = l === "Card shark" && cards >= 5; S.badgesOn[l] = on; return `<span class="badge ${on ? "on" : ""}" title="${why}">${on ? "✓ " : ""}${l}</span>`; }).join("");
    S.lastPrintReady = false; S.lastScore = 0; S.lastReady = false; S.lastWarns = ["Nothing on the page yet"];
    return;
  }
  const stationery = S.F.family !== "display";
  if (!clearOK) warns.push("Give the logo room — keep a symbol's height clear all round it");
  if (websiteBeside) warns.push("Move the website away from the logo — they never sit side by side");
  if (small) warns.push(`${small} text${small > 1 ? "s are" : " is"} under ${floor} ${digital ? "px" : "pt"} — too small to read`);
  if (lowC) warns.push(`${lowC} text${lowC > 1 ? "s are" : " is"} hard to read on ${lowC > 1 ? "their" : "its"} background`);
  if (fonts.size > 2) warns.push("More than two fonts");
  const nCol = Math.max(0, ...perSide.map(x => x.size));
  if (nCol > 3) warns.push(`${nCol} colours in use — keep it to three (paper is free)`);
  if (stationery && coverage > 0.45) warns.push("It's getting busy — stationery breathes best with half the face empty");
  const fr = (a, b) => b ? a / b : 1;
  const alignFrac = fr(aligned, alignN);
  const parts = [
    ["Inside the safe line", 20, fr(inSafe, n)],
    ["Logo there, big enough, with room", 20, logoN ? 0.4 + 0.3 * fr(logoMinOK, logoN) + 0.3 * (clearOK ? 1 : 0) : 0],
    ["Easy to read (contrast)", 15, textN ? 1 - Math.min(1, lowC / textN * 2) : 1],
    ["Two fonts, three colours", 15, (fonts.size <= 2 ? 0.5 : 0) + (nCol <= 3 ? 0.5 : nCol === 4 ? 0.2 : 0)],
    ["Every word big enough", 10, textN ? 1 - Math.min(1, small / textN * 2) : 1],
    ["Lined up, nothing overlapping", 10, overlaps.length ? 0 : alignFrac >= 0.8 ? 1 : alignFrac / 0.8],
    ["Room to breathe", 10, stationery ? (coverage <= 0.45 ? 1 : Math.max(0, 1 - (coverage - 0.45) * 3)) : 1],
  ];
  warns.unshift(...overlaps);
  let total = Math.round(parts.reduce((a, [, w, v]) => a + w * Math.max(0, Math.min(1, v)), 0));
  if (overlaps.length) total = Math.min(total, 79);   // overlapping words are never print-ready
  // ★ 19 Dec 2026 (Chief): words, logo or QR past the safe line, or text under the floor, spoil a print job — never 90+
  if (printBreak || small) total = Math.min(total, 84);
  const uniq = [...new Set(warns)];
  const ready = total >= 90 && !uniq.length;
  const cards = gallery().filter(g => g.snap && g.snap.format === "card").length;
  const badges = [
    ["Print-ready!", ready, "90+, bleed filled, nothing to fix"],
    ["Minimalist", maxEls <= 5, "five pieces or fewer"],
    ["Festive", festive, "a festive template, border or motif"],
    ["Clean lines", alignN > 0 && aligned === alignN && !overlaps.length, "every piece lined up, nothing overlapping"],
    ["Card shark", cards >= 5, "five visiting cards saved"],
    ["Full kit", ["lockup", "symbol", "pattern", "icon"].every(k => used.has(k)), "used the lockup, symbol, a pattern and an icon"],
  ];
  const stars = total >= 90 ? 5 : total >= 75 ? 4 : total >= 60 ? 3 : total >= 40 ? 2 : 1;
  $("#scoreNum").textContent = total;
  $("#ring").style.setProperty("--p", total);
  $("#ring").classList.toggle("ready", ready);
  $("#stars").innerHTML = [1, 2, 3, 4, 5].map(i => `<i class="${stars >= i ? "f" : ""}">★</i>`).join("");
  $("#parts").innerHTML = parts.map(([l, w, v]) => `<li class="${v >= 0.999 ? "ok" : v > 0.5 ? "mid" : "no"}"><span>${l}</span><b>${Math.round(w * Math.max(0, Math.min(1, v)))}/${w}</b></li>`).join("");
  $("#warns").innerHTML = uniq.slice(0, 5).map(w => `<li>${w}</li>`).join("") || `<li class="good">Nothing to fix.</li>`;
  const prev = S.badgesOn || {}; S.badgesOn = {};
  $("#badges").innerHTML = badges.map(([l, on, why]) => { S.badgesOn[l] = on; return `<span class="badge ${on ? "on" : ""}" title="${why}">${on ? "✓ " : ""}${l}</span>`; }).join("");
  if (S.touched) badges.forEach(([l, on]) => { if (on && !prev[l] && l !== "Print-ready!") toast(`Badge: ${l}!`); });
  if (ready && !S.lastPrintReady && S.touched) confetti();
  S.lastPrintReady = ready; S.lastScore = total; S.lastReady = ready; S.lastWarns = uniq;
};

// confetti in the kit's colours (no library)
function confetti() {
  const cvs = $("#confetti"), g = cvs.getContext("2d"); cvs.width = innerWidth; cvs.height = innerHeight; cvs.style.display = "block";
  const cols = ["#14532D", "#E8A33D", "#14532D", "#E8A33D", "#7FC796"], P = []; // Brand: green + amber
  const ox = innerWidth - 160, oy = 140;
  for (let i = 0; i < 160; i++) P.push({ x: ox, y: oy, vx: (Math.random() - 0.5) * 14, vy: -Math.random() * 12 - 2, r: Math.random() * 6 + 3, c: cols[i % cols.length], a: Math.random() * 6, s: Math.random() < 0.5 });
  let f = 0; (function step() { g.clearRect(0, 0, cvs.width, cvs.height);
    P.forEach(p => { p.vy += 0.35; p.x += p.vx; p.y += p.vy; p.a += 0.2; g.save(); g.translate(p.x, p.y); g.rotate(p.a); g.fillStyle = p.c;
      if (p.s) g.fillRect(-p.r / 2, -p.r / 4, p.r, p.r / 2); else { g.beginPath(); g.arc(0, 0, p.r / 2.4, 0, 7); g.fill(); } g.restore(); });
    if (++f < 110) requestAnimationFrame(step); else { cvs.style.display = "none"; } })();
  toast("Print-ready! ★ Your design meets every brand rule.");
}
function toast(m) { const t = $("#toast"); t.textContent = m; t.classList.add("on"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("on"), 3200); }

// ---------------------------------------------------------------- surprise me
function surprise() { // Brand's rule: random template, random allowed ground, pattern on/off — re-roll below 75
  const list = templatesFor(S.F);
  for (let tries = 0; tries < 12; tries++) {
    const i = Math.floor(Math.random() * list.length); if (list.length > 1 && list[i].label === S.recipe) continue;
    applyRecipe(i);
    const grounds = ["paper", "ivory", "green", "deep", ...(list[i].festive ? ["sindoor"] : [])].map(COLHEX);
    if (Math.random() < 0.5) { const g = grounds[Math.floor(Math.random() * grounds.length)]; S.pages.forEach(c => { if (!/#14532D|#0D2419|#B3261E/i.test(c.backgroundColor)) c.backgroundColor = g; }); }
    if (Math.random() < 0.3 && S.F.unit === "mm") { const c = S.pages[0], t = trimU(), b = bleedMM() * U();
      const pat = makePattern(["jaali", "dots", "weave"][Math.floor(Math.random() * 3)], /#14532D|#0D2419|#B3261E/i.test(c.backgroundColor) ? "#F6F1E7" : "#14532D", 0, 0, t.w + 2 * b, t.h + 2 * b, Math.max(0.5, S.F.W / 105), 0.07);
      if (pat) c.insertAt(pat, 0); }
    S.pages.forEach(c => c.requestRenderAll());
    score.now();
    if (S.lastScore >= 75) { pushHist(); toast(`Surprise: “${list[i].label}” · ${S.lastScore}/100`); return; }
  }
}

// ---------------------------------------------------------------- gallery (this browser only)
function gallery() { return store.get("gallery", []); }
function thumb() { const c = S.pages[0]; c._exporting = true; c.discardActiveObject(); c.renderAll(); const t = trimU();
  const z = c.getZoom(); const url = c.toDataURL({ format: "jpeg", quality: 0.7, multiplier: 160 / (t.w * z), left: t.x * z, top: t.y * z, width: t.w * z, height: t.h * z });
  c._exporting = false; c.renderAll(); return url; }
function saveDesign() {
  const g = gallery(), name = `${KIT.formats.find(f => f.id === S.F.id).name} · ${fieldText("name")} · ${new Date().toLocaleDateString("en-IN", { day: "numeric", month: "short" })}`;
  const item = { id: S.designId || ("d" + Date.now()), name, at: Date.now(), score: S.lastScore, thumb: thumb(), snap: snapshot() };
  const i = g.findIndex(x => x.id === item.id); if (i >= 0) g[i] = item; else g.unshift(item);
  if (store.set("gallery", g.slice(0, 40))) { S.designId = item.id; toast("Saved in My designs (this browser)."); renderGallery(); }
}
function renderGallery() {
  const g = gallery();
  $("#gallery").innerHTML = g.length ? g.map(x => `<div class="gi"><img src="${x.thumb}"><div><b>${x.name}</b><span>${x.score ?? "–"}/100</span></div><button data-open="${x.id}">Open</button><button data-delg="${x.id}" class="warn">×</button></div>`).join("")
    : `<p class="hint">Nothing saved yet. Press <b>Save</b> to keep a design here. Saved designs stay in this browser only.</p>`;
  $$("#gallery [data-open]").forEach(b => b.onclick = async () => { const x = gallery().find(y => y.id === b.dataset.open); S.designId = x.id; await restore(x.snap); renderTemplateList(); });
  $$("#gallery [data-delg]").forEach(b => b.onclick = () => { store.set("gallery", gallery().filter(y => y.id !== b.dataset.delg)); renderGallery(); });
}

// ---------------------------------------------------------------- export
const slug = s => (s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
function fileBase() { const d = new Date(); const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  return `${slug(S.F.id)}-${slug(fieldText("name")) || "design"}-${iso}`; }
function download(blob, name) {
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  window.__lastDownload = { name, size: blob.size, blob };
}
async function withUnitView(c, fn) { // temporarily render at zoom 1 with no guides / selection
  const z = c.getZoom(), w = c.getWidth(), h = c.getHeight(), act = c.getActiveObject();
  c.discardActiveObject(); c._exporting = true; const p = pageSizeU();
  c.setViewportTransform([1, 0, 0, 1, 0, 0]); c.setDimensions({ width: p.w, height: p.h }, { backstoreOnly: false });
  try { return await fn(); } finally { c.setDimensions({ width: w, height: h }); c.setZoom(z); c._exporting = false; if (act) c.setActiveObject(act); c.requestRenderAll(); }
}
async function pagePNG(c, withBleed, mulOverride) {
  const t = trimU(), p = pageSizeU(), mul = mulOverride || (S.F.unit === "mm" ? 300 / 72 : (S.F.id === "signature" ? 2 : 1));
  const r = withBleed ? { left: 0, top: 0, width: p.w, height: p.h } : { left: t.x, top: t.y, width: t.w, height: t.h };
  return withUnitView(c, async () => { c.renderAll(); return c.toDataURL({ format: "png", multiplier: mul, ...r, enableRetinaScaling: false }); });
}
async function exportPNG() {
  const base = fileBase(); const out = [];
  for (let i = 0; i < S.pages.length; i++) {
    const side = S.pages.length > 1 ? "-" + slug(S.F.pages[i]) : "";
    if (S.F.unit === "mm") { // Brand: a 300 dpi print PNG WITH bleed, plus a screen PNG without it (1600 px long side)
      const pr = await pagePNG(S.pages[i], bleedMM() > 0); out.push({ name: `${base}${side}-print-300dpi.png`, blob: await (await fetch(pr)).blob() });
      const t = trimU(), sc = 1600 / Math.max(t.w, t.h);
      const sr = await pagePNG(S.pages[i], false, sc); out.push({ name: `${base}${side}-screen.png`, blob: await (await fetch(sr)).blob() });
    } else { const url = await pagePNG(S.pages[i]); out.push({ name: base + side + ".png", blob: await (await fetch(url)).blob() }); }
  }
  for (const f of out) { download(f.blob, f.name); await new Promise(r => setTimeout(r, 450)); }
  window.__lastExport = out; toast(`Downloaded ${out.length} PNG${out.length > 1 ? "s" : ""} at ${S.F.unit === "mm" ? "300 dpi" : "full size"}.`);
  return out;
}
function rgb(hex) { const v = hex.replace("#", "").match(/../g).map(x => parseInt(x, 16) / 255); return PDFLib.rgb(v[0], v[1], v[2]); }
async function exportPDF() {
  if (S.F.unit !== "mm") { toast("Screen formats download as PNG."); return; }
  const { PDFDocument, pushGraphicsState, popGraphicsState, concatTransformationMatrix } = PDFLib;
  const doc = await PDFDocument.create(); doc.registerFontkit(fontkit);
  doc.setTitle(`Peanuts Retail — ${S.F.name}`); doc.setCreator("Peanuts Brand Studio"); doc.setProducer("Peanuts Brand Studio");
  const FK = { "Newsreader|400|normal": "news-400", "Newsreader|300|normal": "news-300", "Newsreader|300|italic": "news-300i", "Newsreader|400|italic": "news-400i",
    "Hanken Grotesk|400|normal": "hanken-400", "Hanken Grotesk|500|normal": "hanken-500", "Hanken Grotesk|600|normal": "hanken-600", "Hanken Grotesk|700|normal": "hanken-700" };
  const fontCache = {};
  const fontFor = async o => { const k = FK[`${o.fontFamily}|${o.fontWeight}|${o.fontStyle}`] || (o.fontFamily === "Newsreader" ? "news-400" : "hanken-400");
    if (!fontCache[k]) fontCache[k] = await doc.embedFont(b64bytes(FONTS_B64[k]), { subset: false }); return fontCache[k]; };
  const pngCache = {};
  const B = bleedMM() * MM2PT, SLUG = 9 * MM2PT, TW = S.F.W * MM2PT, TH = S.F.H * MM2PT;
  const PW = TW + 2 * (B + SLUG), PH = TH + 2 * (B + SLUG);
  for (let pi = 0; pi < S.pages.length; pi++) {
    const c = S.pages[pi], page = doc.addPage([PW, PH]);
    page.setBleedBox(SLUG, SLUG, TW + 2 * B, TH + 2 * B); page.setTrimBox(SLUG + B, SLUG + B, TW, TH);
    // page colour across the bleed
    page.drawRectangle({ x: SLUG, y: SLUG, width: TW + 2 * B, height: TH + 2 * B, color: rgb(c.backgroundColor || "#FFFFFF") });
    const base = [1, 0, 0, -1, SLUG, PH - SLUG]; // canvas units (pt, y down) -> PDF
    const mul = (a, b) => [a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3], a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5]];
    const inM = (m, fn) => { page.pushOperators(pushGraphicsState(), concatTransformationMatrix(...m)); fn(); page.pushOperators(popGraphicsState()); };
    for (const o of c.getObjects()) {
      if (o.visible === false) continue;
      const m = mul(base, o.calcTransformMatrix()), op = o.opacity ?? 1;
      if (o.kind === "text") {
        const font = await fontFor(o); o.initDimensions();
        const flip = mul(m, [1, 0, 0, -1, 0, 0]);
        inM(flip, () => {
          let lt = 0; const L = o._getLeftOffset(), top = o._getTopOffset();
          o._textLines.forEach((line, i) => {
            const hl = o.getHeightOfLine(i), base_ = top + lt + hl / o.lineHeight - hl * o._fontSizeFraction / o.lineHeight;
            const lo = o._getLineLeftOffset(i), cb = o.__charBounds[i];
            line.forEach((ch, j) => { if (ch === " " || ch === "\u00a0") return;
              const x = L + lo + cb[j].left; page.drawText(ch, { x, y: -base_, size: o.fontSize, font, color: rgb(hexU(o.fill)), opacity: op }); });
            lt += hl;
          });
        });
        continue;
      }
      if (o.type === "line") {
        const p = o.calcLinePoints();
        inM(m, () => page.drawLine({ start: { x: p.x1, y: p.y1 }, end: { x: p.x2, y: p.y2 }, thickness: o.strokeWidth, color: rgb(hexU(o.stroke)), opacity: op }));
        continue;
      }
      if ((o.type === "rect" || o.type === "circle") && o.kind !== "pattern") {
        const fill = typeof o.fill === "string" && o.fill !== "transparent" ? rgb(hexU(o.fill)) : undefined;
        const sc = o.strokeUniform ? 1 / Math.max(o.scaleX, o.scaleY) : 1;
        const stroke = o.stroke && o.strokeWidth ? rgb(hexU(o.stroke)) : undefined;
        inM(m, () => {
          if (o.type === "circle") page.drawEllipse({ x: 0, y: 0, xScale: o.radius, yScale: o.radius, color: fill, borderColor: stroke, borderWidth: stroke ? o.strokeWidth * sc : 0, opacity: op, borderOpacity: op });
          else page.drawRectangle({ x: -o.width / 2, y: -o.height / 2, width: o.width, height: o.height, color: fill, borderColor: stroke, borderWidth: stroke ? o.strokeWidth * sc : 0, opacity: op, borderOpacity: op });
        });
        continue;
      }
      if (o.kind === "qr") { // vector squares
        const mat = qrMatrix(o.qrMode), n = mat.length, s = o.width / n, dark = o.variant === "dark";
        const flip = mul(m, [1, 0, 0, -1, 0, 0]);
        inM(flip, () => {
          page.drawRectangle({ x: -o.width / 2, y: -o.height / 2, width: o.width, height: o.height, color: rgb(dark ? "#F6F1E7" : "#FFFFFF"), opacity: op });
          for (let r = 0; r < n; r++) for (let cc = 0; cc < n; cc++) if (mat[r][cc]) page.drawRectangle({ x: -o.width / 2 + cc * s, y: o.height / 2 - (r + 1) * s, width: s * 1.002, height: s * 1.002, color: rgb(dark ? "#0D2419" : "#16130E"), opacity: op });
        });
        continue;
      }
      if (o.kind === "logo") { // the original PNG — never redrawn
        const key = o.asset; if (!pngCache[key]) pngCache[key] = await doc.embedPng(b64bytes(ASSETS.lockup[key]));
        const flip = mul(m, [1, 0, 0, -1, 0, 0]);
        inM(flip, () => page.drawImage(pngCache[key], { x: -o.width / 2, y: -o.height / 2, width: o.width, height: o.height, opacity: op }));
        continue;
      }
      // everything else (symbol, icons, patterns, motifs, photos): drawn at 600 ppi as it appears
      const br = o.getBoundingRect(true, true), k = 600 / 72;
      const url = await withUnitView(c, async () => o.toDataURL({ format: "png", multiplier: k, enableRetinaScaling: false }));
      const img = await doc.embedPng(await (await fetch(url)).arrayBuffer());
      page.drawImage(img, { x: SLUG + br.left, y: PH - SLUG - br.top - br.height, width: br.width, height: br.height });
    }
    // crop marks + a note for the printer, in the slug
    const mk = (x1, y1, x2, y2) => page.drawLine({ start: { x: x1, y: y1 }, end: { x: x2, y: y2 }, thickness: 0.25, color: PDFLib.rgb(0, 0, 0) });
    const x0 = SLUG + B, y0 = SLUG + B, x1 = x0 + TW, y1 = y0 + TH, g = B + 1, len = 5 * MM2PT;
    for (const [x, sx] of [[x0, -1], [x1, 1]]) for (const [y, sy] of [[y0, -1], [y1, 1]]) { mk(x + sx * g, y, x + sx * (g + len), y); mk(x, y + sy * g, x, y + sy * (g + len)); }
    const f = await fontFor({ fontFamily: "Hanken Grotesk", fontWeight: 400, fontStyle: "normal" });
    const note = `Peanuts Retail · ${S.F.label} · ${S.F.pages[pi]} · trim ${S.F.W} × ${S.F.H} mm · ${S.F.bleed} mm bleed · fonts embedded · RGB file · ask the printer to convert to CMYK; green = #14532D`;
    let sz = 5; while (f.widthOfTextAtSize(note, sz) > PW - 4 && sz > 3) sz -= 0.25;
    page.drawText(note, { x: 2, y: 2.5, size: sz, font: f, color: PDFLib.rgb(0.35, 0.35, 0.35) });
  }
  const bytes = await doc.save();
  const name = fileBase() + ".pdf"; const blob = new Blob([bytes], { type: "application/pdf" });
  download(blob, name); window.__lastExport = [{ name, blob }];
  toast("Downloaded a print-ready PDF (bleed + crop marks, fonts embedded)."); return [{ name, blob }];
}

// ---------------------------------------------------------------- boot
async function boot() {
  const coarse = matchMedia("(pointer: coarse)").matches;
  Object.assign(fabric.Object.prototype, { cornerSize: coarse ? 22 : 11, touchCornerSize: 44, transparentCorners: false, cornerColor: "#FFFFFF", cornerStrokeColor: "#14532D", borderColor: "#14532D", cornerStyle: "circle", padding: 2 });
  $("#format").innerHTML = KIT.formats.map(f => `<option value="${f.id}">${f.label}</option>`).join("");
  await preload();
  renderForm(); renderElements(); renderGallery();
  const last = store.get("last", null);
  setFormat(last?.snap?.format || "card"); $("#format").value = S.F.id;
  buildCanvases(); renderTemplateList();
  if (last?.snap) { S.designId = last.id; await restore(last.snap); } else applyRecipe(0);
  $("#format").onchange = e => { setFormat(e.target.value); buildCanvases(); renderTemplateList(); S.hist = []; applyRecipe(0); $("#pdfBtn").disabled = S.F.unit !== "mm"; };
  $("#pdfBtn").disabled = S.F.unit !== "mm";
  $("#undo").onclick = undo; $("#redo").onclick = redo; $("#surprise").onclick = surprise; $("#save").onclick = saveDesign;
  $("#pngBtn").onclick = exportPNG; $("#pdfBtn").onclick = exportPDF;
  $("#guides").onclick = () => { S.guides = !S.guides; $("#guides").classList.toggle("on", S.guides); S.pages.forEach(c => c.requestRenderAll()); };
  $("#zin").onclick = () => { S.zoomMul = (S.zoomMul || 1) * 1.2; fit(); }; $("#zout").onclick = () => { S.zoomMul = (S.zoomMul || 1) / 1.2; fit(); };
  $$(".tabs button").forEach(b => b.onclick = () => { $$(".tabs button").forEach(x => x.classList.toggle("on", x === b)); $$(".panel").forEach(p => p.classList.toggle("on", p.id === b.dataset.t));
    if (b.dataset.t === "pTemplates" && $("#tpls").dataset.stale) { $("#tpls").dataset.stale = ""; renderTemplateList(); } });
  addEventListener("resize", () => fit());
  addEventListener("keydown", e => {
    const c = cv(), o = c && c.getActiveObject(); if (o && o.isEditing) return; if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? redo() : undo(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") { e.preventDefault(); redo(); }
    else if ((e.key === "Delete" || e.key === "Backspace") && o) { e.preventDefault(); c.remove(o); c.discardActiveObject(); commit(); }
    else if (o && e.key.startsWith("Arrow")) { e.preventDefault(); const st = (e.shiftKey ? 1 : 0.25) * U(); if (e.key === "ArrowLeft") o.left -= st; if (e.key === "ArrowRight") o.left += st; if (e.key === "ArrowUp") o.top -= st; if (e.key === "ArrowDown") o.top += st; o.setCoords(); c.requestRenderAll(); clearTimeout(boot.k); boot.k = setTimeout(commit, 300); }
  });
  document.body.classList.add("ready");
  window.studio = { S, setFormat, buildCanvases, applyRecipe, exportPNG, exportPDF, recipesFor: templatesFor, templatesFor, restore, snapshot, liveFields, renderTemplateList, renderForm, store };
}
boot();
