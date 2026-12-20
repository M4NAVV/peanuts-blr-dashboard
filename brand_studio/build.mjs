import { readFileSync, writeFileSync, readdirSync, existsSync, mkdirSync } from "node:fs";
import { join } from "node:path";
const R = p => readFileSync(new URL(p, import.meta.url));
const ASSET_DIR = process.env.ASSETS || "/Users/manavbansal/peanuts-team/agents/brand/brand-studio/assets";
const dir = d => existsSync(join(ASSET_DIR, d)) ? readdirSync(join(ASSET_DIR, d)).sort() : [];
const assets = { lockup: {}, symbol: {}, icons: {}, patterns: {}, motifs: {} };
for (const f of dir("lockup")) if (f.endsWith(".png")) assets.lockup[f.replace(".png", "")] = readFileSync(join(ASSET_DIR, "lockup", f)).toString("base64");
for (const k of ["symbol", "icons", "patterns"]) for (const f of dir(k)) if (f.endsWith(".svg")) assets[k][f.replace(".svg", "")] = readFileSync(join(ASSET_DIR, k, f), "utf8");
for (const sub of ["motifs", "festival", "cities"]) for (const f of dir(sub)) if (f.endsWith(".svg")) assets.motifs[f.replace(".svg", "")] = readFileSync(join(ASSET_DIR, sub, f), "utf8");
const fonts = {}; for (const f of readdirSync(new URL("fonts/", import.meta.url))) if (f.endsWith(".ttf")) fonts[f.replace(".ttf", "")] = R("fonts/" + f).toString("base64");
const face = (fam, w, st, k) => `@font-face{font-family:'${fam}';font-weight:${w};font-style:${st};font-display:block;src:url(data:font/ttf;base64,${fonts[k]}) format('truetype')}`;
const faces = [face("Newsreader", 300, "normal", "news-300"), face("Newsreader", 400, "normal", "news-400"), face("Newsreader", 300, "italic", "news-300i"), face("Newsreader", 400, "italic", "news-300i"),
  face("Hanken Grotesk", 400, "normal", "hanken-400"), face("Hanken Grotesk", 500, "normal", "hanken-500"), face("Hanken Grotesk", 600, "normal", "hanken-600"), face("Hanken Grotesk", 700, "normal", "hanken-600")].join("\n");
const libs = ["node_modules/fabric/dist/fabric.min.js", "node_modules/pdf-lib/dist/pdf-lib.min.js", "node_modules/@pdf-lib/fontkit/dist/fontkit.umd.min.js", "node_modules/qrcode-generator/qrcode.js"]
  .map(p => R(p).toString().replace(/<\/script/gi, "<\\/script")).join("\n;\n");
let html = R("src/page.html").toString();
const rep = (k, v) => { if (!html.includes(k)) throw new Error("missing " + k); html = html.split(k).join(v); };
rep("@@LOCKUP_LIGHT@@", assets.lockup["peanuts-horizontal-colour-on-light"] || "");
const brandJSON = readFileSync(join(ASSET_DIR, "..", "templates.json"), "utf8");
rep("@@BRAND@@", `const BRAND=${JSON.stringify(JSON.parse(brandJSON))};`);
rep("@@LIBS@@", libs);
rep("@@DATA@@", `const ASSETS=${JSON.stringify(assets)};const FONTS_B64=${JSON.stringify(fonts)};`);
rep("@@KIT@@", R("src/kit.js").toString()); rep("@@TEMPLATES@@", R("src/templates.js").toString()); rep("@@APP@@", R("src/app.js").toString());
if (/@@[A-Z_]+@@/.test(html)) throw new Error("placeholder left");
mkdirSync(new URL("dist/", import.meta.url), { recursive: true });
writeFileSync(new URL("dist/brand-studio.html", import.meta.url), html);
console.log("templates from Brand:", JSON.parse(brandJSON).templates.length, "·", "dist/brand-studio.html", Math.round(html.length / 1024), "KB · assets:", Object.entries(assets).map(([k, v]) => k + " " + Object.keys(v).length).join(", "));
