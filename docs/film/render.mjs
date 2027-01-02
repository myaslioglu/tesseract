// Makes pictures of the film, frame by frame.
//   node render.mjs film.html tr --sheet out.png --from 0 --to 10 --n 12 [--cols 4] [--w 480]   n moments on one sheet, each with its second
//   node render.mjs film.html tr --video out.mp4 [--fps 30] [--pages 6] [--crf 26]               the whole film
//   node render.mjs summary.html tr --pdf out.pdf                                                a page made for paper, as the sheets its CSS asks for
// The film's page must give window.SECONDS and window.renderAt(seconds). It needs Chrome (or chrome-headless-shell) and, for the video, ffmpeg.
import { spawn, spawnSync } from "node:child_process"; import fs from "node:fs"; import path from "node:path"; import os from "node:os";
const [page, lang, ...rest] = process.argv.slice(2), opt = { from: 0, to: null, n: 12, cols: 4, w: 480, fps: 30, pages: 6, crf: 26 };
for (let i = 0; i < rest.length; i += 2) opt[rest[i].slice(2)] = isNaN(+rest[i + 1]) ? rest[i + 1] : +rest[i + 1];
const newest = d => { try { return fs.readdirSync(d).sort((a, b) => a.localeCompare(b, "en", { numeric: true })).reverse().map(v => path.join(d, v)); } catch { return []; } };
const inside = d => { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) { const r = inside(p); if (r) return r; } else if (e.name === "chrome-headless-shell") return p; } };
const chromePath = process.env.CHROME || newest(path.join(os.homedir(), ".cache/puppeteer/chrome-headless-shell")).map(inside).find(Boolean) || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "film-"));
const chrome = spawn(chromePath, ["--headless", "--remote-debugging-port=0", "--user-data-dir=" + profile, "--allow-file-access-from-files", "--hide-scrollbars", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const address = await new Promise(r => chrome.stderr.on("data", b => { const m = String(b).match(/ws:\/\/\S+/); if (m) r(m[0]); }));
const socket = new WebSocket(address); await new Promise(r => socket.onopen = r);
let id = 0; const waiting = new Map(); socket.onmessage = e => { const m = JSON.parse(e.data); if (m.id) { waiting.get(m.id)(m.result ?? { failed: m.error }); waiting.delete(m.id); } };
const send = (method, params = {}, sessionId) => new Promise(r => { waiting.set(++id, r); socket.send(JSON.stringify({ id, method, params, sessionId })); });
async function open(url, width, height) {
  const { targetId } = await send("Target.createTarget", { url: "about:blank" }), { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
  const go = (m, p) => send(m, p, sessionId);
  await go("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await go("Page.enable"); await go("Page.navigate", { url }); await new Promise(r => setTimeout(r, 700));
  const run = async js => { const r = await go("Runtime.evaluate", { expression: js, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) { console.error("the page failed:", JSON.stringify(r.exceptionDetails).slice(0, 600)); await end(1); } return r.result?.value; };
  await run("document.fonts.ready.then(() => 0)");
  const picture = async () => Buffer.from((await go("Page.captureScreenshot", { format: "png", optimizeForSpeed: true })).data, "base64");
  return { go, run, picture };
}
async function end(code = 0) { try { socket.close(); } catch {} chrome.kill(); await new Promise(r => setTimeout(r, 300)); fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); process.exit(code); }
const url = "file://" + path.resolve(page) + "?hold&lang=" + lang;
if (opt.pdf) {
  const p = await open(url, 1240, 1754), made = await p.go("Page.printToPDF", { printBackground: true, preferCSSPageSize: true, generateTaggedPDF: true, generateDocumentOutline: false });
  if (!made.data) { console.error("no PDF:", JSON.stringify(made).slice(0, 300)); await end(1); }
  fs.writeFileSync(opt.pdf, Buffer.from(made.data, "base64")); console.log(opt.pdf, (fs.statSync(opt.pdf).size / 1e6).toFixed(2), "MB");
} else if (opt.sheet) {
  const h = Math.round(opt.w * 9 / 16), p = await open(url, opt.w, h), to = opt.to ?? await p.run("SECONDS"), cells = [];
  for (let i = 0; i < opt.n; i++) {
    const s = opt.from + (to - opt.from) * (opt.n === 1 ? 0 : i / (opt.n - 1));
    await p.run(`renderAt(${s})`); cells.push(`<figure><img src="data:image/png;base64,${(await p.picture()).toString("base64")}"><figcaption>${s.toFixed(2)} s</figcaption></figure>`);
  }
  const rows = Math.ceil(opt.n / opt.cols), file = path.join(profile, "sheet.html");
  fs.writeFileSync(file, `<style>body{margin:0;background:#fff;display:grid;grid-template-columns:repeat(${opt.cols},${opt.w}px);gap:6px;font:600 15px sans-serif}figure{margin:0}img{display:block}figcaption{padding:1px 4px}</style>${cells.join("")}`);
  const b = await open("file://" + file, opt.cols * (opt.w + 6) - 6, rows * (h + 26)); fs.writeFileSync(opt.sheet, await b.picture()); console.log(opt.sheet, opt.n, "moments,", opt.from, "to", to, "s");
} else if (opt.video) {
  const frames = fs.mkdtempSync(path.join(os.tmpdir(), "frames-")), pages = await Promise.all(Array.from({ length: opt.pages }, () => open(url, 1920, 1080)));
  const total = Math.round(await pages[0].run("SECONDS") * opt.fps); let next = 0, done = 0; const began = Date.now();
  await Promise.all(pages.map(async p => { while (next < total) { const i = next++; await p.run(`renderAt(${i / opt.fps})`); fs.writeFileSync(path.join(frames, String(i).padStart(5, "0") + ".png"), await p.picture()); if (++done % 300 === 0) console.log(done, "of", total, "frames,", Math.round((Date.now() - began) / 1000), "s"); } }));
  const made = spawnSync("ffmpeg", ["-y", "-loglevel", "error", "-framerate", String(opt.fps), "-i", path.join(frames, "%05d.png"), "-c:v", "libx264", "-preset", "slow", "-tune", "animation", "-crf", String(opt.crf), "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-movflags", "+faststart", opt.video], { stdio: "inherit" });
  fs.rmSync(frames, { recursive: true, force: true }); if (made.status) await end(made.status);
  console.log(opt.video, total, "frames,", (fs.statSync(opt.video).size / 1e6).toFixed(1), "MB,", Math.round((Date.now() - began) / 1000), "s");
}
await end();
