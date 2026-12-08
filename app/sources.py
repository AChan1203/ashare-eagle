# -*- coding: utf-8 -*-
"""行情数据源：新浪财经为主，东方财富/腾讯为备用。所有函数失败时抛出异常或返回空。"""
import re
import json
import time
import threading
import datetime as dt
from concurrent.futures import ThreadPoolExecutor

import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

_local = threading.local()


def _sess():
    s = getattr(_local, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": UA, "Referer": "https://finance.sina.com.cn/"})
        a = requests.adapters.HTTPAdapter(pool_connections=8, pool_maxsize=16, max_retries=1)
        s.mount("https://", a)
        s.mount("http://", a)
        _local.s = s
    return s


def get(url, params=None, timeout=10, referer=None, enc=None, tries=2):
    last = None
    for i in range(tries):
        try:
            h = {"Referer": referer} if referer else None
            r = _sess().get(url, params=params, timeout=timeout, headers=h)
            if r.status_code != 200:
                raise IOError(f"HTTP {r.status_code}")
            return r.content.decode(enc, "ignore") if enc else r.text
        except Exception as e:  # noqa
            last = e
            time.sleep(0.4 * (i + 1))
    raise last


def fnum(x, default=None):
    try:
        if x is None or x == "" or x == "-":
            return default
        v = float(x)
        if v != v:
            return default
        return v
    except Exception:
        return default


# ───────────────────────── 代码规范 ─────────────────────────
def norm_symbol(code):
    """'600519' / 'sh600519' / '1.600519' -> 'sh600519'"""
    c = str(code).strip().lower()
    if c[:2] in ("sh", "sz", "bj") and c[2:].isdigit():
        return c
    if "." in c:
        m, n = c.split(".", 1)
        return ("sh" if m == "1" else "sz") + n
    if not c.isdigit():
        return c
    if c.startswith(("6", "5", "9")) and not c.startswith(("92",)):
        return "sh" + c
    if c.startswith(("4", "8", "92")):
        return "bj" + c
    return "sz" + c


def em_secid(sym):
    s = norm_symbol(sym)
    return ("1." if s.startswith("sh") else "0.") + s[2:]


# ───────────────────────── 指数实时 ─────────────────────────
INDEX_MAIN = [("sh000001", "上证指数"), ("sz399001", "深证成指"), ("sz399006", "创业板指"), ("sh000688", "科创50")]
INDEX_WATCH = [("sh000016", "上证50"), ("sz399006", "创业板指"), ("sh000688", "科创50"),
               ("sh000300", "沪深300"), ("sh000852", "中证1000")]


def sina_hq(symbols):
    """新浪 hq 批量报价，返回 {sym: [fields...]}"""
    out = {}
    for i in range(0, len(symbols), 800):
        part = symbols[i:i + 800]
        txt = get("https://hq.sinajs.cn/list=" + ",".join(part), enc="gbk")
        for m in re.finditer(r'hq_str_(\w+)="([^"]*)"', txt):
            f = m.group(2).split(",")
            if len(f) > 5:
                out[m.group(1)] = f
    return out


def parse_hq(sym, f):
    """解析新浪 A 股/指数完整报价字段"""
    name = f[0]
    op, pre, px, hi, lo = (fnum(f[i], 0.0) for i in (1, 2, 3, 4, 5))
    vol, amt = fnum(f[8], 0.0), fnum(f[9], 0.0)
    if px == 0 and pre:
        px = pre
    chg = px - pre if pre else 0.0
    pct = chg / pre * 100 if pre else 0.0
    date = f[30] if len(f) > 31 else ""
    tm = f[31] if len(f) > 31 else ""
    return dict(symbol=sym, code=sym[2:], name=name, open=op, pre=pre, price=px, high=hi, low=lo,
                vol=vol, amount=amt, chg=round(chg, 3), pct=round(pct, 3), date=date, time=tm)


def index_quotes(symbols):
    raw = sina_hq(list(dict.fromkeys(symbols)))
    return {s: parse_hq(s, raw[s]) for s in raw}


# ───────────────────────── 全市场快照 ─────────────────────────
_NODE_URL = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData"
_CNT_URL = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeStockCount"


def _node_page(node, page, sort="symbol", asc=1):
    txt = get(_NODE_URL, params=dict(page=page, num=100, sort=sort, asc=asc, node=node, _s_r_a="page"), timeout=12, tries=3)
    if not txt or txt.strip() in ("null", "[]"):
        return []
    return json.loads(txt)


def _row(d, kind):
    px = fnum(d.get("trade"), 0.0)
    pre = fnum(d.get("settlement"), 0.0)
    vol = fnum(d.get("volume"), 0.0)
    if px == 0 and vol == 0:
        px_eff = pre
    else:
        px_eff = px
    return dict(symbol=d.get("symbol"), code=d.get("code"), name=d.get("name", ""), kind=kind,
                price=px_eff, pre=pre, open=fnum(d.get("open"), 0.0), high=fnum(d.get("high"), 0.0),
                low=fnum(d.get("low"), 0.0), pct=fnum(d.get("changepercent"), 0.0), vol=vol,
                amount=fnum(d.get("amount"), 0.0), turnover=fnum(d.get("turnoverratio"), 0.0),
                mktcap=fnum(d.get("mktcap"), 0.0) * 1e4, nmc=fnum(d.get("nmc"), 0.0) * 1e4,
                pe=fnum(d.get("per"), 0.0), pb=fnum(d.get("pb"), 0.0), suspended=(vol == 0 and px == 0),
                ticktime=d.get("ticktime", ""))


def node_snapshot(node, kind, workers=6):
    cnt = int(json.loads(get(_CNT_URL, params=dict(node=node))))
    pages = (cnt + 99) // 100
    rows = []
    with ThreadPoolExecutor(workers) as ex:
        for lst in ex.map(lambda p: _safe(_node_page, node, p) or [], range(1, pages + 1)):
            rows.extend(lst)
    seen, out = set(), []
    for d in rows:
        s = d.get("symbol")
        if s and s not in seen:
            seen.add(s)
            out.append(_row(d, kind))
    return out


def _safe(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception:
        return None


def em_snapshot():
    """东财全 A 快照（备用）"""
    rows, pn = [], 1
    while True:
        txt = get("https://push2.eastmoney.com/api/qt/clist/get", referer="https://quote.eastmoney.com/",
                  params=dict(pn=pn, pz=100, po=1, np=1, fltt=2, invt=2, fid="f12",
                              fs="m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048",
                              fields="f2,f3,f5,f6,f8,f12,f13,f14,f15,f16,f17,f18,f20,f21,f9,f23"))
        d = json.loads(txt).get("data") or {}
        diff = d.get("diff") or []
        for x in diff:
            sym = ("sh" if x.get("f13") == 1 else ("bj" if str(x.get("f12", "")).startswith(("4", "8", "92")) else "sz")) + str(x["f12"])
            px = fnum(x.get("f2"), 0.0)
            pre = fnum(x.get("f18"), 0.0)
            vol = fnum(x.get("f5"), 0.0) * 100
            rows.append(dict(symbol=sym, code=x["f12"], name=x.get("f14", ""), kind="stock",
                             price=px or pre, pre=pre, open=fnum(x.get("f17"), 0.0), high=fnum(x.get("f15"), 0.0),
                             low=fnum(x.get("f16"), 0.0), pct=fnum(x.get("f3"), 0.0), vol=vol,
                             amount=fnum(x.get("f6"), 0.0), turnover=fnum(x.get("f8"), 0.0),
                             mktcap=fnum(x.get("f20"), 0.0), nmc=fnum(x.get("f21"), 0.0),
                             pe=fnum(x.get("f9"), 0.0), pb=fnum(x.get("f23"), 0.0),
                             suspended=(not px), ticktime=""))
        if len(diff) < 100 or pn * 100 >= d.get("total", 0):
            break
        pn += 1
    return rows


def stock_snapshot():
    try:
        rows = node_snapshot("hs_a", "stock")
        if len(rows) > 3000:
            return rows, "新浪财经"
    except Exception:
        pass
    return em_snapshot(), "东方财富"


def etf_snapshot():
    try:
        return node_snapshot("etf_hq_fund", "etf")
    except Exception:
        return []


# ───────────────────────── K 线 ─────────────────────────
def _jsonp_list(txt):
    m = re.search(r"\((\[.*\])\)", txt, re.S)
    if not m:
        m = re.search(r"(\[.*\])", txt, re.S)
    return json.loads(m.group(1)) if m else []


def sina_kline(sym, scale=240, n=250):
    """scale: 5/15/30/60/240(日)/1200(周)/7200(月)。返回 list[dict(date,open,high,low,close,vol,amount)]"""
    txt = get("https://quotes.sina.cn/cn/api/jsonp_v2.php/var%20_x=/CN_MarketDataService.getKLineData",
              params=dict(symbol=sym, scale=scale, ma="no", datalen=n), timeout=10)
    out = []
    for d in _jsonp_list(txt):
        out.append(dict(date=d["day"], open=fnum(d["open"]), high=fnum(d["high"]), low=fnum(d["low"]),
                        close=fnum(d["close"]), vol=fnum(d.get("volume"), 0.0),
                        amount=fnum(d.get("amount"), None)))
    return out


def em_kline(sym, klt=101, n=250, fqt=1):
    txt = get("https://push2his.eastmoney.com/api/qt/stock/kline/get", referer="https://quote.eastmoney.com/",
              params=dict(secid=em_secid(sym), klt=klt, fqt=fqt, lmt=n, end="20500101",
                          fields1="f1,f2,f3,f4,f5,f6", fields2="f51,f52,f53,f54,f55,f56,f57"), timeout=10)
    d = json.loads(txt).get("data") or {}
    out = []
    for line in d.get("klines") or []:
        a = line.split(",")
        out.append(dict(date=a[0], open=fnum(a[1]), close=fnum(a[2]), high=fnum(a[3]), low=fnum(a[4]),
                        vol=fnum(a[5], 0.0) * 100, amount=fnum(a[6], 0.0)))
    return out


def daily_kline(sym, n=250):
    try:
        k = sina_kline(sym, 240, n)
        if k:
            return k
    except Exception:
        pass
    try:
        return em_kline(sym, 101, n)
    except Exception:
        return []


def _agg(bars, key):
    out = []
    for b in bars:
        k = key(b["date"])
        if out and out[-1]["_k"] == k:
            o = out[-1]
            o["high"] = max(o["high"], b["high"])
            o["low"] = min(o["low"], b["low"])
            o["close"] = b["close"]
            o["vol"] += b["vol"] or 0
            o["amount"] = (o["amount"] or 0) + (b["amount"] or 0)
            o["date"] = b["date"]
        else:
            o = dict(b)
            o["_k"] = k
            o["amount"] = b["amount"] or 0
            out.append(o)
    for o in out:
        o.pop("_k", None)
    return out


def kline(sym, period="day", n=300):
    sym = norm_symbol(sym)
    if period in ("5", "15", "30", "60"):
        try:
            return sina_kline(sym, int(period), n)
        except Exception:
            return em_kline(sym, int(period), n)
    if period == "week":
        d = daily_kline(sym, min(1023, n * 5))
        return _agg(d, lambda s: dt.date.fromisoformat(s[:10]).isocalendar()[:2])[-n:]
    if period == "month":
        d = daily_kline(sym, 1023)
        return _agg(d, lambda s: s[:7])[-n:]
    return daily_kline(sym, n)


def minline(sym):
    """当日分时：list[dict(t, price, avg, vol)]，以及昨收"""
    sym = norm_symbol(sym)
    out = []
    try:
        txt = get("https://quotes.sina.cn/cn/api/openapi.php/CN_MinlineService.getMinlineData", params=dict(symbol=sym))
        data = (json.loads(txt).get("result") or {}).get("data") or []
        for d in data:
            out.append(dict(t=d["m"][:5], price=fnum(d["p"]), avg=fnum(d.get("avg_p")), vol=fnum(d.get("v"), 0.0)))
    except Exception:
        pass
    if not out:
        try:
            txt = get("https://push2his.eastmoney.com/api/qt/stock/trends2/get", referer="https://quote.eastmoney.com/",
                      params=dict(secid=em_secid(sym), ndays=1, iscr=0, fields1="f1,f2,f3,f4,f5,f6,f7,f8",
                                  fields2="f51,f52,f53,f54,f55,f56,f57,f58"))
            for line in (json.loads(txt).get("data") or {}).get("trends") or []:
                a = line.split(",")
                out.append(dict(t=a[0][11:16], price=fnum(a[2]), avg=fnum(a[7]), vol=fnum(a[5], 0.0) * 100))
        except Exception:
            pass
    return out


# ───────────────────────── 板块 ─────────────────────────
def _sina_board(url):
    txt = get(url, enc="gbk")
    m = re.search(r"=\s*(\{.*\})", txt, re.S)
    if not m:
        return []
    d = json.loads(m.group(1))
    out = []
    for k, v in d.items():
        a = v.split(",")
        if len(a) < 13:
            continue
        out.append(dict(id=a[0], name=a[1], count=int(fnum(a[2], 0)), avg_price=fnum(a[3], 0.0),
                        chg=fnum(a[4], 0.0), pct=fnum(a[5], 0.0), vol=fnum(a[6], 0.0), amount=fnum(a[7], 0.0),
                        lead_symbol=a[8], lead_pct=fnum(a[9], 0.0), lead_price=fnum(a[10], 0.0),
                        lead_name=a[12]))
    return out


def boards(kind="industry"):
    url = ("https://vip.stock.finance.sina.com.cn/q/view/newSinaHy.php" if kind == "industry"
           else "https://vip.stock.finance.sina.com.cn/q/view/newFLJK.php?param=class")
    return _sina_board(url)


def board_members(node):
    rows = []
    for p in range(1, 20):
        lst = _node_page(node, p, sort="changepercent", asc=0)
        rows.extend(lst)
        if len(lst) < 100:
            break
    return [_row(d, "stock") for d in rows]


# ───────────────────────── 龙虎榜 ─────────────────────────
def lhb(days_back=10):
    start = (dt.date.today() - dt.timedelta(days=days_back)).isoformat()
    txt = get("https://datacenter-web.eastmoney.com/api/data/v1/get", referer="https://data.eastmoney.com/",
              params=dict(sortColumns="TRADE_DATE,BILLBOARD_NET_AMT", sortTypes="-1,-1", pageSize=500, pageNumber=1,
                          reportName="RPT_DAILYBILLBOARD_DETAILSNEW",
                          columns="SECURITY_CODE,SECURITY_NAME_ABBR,TRADE_DATE,CLOSE_PRICE,CHANGE_RATE,"
                                  "BILLBOARD_NET_AMT,BILLBOARD_BUY_AMT,BILLBOARD_SELL_AMT,BILLBOARD_DEAL_AMT,"
                                  "ACCUM_AMOUNT,DEAL_NET_RATIO,TURNOVERRATE,FREE_MARKET_CAP,EXPLANATION,EXPLAIN",
                          source="WEB", client="WEB", filter=f"(TRADE_DATE>='{start}')"), timeout=12)
    j = json.loads(txt)
    data = ((j.get("result") or {}).get("data")) or []
    if not data:
        return None, []
    last = max(d["TRADE_DATE"][:10] for d in data)
    agg = {}
    for d in data:
        if d["TRADE_DATE"][:10] != last:
            continue
        c = d["SECURITY_CODE"]
        if c in agg:
            agg[c]["reasons"].append(d.get("EXPLANATION") or "")
            continue
        agg[c] = dict(code=c, symbol=norm_symbol(c), name=d.get("SECURITY_NAME_ABBR"), close=fnum(d.get("CLOSE_PRICE")),
                      pct=fnum(d.get("CHANGE_RATE"), 0.0), net=fnum(d.get("BILLBOARD_NET_AMT"), 0.0),
                      buy=fnum(d.get("BILLBOARD_BUY_AMT"), 0.0), sell=fnum(d.get("BILLBOARD_SELL_AMT"), 0.0),
                      amount=fnum(d.get("ACCUM_AMOUNT"), 0.0), net_ratio=fnum(d.get("DEAL_NET_RATIO"), 0.0),
                      turnover=fnum(d.get("TURNOVERRATE"), 0.0), explain=d.get("EXPLAIN") or "",
                      reasons=[d.get("EXPLANATION") or ""])
    rows = sorted(agg.values(), key=lambda x: -x["net"])
    for r in rows:
        r["reasons"] = list(dict.fromkeys([x for x in r["reasons"] if x]))
    return last, rows


_EM_DC = "https://datacenter-web.eastmoney.com/api/data/v1/get"


def _em_rows(report, flt, sort_col, page_size=100, columns="ALL"):
    txt = get(_EM_DC, referer="https://data.eastmoney.com/", timeout=12,
              params=dict(reportName=report, columns=columns, source="WEB", client="WEB", pageSize=page_size,
                          pageNumber=1, sortColumns=sort_col, sortTypes="-1", filter=flt))
    j = json.loads(txt)
    return ((j.get("result") or {}).get("data")) or []


def seat_kind(name):
    n = name or ""
    if "机构专用" in n:
        return "inst"
    if "沪股通" in n or "深股通" in n:
        return "hk"
    if "自然人" in n or "其他" == n.strip():
        return "other"
    return "dept"


def lhb_detail(code, date):
    """单只股票某日龙虎榜明细：按上榜原因分组的买入/卖出前五席位。code 为 6 位数字，date 为 YYYY-MM-DD。"""
    flt = f"(TRADE_DATE='{date}')(SECURITY_CODE=\"{code}\")"
    with ThreadPoolExecutor(2) as ex:
        fb = ex.submit(_em_rows, "RPT_BILLBOARD_DAILYDETAILSBUY", flt, "BUY")
        fs = ex.submit(_em_rows, "RPT_BILLBOARD_DAILYDETAILSSELL", flt, "SELL")
        buys, sells = fb.result(), fs.result()
    groups = {}

    def seat(d):
        b, s = fnum(d.get("BUY"), 0.0), fnum(d.get("SELL"), 0.0)
        nm = d.get("OPERATEDEPT_NAME") or "--"
        return dict(name=nm, kind=seat_kind(nm), buy=b, sell=s, net=b - s)

    for side, data in (("buy", buys), ("sell", sells)):
        for d in data:
            g = groups.setdefault(d.get("EXPLANATION") or "", dict(reason=d.get("EXPLANATION") or "", buy=[], sell=[]))
            g[side].append(seat(d))
    out = []
    for g in groups.values():
        g["buy"].sort(key=lambda x: -x["buy"])
        g["sell"].sort(key=lambda x: -x["sell"])
        g["buy"], g["sell"] = g["buy"][:5], g["sell"][:5]
        # 同一席位可能同时出现在买入、卖出前五，合计时去重
        uniq = {}
        for x in g["buy"] + g["sell"]:
            uniq[(x["name"], round(x["buy"]), round(x["sell"]))] = x
        tot = dict(buy=0.0, sell=0.0, inst=0.0, hk=0.0, dept=0.0, inst_n_buy=0, inst_n_sell=0)
        for x in uniq.values():
            tot["buy"] += x["buy"]
            tot["sell"] += x["sell"]
            k = x["kind"] if x["kind"] in ("inst", "hk") else "dept"
            tot[k] += x["net"]
            if x["kind"] == "inst":
                tot["inst_n_buy" if x["net"] > 0 else "inst_n_sell"] += 1
        tot["net"] = tot["buy"] - tot["sell"]
        g["total"] = tot
        out.append(g)
    return out


def lhb_history(code, days=180):
    """个股近 days 天的上榜记录（含上榜后 1/5 日涨跌幅）。"""
    start = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    data = _em_rows("RPT_DAILYBILLBOARD_DETAILSNEW", f"(SECURITY_CODE=\"{code}\")(TRADE_DATE>='{start}')",
                    "TRADE_DATE", 60,
                    "TRADE_DATE,SECURITY_NAME_ABBR,EXPLANATION,EXPLAIN,CLOSE_PRICE,CHANGE_RATE,BILLBOARD_NET_AMT,BILLBOARD_BUY_AMT,"
                    "BILLBOARD_SELL_AMT,TURNOVERRATE,DEAL_AMOUNT_RATIO,ACCUM_AMOUNT,FREE_MARKET_CAP,"
                    "D1_CLOSE_ADJCHRATE,D5_CLOSE_ADJCHRATE,D10_CLOSE_ADJCHRATE")
    out, seen = [], set()
    for d in data:
        k = (d["TRADE_DATE"][:10], d.get("EXPLANATION"))
        if k in seen:
            continue
        seen.add(k)
        out.append(dict(date=k[0], name=d.get("SECURITY_NAME_ABBR") or "", reason=d.get("EXPLANATION") or "", explain=d.get("EXPLAIN") or "",
                        close=fnum(d.get("CLOSE_PRICE")), pct=fnum(d.get("CHANGE_RATE")),
                        net=fnum(d.get("BILLBOARD_NET_AMT"), 0.0), buy=fnum(d.get("BILLBOARD_BUY_AMT"), 0.0),
                        sell=fnum(d.get("BILLBOARD_SELL_AMT"), 0.0), turnover=fnum(d.get("TURNOVERRATE")),
                        deal_ratio=fnum(d.get("DEAL_AMOUNT_RATIO")), amount=fnum(d.get("ACCUM_AMOUNT")),
                        float_cap=fnum(d.get("FREE_MARKET_CAP")), d1=fnum(d.get("D1_CLOSE_ADJCHRATE")),
                        d5=fnum(d.get("D5_CLOSE_ADJCHRATE")), d10=fnum(d.get("D10_CLOSE_ADJCHRATE"))))
    out.sort(key=lambda x: x["date"], reverse=True)
    return out


# ───────────────────────── 搜索 ─────────────────────────
def suggest(key):
    try:
        txt = get("https://suggest3.sinajs.cn/suggest/type=11,12,15,21,22,23,24,25,26,31,33,81,82&key=" +
                  requests.utils.quote(key), enc="gbk", timeout=6)
        m = re.search(r'"(.*)"', txt)
        out = []
        for item in (m.group(1).split(";") if m else []):
            a = item.split(",")
            if len(a) > 4 and a[3][:2] in ("sh", "sz", "bj"):
                out.append(dict(symbol=a[3], code=a[2], name=a[4] or a[0]))
        return out
    except Exception:
        return []
