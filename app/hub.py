# -*- coding: utf-8 -*-
"""数据中枢：带 TTL 的行情缓存、15 分钟全市场扫描、成交额预测、指数放量主力信号监控"""
import os
import json
import time
import gzip
import pickle
import threading
import traceback
import datetime as dt
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import sources as S
import analysis as A
import potential as PT
import calendar_cn as cal

from paths import APP_DIR, CACHE_DIR
try:
    os.makedirs(CACHE_DIR, exist_ok=True)
except Exception:
    pass
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")

DEFAULT_SETTINGS = dict(include_st=False, include_new=False, include_etf=True, etf_min_amount=3e7,
                        interval=15, weights=dict(A.DEFAULT_WEIGHTS), alert_ratio=1.8)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ───────────────────────── 设置 ─────────────────────────
class Settings:
    def __init__(self):
        self.lock = threading.Lock()
        self.data = json.loads(json.dumps(DEFAULT_SETTINGS))
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            self._merge(d)
        except Exception:
            pass

    RANGES = dict(interval=(5, 120), etf_min_amount=(0, 1e10), alert_ratio=(1.0, 10.0))

    def _merge(self, d):
        if not isinstance(d, dict):
            return
        for k, v in d.items():
            try:
                if k == "weights" and isinstance(v, dict):
                    self.data["weights"].update({kk: max(0.0, min(100.0, float(vv))) for kk, vv in v.items()
                                                 if kk in A.DEFAULT_WEIGHTS})
                elif k in DEFAULT_SETTINGS and k != "weights":
                    t = type(DEFAULT_SETTINGS[k])
                    if t is bool:
                        val = v.strip().lower() in ("1", "true", "yes", "on") if isinstance(v, str) else bool(v)
                    else:
                        val = t(v)
                        if k in self.RANGES:
                            lo, hi = self.RANGES[k]
                            val = t(max(lo, min(hi, val)))
                    self.data[k] = val
            except (TypeError, ValueError):
                continue

    def get(self):
        with self.lock:
            return json.loads(json.dumps(self.data))

    def update(self, d):
        with self.lock:
            self._merge(d)
            self.data["interval"] = max(5, min(120, int(self.data["interval"])))
            try:
                with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False, indent=1)
            except Exception:
                pass
            return json.loads(json.dumps(self.data))


# ───────────────────────── TTL 缓存 ─────────────────────────
class TTL:
    def __init__(self):
        self.store = {}
        self.locks = {}
        self.glock = threading.Lock()

    def get(self, key, ttl, fn):
        now = time.time()
        it = self.store.get(key)
        if it and now - it[0] < ttl:
            return it[1]
        with self.glock:
            lk = self.locks.setdefault(key, threading.Lock())
        with lk:
            it = self.store.get(key)
            if it and time.time() - it[0] < ttl:
                return it[1]
            try:
                val = fn()
                self.store[key] = (time.time(), val)
                return val
            except Exception as e:
                log("fetch fail", key, repr(e)[:200])
                if it:
                    return it[1]
                raise


# ───────────────────────── 工具 ─────────────────────────
def is_st(name):
    n = (name or "").upper().replace(" ", "")
    return "ST" in n or "退" in n


def is_new_name(name):
    return (name or "").startswith(("N", "C")) and not (name or "").startswith(("CDR",))


def limit_pct(sym, name):
    c = sym[2:]
    if sym.startswith("bj"):
        return 30.0
    if c.startswith(("688", "689", "300", "301")):
        return 20.0
    if is_st(name):
        return 5.0
    return 10.0


def limit_state(r):
    """返回 1 涨停 / -1 跌停 / 0；新股无涨跌幅限制返回 0"""
    pre, px = r["pre"], r["price"]
    if not pre or not px or is_new_name(r["name"]):
        return 0
    p = limit_pct(r["symbol"], r["name"])
    up = round(pre * (1 + p / 100) + 1e-9, 2)
    dn = round(pre * (1 - p / 100) + 1e-9, 2)
    if px >= up - 0.0001:
        return 1
    if px <= dn + 0.0001:
        return -1
    return 0


BUCKETS = [("<-20%", -999, -20), ("-20~-10", -20, -10), ("-10~-5", -10, -5), ("-5~-3", -5, -3), ("-3~-1", -3, -1),
           ("-1~0", -1, 0), ("0~1", 0, 1), ("1~3", 1, 3), ("3~5", 3, 5), ("5~10", 5, 10), ("10~20", 10, 20),
           ("20~30", 20, 30), (">30%", 30, 9999)]


