// headless driver: node drive.mjs <url> <outdir> [script.js]
import { spawn } from "node:child_process"; import { writeFileSync, readFileSync, mkdirSync } from "node:fs";
const [URL_, OUT, SCRIPT] = process.argv.slice(2); mkdirSync(OUT, { recursive: true });
const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", ["--headless=new", "--remote-debugging-port=9341", "--user-data-dir=/tmp/studio/prof", "--no-first-run", "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let t; for (let i = 0; i < 40; i++) { try { t = await (await fetch("http://127.0.0.1:9341/json")).json(); break; } catch { await sleep(250); } }
const ws = new WebSocket(t.find(x => x.type === "page").webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const P = new Map(); const logs = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && P.has(m.id)) { P.get(m.id)(m); P.delete(m.id); }
  if (m.method === "Runtime.exceptionThrown") logs.push("EXC " + JSON.stringify(m.params.exceptionDetails).slice(0, 600));
  if (m.method === "Runtime.consoleAPICalled" && /error|warn/.test(m.params.type)) logs.push(m.params.type + " " + m.params.args.map(a => a.value || a.description).join(" ").slice(0, 300)); };
const cdp = (method, params = {}) => new Promise((res, rej) => { const i = ++id; P.set(i, m => m.error ? rej(new Error(method + " " + m.error.message)) : res(m.result)); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await cdp("Runtime.evaluate", { expression: x, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(x.slice(0, 80) + "\n" + JSON.stringify(r.exceptionDetails).slice(0, 800)); return r.result.value; };
const shot = async (name, w = 1440, h = 900) => { await cdp("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 2, mobile: false }); await sleep(500);
  const r = await cdp("Page.captureScreenshot", { format: "png" }); writeFileSync(`${OUT}/${name}.png`, Buffer.from(r.data, "base64")); console.log("shot", name); };
const save = async (name) => { const r = await ev(`(async()=>{const out=window.__lastExport||[];const res=[];for(const f of out){const b=new Uint8Array(await f.blob.arrayBuffer());let s='';for(let i=0;i<b.length;i+=32768)s+=String.fromCharCode.apply(null,b.subarray(i,i+32768));res.push({name:f.name,b64:btoa(s)});}return res})()`);
  for (const f of r) { writeFileSync(`${OUT}/${name ? name + "__" : ""}${f.name}`, Buffer.from(f.b64, "base64")); console.log("file", f.name, f.b64.length * 0.75 | 0); } return r.map(f => f.name); };
await cdp("Page.enable"); await cdp("Runtime.enable");
await cdp("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 2, mobile: false });
await cdp("Page.navigate", { url: URL_ }); 
for (let i = 0; i < 60; i++) { await sleep(250); try { if (await ev("document.body.classList.contains('ready')")) break; } catch {} }
const ctx = { ev, shot, save, sleep, cdp, logs };
if (SCRIPT) { const fn = (await import(SCRIPT)).default; await fn(ctx); }
console.log("LOGS:\n" + logs.join("\n"));
chrome.kill(); process.exit(0);
