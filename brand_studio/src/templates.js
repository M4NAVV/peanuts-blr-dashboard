// Starter templates. Each recipe draws every page of a format with the T builder (mm from the trim's top-left;
// type in pt at the format's scale). Stationery recipes follow Manav's 9 Oct rule: portrait cards, mostly paper,
// a small mark, one green ink + a quiet grey, hairlines at most. Display recipes may be bolder (festive).
// Brand tunes / adds recipes here — the studio picks up every entry in RECIPES.

const C = Object.fromEntries(KIT.colours.map(c => [c.id, c.hex]));

// ---------- shared blocks
function contactLines(d) { return [d.phone, d.email, d.website].filter(Boolean); }

function detailsBlock(T, F, d, x, y, w, align = "left", opts = {}) {
  const k = opts.k || 1;
  let yy = y;
  yy += T.text("name", "name", x, yy, w, { align, size: 11 * k, colour: opts.nameColour });
  yy += T.gap(1.4 * k);
  yy += T.text("title", "title", x, yy, w, { align, size: 6 * k, colour: opts.quietColour });
  return yy;
}

function contactsBlock(T, F, d, x, yBottom, w, align = "left", opts = {}) {
  // draws contacts then address (with a hairline) upward from yBottom; returns top y
  const k = opts.k || 1, hair = opts.hairColour || C.hair;
  const addr = [d.office, d.address].filter(Boolean).join("\n");
  const ah = T.measure(addr, "small", w, { size: 6 * k });
  const ch = T.measure(contactLines(d).join("\n"), "body", w, { size: 6.8 * k });
  let top = yBottom - ah - 2.4 * k - ch - (opts.noAddrRule ? 0 : 0.2);
  T.textRaw(contactLines(d).join("\n"), "body", x, top, w, { align, size: 6.8 * k, colour: opts.inkColour, field: "contacts" });
  const ry = top + ch + 1.2 * k;
  if (!opts.noAddrRule) T.line(x, ry, x + w, ry, hair, 0.15);
  T.textRaw(addr, "small", x, ry + 1.2 * k, w, { align, size: 6 * k, colour: opts.quietColour, field: "addressblock" });
  return top;
}

const isPortrait = F => F.H >= F.W;

// ---------- STATIONERY (card, ID card, badge, letterhead, slip, envelope, signature)
function stationeryBack(T, F, d, v) {
  // the details face for small formats, in recipe variant v
  const m = F.family === "small" ? 6 : 14, W = F.W, H = F.H, k = F.family === "sheet" ? 1.2 : 1;
  const ink = v.dark ? C.ivory : C.ink, quiet = v.dark ? C.leaf : C.quiet, nameC = v.dark ? C.ivory : C.green;
  if (F.id === "badge") {
    T.bg(v.dark ? C.green : (v.ivory ? C.ivory : C.paper));
    T.symbol(v.dark ? "colour-on-dark" : "colour-on-light", m, H / 2 - 5, 10);
    T.text("name", "name", m + 15, H / 2 - 6.5, W - m * 2 - 15, { size: 14, colour: nameC });
    T.text("title", "title", m + 15, H / 2 + 3, W - m * 2 - 15, { size: 6.5, colour: quiet });
    return;
  }
  T.bg(v.dark ? C.green : (v.ivory ? C.ivory : C.paper));
  const align = v.centre ? "center" : "left";
  let x = m, w = W - 2 * m, top = m + 1;
  if (v.leftRule) { T.line(m, m, m, H - m, C.green, 0.35); x = m + 4; w = W - m - x; }
  if (v.frame) T.rect(3.5, 3.5, W - 7, H - 7, { stroke: v.dark ? C.leaf : C.green, sw: 0.2 });
  if (v.symbolTop) { T.symbol(v.dark ? "colour-on-dark" : "colour-on-light", v.centre ? W / 2 - 3 : x, top, 6); top += 9.5; }
  if (F.id === "idcard") {
    T.rect(v.centre ? W / 2 - 13 : x, top, 26, 30, { fill: v.dark ? C.deep : C.ivory, stroke: C.hair, sw: 0.2, kind: "photo" });
    T.textRaw("PHOTO", "label", v.centre ? W / 2 - 13 : x, top + 13.5, 26, { align: "center", size: 6, colour: C.quiet });
    top += 34;
  }
  top = detailsBlock(T, F, d, x, top, w, align, { k, nameColour: nameC, quietColour: quiet });
  if (v.qr) {
    const q = 14;
    T.qr(v.centre ? W / 2 - q / 2 : W - m - q, H - m - q, q, { dark: v.dark });
    contactsBlock(T, F, d, x, H - m - q - 3, w, align, { k, inkColour: ink, quietColour: quiet, hairColour: v.dark ? C.leaf : C.hair });
  } else if (v.lockupFoot) {
    T.logo(v.dark ? "white" : "colour-on-light", v.centre ? W / 2 - 13 : x, H - m - 5.3, 26);
    contactsBlock(T, F, d, x, H - m - 8, w, align, { k, inkColour: ink, quietColour: quiet, hairColour: v.dark ? C.leaf : C.hair });
  } else {
    contactsBlock(T, F, d, x, H - m, w, align, { k, inkColour: ink, quietColour: quiet, hairColour: v.dark ? C.leaf : C.hair });
  }
}