def fmt_yi(x):
    return round((x or 0) / 1e8, 2)


class Hub:
    def __init__(self):
        self.settings = Settings()
        self.ttl = TTL()
        self.lock = threading.RLock()
        self.hist = {}          # sym -> np.ndarray (n,6) [date_ord, o, h, l, c, v]  (不含当日)
        self.hist_key = None
        self.industry = {}      # sym -> (board_id, board_name)
        self.industry_key = None
        self.scan = dict(status="idle", progress=0, total=0, msg="等待首次扫描", started=None, finished=None,
                         results={}, buy=[], sell=[], etf_buy=[], etf_sell=[], opp=[], risk=[], etf_opp=[], etf_risk=[], duration=0, count=0, source="")
        self.scan_lock = threading.Lock()
        self.alerts = []        # 主力信号日志
        self.alert_seen = set()
        self.index_flow = {}    # 指数分钟量比状态
        self.turnover = {}
        self.next_scan_at = 0
        self._stop = False

    # ─────────── 基础行情 ───────────
    def indices(self):
        syms = [s for s, _ in S.INDEX_MAIN] + [s for s, _ in S.INDEX_WATCH] + ["sz399106", "bj899050"]
        q = self.ttl.get("indices", 3, lambda: S.index_quotes(syms))
        return q

    def snapshot(self):
        st = cal.market_status()
        ttl = 20 if st["trading"] or st["code"] == "auction" else 180

        def f():
            rows, src = S.stock_snapshot()
            return dict(rows=rows, src=src, t=time.time())
        return self.ttl.get("snapshot", ttl, f)

    def etfs(self):
        st = cal.market_status()
        return self.ttl.get("etf", 60 if st["trading"] else 600, S.etf_snapshot)

    def boards(self, kind):
        st = cal.market_status()
        return self.ttl.get("board_" + kind, 30 if st["trading"] else 600, lambda: S.boards(kind))

    def lhb(self):
        return self.ttl.get("lhb", 1800, lambda: S.lhb(12))

    def lhb_detail(self, code, date):
        # 历史日期的席位数据不会再变，盘后当日数据可能在 17~20 点陆续补全，故短缓存
        today = dt.date.today().isoformat()
        ttl = 600 if date >= today else 6 * 3600
        key = f"lhbd_{code}_{date}"
        self._trim_ttl("lhbd_", 300)
        return self.ttl.get(key, ttl, lambda: dict(groups=S.lhb_detail(code, date),
                                                   history=S.lhb_history(code, 180)))

    def _trim_ttl(self, prefix, cap):
        ks = [k for k in list(self.ttl.store) if k.startswith(prefix)]
        if len(ks) > cap:
            ks.sort(key=lambda k: self.ttl.store.get(k, (0,))[0])
            for k in ks[:len(ks) - cap]:
                self.ttl.store.pop(k, None)

    # ─────────── 市场宽度 ───────────
    def breadth(self):
        snap = self.snapshot()
        rows = [r for r in snap["rows"] if not r["suspended"]]
        up = down = flat = zt = dt_ = 0
        bins = [0] * len(BUCKETS)
        for r in rows:
            p = r["pct"]
            if p > 0:
                up += 1
            elif p < 0:
                down += 1
            else:
                flat += 1
            ls = limit_state(r)
            if ls == 1:
                zt += 1
                continue
            if ls == -1:
                dt_ += 1
                continue
            if p == 0:
                continue
            for i, (_, lo, hi) in enumerate(BUCKETS):
                if (lo <= p < hi) if p > 0 else (lo < p <= hi):
                    bins[i] += 1
                    break
        total_amt = sum(r["amount"] for r in snap["rows"])
        dist = [dict(label="跌停", count=dt_, kind="limit_down")]
        for (lab, lo, hi), cnt in zip(BUCKETS, bins):
            if lab in ("-1~0",):
                dist.append(dict(label=lab, count=cnt, kind="down"))
                dist.append(dict(label="平盘", count=flat, kind="flat"))
                continue
            dist.append(dict(label=lab, count=cnt, kind="up" if lo >= 0 else "down"))
        dist.append(dict(label="涨停", count=zt, kind="limit_up"))
        return dict(up=up, down=down, flat=flat, limit_up=zt, limit_down=dt_, total=len(rows),
                    suspended=len(snap["rows"]) - len(rows), dist=dist, amount=total_amt, source=snap["src"],
                    t=snap["t"])

    # ─────────── 成交额对比 + 预测 ───────────
    def _k5(self, sym, n=48 * 7):
        st = cal.market_status()
        return self.ttl.get("k5_" + sym, 60 if st["trading"] else 900, lambda: S.sina_kline(sym, 5, n))

    def turnover_info(self, total_amt):
        """以上证+深证综指 5 分钟成交额为成交曲线，推算昨日同时段与全天预测"""
        try:
            days = {}
            for sym in ("sh000001", "sz399106"):
                for b in self._k5(sym):
                    d, t = b["date"][:10], b["date"][11:16]
                    days.setdefault(d, {}).setdefault(t, 0.0)
                    days[d][t] += b["amount"] or 0.0
            dates = sorted(days)
            if len(dates) < 2:
                return {}
            st = cal.market_status()
            today = cal.now().date().isoformat()
            in_session = dates[-1] == today and st["code"] not in ("after", "closed")
            cur_day = dates[-1]
            hist_days = [d for d in dates if d != cur_day][-5:]
            if not in_session:
                # 已收盘/休市：对比上一交易日全天
                prev = hist_days[-1]
                prev_full = sum(days[prev].values())
                cur_full = sum(days[cur_day].values())
                scale = total_amt / cur_full if cur_full else 1
                return dict(mode="closed", amount=total_amt, prev_same=prev_full * scale, prev_full=prev_full * scale,
                            predict=total_amt, diff=total_amt - prev_full * scale, prev_date=prev, cur_date=cur_day,
                            curve=self._curve(days, cur_day, prev, scale))
            last_t = max(days[cur_day])
            cur_cum = sum(v for t, v in days[cur_day].items() if t <= last_t)
            scale = total_amt / cur_cum if cur_cum else 1
            prev = hist_days[-1]
            prev_same = sum(v for t, v in days[prev].items() if t <= last_t) * scale
            prev_full = sum(days[prev].values()) * scale
            fracs = []
            for d in hist_days:
                full = sum(days[d].values())
                part = sum(v for t, v in days[d].items() if t <= last_t)
                if full > 0 and part > 0:
                    fracs.append(part / full)
            frac = float(np.mean(fracs)) if fracs else max(cal.trade_minutes_elapsed() / 240, 0.05)
            predict = total_amt / max(frac, 0.02)
            return dict(mode="live", amount=total_amt, prev_same=prev_same, prev_full=prev_full, predict=predict,
                        diff=total_amt - prev_same, frac=frac, prev_date=prev, cur_date=cur_day, at=last_t,
                        curve=self._curve(days, cur_day, prev, scale))
        except Exception as e:
            log("turnover_info", repr(e))
            return {}

    @staticmethod
    def _curve(days, cur, prev, scale):
        def cum(d):
            out, s = [], 0.0
            for t in sorted(days[d]):
                s += days[d][t]
                out.append([t, round(s * scale / 1e8, 1)])
            return out
        return dict(today=cum(cur), prev=cum(prev))

    # ─────────── 指数放量主力信号 ───────────
    def check_index_flow(self):
        ratio_th = float(self.settings.get().get("alert_ratio", 1.8))
        out = {}
        for sym, name in S.INDEX_WATCH:
            try:
                bars = self._k5(sym)
            except Exception:
                continue
            days = {}
            for b in bars:
                days.setdefault(b["date"][:10], []).append(b)
            dates = sorted(days)
            if len(dates) < 3:
                continue
            cur = dates[-1]
            hist = dates[:-1][-5:]
            slot = {}
            for d in hist:
                for b in days[d]:
                    slot.setdefault(b["date"][11:16], []).append(b["amount"] or 0)
            today = days[cur]
            ratios = []
            for b in today:
                base = np.mean(slot.get(b["date"][11:16]) or [0]) or 1
                ratios.append((b["amount"] or 0) / base)
            # 当日累计放量比
            last_t = today[-1]["date"][11:16]
            cum_t = sum(b["amount"] or 0 for b in today)
            cum_h = np.mean([sum(x["amount"] or 0 for x in days[d] if x["date"][11:16] <= last_t) for d in hist]) or 1
            cum_ratio = cum_t / cum_h
            prev_close = days[hist[-1]][-1]["close"]
            day_pct = (today[-1]["close"] / prev_close - 1) * 100 if prev_close else 0
            # 最近 15 分钟
            k = today[-3:]
            r15 = float(np.mean(ratios[-3:])) if ratios else 0
            p15 = (k[-1]["close"] / (k[0]["open"] or k[0]["close"]) - 1) * 100 if k else 0
            state = "平稳"
            level = "neutral"
            if r15 >= ratio_th and p15 > 0.15:
                state, level = "放量上攻 · 主力介入", "bull"
            elif r15 >= ratio_th and p15 < -0.15:
                state, level = "放量下挫 · 主力出逃", "bear"
            elif cum_ratio >= 1.3 and day_pct > 0:
                state, level = "全天放量上涨", "bull_soft"
            elif cum_ratio >= 1.3 and day_pct < 0:
                state, level = "全天放量下跌", "bear_soft"
            elif cum_ratio <= 0.75:
                state, level = "明显缩量", "neutral"
            out[sym] = dict(symbol=sym, name=name, r15=round(r15, 2), p15=round(p15, 2), cum_ratio=round(cum_ratio, 2),
                            pct=round(day_pct, 2), state=state, level=level, at=last_t, date=cur,
                            ratios=[[b["date"][11:16], round(r, 2)] for b, r in zip(today, ratios)])
            if level in ("bull", "bear") and cur == cal.now().date().isoformat():
                key = (sym, cur, last_t)
                if key not in self.alert_seen:
                    self.alert_seen.add(key)
                    self.alerts.insert(0, dict(id=f"{sym}-{cur}-{last_t}", symbol=sym, name=name, time=last_t,
                                               date=cur, level=level, text=state,
                                               detail=f"近15分钟成交额为近5日同期 {r15:.1f} 倍，区间涨跌 {p15:+.2f}%",
                                               ts=time.time()))
                    self.alerts = self.alerts[:60]
                    log("ALERT", name, state, r15, p15)
        self.index_flow = out
        return out

    # ─────────── 行业映射（每日一次） ───────────
    def ensure_industry(self):
        key = cal.session_date().isoformat()
        if self.industry_key == key and self.industry:
            return
        fn = os.path.join(CACHE_DIR, f"industry_{key}.json")
        try:
            with open(fn, "r", encoding="utf-8") as f:
                self.industry = {k: tuple(v) for k, v in json.load(f).items()}
                self.industry_key = key
                return
        except Exception:
            pass
        mp = {}
        try:
            bl = S.boards("industry")

            def mem(b):
                try:
                    return b, S.board_members(b["id"])
                except Exception:
                    return b, []
            with ThreadPoolExecutor(4) as ex:
                for b, rows in ex.map(mem, bl):
                    for r in rows:
                        mp[r["symbol"]] = (b["id"], b["name"])
            if mp:
                with open(fn, "w", encoding="utf-8") as f:
                    json.dump(mp, f, ensure_ascii=False)
                self.industry, self.industry_key = mp, key
        except Exception as e:
            log("industry map fail", repr(e))

    # ─────────── 历史日线缓存 ───────────
    def _hist_file(self, key):
        return os.path.join(CACHE_DIR, f"hist_{key}.pkl.gz")

    def ensure_history(self, symbols, progress=None):
        key = cal.session_date().isoformat()
        if self.hist_key != key:
            self.hist = {}
            try:
                with gzip.open(self._hist_file(key), "rb") as f:
                    self.hist = pickle.load(f)
                log("history loaded", len(self.hist))
            except Exception:
                pass
            self.hist_key = key
            for fn in os.listdir(CACHE_DIR):
                if (fn.startswith("hist_") or fn.startswith("industry_")) and key not in fn:
                    try:
                        os.remove(os.path.join(CACHE_DIR, fn))
                    except Exception:
                        pass
        need = [s for s in symbols if s not in self.hist]
        if not need:
            return
        cutoff = key
        done = [0]

        def one(sym):
            k = S.daily_kline(sym, 250)
            arr = [(dt.date.fromisoformat(b["date"][:10]).toordinal(), b["open"], b["high"], b["low"], b["close"], b["vol"])
                   for b in k if b["date"][:10] < cutoff and b["close"]]
            return sym, np.array(arr, dtype=np.float64) if arr else np.zeros((0, 6))

        with ThreadPoolExecutor(8) as ex:
            for sym, arr in ex.map(one, need):
                self.hist[sym] = arr
                done[0] += 1
                if progress and done[0] % 50 == 0:
                    progress(done[0], len(need))
        try:
            fn = self._hist_file(key)
            tmp = fn + f".{os.getpid()}.tmp"
            with gzip.open(tmp, "wb", compresslevel=3) as f:
                pickle.dump(self.hist, f, protocol=4)
            os.replace(tmp, fn)
        except Exception as e:
            log("save hist fail", e)

    def bars_for(self, sym, snap_row=None):
        """历史 + 今日快照 -> bars(list[dict])"""
        arr = self.hist.get(sym)
        if arr is None:
            k = S.daily_kline(sym, 250)
            key = cal.session_date().isoformat()
            arr = np.array([(dt.date.fromisoformat(b["date"][:10]).toordinal(), b["open"], b["high"], b["low"], b["close"], b["vol"])
                            for b in k if b["date"][:10] < key and b["close"]], dtype=np.float64)
            if not len(arr):
                arr = np.zeros((0, 6))
        bars = [dict(date=dt.date.fromordinal(int(a[0])).isoformat(), open=a[1], high=a[2], low=a[3], close=a[4], vol=a[5])
                for a in arr]
        if snap_row and not snap_row.get("suspended") and snap_row.get("price"):
            r = snap_row
            bars.append(dict(date=cal.session_date().isoformat(), open=r["open"] or r["price"], high=max(r["high"], r["price"]),
                             low=min(r["low"] or r["price"], r["price"]), close=r["price"], vol=r["vol"]))
        return bars

    # ─────────── 全市场扫描 ───────────
    def vol_scale(self):
        st = cal.market_status()
        if st["code"] in ("after", "closed"):
            return 1.0
        if not cal.is_trade_day(cal.now().date()):
            return 1.0
        m = cal.trade_minutes_elapsed()
        if m <= 0:
            return 1.0
        frac = self.turnover.get("frac") if self.turnover.get("mode") == "live" else None
        frac = frac or (m / 240)
        return 1.0 / max(frac, 0.06)

    def start_scan(self, reason="manual"):
        if self.scan["status"] == "running":
            return False
        threading.Thread(target=self._scan, args=(reason,), daemon=True).start()
        return True

    def _scan(self, reason):
        if not self.scan_lock.acquire(blocking=False):
            return
        t0 = time.time()
        try:
            cfg = self.settings.get()
            sc = self.scan
            sc.update(status="running", progress=0, total=0, msg="获取全市场快照…", started=t0, reason=reason)
            snap = S.stock_snapshot()
            self.ttl.store["snapshot"] = (time.time(), dict(rows=snap[0], src=snap[1], t=time.time()))
            stocks = snap[0]
            etfs = S.etf_snapshot() if cfg["include_etf"] else []
            self.ttl.store["etf"] = (time.time(), etfs)
            sc["source"] = snap[1]
            # 过滤
            cand = []
            for r in stocks:
                if r["suspended"] or not r["price"]:
                    continue
                if not cfg["include_st"] and is_st(r["name"]):
                    continue
                if not cfg["include_new"] and is_new_name(r["name"]):
                    continue
                cand.append(r)
            ex_words = ("货币", "短融", "快线", "现金", "添益", "日利", "理财", "保证金")
            for r in etfs:
                if r["suspended"] or not r["price"] or r["amount"] < cfg["etf_min_amount"]:
                    continue
                if any(w in r["name"] for w in ex_words):
                    continue
                cand.append(r)
            sc.update(msg="同步行业板块…")
            self.ensure_industry()
            try:
                bmap = {b["id"]: b["pct"] for b in self.boards("industry")}
            except Exception:
                bmap = {}
            try:
                _, lrows = self.lhb()
                lmap = {r["symbol"]: r["net"] for r in lrows}
            except Exception:
                lmap = {}
            try:
                bt = self.breadth()
                self.turnover = self.turnover_info(bt["amount"]) or self.turnover
            except Exception:
                pass
            syms = [r["symbol"] for r in cand]
            sc.update(total=len(syms), msg=f"下载日K线历史（{len(syms)} 只，首次约 1-3 分钟，之后当日缓存）…")
            self.ensure_history(syms, progress=lambda d, t: sc.update(progress=d, msg=f"下载日K线 {d}/{t}"))
            sc.update(msg="计算指标与评分…", progress=0)
            vs = self.vol_scale()
            res = {}
            weights = cfg["weights"]
            for i, r in enumerate(cand):
                sym = r["symbol"]
                arr = self.hist.get(sym)
                if arr is None or len(arr) < 5 and not cfg["include_new"]:
                    continue
                try:
                    bars = self.bars_for(sym, r)
                    ind = self.industry.get(sym)
                    ctx = dict(is_etf=r["kind"] == "etf", board_pct=bmap.get(ind[0]) if ind else None,
                               lhb_net=lmap.get(sym))
                    a = A.analyze(bars, vs, ctx, weights)
                    if a:
                        pt = PT.potential(bars, vs, ctx["is_etf"])
                        if pt:
                            a.update(pt)
                except Exception:
                    a = None
                if not a:
                    continue
                a.update(symbol=sym, code=r["code"], name=r["name"], kind=r["kind"], price=r["price"], pct=r["pct"],
                         amount=r["amount"], turnover=r["turnover"], nmc=r["nmc"], industry=ind[1] if ind else "",
                         limit=limit_state(r) if r["kind"] == "stock" else 0, bars=len(bars))
                res[sym] = a
                if i % 200 == 0:
                    sc.update(progress=i)
            st_rows = [x for x in res.values() if x["kind"] == "stock"]
            et_rows = [x for x in res.values() if x["kind"] == "etf"]
            bond_w = ("债", "国开", "利率", "信用", "可转", "短融", "城投", "地方")
            et_rank = [x for x in et_rows if not any(w in x["name"] for w in bond_w) and x.get("atr_pct", 0) >= 0.5]
            slim = lambda x: {k: v for k, v in x.items() if k not in ("signals",)}  # noqa
            buy = sorted(st_rows, key=lambda x: (-x["score"], -x["amount"]))
            sell = sorted(st_rows, key=lambda x: (x["score"], -x["amount"]))
            with self.lock:
                sc.update(results=res, buy=[slim(x) for x in buy[:200]], sell=[slim(x) for x in sell[:200]],
                          etf_buy=[slim(x) for x in sorted(et_rank, key=lambda x: -x["score"])[:100]],
                          etf_sell=[slim(x) for x in sorted(et_rank, key=lambda x: x["score"])[:100]],
                          opp=[slim(x) for x in sorted([x for x in st_rows if x.get("opp", 0) >= PT.MIN_SHOW["opp"]],
                                                       key=lambda x: (-x["opp"], -x["amount"]))[:200]],
                          risk=[slim(x) for x in sorted([x for x in st_rows if x.get("risk", 0) >= PT.MIN_SHOW["risk"]],
                                                        key=lambda x: (-x["risk"], -x["amount"]))[:200]],
                          etf_opp=[slim(x) for x in sorted([x for x in et_rank if x.get("opp", 0) >= PT.MIN_SHOW["etf_opp"]],
                                                           key=lambda x: (-x["opp"], -x["amount"]))[:100]],
                          etf_risk=[slim(x) for x in sorted([x for x in et_rank if x.get("risk", 0) >= PT.MIN_SHOW["etf_risk"]],
                                                            key=lambda x: (-x["risk"], -x["amount"]))[:100]],
                          count=len(res), stock_count=len(st_rows), etf_count=len(et_rows))
            sc.update(status="done", finished=time.time(), duration=round(time.time() - t0, 1),
                      msg=f"完成：{len(st_rows)} 只个股 + {len(et_rows)} 只 ETF", progress=sc["total"])
            log("scan done", len(res), round(time.time() - t0, 1))
        except Exception as e:
            traceback.print_exc()
            self.scan.update(status="error", msg=f"扫描失败：{e}", finished=time.time())
        finally:
            self.scan_lock.release()
            self.next_scan_at = time.time() + self.settings.get()["interval"] * 60

    # ─────────── 后台调度 ───────────
    def run_background(self):
        def loop():
            self.start_scan("startup")
            last_flow = 0
            while not self._stop:
                try:
                    st = cal.market_status()
                    now = time.time()
                    if now - last_flow > (60 if st["trading"] else 600):
                        last_flow = now
                        self.check_index_flow()
                    if st["trading"] and now >= self.next_scan_at and self.scan["status"] != "running":
                        self.start_scan("auto")
                    # 收盘后补一次终盘扫描
                    if st["code"] == "after" and self.scan.get("finished") and \
                            dt.datetime.fromtimestamp(self.scan["finished"], cal.BJ).time() < dt.time(15, 1) and \
                            self.scan["status"] != "running":
                        self.start_scan("close")
                except Exception:
                    traceback.print_exc()
                time.sleep(2)
        threading.Thread(target=loop, daemon=True).start()
