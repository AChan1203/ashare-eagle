# -*- coding: utf-8 -*-
"""本地 HTTP JSON API + 静态页面"""
import os
import sys
import json
import time
import mimetypes
import threading
import traceback
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

import sources as S
import analysis as A
import potential as PT
import calendar_cn as cal
from hub import Hub, log, limit_state, is_st

VERSION = "1.2.0"


_SYM_RE = __import__("re").compile(r"^(sh|sz|bj)\d{6}$")
_NODE_RE = __import__("re").compile(r"^[A-Za-z0-9_]{1,40}$")
MAX_BODY = 64 * 1024
ALLOWED_HOSTS = ("127.0.0.1", "localhost")
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


def _sym(q):
    sym = S.norm_symbol(q.get("symbol", ""))
    if not _SYM_RE.match(sym):
        raise ValueError("无效代码")
    return sym


def _int(q, k, dflt, lo, hi):
    try:
        return max(lo, min(hi, int(q.get(k, dflt))))
    except (TypeError, ValueError):
        return dflt


def res_dir():
    if os.environ.get("ASHARE_WEB"):
        return os.environ["ASHARE_WEB"]
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "web")


HUB = Hub()
_NAMES = dict(S.INDEX_MAIN + S.INDEX_WATCH + [("sz399106", "深证综指")])


def _r(x, n=2):
    return None if x is None else round(x, n)


# ───────────────────────── API 实现 ─────────────────────────
def api_home(q):
    st = cal.market_status()
    t = cal.now()
    try:
        iq = HUB.indices()
    except Exception:
        iq = {}
    idx = []
    for sym, name in S.INDEX_MAIN:
        x = iq.get(sym)
        if x:
            idx.append(dict(symbol=sym, name=name, price=x["price"], chg=x["chg"], pct=x["pct"], amount=x["amount"],
                            high=x["high"], low=x["low"], open=x["open"], pre=x["pre"]))
    watch = []
    flow = HUB.index_flow or {}
    for sym, name in S.INDEX_WATCH:
        x = iq.get(sym) or {}
        f = flow.get(sym) or {}
        watch.append(dict(symbol=sym, name=name, price=x.get("price"), pct=x.get("pct"), r15=f.get("r15"), p15=f.get("p15"),
                          cum_ratio=f.get("cum_ratio"), state=f.get("state", "监测中"), level=f.get("level", "neutral"),
                          at=f.get("at")))
    try:
        br = HUB.breadth()
    except Exception as e:
        br = dict(error=str(e))
    tv = {}
    if br.get("amount"):
        tv = HUB.turnover_info(br["amount"])
        if tv:
            HUB.turnover = tv
    out_b = {}
    for kind in ("industry", "concept"):
        try:
            bl = sorted(HUB.boards(kind), key=lambda b: -b["pct"])
            out_b[kind] = dict(hot=bl[:6], cold=bl[-6:][::-1])
        except Exception:
            out_b[kind] = dict(hot=[], cold=[])
    sc = HUB.scan
    return dict(time=t.strftime("%Y-%m-%d %H:%M:%S"), weekday="一二三四五六日"[t.weekday()], status=st,
                indices=idx, watch=watch, breadth=br, turnover=tv, boards=out_b,
                buy=sc["buy"][:12], sell=sc["sell"][:6], opp=sc.get("opp", [])[:8], risk=sc.get("risk", [])[:8], alerts=HUB.alerts[:30], scan=scan_status(),
                settings=HUB.settings.get())


def scan_status():
    sc = HUB.scan
    return dict(status=sc["status"], msg=sc["msg"], progress=sc["progress"], total=sc["total"],
                finished=sc.get("finished"), duration=sc.get("duration"), count=sc.get("count", 0),
                stock_count=sc.get("stock_count", 0), etf_count=sc.get("etf_count", 0),
                next_at=HUB.next_scan_at, source=sc.get("source"))


