/* 鹰眼 · A股看盘选股 前端 */
/* 兼容老 WebView（如 Android 9 出厂 Chrome 69）：不支持 flex 布局的 gap 时，用外边距模拟。新内核下不执行。 */
(function flexGapShim() {
  const t = document.createElement('div');
  t.style.cssText = 'display:flex;flex-direction:column;row-gap:1px;position:absolute;visibility:hidden';
  t.appendChild(document.createElement('div')); t.appendChild(document.createElement('div'));
  document.documentElement.appendChild(t);
  const ok = t.scrollHeight === 1; t.remove();
  if (ok) return;
  document.documentElement.classList.add('no-flexgap');
  const sels = new Set();
  const walk = rules => { for (const r of rules) { if (r.cssRules) walk(r.cssRules); else if (r.style && (r.style.gap || r.style.columnGap || r.style.rowGap || r.style.gridGap)) sels.add(r.selectorText); } };
  for (const sh of document.styleSheets) { try { walk(sh.cssRules); } catch (e) { /* 跨源样式表 */ } }
  const sel = Array.from(sels).filter(Boolean).join(',');
  if (!sel) return;
  const px = v => parseFloat(v) || 0;
  const SIDES = ['marginLeft', 'marginTop', 'marginRight', 'marginBottom'];
  // 每个子元素首次遇到时记录"原本就有外边距"的方向（如 margin-left:auto），之后不再读取自己写过的值，保证结果稳定、不来回跳
  const own = new WeakMap();
  const ownOf = c => {
    let o = own.get(c);
    if (!o) { const s = getComputedStyle(c); o = {}; SIDES.forEach(k => { o[k] = !!(c.style[k] || px(s[k])); }); own.set(c, o); }
    return o;
  };
  let pending = false;
  const apply = () => {
    pending = false;
    let boxes; try { boxes = document.querySelectorAll(sel); } catch (e) { return; }
    const plan = [];
    // 先统一读取（不写入），避免读写交错引起反复重排
    boxes.forEach(b => {
      const cs = getComputedStyle(b);
      if (cs.display !== 'flex' && cs.display !== 'inline-flex') return;
      const cg = px(cs.columnGap), rg = px(cs.rowGap);
      const col = cs.flexDirection.indexOf('column') === 0, wrap = cs.flexWrap !== 'nowrap';
      let first = true;
      for (const c of b.children) {
        const o = ownOf(c);
        const ccs = getComputedStyle(c);
        const want = {};
        if (ccs.display !== 'none' && ccs.position !== 'absolute' && ccs.position !== 'fixed' && (cg || rg)) {
          if (wrap) { if (cg) want.marginRight = cg; if (rg) want.marginBottom = rg; }
          else if (!first) { if (col) { if (rg) want.marginTop = rg; } else if (cg) want.marginLeft = cg; }
          first = false;
        }
        plan.push([c, o, want]);
      }
    });
    plan.forEach(([c, o, want]) => {
      SIDES.forEach(k => {
        if (o[k]) return;
        const v = want[k] ? want[k] + 'px' : '';
        if (c.style[k] !== v) c.style[k] = v;
      });
    });
  };
  const schedule = () => { if (!pending) { pending = true; requestAnimationFrame(apply); } };
  const start = () => {
    schedule();
    // 只在新增元素节点或 class 变化时重算；时钟等纯文本刷新不触发
    new MutationObserver(ms => {
      for (const m of ms) {
        if (m.type === 'attributes') { schedule(); return; }
        for (const n of m.addedNodes) if (n.nodeType === 1) { schedule(); return; }
      }
    }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
    window.addEventListener('resize', schedule);
  };
  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
})();
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
const api = async (p, opt) => { const r = await fetch(p, opt); const j = await r.json(); if (j.error) throw new Error(j.error); return j; };
const C = { up: '#ff4d5a', dn: '#16c784', flat: '#8a97b5', gold: '#f5b041', blue: '#4c8dff', purple: '#a37bff', grid: '#1d2843', tx2: '#9aa7c2', tx3: '#66749a' };
const cls = v => v > 0 ? 'up' : v < 0 ? 'down' : 'flat';
const sign = v => (v > 0 ? '+' : '') ;
const f2 = (v, d = 2) => v == null || isNaN(v) ? '--' : Number(v).toFixed(d);
const pct = (v, d = 2) => v == null || isNaN(v) ? '--' : sign(v) + Number(v).toFixed(d) + '%';
const yi = v => v == null ? '--' : (Math.abs(v) >= 1e12 ? (v / 1e12).toFixed(3) + '万亿' : Math.abs(v) >= 1e8 ? (v / 1e8).toFixed(2) + '亿' : Math.abs(v) >= 1e4 ? (v / 1e4).toFixed(0) + '万' : Number(v).toFixed(0));
const yiN = v => v == null ? '--' : (v / 1e8).toFixed(0);
const scoreCls = s => s >= 70 ? 's5' : s >= 60 ? 's4' : s > 40 ? 's3' : s > 30 ? 's2' : 's1';
const verdict = s => s >= 75 ? ['强烈看多', C.up] : s >= 62 ? ['偏多 · 可关注', '#ff8a5a'] : s > 38 ? ['中性 · 观望', C.tx2] : s > 25 ? ['偏空 · 减仓', '#3ddc97'] : ['强烈看空', C.dn];
const BULL_TAGS = ['主力吸筹', '主力介入', '主力接力', '拉升阶段', '突破压力位', '触及支撑位', '反弹', '回踩'];
const BEAR_TAGS = ['主力派筹', '主力离场', '下跌阶段', '跌破支撑位', '触及压力位'];
const tagCls = t => ['主力吸筹', '主力介入', '主力接力', '拉升阶段', '突破压力位'].includes(t) ? 'bull' : ['主力派筹', '主力离场', '下跌阶段', '跌破支撑位'].includes(t) ? 'bear' : 'warn';
const tagsHtml = arr => `<div class="tags">${(arr || []).map(t => `<span class="tg ${tagCls(t)}">${esc(t)}</span>`).join('')}</div>`;
const nz = v => (v == null ? -1e18 : v);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const charts = {};
const chart = (id) => { const el = typeof id === 'string' ? document.getElementById(id) : id; let c = echarts.getInstanceByDom(el); if (!c) c = echarts.init(el, null, { renderer: 'canvas' }); return c; };
let lastNarrow = window.innerWidth <= 600, rzT = null;
window.addEventListener('resize', () => {
  $$('.chart,[data-ec],#gauge').forEach(el => { const c = echarts.getInstanceByDom(el); c && c.resize(); });
  clearTimeout(rzT); rzT = setTimeout(() => { const n = window.innerWidth <= 600; if (n !== lastNarrow) { lastNarrow = n; if (typeof D !== 'undefined' && D.sym && $('#detail').classList.contains('show')) drawPeriod(true); } }, 250);
});

const state = { page: 'home', home: null, settings: null, rankType: 'buy', phase: '', sort: null, rankRows: [], seenAlerts: new Set(), firstHome: true, bkKind: 'industry', bkKind2: 'industry', lhbSort: 'net' };

function toast(title, text, kind = '', onclick) {
  const d = document.createElement('div');
  d.className = 'toast ' + kind; d.innerHTML = `<b>${esc(title)}</b><span>${esc(text)}</span>`;
  d.onclick = () => { onclick && onclick(); d.remove(); };
  $('#toasts').appendChild(d); setTimeout(() => d.remove(), 9000);
}

/* ===================== 导航 ===================== */
function go(page) {
  state.page = page;
  $$('#tabs a').forEach(a => a.classList.toggle('active', a.dataset.page === page));
  const sec = ['buy', 'sell', 'etf', 'opp', 'risk'].includes(page) ? 'rank' : page;
  $$('.page').forEach(p => p.classList.toggle('active', p.id === 'page-' + sec));
  if (sec === 'rank') { state.rankType = page === 'etf' ? 'etf_buy' : page; state.phase = ''; state.sort = null; loadRank(); }
  if (page === 'lhb') loadLhb();
  if (page === 'boards') loadBoards();
  if (page === 'home') { loadHome(); setTimeout(() => $$('#page-home .chart').forEach(el => { const c = echarts.getInstanceByDom(el); c && c.resize(); }), 30); }
}
$$('#tabs a').forEach(a => a.onclick = () => go(a.dataset.page));
document.addEventListener('click', e => { const g = e.target.closest('[data-goto]'); if (g) go(g.dataset.goto); });

/* ===================== 时钟 ===================== */
let clockBase = null;
function tickClock() {
  const d = new Date();
  const s = d.toLocaleTimeString('zh-CN', { hour12: false, timeZone: 'Asia/Shanghai' });
  $('#clock').textContent = s;
}
setInterval(tickClock, 1000); tickClock();

/* ===================== 首页 ===================== */
async function loadHome() {
  let h;
  try { h = await api('/api/home'); } catch (e) { console.error(e); return; }
  state.home = h; state.settings = h.settings;
  const st = h.status;
  const ms = $('#mstatus'); ms.textContent = `周${h.weekday} · ${st.text}`; ms.className = 'pill ' + st.code; ms.title = st.detail || '';
  renderScan(h.scan);
  if (state.page !== 'home') return;
  renderIndices(h.indices);
  renderTurnover(h.turnover, h.breadth);
  renderBreadth(h.breadth);
  renderWatch(h.watch, h.alerts);
  renderBoardsMini(h.boards);
  renderRec(h.buy, h.scan);
  renderPot('#oppList', h.opp, 'opp', h.scan);
  renderPot('#riskList', h.risk, 'risk', h.scan);
  state.firstHome = false;
}

function renderIndices(list) {
  const box = $('#indexCards');
  if (!box.children.length) {
    box.innerHTML = list.map(x => `<div class="card idx" data-sym="${esc(x.symbol)}"><div class="nm"><span>${esc(x.name)}</span><span class="lbl">${esc(x.symbol.slice(2))}</span></div>
      <div class="px num"></div><div class="ch num"></div><div class="am"></div><div class="spark" id="sp_${esc(x.symbol)}"></div></div>`).join('');
    $$('.idx').forEach(el => el.onclick = () => openDetail(el.dataset.sym));
    loadSparks();
  }
  list.forEach(x => {
    const el = box.querySelector(`[data-sym="${esc(x.symbol)}"]`); if (!el) return;
    el.className = 'card idx ' + cls(x.pct);
    el.querySelector('.px').innerHTML = `<span class="${cls(x.pct)}">${f2(x.price)}</span>`;
    el.querySelector('.ch').innerHTML = `<span class="${cls(x.pct)}">${sign(x.chg)}${f2(x.chg)}</span><span class="${cls(x.pct)}">${pct(x.pct)}</span>`;
    el.querySelector('.am').textContent = `成交 ${yi(x.amount)}  ·  高 ${f2(x.high)}  低 ${f2(x.low)}`;
  });
}

async function loadSparks() {
  for (const el of $$('.idx')) {
    const sym = el.dataset.sym;
    try {
      const d = await api('/api/minline?symbol=' + sym);
      const pts = d.points || []; const pre = d.pre;
      const last = pts.length ? pts[pts.length - 1].price : pre;
      const col = last >= pre ? C.up : C.dn;
      const vals = pts.map(p => p.price);
      const mn = Math.min(pre, ...vals), mx = Math.max(pre, ...vals);
      chart('sp_' + sym).setOption({
        animation: false, grid: { left: 0, right: 0, top: 4, bottom: 2 },
        xAxis: { type: 'category', show: false, data: pts.map(p => p.t), boundaryGap: false, max: 240 },
        yAxis: { type: 'value', show: false, min: mn - (mx - mn) * .05, max: mx + (mx - mn) * .05 },
        series: [{ type: 'line', data: vals, showSymbol: false, lineStyle: { width: 1.5, color: col },
          areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: col + '55' }, { offset: 1, color: col + '00' }]) },
          markLine: { silent: true, symbol: 'none', label: { show: false }, lineStyle: { color: '#56627f', type: 'dashed', width: 1 }, data: [{ yAxis: pre }] } }]
      });
    } catch (e) { }
  }
}

