// CDP 设备模拟截图：node cdpshot.mjs <outdir> <spec>...
// spec = W x H @ dpr : hash : name   例：390x844@3:#buy:phone_buy
import { spawn } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { tmpdir } from 'node:os';

const [outDir, ...specs] = process.argv.slice(2);
mkdirSync(outDir, { recursive: true });
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const port = 9333;
const prof = join(tmpdir(), 'edge_cdp_prof');
const edge = spawn(EDGE, ['--headless=new', '--disable-gpu', `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`, '--hide-scrollbars', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function getWs() {
  for (let i = 0; i < 50; i++) {
    try { const r = await fetch(`http://127.0.0.1:${port}/json/list`); const j = await r.json(); const p = j.find(x => x.type === 'page'); if (p) return p.webSocketDebuggerUrl; } catch { }
    await sleep(200);
  }
  throw new Error('no cdp');
}
const ws = new WebSocket(await getWs());
await new Promise(r => ws.onopen = r);
let id = 0; const pend = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });

await send('Page.enable'); await send('Runtime.enable');
for (const spec of specs) {
  const [sz, hash, name, evalJs] = spec.split(':');
  const [wh, dpr = '2'] = sz.split('@');
  const [W, H] = wh.split('x').map(Number);
  const mobile = Math.min(W, H) < 1000;
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: Number(dpr), mobile, screenOrientation: W > H ? { type: 'landscapePrimary', angle: 90 } : { type: 'portraitPrimary', angle: 0 } });
  await send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
  await send('Emulation.setUserAgentOverride', { userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36' });
  await send('Page.navigate', { url: 'about:blank' }); await sleep(200);
  await send('Page.navigate', { url: `http://127.0.0.1:18765/${hash || ''}` });
  await sleep(5500);
  if (evalJs) { await send('Runtime.evaluate', { expression: decodeURIComponent(evalJs) }); await sleep(2500); }
  const m = await send('Runtime.evaluate', { expression: 'JSON.stringify({sw:document.documentElement.scrollWidth,iw:innerWidth})', returnByValue: true });
  const r = await send('Page.captureScreenshot', { format: 'png' });
  writeFileSync(resolve(outDir, name + '.png'), Buffer.from(r.result.data, 'base64'));
  console.log(name, m.result.result.value);
}
ws.close(); edge.kill();
process.exit(0);