def api_rank(q):
    typ = q.get("type", "buy")
    lim = int(q.get("limit", 100))
    phase = q.get("phase")
    rows = HUB.scan.get(typ) or []
    pk = "opp" if typ.endswith("opp") else "risk" if typ.endswith("risk") else None
    if phase and pk:
        rows = [x for x in rows if phase in (x.get(pk + "_tags") or [])]
    elif phase:
        res = HUB.scan.get("results") or {}
        allr = [x for x in res.values() if phase in x["phases"] and (x["kind"] == ("etf" if typ.startswith("etf") else "stock"))]
        rev = not typ.endswith("sell")
        rows = sorted(allr, key=lambda x: x["score"], reverse=rev)
        rows = [{k: v for k, v in x.items() if k != "signals"} for x in rows]
    out = dict(rows=rows[:lim], scan=scan_status())
    if pk:
        out.update(calib=PT.CALIB.get(typ), min_show=PT.MIN_SHOW.get(typ, PT.MIN_SHOW[pk]),
                   tags=PT.OPP_TAGS if pk == "opp" else PT.RISK_TAGS)
    return out


def api_lhb(q):
    d, rows = HUB.lhb()
    res = HUB.scan.get("results") or {}
    out = []
    for r in rows:
        a = res.get(r["symbol"])
        x = dict(r)
        x["score"] = a["score"] if a else None
        x["phases"] = a["phases"] if a else []
        out.append(x)
    return dict(date=d, rows=out)


_DATE_RE = __import__("re").compile(r"^20\d{2}-\d{2}-\d{2}$")


def api_lhb_detail(q):
    sym = _sym(q)
    date = (q.get("date") or "").strip()
    ld, lrows = HUB.lhb()
    if not _DATE_RE.match(date):
        date = ld or ""
    if not _DATE_RE.match(date):
        raise ValueError("bad date")
    code = sym[2:]
    r = HUB.lhb_detail(code, date)
    row = next((x for x in (lrows or []) if x["code"] == code), None) if date == ld else None
    a = (HUB.scan.get("results") or {}).get(sym)
    return dict(symbol=sym, code=code, date=date, row=row, groups=r["groups"], history=r["history"],
                score=a["score"] if a else None, phases=a["phases"] if a else [])


def api_search(q):
    key = (q.get("q") or "").strip()[:20]
    if not key:
        return dict(rows=[])
    ku = key.upper()
    out, seen = [], set()
    pool = []
    try:
        pool += HUB.snapshot()["rows"]
    except Exception:
        pass
    try:
        pool += HUB.etfs()
    except Exception:
        pass
    for sym, name in list(_NAMES.items()):
        pool.append(dict(symbol=sym, code=sym[2:], name=name, kind="index", price=None, pct=None))
    res = HUB.scan.get("results") or {}
    for r in pool:
        if r["code"].startswith(key) or ku in (r["name"] or "").upper() or r["symbol"] == key.lower():
            if r["symbol"] in seen:
                continue
            seen.add(r["symbol"])
            a = res.get(r["symbol"])
            out.append(dict(symbol=r["symbol"], code=r["code"], name=r["name"], kind=r.get("kind"), price=r.get("price"),
                            pct=r.get("pct"), score=a["score"] if a else None))
        if len(out) >= 20:
            break
    if len(out) < 5:
        for x in S.suggest(key):
            if x["symbol"] not in seen:
                seen.add(x["symbol"])
                out.append(dict(x, kind="", price=None, pct=None, score=None))
    out.sort(key=lambda x: (0 if x["code"] == key else 1, 0 if x.get("kind") != "index" else 1))
    return dict(rows=out[:20])


def _find_row(sym):
    for src in (lambda: HUB.snapshot()["rows"], HUB.etfs):
        try:
            for r in src():
                if r["symbol"] == sym:
                    return r
        except Exception:
            pass
    return None