function renderTurnover(tv, br) {
  const amt = br && br.amount;
  $('#tvAmt').innerHTML = `<span class="num">${amt ? (amt / 1e8).toFixed(0) : '--'}</span><small style="font-size:14px;color:#9aa7c2"> 亿</small>`;
  if (!tv || !tv.mode) { $('#tvSub').textContent = '数据加载中'; return; }
  const live = tv.mode === 'live';
  $('#tvSub').textContent = live ? `截至 ${tv.at} · 对比 ${tv.prev_date.slice(5)} 同时段` : `${tv.cur_date} 全天 · 对比 ${tv.prev_date.slice(5)}`;
  const diff = tv.diff;
  $('#tvDiff').innerHTML = `<span class="${cls(diff)} num">${diff > 0 ? '放量 ' : '缩量 '}${(Math.abs(diff) / 1e8).toFixed(0)}亿</span>`;
  $('#tvDiffLbl').textContent = live ? `昨日同时段 ${yiN(tv.prev_same)}亿 (${pct((tv.amount / tv.prev_same - 1) * 100, 1)})` : `昨日全天 ${yiN(tv.prev_full)}亿`;
  $('#tvPred').innerHTML = `<span class="num">${yiN(tv.predict)}</span><small style="font-size:12px"> 亿</small>`;
  $('#tvPredLbl').textContent = live ? `预测全天 · 较昨日 ${pct((tv.predict / tv.prev_full - 1) * 100, 1)}` : '全天成交额';
  const cv = tv.curve || {};
  const times = (cv.prev || []).map(x => x[0]);
  chart('tvChart').setOption({
    animation: false,
    grid: { left: 40, right: 8, top: 22, bottom: 20 },
    legend: { right: 0, top: 0, textStyle: { color: C.tx2, fontSize: 11 }, itemWidth: 14, itemHeight: 3, data: ['今日', '昨日'] },
    tooltip: { trigger: 'axis', backgroundColor: '#17213a', borderColor: '#2b3b5e', textStyle: { color: '#e6ebf5' }, valueFormatter: v => v == null ? '--' : v + ' 亿' },
    xAxis: { type: 'category', data: times, axisLine: { lineStyle: { color: C.grid } }, axisLabel: { color: C.tx3, fontSize: 10, interval: 11 }, axisTick: { show: false } },
    yAxis: { type: 'value', splitLine: { lineStyle: { color: C.grid } }, axisLabel: { color: C.tx3, fontSize: 10 } },
    series: [
      { name: '昨日', type: 'line', data: (cv.prev || []).map(x => x[1]), showSymbol: false, lineStyle: { width: 1.5, color: '#6b7aa0', type: 'dashed' } },
      { name: '今日', type: 'line', data: (cv.today || []).map(x => x[1]), showSymbol: false, lineStyle: { width: 2.2, color: C.gold },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(245,176,65,.3)' }, { offset: 1, color: 'rgba(245,176,65,0)' }]) } }
    ]
  });
}

function renderBreadth(b) {
  if (!b || b.error) return;
  $('#brUp').textContent = b.up; $('#brDown').textContent = b.down; $('#brZt').textContent = b.limit_up; $('#brDt').textContent = b.limit_down; $('#brFlat').textContent = b.flat;
  const t = b.up + b.down + b.flat || 1;
  $('#brBarU').style.width = (b.up / t * 100) + '%'; $('#brBarF').style.width = (b.flat / t * 100) + '%'; $('#brBarD').style.width = (b.down / t * 100) + '%';
  $('#brSub').textContent = `共 ${b.total} 只 · 上涨占比 ${(b.up / t * 100).toFixed(0)}%`;
  const colorOf = k => ({ limit_down: '#0e9f69', down: C.dn, flat: '#6b7aa0', up: C.up, limit_up: '#ff2a3a' }[k]);
  chart('distChart').setOption({
    animation: state.firstHome,
    grid: { left: 4, right: 4, top: 20, bottom: 30 },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, backgroundColor: '#17213a', borderColor: '#2b3b5e', textStyle: { color: '#e6ebf5' } },
    xAxis: { type: 'category', data: b.dist.map(d => d.label), axisLabel: { color: C.tx2, fontSize: 10, interval: 0, lineHeight: 12, formatter: v => v.replace(/%/g, '').replace('~', '~\n') }, axisLine: { lineStyle: { color: C.grid } }, axisTick: { show: false } },
    yAxis: { type: 'value', show: false },
    series: [{ type: 'bar', barWidth: '62%', data: b.dist.map(d => ({ value: d.count, itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: colorOf(d.kind) }, { offset: 1, color: colorOf(d.kind) + '66' }]), borderRadius: [4, 4, 0, 0] } })),
      label: { show: true, position: 'top', color: '#cfd7ea', fontSize: 10, formatter: p => p.value || '' } }]
  });
}

function renderWatch(watch, alerts) {
  const closed = !(state.home && state.home.status && state.home.status.trading);
  $('#watchList').innerHTML = (watch || []).map(w => {
    const r = w.r15 || 0; const width = Math.min(100, r / 3 * 100);
    const mcls = w.level === 'bull' || w.level === 'bull_soft' ? 'hot' : w.level === 'bear' || w.level === 'bear_soft' ? 'cold' : '';
    return `<div class="wrow ${esc(w.level)}" data-sym="${esc(w.symbol)}" title="近15分钟量比 ${f2(r)}×，全天累计量比 ${f2(w.cum_ratio)}×">
      <span class="nm">${esc(w.name)}</span><span class="${cls(w.pct)} num">${pct(w.pct)}</span>
      <div><div class="meter ${mcls}"><i style="width:${width}%"></i></div><div class="lbl">${closed ? (w.cum_ratio ? '已收盘 · 全天 ' + f2(w.cum_ratio) + '×' : '已收盘') : `15分 ${f2(r)}× · 全天 ${f2(w.cum_ratio)}×`}</div></div>
      <span class="st st-${esc(w.level)}">${esc(closed && w.state === '监控中' ? '休市' : w.state)}</span></div>`;
  }).join('');
  $$('#watchList .wrow').forEach(el => el.onclick = () => openDetail(el.dataset.sym));
  const log = $('#alertLog');
  if (!alerts || !alerts.length) log.innerHTML = '<div class="empty">今日暂无放量主力信号，系统每分钟检测一次</div>';
  else log.innerHTML = alerts.map(a => `<div class="it"><span class="t">${esc(a.date.slice(5))} ${esc(a.time)}</span><span class="${a.level === 'bull' ? 'up' : 'down'}"><b>${esc(a.name)}</b> ${esc(a.text)}</span></div>`).join('');
  (alerts || []).forEach(a => {
    if (!state.seenAlerts.has(a.id)) {
      state.seenAlerts.add(a.id);
      if (!state.firstHome && Date.now() / 1000 - a.ts < 600) toast(`${a.name} · ${a.text}`, a.detail, a.level, () => openDetail(a.symbol));
    }
  });
}