function stationeryFront(T, F, d, v) {
  const W = F.W, H = F.H;
  if (v.frontGreen) { T.bg(v.frontDeep ? C.deep : C.green); T.symbol("colour-on-dark", W / 2 - 5, H / 2 - 5, 10); return; }
  T.bg(v.ivory ? C.ivory : C.paper);
  if (v.jaali) T.pattern("jaali", -3, -3, W + 6, H + 6, { opacity: 0.07, scale: 0.5 });
  if (v.frame) T.rect(3.5, 3.5, W - 7, H - 7, { stroke: C.green, sw: 0.2 });
  if (v.monogram) {
    const ini = (d.name || "P").trim().charAt(0).toUpperCase();
    T.textRaw(ini, "headline", 0, H / 2 - 16, W, { align: "center", size: 64, colour: C.green, field: "initial" });
    T.logo("colour-on-light", W / 2 - 12, H - 12, 24);
    return;
  }
  if (v.lockupFront) { T.logo("colour-on-light", W / 2 - 18, H / 2 - 3.7, 36); return; }
  T.symbol("colour-on-light", W / 2 - 5.5, H / 2 - 5.5, 11);
  if (v.sindoor) T.line(W / 2 - 4, H / 2 + 9, W / 2 + 4, H / 2 + 9, C.sindoor, 0.3);
}

function sheetLayout(T, F, d, v) {
  const W = F.W, H = F.H, m = F.id === "letterhead" ? 20 : 14;
  T.bg(v.ivory ? C.ivory : C.paper);
  if (v.frame) T.rect(6, 6, W - 12, H - 12, { stroke: C.green, sw: 0.25 });
  if (v.leftRule) T.line(m - 6, m, m - 6, H - m, C.green, 0.35);
  const lw = F.id === "letterhead" ? 46 : 40;
  if (v.symbolOnly) T.symbol("colour-on-light", v.centre ? W / 2 - 5.5 : m, m - 2, 11);
  else T.logo("colour-on-light", v.centre ? W / 2 - lw / 2 : m, m - 2, lw);
  if (F.id === "slip") {
    T.textRaw("With compliments", "italic", v.centre ? 0 : m, H / 2 - 6, v.centre ? W : 120, { align: v.centre ? "center" : "left", size: 16, colour: C.green, field: "slipline" });
  }
  if (F.id === "envelope") {
    T.textRaw([d.office, d.address].filter(Boolean).join("\n"), "small", m, m + 11, 90, { size: 7, colour: C.quiet, field: "addressblock" });
    T.line(110, 62, 196, 62, C.hair, 0.2); T.line(110, 72, 196, 72, C.hair, 0.2); T.line(110, 82, 196, 82, C.hair, 0.2);
    return;
  }
  // footer
  const fy = H - m - 4;
  T.line(m, fy - 4, W - m, fy - 4, v.sindoor ? C.sindoor : C.hair, v.sindoor ? 0.3 : 0.2);
  const foot = [d.office, d.address].filter(Boolean).join(" · ").replace(/,?\s*\n\s*/g, ", ");
  const cont = contactLines(d).join("   ·   ");
  const fh = T.textRaw(foot, "small", m, fy - 2.2, W - 2 * m, { align: v.centre ? "center" : "left", size: 7, colour: C.quiet, field: "footline" });
  T.textRaw(cont, "small", m, fy - 2.2 + fh + 0.6, W - 2 * m, { align: v.centre ? "center" : "left", size: 7, colour: C.green, field: "contacts" });
  if (v.qr && F.id === "letterhead") T.qr(W - m - 14, m - 2, 14, {});
  if (F.id === "letterhead" && v.nameHead) {
    T.text("name", "name", W - m - 70, m - 1, 70, { align: "right", size: 11, colour: C.green });
    T.text("title", "title", W - m - 70, m + 4.5, 70, { align: "right", size: 6.5 });
  }
}