def api_stock(q):
    sym = _sym(q)
    raw = S.sina_hq([sym]).get(sym)
    if not raw:
        raise ValueError("未找到代码 " + sym)
    qt = S.parse_hq(sym, raw)
    book = None
    if len(raw) >= 30:
        f = lambda i: S.fnum(raw[i], 0.0)  # noqa
        book = dict(bids=[[f(11 + 2 * i), f(10 + 2 * i)] for i in range(5)],
                    asks=[[f(21 + 2 * i), f(20 + 2 * i)] for i in range(5)])
    row = _find_row(sym)
    is_index = sym in _NAMES or sym.startswith(("sh000", "sz399"))
    kind = row["kind"] if row else ("index" if is_index else "stock")
    if row:
        qt.update(turnover=row.get("turnover"), pe=row.get("pe"), pb=row.get("pb"), mktcap=row.get("mktcap"),
                  nmc=row.get("nmc"))
    res = (HUB.scan.get("results") or {}).get(sym)
    if res is None:
        try:
            snap_row = row or dict(symbol=sym, name=qt["name"], price=qt["price"], pre=qt["pre"], open=qt["open"],
                                   high=qt["high"], low=qt["low"], vol=qt["vol"], suspended=not qt["vol"])
            bars = HUB.bars_for(sym, snap_row)
            ind = HUB.industry.get(sym)
            res = A.analyze(bars, HUB.vol_scale(), dict(is_etf=kind in ("etf", "index")), HUB.settings.get()["weights"])
            if res:
                res.update(industry=ind[1] if ind else "", phases=res["phases"])
        except Exception:
            traceback.print_exc()
            res = None
    ind = HUB.industry.get(sym)
    qt.update(kind=kind, industry=ind[1] if ind else "", industry_id=ind[0] if ind else "",
              st=is_st(qt["name"]), limit=limit_state(dict(qt, symbol=sym)) if kind == "stock" else 0)
    return dict(quote=qt, book=book, analysis=res, weights=HUB.settings.get()["weights"])


def api_kline(q):
    sym = _sym(q)
    period = q.get("period", "day")
    if period not in ("day", "week", "month", "5", "15", "30", "60"):
        raise ValueError("无效周期")
    n = _int(q, "n", 300, 10, 1000)
    bars = S.kline(sym, period, n)
    if period in ("day", "week", "month") and bars:
        # 新浪日线盘中不含当日，用实时报价补齐（周/月线并入当期）
        try:
            raw = S.sina_hq([sym]).get(sym)
            qt = S.parse_hq(sym, raw)
            d = qt["date"] or cal.now().date().isoformat()
            if qt["vol"] and qt["price"] and bars[-1]["date"][:10] < d:
                nb = dict(date=d, open=qt["open"], high=qt["high"], low=qt["low"], close=qt["price"],
                          vol=qt["vol"], amount=qt["amount"])
                last = bars[-1]
                import datetime as _dt
                same = False
                if period == "week":
                    same = _dt.date.fromisoformat(last["date"][:10]).isocalendar()[:2] == _dt.date.fromisoformat(d).isocalendar()[:2]
                elif period == "month":
                    same = last["date"][:7] == d[:7]
                if same:
                    last.update(high=max(last["high"], nb["high"]), low=min(last["low"], nb["low"]), close=nb["close"],
                                vol=(last["vol"] or 0) + nb["vol"], amount=(last["amount"] or 0) + (nb["amount"] or 0), date=d)
                else:
                    bars.append(nb)
        except Exception:
            pass
    return dict(symbol=sym, period=period, bars=bars, ind=A.chart_indicators(bars))


def api_minline(q):
    sym = _sym(q)
    pts = S.minline(sym)
    pre = None
    try:
        pre = S.parse_hq(sym, S.sina_hq([sym])[sym])["pre"]
    except Exception:
        pass
    return dict(symbol=sym, pre=pre, points=pts)


def api_boards(q):
    kind = q.get("kind", "industry")
    if kind not in ("industry", "concept"):
        raise ValueError("无效板块类型")
    return dict(rows=sorted(HUB.boards(kind), key=lambda b: -b["pct"]))