function boardItem(b, maxAbs) {
  const w = Math.min(100, Math.abs(b.pct) / (maxAbs || 1) * 100);
  return `<div class="bk" data-id="${esc(b.id)}" data-name="${esc(b.name)}"><i class="bar" style="width:${w}%;background:${b.pct >= 0 ? C.up : C.dn}"></i>
    <span class="n">${esc(b.name)}</span><span class="p ${cls(b.pct)} num">${pct(b.pct)}</span>
    <span class="l">领涨 ${esc(b.lead_name || '--')} <span class="${cls(b.lead_pct)}">${pct(b.lead_pct)}</span> · 成交 ${yi(b.amount)}</span></div>`;
}
function renderBoardsMini(bs) {
  const d = (bs || {})[state.bkKind] || { hot: [], cold: [] };
  const mx = Math.max(...d.hot.map(b => Math.abs(b.pct)), ...d.cold.map(b => Math.abs(b.pct)), 0.01);
  $('#bkHot').innerHTML = d.hot.map(b => boardItem(b, mx)).join('');
  $('#bkCold').innerHTML = d.cold.map(b => boardItem(b, mx)).join('');
  $$('#bkHot .bk,#bkCold .bk').forEach(el => el.onclick = () => { go('boards'); setTimeout(() => loadBoardMembers(el.dataset.id, el.dataset.name), 200); });
}
$$('#bkSeg a').forEach(a => a.onclick = () => { $$('#bkSeg a').forEach(x => x.classList.toggle('on', x === a)); state.bkKind = a.dataset.k; state.home && renderBoardsMini(state.home.boards); });

function renderRec(rows, sc) {
  const box = $('#recList');
  $('#recSub').textContent = sc.finished ? `基于 ${sc.stock_count} 只个股综合评分` : '';
  if (!rows || !rows.length) { box.innerHTML = `<div class="empty-big" style="grid-column:1/3">${sc.status === 'running' ? '正在进行全市场分析…<br><small>' + esc(sc.msg) + '</small>' : '暂无数据，点击「立即分析」'}</div>`; return; }
  box.innerHTML = rows.map((x, i) => `<div class="ri" data-sym="${esc(x.symbol)}"><span class="rk">${i + 1}</span>
    <div class="nm"><b>${esc(x.name)} <span>${esc(x.code)}</span></b><span class="ph">${(x.phases || []).slice(0, 2).join(' · ') || esc(x.industry || '')}</span></div>
    <span class="${cls(x.pct)} num" style="text-align:right">${pct(x.pct)}</span><span class="score ${scoreCls(x.score)}">${f2(x.score, 1)}</span></div>`).join('');
  $$('#recList .ri').forEach(el => el.onclick = () => openDetail(el.dataset.sym));
}

function whyText(x, k) {
  return (x[k + '_why'] || []).filter(w => w.pts > 0).sort((a, b) => b.pts - a.pts).map(w => w.text).join('；');
}
function renderPot(sel, rows, k, sc) {
  const box = $(sel); if (!box) return;
  if (!rows || !rows.length) { box.innerHTML = `<div class="empty-big">${sc.status === 'running' ? '正在进行全市场分析…' : '暂无符合条件的标的'}</div>`; return; }
  box.innerHTML = rows.map((x, i) => `<div class="pi" data-sym="${esc(x.symbol)}"><span class="rk">${i + 1}</span>
    <div class="nm"><b>${esc(x.name)}</b><span>${esc(x.code)}</span></div>
    <span class="why" title="${esc(whyText(x, k))}">${esc((x[k + '_tags'] || []).slice(0, 3).join(' · ') || whyText(x, k))}</span>
    <span class="${cls(x.pct)} num" style="text-align:right">${pct(x.pct)}</span>
    <span class="score ${k === 'opp' ? scoreCls(x.opp + 10) : 'srisk'}" style="${k === 'risk' ? 'background:#7a2a2a;color:#ffd6d6' : ''}">${f2(x[k], 0)}</span></div>`).join('');
  box.querySelectorAll('.pi').forEach(el => el.onclick = () => openDetail(el.dataset.sym));
}

/* ===================== 扫描状态 ===================== */
function renderScan(sc) {
  if (!sc) return;
  $('#scanDot').className = 'dot ' + sc.status;
  $('#scanMsg').textContent = sc.status === 'running' ? sc.msg : sc.status === 'done' ? `分析完成 · ${sc.stock_count} 只个股 + ${sc.etf_count} 只ETF · 用时 ${sc.duration}s` : sc.msg;
  const p = sc.status === 'running' ? (sc.total ? sc.progress / sc.total * 100 : 5) : sc.status === 'done' ? 100 : 0;
  $('#scanProg').style.width = p + '%';
  const fin = sc.finished ? new Date(sc.finished * 1000).toLocaleTimeString('zh-CN', { hour12: false }) : '--';
  const nxt = sc.next_at && sc.next_at * 1000 > Date.now() ? new Date(sc.next_at * 1000).toLocaleTimeString('zh-CN', { hour12: false, hour: '2-digit', minute: '2-digit' }) : '--';
  $('#scanMeta').textContent = `上次分析 ${fin} · 下次自动 ${state.home && state.home.status.trading ? nxt : '收盘后暂停'}`;
  $('#btnScan').disabled = sc.status === 'running';
  if (state.lastScanFinished && sc.finished && sc.finished !== state.lastScanFinished && sc.status === 'done') {
    if (['buy', 'sell', 'etf', 'opp', 'risk'].includes(state.page)) loadRank();
    if (state.page === 'lhb') loadLhb();
  }
  state.lastScanFinished = sc.finished || state.lastScanFinished || -1;
}
$('#btnScan').onclick = async () => { const r = await api('/api/scan', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); renderScan(r.scan); toast('已开始全市场分析', '完成后榜单将自动刷新'); };
async function pollScan() { try { const r = await api('/api/scan'); renderScan(r.scan); } catch (e) { } }