function signatureLayout(T, F, d, v) {
  const W = F.W, H = F.H; // virtual mm (60 x 15)
  T.bg(C.paper);
  let x = 3;
  if (!v.noSymbol && !v.lockupFoot) { T.symbol("colour-on-light", 3, H / 2 - 3.5, 7); x = 14; T.line(11.6, 2.6, 11.6, H - 2.6, v.sindoor ? C.sindoor : C.hair, 0.25); }
  let y = v.lockupFoot ? 2 : 2.7;
  y += T.text("name", "name", x, y, W - x - 2, { size: 13.75, colour: C.green });
  y += T.text("title", "title", x, y + 0.3, W - x - 2, { size: 6.6 });
  T.textRaw(contactLines(d).join("  ·  "), "body", x, y + 1.6, W - x - 2, { size: 6.8, colour: C.ink, field: "contacts" });
  if (v.lockupFoot) T.logo("colour-on-light", W - 3 - 18, 2.4, 18);
}

// ---------- DISPLAY (greeting, thank-you, tent, poster, Instagram, status)
function displayFace(T, F, d, v, pageIndex) {
  const W = F.W, H = F.H, s = Math.min(W, H) / 105, m = 9 * s;
  const dark = v.dark, ink = dark ? C.ivory : C.green, quiet = dark ? C.leaf : C.quiet;
  if (pageIndex === 1) { // inside / back
    T.bg(v.ivory || dark ? C.ivory : C.paper);
    if (F.id === "thanks") {
      T.symbol("colour-on-light", W / 2 - 5 * s, H / 2 - 9 * s, 10 * s);
      T.text("website", "label", 0, H / 2 + 5 * s, W, { align: "center", size: 7 * s, colour: C.green });
      return;
    }
    T.text("message", "italic", m * 1.5, H * 0.36, W - m * 3, { align: "center", size: 12 * s, colour: C.green });
    T.line(W / 2 - 6 * s, H * 0.56, W / 2 + 6 * s, H * 0.56, C.amber, 0.35 * s);
    T.text("name", "name", 0, H * 0.6, W, { align: "center", size: 11 * s, colour: C.green });
    T.text("title", "title", 0, H * 0.6 + 6 * s, W, { align: "center", size: 6 * s });
    T.logo("colour-on-light", W / 2 - 13 * s, H - m - 5 * s, 26 * s);
    return;
  }
  T.bg(dark ? (v.deep ? C.deep : C.green) : (v.ivory ? C.ivory : C.paper));
  if (v.jaali) T.pattern("jaali", -3, -3, W + 6, H + 6, { opacity: dark ? 0.12 : 0.08, scale: 0.9 * s, colour: dark ? C.leaf : C.green });
  if (v.dots) T.pattern("dots", -3, -3, W + 6, 22 * s, { opacity: 0.35, scale: 0.6 * s });
  if (v.weave) T.pattern("weave", -3, H * 0.62, W + 6, H * 0.38 + 3, { opacity: 0.12, scale: 0.8 * s });
  if (v.temple) { T.pattern("border-temple", -3, m * 0.6, W + 6, 9 * s, { opacity: 0.9, scale: 0.36 * s, strip: true }); T.pattern("border-temple", -3, H - m * 0.6 - 9 * s, W + 6, 9 * s, { opacity: 0.9, scale: 0.36 * s, strip: true }); }
  if (v.paisley) T.pattern("border-paisley", -3, -3, 16 * s, H + 6, { opacity: 0.85, scale: 0.36 * s, strip: true });
  if (v.frame) { T.rect(m * 0.55, m * 0.55, W - m * 1.1, H - m * 1.1, { stroke: dark ? C.amber : C.green, sw: 0.35 * s }); T.rect(m * 0.75, m * 0.75, W - m * 1.5, H - m * 1.5, { stroke: dark ? C.amber : C.green, sw: 0.15 * s }); }
  if (v.panel) T.rect(m * 1.4, H * 0.18, W - m * 2.8, H * 0.56, { fill: C.paper, stroke: C.hair, sw: 0.2 * s });
  const left = v.left, x = left ? m * 1.6 + (v.paisley ? 12 * s : 0) : m, w = left ? W - x - m : W - 2 * m;
  const align = left ? "left" : "center";
  let y = v.big ? H * 0.14 : H * (v.panel ? 0.33 : 0.36);
  if (!v.big) { T.symbol(dark ? "colour-on-dark" : "colour-on-light", left ? x : W / 2 - 5 * s, y - 14 * s, 10 * s); }
  if (v.labelCaps) { y += T.textRaw(v.labelCaps, "label", x, y, w, { align, size: 7 * s, colour: dark ? C.amber : C.sindoor, field: "label" }) + 2 * s; }
  const greet = v.thanks ? "Thank you" : null;
  y += greet ? T.textRaw(greet, "headline", x, y, w, { align, size: (v.big ? 40 : 26) * s, colour: ink, field: "greetingfixed" })
             : T.text("greeting", "headline", x, y, w, { align, size: (v.big ? 40 : 26) * s, colour: ink });
  y += 3 * s;
  T.line(left ? x : W / 2 - 6 * s, y, left ? x + 12 * s : W / 2 + 6 * s, y, v.sindoorRule ? C.sindoor : C.amber, 0.4 * s);
  y += 4 * s;
  y += T.text("message", "italic", x, y, w, { align, size: 11 * s, colour: ink });
  if (v.qr) T.qr(left ? x : W / 2 - 9 * s, y + 5 * s, 18 * s, { dark });
  // foot: the lockup small
  const footY = v.temple ? H - m * 0.6 - 9 * s - 11 * s : H - m - 6 * s;
  T.logo(dark ? "white" : "colour-on-light", left ? x : W / 2 - 15 * s, footY, 30 * s);
}