def api_board(q):
    node = q.get("id") or ""
    if not _NODE_RE.match(node):
        raise ValueError("无效板块")
    rows = HUB.ttl.get("bm_" + node, 30, lambda: S.board_members(node))
    res = HUB.scan.get("results") or {}
    out = []
    for r in rows:
        a = res.get(r["symbol"])
        out.append(dict(symbol=r["symbol"], code=r["code"], name=r["name"], price=r["price"], pct=r["pct"],
                        amount=r["amount"], turnover=r["turnover"], score=a["score"] if a else None,
                        phases=a["phases"] if a else []))
    return dict(rows=out)


def api_scan(q):
    ok = HUB.start_scan("manual")
    return dict(started=ok, scan=scan_status())


def api_settings_post(body):
    s = HUB.settings.update(body or {})
    HUB.start_scan("settings")
    return dict(settings=s)


def api_alerts(q):
    return dict(alerts=HUB.alerts, flow=HUB.index_flow)


GET = {"/api/home": api_home, "/api/rank": api_rank, "/api/lhb": api_lhb, "/api/lhb_detail": api_lhb_detail,
       "/api/search": api_search,
       "/api/stock": api_stock, "/api/kline": api_kline, "/api/minline": api_minline, "/api/boards": api_boards,
       "/api/board": api_board, "/api/scan": lambda q: dict(scan=scan_status()),
       "/api/settings": lambda q: dict(settings=HUB.settings.get()), "/api/alerts": api_alerts,
       "/api/version": lambda q: dict(version=VERSION)}
POST = {"/api/scan": lambda b: api_scan({}), "/api/settings": api_settings_post}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", cache=False):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=86400" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if ctype.startswith("text/html"):
            self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False, default=_default).encode("utf-8"))

    def _host_ok(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        return host in ALLOWED_HOSTS

    def _origin_ok(self):
        o = self.headers.get("Origin")
        if not o:
            return True
        return urlparse(o).hostname in ALLOWED_HOSTS and urlparse(o).port == self.server.server_address[1]

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        if u.path.startswith("/api/"):
            fn = GET.get(u.path)
            if not fn:
                return self._json(dict(error="not found"), 404)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                return self._json(fn(q))
            except ValueError as e:
                return self._json(dict(error=str(e)), 400)
            except Exception as e:
                traceback.print_exc()
                return self._json(dict(error=str(e)), 500)
        p = u.path.lstrip("/") or "index.html"
        root = os.path.realpath(res_dir())
        fp = os.path.realpath(os.path.join(root, p))
        if os.path.commonpath([root, fp]) != root or not os.path.isfile(fp):
            return self._send(404, b"not found", "text/plain")
        with open(fp, "rb") as f:
            data = f.read()
        ct = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        if ct.startswith("text/") or ct.endswith("javascript"):
            ct += "; charset=utf-8"
        self._send(200, data, ct, cache=p.endswith(".min.js"))

    def do_POST(self):
        u = urlparse(self.path)
        fn = POST.get(u.path)
        if not fn:
            return self._json(dict(error="not found"), 404)
        if not self._host_ok() or not self._origin_ok():
            return self._json(dict(error="forbidden"), 403)
        if not (self.headers.get("Content-Type") or "").lower().startswith("application/json"):
            return self._json(dict(error="需要 application/json"), 415)
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > MAX_BODY:
            self.close_connection = True
            return self._json(dict(error="请求体过大"), 413)
        try:
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
            if not isinstance(body, dict):
                raise ValueError("请求体必须是 JSON 对象")
            return self._json(fn(body))
        except ValueError as e:
            return self._json(dict(error=str(e)), 400)
        except Exception as e:
            traceback.print_exc()
            return self._json(dict(error=str(e)), 500)


def _default(o):
    try:
        import numpy as np
        if isinstance(o, np.generic):
            return o.item()
    except Exception:
        pass
    return str(o)


def serve(port=0):
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    log("server on", httpd.server_address[1])
    return httpd.server_address[1]