/* ===================== 排行 ===================== */
const PHASES = {
  buy: ['主力吸筹', '主力介入', '主力接力', '拉升阶段', '突破压力位', '回踩', '反弹', '触及支撑位'],
  sell: ['主力派筹', '主力离场', '下跌阶段', '跌破支撑位', '触及压力位'],
};
PHASES.etf_buy = PHASES.buy; PHASES.etf_sell = PHASES.sell;
PHASES.opp = PHASES.etf_opp = ['深度低位', '贴近低点', '低波动', '底部收敛', '地量', '假跌破', '低位金叉', '止跌K线', '底背离'];
PHASES.risk = PHASES.etf_risk = ['严重超买', '超买回落', '高位死叉', '看跌吞没', '破MA10', '跳空低开', '顶背离', '量价背离', '放量滞涨', '派发', '长上影'];
const posBar = p => `<span class="pbar lo"><i style="width:${Math.max(4, Math.min(100, (p || 0) * 100))}%"></i></span>${f2((p || 0) * 100, 0)}%`;
const POT_COLS = k => [
  { k: 'rank', t: '#', l: 1, f: (x, i) => i + 1 },
  { k: 'name', t: '名称', l: 1, f: x => `<span class="nm"><b>${esc(x.name)}</b><span>${esc(x.code)}</span></span>` },
  { k, t: k === 'opp' ? '机会分' : '风险分', f: x => `<span class="score ${k === 'opp' ? scoreCls(x.opp + 10) : ''}" style="${k === 'risk' ? 'background:#7a2a2a;color:#ffd6d6' : ''}">${f2(x[k], 0)}</span>` },
  { k: 'price', t: '现价', f: x => `<span class="num">${f2(x.price, x.kind === 'etf' ? 3 : 2)}</span>` },
  { k: 'pct', t: '涨跌幅', f: x => `<span class="${cls(x.pct)} num">${pct(x.pct)}</span>` },
  { k: 'hist', t: '历史同分段', f: x => { const c = (state.calib || []).find(c => x[k] >= c[0] && x[k] < c[1]); return c ? `<span class="${k === 'opp' ? 'up' : 'down'}" title="回测：未来20日相对同期平均超额 ${c[2] > 0 ? '+' : ''}${c[2]}%">${k === 'opp' ? '跑赢' : '跑输'} ${k === 'opp' ? c[3] : (100 - c[3]).toFixed(1)}%</span>` : '--'; } },
  { k: 'pos120', t: '120日位置', f: x => posBar(x.pos120) },
  k === 'opp' ? { k: 'dd_hi', t: '距年内高点', f: x => `<span class="down">${pct(x.dd_hi, 0)}</span>` }
              : { k: 'bias60', t: '偏离60日线', f: x => `<span class="up">${sign(x.bias60)}${f2(x.bias60, 0)}%</span>` },
  k === 'opp' ? { k: 'upside', t: '修复空间', f: x => `<span class="up" title="至60日线或120日高点">${sign(x.upside)}${f2(x.upside, 0)}%</span>` }
              : { k: 'downside', t: '回落至20日线', f: x => `<span class="down">${f2(x.downside, 1)}%</span>` },
  { k: 'g20', t: '20日涨幅', f: x => `<span class="${cls(x.g20)}">${pct(x.g20, 1)}</span>` },
  { k: 'atr_p', t: '波动(ATR)', f: x => f2(x.atr_p, 1) + '%' },
  { k: k + '_tags', t: '信号', l: 1, f: x => tagsHtml((x[k + '_tags'] || []).slice(0, 3)) },
  { k: 'why', t: '理由', l: 1, f: x => `<span class="why-cell" title="${esc(whyText(x, k))}">${esc(whyText(x, k))}</span>` },
  { k: 'industry', t: '行业', l: 1, f: x => `<span class="lbl">${esc(x.industry || '')}</span>` },
];
const RANK_COLS0 = [
  { k: 'rank', t: '#', l: 1, f: (x, i) => i + 1 },
  { k: 'name', t: '名称', l: 1, f: x => `<span class="nm"><b>${esc(x.name)}</b><span>${esc(x.code)}</span></span>` },
  { k: 'score', t: '评分', f: x => `<span class="score ${scoreCls(x.score)}">${f2(x.score, 1)}</span>` },
  { k: 'price', t: '现价', f: x => `<span class="num">${f2(x.price, x.kind === 'etf' ? 3 : 2)}</span>` },
  { k: 'pct', t: '涨跌幅', f: x => `<span class="${cls(x.pct)} num">${pct(x.pct)}</span>` },
  { k: 'phases', t: '主力 / 阶段', l: 1, f: x => tagsHtml(x.phases) },
  { k: 'vr', t: '量比', f: x => `<span class="${x.vr >= 2 ? 'gold' : ''} num">${f2(x.vr)}</span>` },
  { k: 'amount', t: '成交额', f: x => yi(x.amount) },
  { k: 'turnover', t: '换手', f: x => x.turnover == null ? '--' : f2(x.turnover) + '%' },
  { k: 'g20', t: '20日涨幅', f: x => `<span class="${cls(x.g20)}">${pct(x.g20, 1)}</span>` },
  { k: 'rsi6', t: 'RSI6', f: x => f2(x.rsi6, 0) },
  { k: 'support', t: '支撑', f: x => f2(x.support) },
  { k: 'resist', t: '压力', f: x => f2(x.resist) },
  { k: 'industry', t: '行业', l: 1, f: x => `<span class="lbl">${esc(x.industry || '')}</span>` },
];
async function loadRank() {
  const t = state.rankType;
  const titles = { buy: '推荐买入排行', sell: '卖出预警排行', etf_buy: 'ETF 精选（偏多）', etf_sell: 'ETF 偏空', opp: '潜在机会 · 个股', etf_opp: '潜在机会 · ETF', risk: '潜在风险 · 个股', etf_risk: '潜在风险 · ETF' };
  $('#rankTitle').textContent = titles[t];
  const chips = [['', '全部']].concat(PHASES[t].map(p => [p, p]));
  const pot = /opp|risk/.test(t);
  if (pot) chips.unshift(['@pswitch', t.startsWith('etf') ? '切换到个股 ›' : '切换到 ETF ›']);
  else if (t.startsWith('etf')) chips.unshift(['@switch', t === 'etf_buy' ? '切换到偏空 ›' : '切换到偏多 ›']);
  $('#phaseChips').innerHTML = chips.map(([k, n]) => `<a data-k="${k}" class="${k === state.phase ? 'on' : ''}">${n}</a>`).join('');
  $$('#phaseChips a').forEach(a => a.onclick = () => {
    if (a.dataset.k === '@pswitch') { state.rankType = state.rankType.startsWith('etf_') ? state.rankType.slice(4) : 'etf_' + state.rankType; state.phase = ''; state.sort = null; return loadRank(); }
    if (a.dataset.k === '@switch') { state.rankType = state.rankType === 'etf_buy' ? 'etf_sell' : 'etf_buy'; state.phase = ''; return loadRank(); }
    state.phase = a.dataset.k; loadRank();
  });
  const r = await api(`/api/rank?type=${t}&limit=200&phase=${encodeURIComponent(state.phase)}`);
  state.rankRows = r.rows; state.calib = r.calib;
  const note = $('#rankNote');
  if (pot) {
    const isO = t.endsWith('opp');
    const cal = (r.calib || []).filter(c => c[0] >= r.min_show).map(c => `${c[0]}${c[1] > 100 ? '+' : '-' + c[1]} 分：${isO ? '跑赢' : '跑输'}同期平均 <b>${isO ? c[3] : (100 - c[3]).toFixed(1)}%</b>，平均超额 <b>${c[2] > 0 ? '+' : ''}${c[2]}%</b>`).join('　|　');
    note.innerHTML = (isO
      ? `筛选<b>处于低位</b>（120日区间位置&lt;35% 或较年内高点回撤&gt;35%）且<b>止跌企稳、波动收敛、出现转折信号</b>的标的，列出 ≥${r.min_show} 分者。`
      : `筛选<b>处于高位且涨幅透支</b>（120日区间位置&gt;80% 且偏离60日线/60日涨幅过大）并<b>出现见顶反转信号</b>的标的，列出 ≥${r.min_show} 分者；持有者宜警惕回撤。`)
      + (cal ? `<br>历史回测（${t.startsWith('etf') ? '全部ETF' : '全市场个股'}日K，未来20个交易日，相对同期平均）：${cal}` : '')
      + '<br><span style="color:var(--tx3)">概率统计非保证，回测样本期较短（约半年），仅供参考，不构成投资建议。</span>';
    note.style.display = '';
  } else note.style.display = 'none';
  $('#rankSub').textContent = r.scan.finished ? `共 ${r.rows.length} 条 · 更新于 ${new Date(r.scan.finished * 1000).toLocaleTimeString('zh-CN', { hour12: false })}` : '分析中，请稍候…';
  drawRank();
}
function drawRank() {
  const t = state.rankType, RANK_COLS = /opp|risk/.test(t) ? POT_COLS(t.endsWith('opp') ? 'opp' : 'risk') : RANK_COLS0;
  let rows = state.rankRows.slice();
  if (state.sort) { const { k, d } = state.sort; rows.sort((a, b) => (nz(a[k]) > nz(b[k]) ? 1 : -1) * d); }
  const tb = $('#rankTable');
  tb.innerHTML = `<thead><tr>${RANK_COLS.map(c => `<th class="${c.l ? 'l' : ''}" data-k="${c.k}">${c.t}${state.sort && state.sort.k === c.k ? `<span class="arr">${state.sort.d > 0 ? '▲' : '▼'}</span>` : ''}</th>`).join('')}</tr></thead>
  <tbody>${rows.length ? rows.map((x, i) => `<tr data-sym="${esc(x.symbol)}">${RANK_COLS.map(c => `<td class="${c.l ? 'l' : ''}">${c.f(x, i)}</td>`).join('')}</tr>`).join('') : `<tr><td colspan="${RANK_COLS.length}" class="empty-big l" style="text-align:center">${state.home && state.home.scan.status === 'running' ? '正在分析全市场…' : (/risk/.test(state.rankType) ? '当前没有处于高位且出现反转信号的标的（这是好事）' : /opp/.test(state.rankType) ? '当前没有达到分数线的低位机会' : '暂无符合条件的标的')}</td></tr>`}</tbody>`;
  tb.querySelectorAll('th').forEach(th => th.onclick = () => {
    const k = th.dataset.k; if (['rank', 'phases', 'why', 'opp_tags', 'risk_tags'].includes(k)) return;
    state.sort = state.sort && state.sort.k === k ? { k, d: -state.sort.d } : { k, d: -1 }; drawRank();
  });
  tb.querySelectorAll('tbody tr[data-sym]').forEach(tr => tr.onclick = () => openDetail(tr.dataset.sym));
}

