export default async ({ ev, shot, save, sleep, cdp }) => {
  await ev("localStorage.clear()");
  const fill = async d => { await ev(`(()=>{const d=${JSON.stringify(d)};for(const k in d){const i=document.querySelector('[data-f="'+k+'"]');i.value=d[k];i.dispatchEvent(new Event('input'))}})()`); await sleep(500); };
  const byId = async tid => { const i = await ev(`studio.templatesFor(studio.S.F).findIndex(x=>x.brand&&x.tpl.id==="${tid}")`); await ev(`studio.applyRecipe(${i})`); await sleep(500); };
  const fmt = async (id, ri) => { await ev(`(()=>{const s=document.querySelector('#format');s.value='${id}';s.dispatchEvent(new Event('change'))})()`); await sleep(700); if (ri != null) { await ev(`studio.applyRecipe(${ri})`); await sleep(500); } };
  const page = async i => { await ev(`document.querySelectorAll('#pagetabs button')[${i}].click()`); await sleep(300); };
  const tab = async t => { await ev(`document.querySelector('[data-t=${t}]').click()`); await sleep(400); };
  await tab("pDetails");
  await fill({ name: "Manav Bansal", title: "Director", phone: "+91 98008 33561", email: "ho@peanutsretail.com", office: "Peanuts Retail Private Limited",
    address: "Shantiniketan Complex, Jyoti Nagar, Sevoke Road, Siliguri 734001", website: "peanutsretail.com", greeting: "Season's Greetings", message: "Warm wishes for a bright new year — from all of us at Peanuts Retail" });
  await shot("03 Your details fill every template live");
  await tab("pTemplates");
  await fmt("card", 0); await page(1); await sleep(300); await ev("studio.renderTemplateList()"); await sleep(800);
  await shot("01 Visiting card — templates, brand score 100");
  await ev("studio.exportPDF()"); await sleep(1500); await save("OUT");
  // select the name: properties panel
  await ev(`(()=>{const c=studio.S.pages[1];const o=c.getObjects().find(x=>x.field==='name');c.setActiveObject(o);c.requestRenderAll();c.fire('selection:created',{selected:[o]})})()`); await sleep(400);
  await shot("04 Click a piece — kit colours, kit type, sizes only");
  // break a rule: shrink text + move off safe -> warnings
  await ev(`(()=>{const c=studio.S.pages[1];const o=c.getObjects().find(x=>x.field==='title');o.set({fontSize:4});o.left-=20;o.setCoords();c.fire('object:modified',{target:o});c.requestRenderAll()})()`); await sleep(500);
  await shot("05 Break a rule — the score drops and says why");
  await ev("studio.applyRecipe(0)"); await sleep(400);
  await tab("pElements"); await shot("02 Elements — lockups, symbol, icons, patterns, shapes, QR");
  await tab("pTemplates");
  await fmt("greeting", null); await byId("greet-diwali"); await ev("studio.renderTemplateList()"); await sleep(900);
  await shot("06 Festive greeting card — Festive badge");
  await ev("studio.exportPNG()"); await sleep(2500); await save("OUT");
  await fmt("letterhead", null); await byId("lh-city-foot"); await ev("studio.renderTemplateList()"); await sleep(900);
  await shot("07 Letterhead A4");
  await ev("studio.exportPDF()"); await sleep(2500); await save("OUT");
  await fmt("ig", null); await byId("ig-quote"); await ev("studio.renderTemplateList()"); await sleep(900); await shot("08 Instagram post 1080x1350");
  await fmt("signature", 0); await sleep(500); await shot("09 Email signature");
  // confetti moment: card, tweak something to trigger touched + ready
  await fmt("card", 3); await page(1);
  await ev(`(()=>{const c=studio.S.pages[1];const o=c.getObjects().find(x=>x.field==='title');o.set({fontSize:4});c.fire('object:modified',{target:o})})()`); await sleep(400);
  await ev(`(()=>{const c=studio.S.pages[1];const o=c.getObjects().find(x=>x.field==='title');o.set({fontSize:6});c.fire('object:modified',{target:o})})()`); await sleep(350);
  await shot("10 Fix it — confetti at print-ready");
  await ev(`document.querySelector('#save').click()`); await sleep(500); await tab("pMine"); await shot("11 My designs (saved in this browser)");
  await ev("studio.applyRecipe(0)"); await ev(`document.querySelector('#surprise').click()`); await sleep(800); await tab("pTemplates"); await shot("12 Surprise me");
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1180, height: 820, deviceScaleFactor: 2, mobile: false }); await sleep(600); await ev("dispatchEvent(new Event('resize'))"); await sleep(500);
  await shot("13 iPad landscape (1180 wide)", 1180, 820);
};
