// Peanuts Brand Studio — the kit. Brand owns it: colours, text presets, formats, defaults and the starter templates come
// from Brand's templates.json (agents/brand/brand-studio, embedded at build as BRAND). This file only adapts names.
/* global BRAND */
const KIT = (() => {
  const B = BRAND;
  const NAMES = { green: "Green", deep: "Deep green", leaf: "Leaf", ivory: "Ivory", ink: "Ink", sindoor: "Sindoor", amber: "Amber",
    paper: "Paper", quiet: "Quiet grey", hair: "Hairline", white: "White" };
  const colours = Object.entries(B.colours).map(([id, hex]) => ({ id, name: NAMES[id] || id, hex: hex.toUpperCase() }));
  const LABEL = { name: "Name", title: "Title", small: "Contact line", address: "Address", headline: "Headline", stress: "Stress (italic)", body: "Body", label: "Label caps" };
  const LH = { name: 1.1, title: 1.25, small: 1.45, address: 1.45, headline: 1.05, stress: 1.05, body: 1.45, label: 1.2 };
  const styles = {};
  for (const [id, s] of Object.entries(B.styles)) styles[id] = { label: LABEL[id] || id, font: s.font, weight: s.weight, italic: !!s.italic, size: s.size,
    track: Math.round((s.tracking || 0) * 1000), upper: s.case === "upper", colour: (B.colours[s.color] || "#16130E").toUpperCase(), lh: LH[id] || 1.3 };
  // our own recipes use two extra names; map them onto Brand's presets
  styles.italic = { ...styles.stress, label: "Italic note", colour: (B.colours.green).toUpperCase(), size: 10, lh: 1.3 };
  const FAM = { card: "small", idcard: "small", badge: "small", letterhead: "sheet", slip: "sheet", envelope: "sheet", signature: "signature" };
  const formats = Object.entries(B.formats).map(([id, f]) => ({ id, name: f.label.replace(/\s+[\d.]+×[\d.]+.*$/, "").replace(/ A4$| A6$/, "") || f.label,
    label: f.label, w: f.w, h: f.h, unit: f.unit, bleed: f.bleed, safe: f.safe, pages: f.pages.map(p => p[0].toUpperCase() + p.slice(1)), pageKeys: f.pages,
    family: FAM[id] || "display", note: f.label }));
  const D = B.defaults || {};
  const fields = [
    { id: "name", label: "Name", ph: D.name || "Your Name" },
    { id: "title", label: "Title", ph: D.title || "Designation" },
    { id: "phone", label: "Phone", ph: D.phone || "+91 00000 00000" },
    { id: "email", label: "Email", ph: D.email || "name@peanutsretail.com" },
    { id: "office", label: "Store / office", ph: D.office || "Peanuts Retail Private Limited" },
    { id: "address", label: "Address", ph: D.address || "", area: true },
    { id: "website", label: "Website", ph: D.website || "peanutsretail.com" },
    { id: "greeting", label: "Greeting (cards & posts)", ph: "Season's Greetings" },
    { id: "message", label: "Message line", ph: "Warm wishes for the year ahead", area: true },
  ];
  return { colours, styles, formats, fields, PX_PER_VMM: 10, LOCK_AR: B.lockup_aspect || 4.926, templates: B.templates || [] };
})();