/* ===================== 龙虎榜 ===================== */
async function loadLhb() {
  const r = await api('/api/lhb');
  state.lhb = r; drawLhb();
}
function drawLhb() {
  const r = state.lhb; if (!r) return;
  $('#lhbSub').textContent = `${r.date} · ${r.rows.length} 只上榜`;
  const k = state.lhbSort;
  const rows = r.rows.slice().sort((a, b) => nz(b[k]) - nz(a[k]));
  $('#lhbTable').innerHTML = `<thead><tr><th class="l">#</th><th class="l">名称</th><th>收盘</th><th>涨跌幅</th><th>净买额</th><th>买入额</th><th>卖出额</th><th>净买占比</th><th>换手</th><th>评分</th><th class="l">主力/阶段</th><th class="l">上榜原因</th></tr></thead><tbody>` +
    rows.map((x, i) => `<tr data-sym="${esc(x.symbol)}"><td class="l">${i + 1}</td><td class="l nm"><b>${esc(x.name)}</b><span>${esc(x.code)}</span></td><td class="num">${f2(x.close)}</td>
    <td class="${cls(x.pct)} num">${pct(x.pct)}</td><td class="${cls(x.net)} num"><b>${yi(x.net)}</b></td><td class="up">${yi(x.buy)}</td><td class="down">${yi(x.sell)}</td>
    <td class="${cls(x.net_ratio)}">${pct(x.net_ratio)}</td><td>${f2(x.turnover)}%</td><td>${x.score == null ? '--' : `<span class="score ${scoreCls(x.score)}">${f2(x.score, 1)}</span>`}</td>
    <td class="l">${tagsHtml(x.phases)}</td><td class="l lbl" title="${esc(x.reasons)}" style="max-width:320px;overflow:hidden;text-overflow:ellipsis">${esc(x.explain || x.reasons)}</td></tr>`).join('') + '</tbody>';
  $$('#lhbTable tbody tr').forEach(tr => tr.onclick = () => openLhb(tr.dataset.sym, r.date));
}
$$('#lhbSeg a').forEach(a => a.onclick = () => { $$('#lhbSeg a').forEach(x => x.classList.toggle('on', x === a)); state.lhbSort = a.dataset.k; drawLhb(); });

/* ---------- 龙虎榜明细 ---------- */
const SEAT_KIND = { inst: ['机构', 'inst'], hk: ['北向', 'hk'], dept: ['营业部', 'dept'], other: ['其他', 'dept'] };
const shortSeat = n => String(n || '').replace(/股份有限公司|有限责任公司|有限公司/g, ' ').replace(/证券营业部$/, '营业部').replace(/\s+/g, ' ').trim();
const L = { sym: null, date: null, seq: 0 };
async function openLhb(sym, date) {
  L.sym = sym; L.date = date; const seq = ++L.seq;
  const row = ((state.lhb && state.lhb.rows) || []).find(x => x.symbol === sym);
  $('#lName').textContent = row ? row.name : sym; $('#lCode').textContent = row ? row.code : sym.slice(2);
  $('#lDate').textContent = date || ''; $('#lClose').textContent = row ? f2(row.close) : '--';
  $('#lPct').textContent = row ? pct(row.pct) : ''; $('#lPct').className = row ? cls(row.pct) : '';
  $('#lStats').innerHTML = ''; $('#lBody').innerHTML = '<div class="empty">席位明细加载中…</div>';
  $('#lhbd').classList.add('show'); $('#lBody').scrollTop = 0;
  let r;
  try { r = await api(`/api/lhb_detail?symbol=${encodeURIComponent(sym)}&date=${encodeURIComponent(date || '')}`); }
  catch (e) { if (seq === L.seq) $('#lBody').innerHTML = `<div class="empty">加载失败：${esc(e.message)}</div>`; return; }
  if (seq !== L.seq) return;
  drawLhbDetail(r);
}
function seatRows(list, side) {
  if (!list.length) return '<div class="empty sm">暂无数据</div>';
  const mx = Math.max(...list.map(x => side === 'buy' ? x.buy : x.sell), 1);
  return '<div class="seat hd"><i></i><div class="sn">席位</div><div class="sv">买入</div><div class="sv">卖出</div><div class="sv">净额</div></div>' + list.map((x, i) => {
    const k = SEAT_KIND[x.kind] || SEAT_KIND.dept, v = side === 'buy' ? x.buy : x.sell;
    return `<div class="seat"><i class="rk">${i + 1}</i>
      <div class="sn" title="${esc(x.name)}"><span class="sk ${k[1]}">${k[0]}</span>${esc(shortSeat(x.name))}
        <div class="sbar ${side}"><b style="width:${(v / mx * 100).toFixed(1)}%"></b></div></div>
      <div class="sv"><em>买</em><span class="up">${yi(x.buy)}</span></div>
      <div class="sv"><em>卖</em><span class="down">${yi(x.sell)}</span></div>
      <div class="sv"><em>净</em><b class="${cls(x.net)}">${yi(x.net)}</b></div></div>`;
  }).join('');
}
function drawLhbDetail(r) {
  const row = r.row, h0 = (r.history || []).find(x => x.date === r.date);
  const base = row || h0;
  const nm = (row && row.name) || ((r.history || [])[0] || {}).name;
  if (nm) $('#lName').textContent = nm;
  $('#lCode').textContent = r.code; $('#lDate').textContent = r.date;
  if (base) {
    $('#lClose').textContent = f2(base.close); $('#lPct').textContent = pct(base.pct); $('#lPct').className = cls(base.pct);
  }
  const st = [];
  if (row) st.push(['龙虎榜净买', `<em class="${cls(row.net)}">${yi(row.net)}</em>`], ['买入总额', `<em class="up">${yi(row.buy)}</em>`],
    ['卖出总额', `<em class="down">${yi(row.sell)}</em>`], ['净买占比', `<em class="${cls(row.net_ratio)}">${pct(row.net_ratio)}</em>`],
    ['换手', `<em>${f2(row.turnover)}%</em>`], ['成交额', `<em>${yi(row.amount)}</em>`]);
  else if (h0) st.push(['龙虎榜净买', `<em class="${cls(h0.net)}">${yi(h0.net)}</em>`], ['买入总额', `<em class="up">${yi(h0.buy)}</em>`],
    ['卖出总额', `<em class="down">${yi(h0.sell)}</em>`], ['换手', `<em>${f2(h0.turnover)}%</em>`], ['成交额', `<em>${yi(h0.amount)}</em>`]);
  $('#lStats').innerHTML = st.map(([a, b]) => `<div>${a}${b}</div>`).join('');

  let html = '';
  const ex = (row && row.explain) || (h0 && h0.explain);
  if (ex || r.score != null || (r.phases || []).length) {
    html += `<div class="l-sum">${ex ? `<div class="l-ex">📌 ${esc(ex)}</div>` : ''}
      ${r.score != null ? `<span class="score ${scoreCls(r.score)}">综合评分 ${f2(r.score, 1)}</span>` : ''}${tagsHtml(r.phases)}</div>`;
  }
  if (!(r.groups || []).length) {
    html += `<div class="empty">该日席位明细暂未公布（交易所通常在收盘后 17:00~20:00 陆续披露），稍后再试。</div>`;
  }
  for (const g of r.groups || []) {
    const t = g.total;
    const chips = [
      ['前五席位合计净买', t.net], ['机构净买', t.inst], ['北向净买', t.hk], ['营业部净买', t.dept],
    ].map(([a, v]) => `<span class="chip">${a}<b class="${cls(v)}">${yi(v)}</b></span>`).join('') +
      ((t.inst_n_buy || t.inst_n_sell) ? `<span class="chip">机构席位<b>${t.inst_n_buy} 买 / ${t.inst_n_sell} 卖</b></span>` : '');
    html += `<section class="l-grp"><div class="l-reason">${esc(g.reason || '上榜')}</div><div class="chips">${chips}</div>
      <div class="l-cols"><div class="l-col"><div class="l-ct up">买入金额最大的前 5 名</div>${seatRows(g.buy, 'buy')}</div>
      <div class="l-col"><div class="l-ct down">卖出金额最大的前 5 名</div>${seatRows(g.sell, 'sell')}</div></div></section>`;
  }
  const hs = r.history || [];
  if (hs.length) {
    const wins = hs.filter(x => x.d1 != null), up1 = wins.filter(x => x.d1 > 0).length;
    html += `<section class="l-grp"><div class="l-reason">近半年上榜记录 <span class="sub">${hs.length} 条${wins.length ? ` · 次日上涨 ${up1}/${wins.length}` : ''}</span></div>
      <div class="tablewrap"><table class="tbl l-hist"><thead><tr><th class="l">日期</th><th class="l c-rs">上榜原因</th><th>涨跌幅</th><th>龙虎榜净买</th><th>次日</th><th>5日后</th><th class="c-10">10日后</th></tr></thead><tbody>${hs.map(x => `<tr class="${x.date === r.date ? 'cur' : ''}"><td class="l">${esc(x.date.slice(2))}<div class="rs">${esc(x.reason)}</div></td><td class="l lbl c-rs">${esc(x.reason)}</td>
      <td class="${cls(x.pct)}">${pct(x.pct)}</td><td class="${cls(x.net)}">${yi(x.net)}</td><td class="${cls(x.d1)}">${pct(x.d1)}</td><td class="${cls(x.d5)}">${pct(x.d5)}</td><td class="${cls(x.d10)} c-10">${pct(x.d10)}</td></tr>`).join('')}</tbody></table></div>
      <p class="hint">“次日/5日后/10日后”为上榜后复权收盘涨跌幅，仅供复盘参考，不构成投资建议。</p></section>`;
  }
  $('#lBody').innerHTML = html;
}
function closeLhb() { $('#lhbd').classList.remove('show'); L.seq++; }
$('#lClose_').onclick = closeLhb;
$('#lKline').onclick = () => { if (L.sym) openDetail(L.sym); };
$('#lhbd').addEventListener('click', e => { if (e.target.id === 'lhbd') closeLhb(); });