// ---------- the catalogue: [id, label, families, fn]
const ST = (label, v) => ({ label, kind: "stationery", v });
const DP = (label, v) => ({ label, kind: "display", v });
const RECIPES = [
  ST("Paper", {}),
  ST("Green front", { frontGreen: true, symbolTop: true }),
  ST("Quiet lockup", { lockupFoot: true }),
  ST("Centred", { centre: true, symbolTop: true }),
  ST("Left rule", { leftRule: true }),
  ST("With QR", { qr: true }),
  ST("Ivory", { ivory: true, lockupFront: true }),
  ST("Jaali whisper", { jaali: true, ivory: true, symbolTop: true }),
  ST("Monogram", { monogram: true }),
  ST("Hairline frame", { frame: true, centre: true }),
  ST("Deep front", { frontGreen: true, frontDeep: true, lockupFoot: true }),
  ST("Sindoor note", { sindoor: true, symbolTop: true }),
  DP("Quiet greeting", {}),
  DP("Green evening", { dark: true }),
  DP("Temple border", { temple: true, ivory: true }),
  DP("Paisley edge", { paisley: true, left: true, ivory: true }),
  DP("Jaali field", { jaali: true, ivory: true, panel: true }),
  DP("Big serif", { big: true, left: true }),
  DP("Double frame", { frame: true, ivory: true }),
  DP("Festive dots", { dots: true, sindoorRule: true }),
  DP("Weave", { weave: true, ivory: true, left: true }),
  DP("Deep festive", { dark: true, deep: true, frame: true, jaali: true }),
  DP("Thank you", { thanks: true, ivory: true }),
  DP("Now open (QR)", { labelCaps: "NOW OPEN", qr: true, ivory: true }),
];

function recipesFor(F) {
  const display = F.family === "display";
  return RECIPES.filter(r => display ? r.kind === "display" : r.kind === "stationery");
}

function drawRecipe(T, F, d, r) {
  const v = r.v;
  F.pages.forEach((p, i) => {
    T.page(i);
    if (r.kind === "display") return displayFace(T, F, d, v, i);
    if (F.family === "sheet") return sheetLayout(T, F, d, v);
    if (F.family === "signature") return signatureLayout(T, F, d, v);
    if (F.pages.length === 2 && i === 0) return stationeryFront(T, F, d, v);
    return stationeryBack(T, F, d, v);
  });
}
