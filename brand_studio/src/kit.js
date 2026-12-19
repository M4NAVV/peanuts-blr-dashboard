// Peanuts Brand Studio — the kit: colours, type presets, formats. Brand owns these values (agents/brand/brand-studio).
const KIT = {
  colours: [
    { id: "green", name: "Green", hex: "#14532D" },
    { id: "deep", name: "Deep green", hex: "#0D2419" },
    { id: "leaf", name: "Leaf", hex: "#7FC796" },
    { id: "ivory", name: "Ivory", hex: "#F6F1E7" },
    { id: "ink", name: "Ink", hex: "#16130E" },
    { id: "sindoor", name: "Sindoor", hex: "#B3261E" },
    { id: "amber", name: "Amber", hex: "#E8A33D" },
    { id: "paper", name: "Paper", hex: "#FFFFFF" },
    { id: "quiet", name: "Quiet grey", hex: "#7A7466" },
    { id: "hair", name: "Hairline", hex: "#DCD5C6" },
  ],
  // text presets: family, weight, italic, size (pt at the format's type scale), tracking (1/1000 em), upper, colour
  styles: {
    name:     { label: "Name",        font: "Newsreader", weight: 400, italic: false, size: 11,  track: -5,  upper: false, colour: "#14532D", lh: 1.1 },
    title:    { label: "Title",       font: "Hanken Grotesk", weight: 500, italic: false, size: 6, track: 200, upper: true, colour: "#7A7466", lh: 1.2 },
    body:     { label: "Body",        font: "Hanken Grotesk", weight: 400, italic: false, size: 6.8, track: 0, upper: false, colour: "#16130E", lh: 1.55 },
    small:    { label: "Small print", font: "Hanken Grotesk", weight: 400, italic: false, size: 6, track: 10, upper: false, colour: "#7A7466", lh: 1.5 },
    headline: { label: "Headline",    font: "Newsreader", weight: 300, italic: false, size: 24, track: -10, upper: false, colour: "#14532D", lh: 1.05 },
    italic:   { label: "Italic note", font: "Newsreader", weight: 300, italic: true, size: 10, track: 0, upper: false, colour: "#14532D", lh: 1.3 },
    label:    { label: "Label caps",  font: "Hanken Grotesk", weight: 600, italic: false, size: 6.5, track: 240, upper: true, colour: "#14532D", lh: 1.2 },
  },
  // print formats in mm (trim). digital in px (unit "px"). two-sided formats list their page names.
  formats: [
    { id: "card", name: "Visiting card", w: 55, h: 85, unit: "mm", pages: ["Front", "Back"], family: "small", note: "55 × 85 mm portrait" },
    { id: "letterhead", name: "Letterhead", w: 210, h: 297, unit: "mm", pages: ["Page"], family: "sheet", note: "A4" },
    { id: "slip", name: "Compliments slip", w: 210, h: 99, unit: "mm", pages: ["Slip"], family: "sheet", note: "210 × 99 mm" },
    { id: "envelope", name: "Envelope DL", w: 220, h: 110, unit: "mm", pages: ["Front"], family: "sheet", note: "220 × 110 mm" },
    { id: "idcard", name: "ID card", w: 54, h: 86, unit: "mm", pages: ["Front", "Back"], family: "small", note: "CR80 portrait" },
    { id: "badge", name: "Name badge", w: 76, h: 38, unit: "mm", pages: ["Badge"], family: "small", note: "76 × 38 mm" },
    { id: "greeting", name: "Festive greeting card", w: 105, h: 148, unit: "mm", pages: ["Front", "Inside"], family: "display", note: "A6 portrait" },
    { id: "thanks", name: "Thank-you card", w: 148, h: 105, unit: "mm", pages: ["Front", "Back"], family: "display", note: "A6 landscape" },
    { id: "tent", name: "Table tent / shelf talker", w: 100, h: 140, unit: "mm", pages: ["Face"], family: "display", note: "100 × 140 mm face" },
    { id: "poster", name: "A4 poster", w: 210, h: 297, unit: "mm", pages: ["Poster"], family: "display", note: "A4" },
    { id: "insta", name: "Instagram post", w: 1080, h: 1350, unit: "px", pages: ["Post"], family: "display", note: "1080 × 1350 px" },
    { id: "status", name: "WhatsApp status", w: 1080, h: 1920, unit: "px", pages: ["Status"], family: "display", note: "1080 × 1920 px" },
    { id: "signature", name: "Email signature", w: 600, h: 150, unit: "px", pages: ["Signature"], family: "signature", note: "600 × 150 px" },
  ],
  BLEED_MM: 3, SAFE_MM: 4, PX_PER_VMM: 10, // digital formats: 10 px = one "virtual mm" so templates share one ruler
  fields: [
    { id: "name", label: "Name", ph: "Your Name" },
    { id: "title", label: "Title", ph: "Designation" },
    { id: "phone", label: "Phone", ph: "+91 00000 00000" },
    { id: "email", label: "Email", ph: "name@peanutsretail.com" },
    { id: "office", label: "Store / office", ph: "Peanuts Retail Private Limited" },
    { id: "address", label: "Address", ph: "Shantiniketan Complex, Sevoke Road, Siliguri 734001", area: true },
    { id: "website", label: "Website", ph: "peanutsretail.com" },
    { id: "greeting", label: "Greeting (cards & posts)", ph: "Season's Greetings" },
    { id: "message", label: "Message line", ph: "Warm wishes for the year ahead", area: true },
  ],
};