/* ===================== 板块 ===================== */
async function loadBoards() {
  const r = await api('/api/boards?kind=' + state.bkKind2);
  $('#bkTable').innerHTML = `<thead><tr><th class="l">板块</th><th>涨跌幅</th><th>成交额</th><th class="l">领涨股</th><th>领涨涨幅</th></tr></thead><tbody>` +
    r.rows.map(b => `<tr data-id="${esc(b.id)}" data-name="${esc(b.name)}"><td class="l"><b>${esc(b.name)}</b></td><td class="${cls(b.pct)} num">${pct(b.pct)}</td><td>${yi(b.amount)}</td><td class="l">${esc(b.lead_name || '')}</td><td class="${cls(b.lead_pct)}">${pct(b.lead_pct)}</td></tr>`).join('') + '</tbody>';
  $$('#bkTable tbody tr').forEach(tr => tr.onclick = () => { $$('#bkTable tr').forEach(x => x.classList.remove('sel')); tr.classList.add('sel'); loadBoardMembers(tr.dataset.id, tr.dataset.name); });
  if (!state.bmLoaded && r.rows.length) loadBoardMembers(r.rows[0].id, r.rows[0].name);
}
async function loadBoardMembers(id, name) {
  state.bmLoaded = true;
  $('#bmTitle').textContent = name + ' · 成分股';
  $('#bmTable').innerHTML = '<tbody><tr><td class="empty-big">加载中…</td></tr></tbody>';
  const r = await api('/api/board?id=' + encodeURIComponent(id));
  const rows = r.rows.sort((a, b) => b.pct - a.pct);
  $('#bmTable').innerHTML = `<thead><tr><th class="l">名称</th><th>现价</th><th>涨跌幅</th><th>成交额</th><th>换手</th><th>评分</th><th class="l">主力/阶段</th></tr></thead><tbody>` +
    rows.map(x => `<tr data-sym="${esc(x.symbol)}"><td class="l nm"><b>${esc(x.name)}</b><span>${esc(x.code)}</span></td><td class="num">${f2(x.price)}</td><td class="${cls(x.pct)} num">${pct(x.pct)}</td><td>${yi(x.amount)}</td><td>${f2(x.turnover)}%</td>
    <td>${x.score == null ? '--' : `<span class="score ${scoreCls(x.score)}">${f2(x.score, 1)}</span>`}</td><td class="l">${tagsHtml(x.phases)}</td></tr>`).join('') + '</tbody>';
  $$('#bmTable tbody tr').forEach(tr => tr.onclick = () => openDetail(tr.dataset.sym));
}
$$('#bkSeg2 a').forEach(a => a.onclick = () => { $$('#bkSeg2 a').forEach(x => x.classList.toggle('on', x === a)); state.bkKind2 = a.dataset.k; state.bmLoaded = false; loadBoards(); });

/* ===================== 搜索 ===================== */
let sTimer = null, sSel = -1;
$('#q').addEventListener('input', () => { clearTimeout(sTimer); sTimer = setTimeout(doSearch, 180); });
$('#q').addEventListener('focus', () => { if ($('#q').value.trim()) doSearch(); });
$('#q').addEventListener('keydown', e => {
  const items = $$('#sugg a'); if (!items.length) return;
  if (e.key === 'ArrowDown') { sSel = Math.min(items.length - 1, sSel + 1); e.preventDefault(); }
  else if (e.key === 'ArrowUp') { sSel = Math.max(0, sSel - 1); e.preventDefault(); }
  else if (e.key === 'Enter') { (items[Math.max(0, sSel)]).click(); return; }
  else if (e.key === 'Escape') { $('#sugg').classList.remove('show'); return; }
  items.forEach((a, i) => a.classList.toggle('sel', i === sSel));
});
document.addEventListener('click', e => { if (!e.target.closest('.search')) $('#sugg').classList.remove('show'); });
async function doSearch() {
  const q = $('#q').value.trim(); if (!q) { $('#sugg').classList.remove('show'); return; }
  const r = await api('/api/search?q=' + encodeURIComponent(q));
  sSel = -1;
  const kindName = { stock: '股票', etf: 'ETF', index: '指数' };
  $('#sugg').innerHTML = r.rows.length ? r.rows.map(x => `<a data-sym="${esc(x.symbol)}"><span class="c">${esc(x.code)}</span><span class="n">${esc(x.name)}</span>
    ${x.pct != null ? `<span class="${cls(x.pct)} num">${pct(x.pct)}</span>` : ''}${x.score != null ? `<span class="score ${scoreCls(x.score)}">${f2(x.score, 0)}</span>` : ''}<span class="k">${kindName[x.kind] || '证券'}</span></a>`).join('') : '<a><span class="n lbl">无匹配结果</span></a>';
  $('#sugg').classList.add('show');
  $$('#sugg a[data-sym]').forEach(a => a.onclick = () => { $('#sugg').classList.remove('show'); $('#q').value = ''; openDetail(a.dataset.sym); });
}

/* ===================== 个股详情 ===================== */
const D = { sym: null, per: 'min', timer: null, data: null };
async function openDetail(sym) {
  D.sym = sym; D.per = 'min';
  $$('#perSeg a').forEach(a => a.classList.toggle('on', a.dataset.p === 'min'));
  $('#detail').classList.add('show');
  $('#dName').textContent = '加载中…'; $('#dCode').textContent = sym; $('#dSignals').innerHTML = ''; $('#dPhases').innerHTML = ''; $('#dParts').innerHTML = ''; $('#dSR').innerHTML = ''; $('#dBook').innerHTML = '';
  chart('dChart').clear();
  setTimeout(() => chart('dChart').resize(), 50);
  loadDetail(true); drawPeriod();
  clearInterval(D.timer);
  D.timer = setInterval(() => { if (!$('#detail').classList.contains('show')) return clearInterval(D.timer); if (state.home && state.home.status.trading) { loadDetail(false); if (D.per === 'min' || /^\d+$/.test(D.per)) drawPeriod(true); } }, 10000);
}
function closeDetail() { $('#detail').classList.remove('show'); clearInterval(D.timer); }
$('#dClose').onclick = closeDetail;
window.eagleBack = () => {
  if ($('#sugg').classList.contains('show')) { $('#sugg').classList.remove('show'); return true; }
  if ($('#settings').classList.contains('show')) { $('#settings').classList.remove('show'); return true; }
  if ($('#detail').classList.contains('show')) { closeDetail(); return true; }
  if ($('#lhbd').classList.contains('show')) { closeLhb(); return true; }
  if (state.page !== 'home') { go('home'); window.scrollTo(0, 0); return true; }
  return false;
};
$('#detail').addEventListener('click', e => { if (e.target.id === 'detail') closeDetail(); });
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  if ($('#settings').classList.contains('show')) $('#settings').classList.remove('show');
  else if ($('#detail').classList.contains('show')) closeDetail();
  else if ($('#lhbd').classList.contains('show')) closeLhb();
});
$$('#perSeg a').forEach(a => a.onclick = () => { $$('#perSeg a').forEach(x => x.classList.toggle('on', x === a)); D.per = a.dataset.p; drawPeriod(); });

async function loadDetail(full) {
  const sym = D.sym;
  let r; try { r = await api('/api/stock?symbol=' + sym); } catch (e) { $('#dName').textContent = '加载失败'; toast('加载失败', e.message, 'bear'); return; }
  if (sym !== D.sym) return;
  D.data = r;
  const q = r.quote, a = r.analysis;
  const dp = q.kind === 'etf' ? 3 : 2;
  $('#dName').textContent = q.name; $('#dCode').textContent = sym.toUpperCase();
  $('#dInd').textContent = q.kind === 'index' ? '指数' : q.kind === 'etf' ? 'ETF' : (q.industry || 'A股'); 
  $('#dPrice').innerHTML = `<span class="${cls(q.pct)} num">${f2(q.price, dp)}</span>`;
  $('#dChg').innerHTML = `<span class="${cls(q.pct)} num">${sign(q.chg)}${f2(q.chg, dp)}  ${pct(q.pct)}</span>${q.limit === 1 ? ' <span class="tg bull">涨停</span>' : q.limit === -1 ? ' <span class="tg bear">跌停</span>' : ''}`;
  const S = [['今开', f2(q.open, dp)], ['最高', `<span class="up">${f2(q.high, dp)}</span>`], ['最低', `<span class="down">${f2(q.low, dp)}</span>`], ['昨收', f2(q.pre, dp)],
    ['成交额', yi(q.amount)], ['成交量', yi(q.vol / 100) + '手']];
  if (q.kind !== 'index') S.push(['换手', q.turnover != null ? f2(q.turnover) + '%' : '--'], ['市盈', f2(q.pe)], ['市净', f2(q.pb)], ['总市值', yi(q.mktcap)], ['流通值', yi(q.nmc)], ['量比', a ? f2(a.vr) : '--']);
  $('#dStats').innerHTML = S.map(([k, v]) => `<span>${k}<em>${v}</em></span>`).join('');
  if (!a) { $('#dVerdict').innerHTML = '<span class="lbl">历史数据不足，无法评分</span>'; chart('gauge').clear(); return; }
  const [vt, vc] = verdict(a.score);
  chart('gauge').setOption({
    series: [{ type: 'gauge', startAngle: 210, endAngle: -30, min: 0, max: 100, radius: '95%', center: ['50%', '58%'], progress: { show: true, width: 12, roundCap: true, itemStyle: { color: vc } },
      axisLine: { roundCap: true, lineStyle: { width: 12, color: [[1, '#1d2843']] } }, axisTick: { show: false }, splitLine: { show: false }, axisLabel: { show: false }, pointer: { show: false }, anchor: { show: false },
      title: { offsetCenter: [0, '32%'], color: C.tx3, fontSize: 11 }, detail: { valueAnimation: true, offsetCenter: [0, '-2%'], fontSize: 34, fontWeight: 700, color: vc, formatter: v => v.toFixed(1) },
      data: [{ value: a.score, name: '综合评分' }] }]
  });
  $('#dVerdict').innerHTML = `<span style="color:${vc}">${vt}</span>`;
  const PN = { trend: '趋势', momentum: '动量', volume: '量能/资金', pattern: 'K线形态', position: '位置/空间' };
  $('#dParts').innerHTML = Object.entries(a.parts).map(([k, v]) => `<div class="p"><span>${PN[k] || k}</span><div class="bar"><i style="width:${v}%;background:${v >= 50 ? 'linear-gradient(90deg,#ff8a3d,#ff4d5a)' : 'linear-gradient(90deg,#16c784,#3ddc97)'}"></i></div><span class="v">${f2(v, 0)}</span></div>`).join('');
  $('#dPhases').innerHTML = (a.phases || []).length ? a.phases.map(t => `<span class="tg ${tagCls(t)}">${esc(t)}</span>`).join('') : '<span class="tg">无明显主力/阶段特征</span>';
  $('#dSR').innerHTML = `<div><span>压力位</span><b class="up num">${f2(a.resist, dp)}</b><span>${pct((a.resist / q.price - 1) * 100, 1)}</span></div><div><span>支撑位</span><b class="down num">${f2(a.support, dp)}</b><span>${pct((a.support / q.price - 1) * 100, 1)}</span></div>
    <div><span>量比 / 量能Z</span><b class="num">${f2(a.vr)} / ${f2(a.vz, 1)}</b></div><div><span>RSI6 / KDJ-J</span><b class="num">${f2(a.rsi6, 0)} / ${f2(a.j, 0)}</b></div>
    <div><span>ADX / MFI</span><b class="num">${f2(a.adx, 0)} / ${f2(a.mfi, 0)}</b></div><div><span>20日涨幅 / 乖离</span><b class="num">${pct(a.g20, 1)} / ${pct(a.bias20, 1)}</b></div>`;
  const sigs = (a.signals || []).slice().sort((x, y) => Math.abs(y.pts) - Math.abs(x.pts));
  $('#dSignals').innerHTML = sigs.length ? sigs.map(s => `<div class="s"><span>${esc(s.text)}</span><b class="${s.pts > 0 ? 'up' : s.pts < 0 ? 'down' : ''}">${s.pts > 0 ? '+' : ''}${s.pts}</b></div>`).join('') : '<div class="lbl">无显著信号</div>';
  if (r.book && q.kind !== 'index') {
    const b = r.book; const row = (n, p, v, c) => `<div class="r"><span class="lbl">${n}</span><span class="${c} num">${f2(p, dp)}</span><span class="num" style="text-align:right">${Math.round(v / 100)}</span></div>`;
    $('#dBook').innerHTML = '<div class="sig-title">五档盘口</div>' + b.asks.slice().reverse().map((x, i) => row('卖' + (5 - i), x[0], x[1], cls(x[0] - q.pre))).join('') + '<div class="sep"></div>' + b.bids.map((x, i) => row('买' + (i + 1), x[0], x[1], cls(x[0] - q.pre))).join('');
  }
}

const AX = { axisLine: { lineStyle: { color: C.grid } }, axisLabel: { color: C.tx3, fontSize: 10 }, splitLine: { lineStyle: { color: C.grid } }, axisTick: { show: false } };
const TT = { confine: true, backgroundColor: 'rgba(23,33,58,.95)', borderColor: '#2b3b5e', textStyle: { color: '#e6ebf5', fontSize: 12 } };
const narrow = () => window.innerWidth <= 600;

async function drawPeriod(silent) {
  const sym = D.sym, per = D.per;
  const ch = chart('dChart');
  if (!silent) ch.showLoading({ text: '', color: C.blue, maskColor: 'rgba(13,20,38,.4)' });
  try {
    if (per === 'min') {
      const d = await api('/api/minline?symbol=' + sym);
      if (sym !== D.sym || per !== D.per) return;
      drawMin(ch, d);
    } else {
      const n = per === 'day' ? 320 : per === 'week' ? 260 : per === 'month' ? 200 : 300;
      const d = await api(`/api/kline?symbol=${sym}&period=${per}&n=${n}`);
      if (sym !== D.sym || per !== D.per) return;
      drawK(ch, d, silent);
    }
  } catch (e) { toast('图表加载失败', e.message, 'bear'); }
  ch.hideLoading();
}

function drawMin(ch, d) {
  const pts = d.points || [], pre = d.pre || (pts[0] && pts[0].price) || 0;
  const times = [];
  for (let m = 570; m <= 690; m++) times.push(String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0'));
  for (let m = 781; m <= 900; m++) times.push(String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0'));
  const idx = {}; times.forEach((t, i) => idx[t] = i);
  const price = new Array(times.length).fill(null), avg = new Array(times.length).fill(null), vol = new Array(times.length).fill(null);
  let lastP = pre;
  pts.forEach(p => { let i = idx[p.t.slice(0, 5)]; if (i == null) i = p.t.slice(0, 5) === '09:25' ? 0 : null; if (i == null) return; price[i] = p.price; avg[i] = p.avg; vol[i] = { value: p.vol, itemStyle: { color: p.price >= lastP ? C.up : C.dn } }; lastP = p.price; });
  const vals = pts.map(p => p.price).concat(pts.map(p => p.avg).filter(Boolean));
  let dev = Math.max(...vals.map(v => Math.abs(v - pre)), pre * 0.004);
  dev *= 1.08;
  ch.setOption({
    animation: false, axisPointer: { link: [{ xAxisIndex: 'all' }] },
    tooltip: { ...TT, trigger: 'axis', axisPointer: { type: 'cross', label: { backgroundColor: '#2b3b5e' } },
      formatter: ps => { const p = ps.find(x => x.seriesName === '价格'); const a = ps.find(x => x.seriesName === '均价'); const v = ps.find(x => x.seriesName === '成交量'); if (!p || p.value == null) return ps[0].axisValue;
        return `${ps[0].axisValue}<br>价格 <b class="${cls(p.value - pre)}">${f2(p.value, 3)}</b> <span class="${cls(p.value - pre)}">${pct((p.value / pre - 1) * 100)}</span><br>均价 ${f2(a && a.value, 3)}<br>成交 ${yi((v && v.value && v.value.value || v && v.value) / 100)}手`; } },
    grid: (m => [{ left: m, right: m, top: 16, height: '62%' }, { left: m, right: m, top: '74%', bottom: 26 }])(narrow() ? 46 : 62),
    xAxis: [{ type: 'category', data: times, ...AX, axisLabel: { show: false }, splitLine: { show: false }, boundaryGap: false },
      { type: 'category', gridIndex: 1, data: times, ...AX, splitLine: { show: false }, boundaryGap: false, axisLabel: { color: C.tx3, fontSize: 10, interval: i => [0, 60, 120, 180, 240].includes(i), formatter: v => v === '11:30' ? '11:30/13:00' : v } }],
    yAxis: [{ type: 'value', min: pre - dev, max: pre + dev, interval: dev / 2, ...AX, axisLabel: { color: C.tx3, fontSize: 10, formatter: v => f2(v, pre < 10 ? 3 : 2) } },
      { type: 'value', min: pre - dev, max: pre + dev, interval: dev / 2, position: 'right', ...AX, splitLine: { show: false }, axisLabel: { fontSize: 10, formatter: v => pct((v / pre - 1) * 100), color: v => '#66749a' } },
      { type: 'value', gridIndex: 1, ...AX, splitNumber: 2, axisLabel: { color: C.tx3, fontSize: 10, formatter: v => yi(v / 100) } }],
    series: [
      { name: '价格', type: 'line', data: price, showSymbol: false, lineStyle: { width: 1.6, color: '#e9eefc' }, connectNulls: true,
        areaStyle: { origin: 'start', color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(76,141,255,.25)' }, { offset: 1, color: 'rgba(76,141,255,0)' }]) },
        markLine: { silent: true, symbol: 'none', label: { show: false }, lineStyle: { color: '#56627f', type: 'dashed' }, data: [{ yAxis: pre }] } },
      { name: '均价', type: 'line', data: avg, showSymbol: false, lineStyle: { width: 1.2, color: C.gold }, connectNulls: true },
      { name: '成交量', type: 'bar', xAxisIndex: 1, yAxisIndex: 2, data: vol, barWidth: '60%' }
    ]
  }, true);
}

function drawK(ch, d, keepZoom) {
  const bars = d.bars || [], ind = d.ind || {};
  const dates = bars.map(b => b.date.length > 10 ? b.date.slice(5, 16) : b.date);
  const k = bars.map(b => [b.open, b.close, b.low, b.high]);
  const vol = bars.map((b, i) => ({ value: b.vol, itemStyle: { color: b.close >= b.open ? C.up : C.dn } }));
  const macd = (ind.macd || []).map(v => ({ value: v == null ? null : +v.toFixed(4), itemStyle: { color: v >= 0 ? C.up : C.dn } }));
  const r = v => v == null ? null : +v.toFixed(3);
  const ma = (n, col) => ({ name: 'MA' + n, type: 'line', data: (ind['ma' + n] || []).map(r), showSymbol: false, lineStyle: { width: 1, color: col }, z: 3 });
  const start = Math.max(0, 100 - 120 / Math.max(bars.length, 1) * 100);
  const a = D.data && D.data.analysis;
  const ml = [];
  if (a && ['day', 'week'].includes(D.per)) {
    if (a.resist) ml.push({ yAxis: a.resist, lineStyle: { color: C.up, type: 'dashed', opacity: .7 }, label: { formatter: '压力 ' + f2(a.resist), color: C.up, position: 'insideEndTop', fontSize: 10 } });
    if (a.support) ml.push({ yAxis: a.support, lineStyle: { color: C.dn, type: 'dashed', opacity: .7 }, label: { formatter: '支撑 ' + f2(a.support), color: C.dn, position: 'insideEndBottom', fontSize: 10 } });
  }
  const opt = {
    animation: false, axisPointer: { link: [{ xAxisIndex: 'all' }] },
    legend: { top: 0, left: narrow() ? 44 : 62, textStyle: { color: C.tx2, fontSize: 11 }, itemWidth: 14, itemHeight: 2, data: ['MA5', 'MA10', 'MA20', 'MA60'] },
    tooltip: { ...TT, trigger: 'axis', axisPointer: { type: 'cross', label: { backgroundColor: '#2b3b5e' } },
      formatter: ps => { const i = ps[0].dataIndex; const b = bars[i]; if (!b) return ''; const pc = i > 0 ? bars[i - 1].close : b.open; const ch = (b.close / pc - 1) * 100;
        return `<b>${b.date}</b><br>开 ${f2(b.open, 3)}　收 <b class="${cls(ch)}">${f2(b.close, 3)}</b><br>高 ${f2(b.high, 3)}　低 ${f2(b.low, 3)}<br>涨跌 <span class="${cls(ch)}">${pct(ch)}</span>　振幅 ${pct((b.high - b.low) / pc * 100)}<br>成交 ${yi(b.vol / 100)}手${b.amount ? ' · ' + yi(b.amount) : ''}<br>` +
          ['ma5', 'ma10', 'ma20', 'ma60'].map(m => `${m.toUpperCase()} ${f2(ind[m] && ind[m][i], 2)}`).join('　') + `<br>DIF ${f2(ind.dif && ind.dif[i], 3)} DEA ${f2(ind.dea && ind.dea[i], 3)}`; } },
    grid: (m => [{ left: m, right: 12, top: 24, height: '54%' }, { left: m, right: 12, top: '64%', height: '12%' }, { left: m, right: 12, top: '79%', bottom: 50 }])(narrow() ? 46 : 62),
    xAxis: [0, 1, 2].map(g => ({ type: 'category', gridIndex: g, data: dates, ...AX, axisLabel: { show: g === 2, color: C.tx3, fontSize: 10 }, splitLine: { show: false }, boundaryGap: true })),
    yAxis: [{ scale: true, ...AX, splitNumber: 5 }, { gridIndex: 1, ...AX, splitNumber: 1, axisLabel: { color: C.tx3, fontSize: 10, formatter: v => yi(v / 100) } }, { gridIndex: 2, ...AX, splitNumber: 2, axisLabel: { color: C.tx3, fontSize: 10, formatter: v => f2(v, 2) } }],
    dataZoom: [{ type: 'inside', xAxisIndex: [0, 1, 2], start, end: 100 }, { type: 'slider', xAxisIndex: [0, 1, 2], start, end: 100, bottom: 4, height: 16, borderColor: C.grid, backgroundColor: 'transparent', fillerColor: 'rgba(76,141,255,.15)', dataBackground: { lineStyle: { color: '#3b4a70' }, areaStyle: { color: '#1d2843' } }, textStyle: { color: C.tx3 }, handleStyle: { color: '#3b4a70' } }],
    series: [
      { name: 'K线', type: 'candlestick', data: k, itemStyle: { color: C.up, color0: C.dn, borderColor: C.up, borderColor0: C.dn }, markLine: { silent: true, symbol: 'none', data: ml } },
      ma(5, '#f5f5f5'), ma(10, '#f5b041'), ma(20, '#c27bff'), ma(60, '#4c8dff'),
      { name: '成交量', type: 'bar', xAxisIndex: 1, yAxisIndex: 1, data: vol, barWidth: '60%' },
      { name: 'MACD', type: 'bar', xAxisIndex: 2, yAxisIndex: 2, data: macd, barWidth: '40%' },
      { name: 'DIF', type: 'line', xAxisIndex: 2, yAxisIndex: 2, data: (ind.dif || []).map(r), showSymbol: false, lineStyle: { width: 1, color: '#f5f5f5' } },
      { name: 'DEA', type: 'line', xAxisIndex: 2, yAxisIndex: 2, data: (ind.dea || []).map(r), showSymbol: false, lineStyle: { width: 1, color: C.gold } },
    ]
  };
  if (keepZoom) { const z = ch.getOption && ch.getOption(); if (z && z.dataZoom) { opt.dataZoom[0].start = opt.dataZoom[1].start = z.dataZoom[0].start; opt.dataZoom[0].end = opt.dataZoom[1].end = z.dataZoom[0].end; } }
  ch.setOption(opt, true);
}

/* ===================== 设置 ===================== */
const WN = { trend: '趋势', momentum: '动量', volume: '量能/资金', pattern: 'K线形态', position: '位置/空间' };
const DEFW = { trend: 25, momentum: 20, volume: 25, pattern: 15, position: 15 };
function fillSettings(s) {
  $('#sST').checked = s.include_st; $('#sNew').checked = s.include_new; $('#sEtf').checked = s.include_etf;
  $('#sEtfAmt').value = Math.round(s.etf_min_amount / 1e4); $('#sInterval').value = s.interval; $('#sRatio').value = s.alert_ratio;
  $('#sWeights').innerHTML = Object.keys(WN).map(k => `<div class="wt"><span>${WN[k]}</span><input type="range" min="0" max="50" step="1" data-k="${k}" value="${s.weights[k]}"><b>${s.weights[k]}</b></div>`).join('');
  $$('#sWeights input').forEach(i => i.oninput = () => i.nextElementSibling.textContent = i.value);
}
function syncSwitches(s) { $('#swST').checked = s.include_st; $('#swNew').checked = s.include_new; }
$('#btnSettings').onclick = async () => { const r = await api('/api/settings'); fillSettings(r.settings); $('#settings').classList.add('show'); };
$('#sClose').onclick = () => $('#settings').classList.remove('show');
$('#settings').addEventListener('click', e => { if (e.target.id === 'settings') $('#settings').classList.remove('show'); });
$('#sReset').onclick = () => fillSettings({ include_st: false, include_new: false, include_etf: true, etf_min_amount: 3e7, interval: 15, alert_ratio: 1.8, weights: DEFW });
async function saveSettings(patch) {
  const r = await api('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(patch) });
  state.settings = r.settings; syncSwitches(r.settings); pollScan();
  toast('设置已保存', '正在按新设置重新分析全市场…');
}
$('#sSave').onclick = () => {
  const w = {}; $$('#sWeights input').forEach(i => w[i.dataset.k] = +i.value);
  saveSettings({ include_st: $('#sST').checked, include_new: $('#sNew').checked, include_etf: $('#sEtf').checked, etf_min_amount: +$('#sEtfAmt').value * 1e4, interval: +$('#sInterval').value, alert_ratio: +$('#sRatio').value, weights: w });
  $('#settings').classList.remove('show');
};
$('#swST').onchange = () => saveSettings({ include_st: $('#swST').checked });
$('#swNew').onchange = () => saveSettings({ include_new: $('#swNew').checked });

/* ===================== 启动 ===================== */
(async function boot() {
  try { const r = await api('/api/settings'); state.settings = r.settings; syncSwitches(r.settings); } catch (e) { }
  await loadHome();
  const hs = decodeURIComponent(location.hash.slice(1));
  if (hs.startsWith('s=')) openDetail(hs.slice(2).split('&')[0]);
  else if (['buy', 'sell', 'etf', 'opp', 'risk', 'lhb', 'boards'].includes(hs)) go(hs);
  else if (['etf_opp', 'etf_risk'].includes(hs)) { go(hs.slice(4)); state.rankType = hs; loadRank(); }
  const pm = hs.match(/p=(\w+)/); if (pm) setTimeout(() => { const a = document.querySelector(`#perSeg a[data-p="${pm[1]}"]`); a && a.click(); }, 300);
  setInterval(() => { if (!document.hidden) loadHome(); }, 5000);
  setInterval(() => { if (state.page === 'home' && state.home && state.home.status.trading) loadSparks(); }, 60000);
  setInterval(pollScan, 3000);
})();
