# -*- coding: utf-8 -*-
"""
技术面分析与加权评分引擎（纯 numpy）
参考并整合的开源/公开思路：
  · 经典指标：MA/EMA、MACD、KDJ、RSI、BOLL、CCI、OBV、ATR、BIAS、WR、DMI(ADX)、MFI、CMF —— 参照 TA-Lib / stockstats / MyTT 公式
  · 量价与资金：量比、成交量 Z-Score 异动、OBV 背离、威廉 A/D、蔡金资金流 —— 参照 InStock / AKShare 社区策略
  · 选股策略：海龟突破、放量上涨、停机坪、回踩年线、均线多头、平台突破、高而窄旗形 —— 参照 myhhub/stock(InStock)、sngyai/Sequoia
  · K 线形态：锤子线、吞没、启明/黄昏星、十字星、三红兵/三黑鸦、长上影、跳空缺口 —— 参照 TA-Lib CDL 形态定义
  · 主力阶段：威科夫(Wyckoff)吸筹/派发、量价配合与筹码位置
"""
import math
import numpy as np

DEFAULT_WEIGHTS = dict(trend=25, momentum=20, volume=25, pattern=15, position=15)
CAPS = dict(trend=20.0, momentum=16.0, volume=20.0, pattern=14.0, position=14.0)


# ───────────────────────── 基础指标 ─────────────────────────
def sma(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        c = np.cumsum(np.insert(x, 0, 0.0))
        out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def ema(x, n):
    out = np.empty(len(x))
    if not len(x):
        return out
    a = 2.0 / (n + 1)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def sma_cn(x, n, m=1):
    """通达信 SMA(X,N,M)"""
    out = np.empty(len(x))
    if not len(x):
        return out
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = (m * x[i] + (n - m) * out[i - 1]) / n
    return out


def rolling_max(x, n):
    out = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        out[i] = np.max(x[i - n + 1:i + 1])
    return out


def rolling_min(x, n):
    out = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        out[i] = np.min(x[i - n + 1:i + 1])
    return out


def macd(c, f=12, s=26, m=9):
    dif = ema(c, f) - ema(c, s)
    dea = ema(dif, m)
    return dif, dea, (dif - dea) * 2


def kdj(h, l, c, n=9):
    hh = np.array([np.max(h[max(0, i - n + 1):i + 1]) for i in range(len(c))])
    ll = np.array([np.min(l[max(0, i - n + 1):i + 1]) for i in range(len(c))])
    rsv = np.where(hh - ll > 0, (c - ll) / np.where(hh - ll > 0, hh - ll, 1) * 100, 50.0)
    k = sma_cn(rsv, 3)
    d = sma_cn(k, 3)
    return k, d, 3 * k - 2 * d


def rsi(c, n):
    d = np.diff(c, prepend=c[0])
    up = sma_cn(np.maximum(d, 0), n)
    dn = sma_cn(np.abs(d), n)
    return np.where(dn > 0, up / np.where(dn > 0, dn, 1) * 100, 50.0)


def boll(c, n=20, k=2):
    mid = sma(c, n)
    sd = np.full(len(c), np.nan)
    for i in range(n - 1, len(c)):
        sd[i] = np.std(c[i - n + 1:i + 1])
    return mid, mid + k * sd, mid - k * sd


def atr(h, l, c, n=14):
    pc = np.insert(c[:-1], 0, c[0])
    tr = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    return sma_cn(tr, n)


def obv(c, v):
    d = np.sign(np.diff(c, prepend=c[0]))
    return np.cumsum(d * v)


def cci(h, l, c, n=14):
    tp = (h + l + c) / 3
    ma = sma(tp, n)
    md = np.full(len(c), np.nan)
    for i in range(n - 1, len(c)):
        md[i] = np.mean(np.abs(tp[i - n + 1:i + 1] - ma[i]))
    return np.where(md > 0, (tp - ma) / (0.015 * np.where(md > 0, md, 1)), 0)


def mfi(h, l, c, v, n=14):
    tp = (h + l + c) / 3
    mf = tp * v
    pos = np.where(np.diff(tp, prepend=tp[0]) > 0, mf, 0)
    neg = np.where(np.diff(tp, prepend=tp[0]) < 0, mf, 0)
    ps, ns = sma(pos, n) * n, sma(neg, n) * n
    return np.where(ns > 0, 100 - 100 / (1 + ps / np.where(ns > 0, ns, 1)), 100.0)


def cmf(h, l, c, v, n=20):
    rng = np.where(h - l > 0, h - l, 1)
    mfm = ((c - l) - (h - c)) / rng
    mfm = np.where(h - l > 0, mfm, 0)
    num = sma(mfm * v, n)
    den = sma(v, n)
    return np.where(den > 0, num / np.where(den > 0, den, 1), 0)


def adx(h, l, c, n=14):
    up = np.diff(h, prepend=h[0])
    dn = -np.diff(l, prepend=l[0])
    pdm = np.where((up > dn) & (up > 0), up, 0)
    ndm = np.where((dn > up) & (dn > 0), dn, 0)
    tr = atr(h, l, c, 1)
    trn = sma_cn(tr, n)
    trn = np.where(trn > 0, trn, 1e-9)
    pdi = sma_cn(pdm, n) / trn * 100
    ndi = sma_cn(ndm, n) / trn * 100
    dx = np.where(pdi + ndi > 0, np.abs(pdi - ndi) / np.where(pdi + ndi > 0, pdi + ndi, 1) * 100, 0)
    return pdi, ndi, sma_cn(dx, n)


def _cross_up(a, b, look=3):
    n = len(a)
    for i in range(max(1, n - look), n):
        if a[i - 1] <= b[i - 1] and a[i] > b[i]:
            return True
    return False


def _cross_dn(a, b, look=3):
    n = len(a)
    for i in range(max(1, n - look), n):
        if a[i - 1] >= b[i - 1] and a[i] < b[i]:
            return True
    return False


def _nz(x, d=0.0):
    try:
        x = float(x)
        return d if (math.isnan(x) or math.isinf(x)) else x
    except Exception:
        return d


# ───────────────────────── 图表指标包 ─────────────────────────
def chart_indicators(bars):
    if not bars:
        return {}
    c = np.array([b["close"] for b in bars], float)
    h = np.array([b["high"] for b in bars], float)
    l = np.array([b["low"] for b in bars], float)
    dif, dea, hist = macd(c)
    k, d, j = kdj(h, l, c)
    mid, up, lo = boll(c)
    r = lambda a: [None if (x != x) else round(float(x), 3) for x in a]  # noqa
    return dict(ma5=r(sma(c, 5)), ma10=r(sma(c, 10)), ma20=r(sma(c, 20)), ma60=r(sma(c, 60)),
                dif=r(dif), dea=r(dea), macd=r(hist), k=r(k), d=r(d), j=r(j),
                boll_mid=r(mid), boll_up=r(up), boll_lo=r(lo), rsi6=r(rsi(c, 6)), rsi12=r(rsi(c, 12)))


# ───────────────────────── 核心分析 ─────────────────────────
def analyze(bars, vol_scale=1.0, ctx=None, weights=None):
    """
    bars: 日线(最后一根为今日，可为盘中)，dict(open,high,low,close,vol)
    vol_scale: 今日成交量放大系数（盘中按已交易时段推算全天量）
    ctx: dict(board_pct=行业涨跌幅, lhb_net=龙虎榜净买额, is_etf=bool)
    返回 dict(score, parts, tags, phases, signals, support, resist, ...)
    """
    ctx = ctx or {}
    w = dict(DEFAULT_WEIGHTS)
    if weights:
        w.update({k: float(v) for k, v in weights.items() if k in w})
    n = len(bars)
    if n < 22:
        return None
    o = np.array([b["open"] for b in bars], float)
    h = np.array([b["high"] for b in bars], float)
    l = np.array([b["low"] for b in bars], float)
    c = np.array([b["close"] for b in bars], float)
    v = np.array([b["vol"] or 0.0 for b in bars], float)
    v_eff = v.copy()
    v_eff[-1] = v[-1] * max(1.0, vol_scale)
    v_eff = np.where(v_eff > 0, v_eff, 1.0)

    ma5, ma10, ma20, ma30, ma60 = sma(c, 5), sma(c, 10), sma(c, 20), sma(c, 30), sma(c, 60)
    ma120 = sma(c, 120)
    ma250 = sma(c, 250) if n >= 250 else np.full(n, np.nan)
    dif, dea, hist = macd(c)
    k, d, j = kdj(h, l, c)
    r6, r12 = rsi(c, 6), rsi(c, 12)
    bmid, bup, blo = boll(c)
    a14 = atr(h, l, c)
    ob = obv(c, v_eff)
    cc = cci(h, l, c)
    mf = mfi(h, l, c, v_eff)
    cm = cmf(h, l, c, v_eff)
    pdi, ndi, ax = adx(h, l, c)
    vma5 = sma(v_eff, 5)
    vma20 = sma(v_eff, 20)

    C, O, H, L = c[-1], o[-1], h[-1], l[-1]
    pc = c[-2]
    pct = (C / pc - 1) * 100 if pc else 0
    body = C - O
    rng = max(H - L, 1e-9)
    up_sh = H - max(C, O)
    lo_sh = min(C, O) - L
    vr = v_eff[-1] / max(np.mean(v_eff[-6:-1]), 1)        # 量比(对前5日均量)
    vz = (v_eff[-1] - np.mean(v_eff[-21:-1])) / max(np.std(v_eff[-21:-1]), 1)  # 成交量 Z
    is_etf = bool(ctx.get("is_etf"))
    big = 1.5 if is_etf else 4.0           # "大阳/大阴"阈值
    tags, signals = [], []
    P = dict(trend=0.0, momentum=0.0, volume=0.0, pattern=0.0, position=0.0, extra=0.0)

    def sig(cat, pts, text, kind=None):
        P[cat] += pts
        if text:
            signals.append(dict(cat=cat, pts=round(pts, 1), text=text,
                                kind=kind or ("bull" if pts > 0 else "bear" if pts < 0 else "neutral")))

    # ── 1. 趋势 ──
    m5, m10, m20 = _nz(ma5[-1]), _nz(ma10[-1]), _nz(ma20[-1])
    m60 = _nz(ma60[-1], _nz(ma30[-1], m20))
    if m5 > m10 > m20 > m60 > 0:
        sig("trend", 8, "均线多头排列(5>10>20>60)")
    elif m5 > m10 > m20 > 0:
        sig("trend", 4, "短期均线多头")
    elif 0 < m5 < m10 < m20 < m60:
        sig("trend", -8, "均线空头排列")
    elif 0 < m5 < m10 < m20:
        sig("trend", -4, "短期均线空头")
    s20 = (ma20[-1] / ma20[-6] - 1) * 100 if n > 26 and ma20[-6] > 0 else 0
    if s20 > 1.0:
        sig("trend", 4, f"20日线上行({s20:+.1f}%/周)")
    elif s20 < -1.0:
        sig("trend", -4, f"20日线下行({s20:+.1f}%/周)")
    if m60 and C > m60:
        sig("trend", 3, None)
    elif m60:
        sig("trend", -3, None)
    m120 = _nz(ma120[-1])
    if m120:
        sig("trend", 2 if C > m120 else -2, None)
    adxv, pdiv, ndiv = _nz(ax[-1]), _nz(pdi[-1]), _nz(ndi[-1])
    if adxv > 25:
        sig("trend", 3 if pdiv > ndiv else -3, f"DMI 趋势{'向上' if pdiv > ndiv else '向下'}(ADX {adxv:.0f})")

    # ── 2. 动量 ──
    if _cross_up(dif, dea):
        sig("momentum", 6 if dif[-1] < 0 else 5, "MACD 金叉" + ("(零轴下)" if dif[-1] < 0 else "(零轴上)"))
    elif _cross_dn(dif, dea):
        sig("momentum", -5, "MACD 死叉")
    if hist[-1] > hist[-2] and dif[-1] > 0:
        sig("momentum", 3, None)
    elif hist[-1] < hist[-2] and dif[-1] < 0:
        sig("momentum", -3, None)
    if _cross_up(k, d, 2) and k[-1] < 35:
        sig("momentum", 4, "KDJ 低位金叉")
    elif _cross_dn(k, d, 2) and k[-1] > 70:
        sig("momentum", -4, "KDJ 高位死叉")
    if j[-1] > 100:
        sig("momentum", -2, "KDJ J值超买")
    elif j[-1] < 0:
        sig("momentum", 2, "KDJ J值超卖")
    if 50 <= r12[-1] <= 72:
        sig("momentum", 2, None)
    elif r12[-1] < 40:
        sig("momentum", -2, None)
    if r6[-1] > 85:
        sig("momentum", -3, f"RSI6 超买({r6[-1]:.0f})")
    elif r6[-1] < 18:
        sig("momentum", 3, f"RSI6 超卖({r6[-1]:.0f})")
    if cc[-1] > 100 and cc[-2] <= 100:
        sig("momentum", 2, "CCI 上穿100")
    elif cc[-1] < -100 and cc[-2] >= -100:
        sig("momentum", -2, "CCI 下破-100")
    # 底/顶背离：价格新低而 MACD 不新低
    if n > 40:
        w1, w2 = slice(-20, None), slice(-40, -20)
        if c[w1].min() < c[w2].min() and dif[w1].min() > dif[w2].min() and hist[-1] > hist[-2]:
            sig("momentum", 4, "MACD 底背离")
        if c[w1].max() > c[w2].max() and dif[w1].max() < dif[w2].max() and hist[-1] < hist[-2]:
            sig("momentum", -4, "MACD 顶背离")

    # ── 3. 量能/资金 ──
    if vr >= 2 and pct > 2:
        sig("volume", 6, f"放量上涨(量比{vr:.1f})")
    elif vr >= 1.3 and pct > 0:
        sig("volume", 3, f"温和放量(量比{vr:.1f})")
    elif vr >= 2 and pct < -2:
        sig("volume", -6, f"放量下跌(量比{vr:.1f})")
    elif vr < 0.6 and pct < 0 and C > m20 > 0:
        sig("volume", 2, "缩量回调")
    elif vr >= 2.5 and abs(pct) < 1 and C > m60 > 0 and C >= np.max(c[-60:]) * 0.92:
        sig("volume", -3, "高位放量滞涨")
    if vz > 3:
        tags.append("量能异动")
        sig("volume", 2 if pct > 0 else -2, f"成交量突变(Z={vz:.1f})")
    ob_s = ob[-1] - ob[-11] if n > 11 else 0
    pr_s = c[-1] - c[-11] if n > 11 else 0
    if ob_s > 0 and pr_s <= 0:
        sig("volume", 3, "OBV 走强/价未涨(资金潜伏)")
    elif ob_s < 0 and pr_s >= 0:
        sig("volume", -3, "OBV 走弱/价未跌(资金流出)")
    elif ob_s > 0 and pr_s > 0:
        sig("volume", 2, None)
    elif ob_s < 0 and pr_s < 0:
        sig("volume", -2, None)
    cmv = _nz(cm[-1])
    if cmv > 0.15:
        sig("volume", 3, f"CMF 资金净流入({cmv:.2f})")
    elif cmv < -0.15:
        sig("volume", -3, f"CMF 资金净流出({cmv:.2f})")
    mfv = _nz(mf[-1], 50)
    if mfv > 85:
        sig("volume", -2, f"MFI 过热({mfv:.0f})")
    elif mfv < 20:
        sig("volume", 2, f"MFI 低位({mfv:.0f})")
    up_v = v_eff[-20:][np.diff(c[-21:]) > 0].sum() if n > 21 else 0
    dn_v = v_eff[-20:][np.diff(c[-21:]) < 0].sum() if n > 21 else 0
    udr = up_v / dn_v if dn_v > 0 else 3.0

    # ── 4. K线形态 ──
    hi20 = np.max(h[-21:-1])
    lo20 = np.min(l[-21:-1])
    hi55 = np.max(h[-56:-1]) if n > 56 else hi20
    if C > hi55 and vr > 1.3:
        sig("pattern", 6, "海龟突破(创55日新高)")
    elif C > hi20 and vr > 1.2:
        sig("pattern", 4, "突破20日高点")
    if C < lo20 and vr > 1.2:
        sig("pattern", -5, "跌破20日低点")
    if lo_sh > 2 * abs(body) and up_sh < 0.3 * rng and c[-1] <= np.min(c[-10:]) * 1.03 and rng / pc > 0.02:
        sig("pattern", 4, "锤子线(低位探底回升)")
    if up_sh > 2 * abs(body) and lo_sh < 0.3 * rng and C >= np.max(c[-20:]) * 0.95 and rng / pc > 0.02:
        sig("pattern", -4, "射击之星/长上影(高位)")
    if c[-2] < o[-2] and C > O and C > o[-2] and O < c[-2] and (C - O) > (o[-2] - c[-2]):
        sig("pattern", 4, "看涨吞没")
    if c[-2] > o[-2] and C < O and C < o[-2] and O > c[-2] and (O - C) > (c[-2] - o[-2]):
        sig("pattern", -4, "看跌吞没")
    if n > 3:
        b1, b2 = c[-3] - o[-3], c[-2] - o[-2]
        if b1 < 0 and abs(b1) / c[-3] > 0.02 and abs(b2) / c[-2] < 0.008 and body > 0 and C > (o[-3] + c[-3]) / 2:
            sig("pattern", 5, "启明星")
        if b1 > 0 and abs(b1) / c[-3] > 0.02 and abs(b2) / c[-2] < 0.008 and body < 0 and C < (o[-3] + c[-3]) / 2:
            sig("pattern", -5, "黄昏星")
        if all(c[i] > o[i] and c[i] > c[i - 1] for i in (-3, -2, -1)):
            sig("pattern", 3, "红三兵")
        if all(c[i] < o[i] and c[i] < c[i - 1] for i in (-3, -2, -1)):
            sig("pattern", -3, "三只乌鸦")
    if L > h[-2] * 1.001:
        sig("pattern", 3, "向上跳空缺口")
    elif H < l[-2] * 0.999:
        sig("pattern", -3, "向下跳空缺口")
    if pct > big and body / rng > 0.6:
        sig("pattern", 3, "大阳线")
    elif pct < -big and -body / rng > 0.6:
        sig("pattern", -3, "大阴线")
    # 停机坪：前3日内有涨停/大涨，之后小幅震荡
    if n > 6 and not is_etf:
        jump = [(c[i] / c[i - 1] - 1) * 100 for i in range(-5, -2)]
        if max(jump) > 9.5 and all(abs(c[i] / c[i - 1] - 1) < 0.03 for i in (-2, -1)):
            sig("pattern", 4, "停机坪(涨停后横盘蓄势)")
    # 平台突破：前20日振幅窄
    if n > 25:
        box = (np.max(h[-21:-1]) - np.min(l[-21:-1])) / np.min(l[-21:-1])
        if box < (0.06 if is_etf else 0.12) and C > np.max(h[-21:-1]) and vr > 1.3:
            sig("pattern", 4, "平台整理后突破")
    # 回踩年线
    m250 = _nz(ma250[-1])
    if m250 and abs(L / m250 - 1) < 0.02 and C > m250 and np.max(c[-60:]) > m250 * 1.1:
        sig("pattern", 3, "回踩年线企稳")

    # ── 5. 位置/风险 ──
    bias20 = (C / m20 - 1) * 100 if m20 else 0
    lim = 0.5 if is_etf else 1.0
    if bias20 > 15 * lim:
        sig("position", -5, f"偏离20日线过大(BIAS {bias20:+.1f}%)")
    elif bias20 > 8 * lim:
        sig("position", -2, None)
    elif bias20 < -12 * lim:
        sig("position", 4, f"超跌(BIAS {bias20:+.1f}%)")
    elif -5 * lim < bias20 < 4 * lim and C > m20:
        sig("position", 3, None)
    bu, bl = _nz(bup[-1]), _nz(blo[-1])
    bpos = (C - bl) / (bu - bl) if bu > bl else 0.5
    if bpos > 1.05:
        sig("position", -3, "突破布林上轨(短线过热)")
    elif bpos < -0.05:
        sig("position", 3, "跌破布林下轨(超卖)")
    hi60, lo60 = np.max(h[-60:]), np.min(l[-60:])
    pos60 = (C - lo60) / (hi60 - lo60) if hi60 > lo60 else 0.5
    hi120, lo120 = np.max(h[-120:]), np.min(l[-120:])
    pos120 = (C - lo120) / (hi120 - lo120) if hi120 > lo120 else 0.5
    g20 = (C / c[-21] - 1) * 100 if n > 21 else 0
    g10 = (C / c[-11] - 1) * 100 if n > 11 else 0
    g60 = (C / c[-61] - 1) * 100 if n > 61 else 0
    if pos60 > 0.92 and g20 > 40 * lim:
        sig("position", -5, f"高位风险(20日涨{g20:.0f}%)")
    if g10 > 50 * lim:
        sig("position", -3, f"短期涨幅过大(10日{g10:.0f}%)")
    if pos120 < 0.25 and g20 > -5:
        sig("position", 2, None)

    # 支撑/压力：前高前低(±5根确认的波段点) + 中长期均线；以昨日收盘为基准判定触及/突破
    look = min(n - 3, 120)
    hs, ls = h[-look - 3:-3], l[-look - 3:-3]
    W = 5
    swing_hi = [hs[i] for i in range(W, len(hs) - W) if hs[i] == max(hs[i - W:i + W + 1])]
    swing_lo = [ls[i] for i in range(W, len(ls) - W) if ls[i] == min(ls[i - W:i + W + 1])]
    lv = [x for x in (m60, _nz(ma120[-1]), m250) if x]
    P0 = c[-2]
    r_prev = [x for x in swing_hi + lv if x > P0 * 1.005]
    s_prev = [x for x in swing_lo + lv if x < P0 * 0.995]
    R0 = min(r_prev) if r_prev else None
    S0 = max(s_prev) if s_prev else None
    tol = 0.006 if is_etf else 0.01
    if R0 and C > R0 * (1 + tol * 0.3):
        if vr > 1.1:
            sig("position", 4, f"放量突破压力位 {R0:.2f}")
        else:
            sig("position", 2, f"突破压力位 {R0:.2f}")
        tags.append("突破压力位")
    elif R0 and H >= R0 * (1 - tol * 0.5) and P0 >= R0 * 0.95:
        sig("position", -1, f"触及压力位 {R0:.2f}")
        tags.append("触及压力位")
    if S0 and C < S0 * (1 - tol * 0.3):
        sig("position", -4, f"跌破支撑位 {S0:.2f}")
        tags.append("跌破支撑位")
    elif S0 and L <= S0 * (1 + tol * 0.5) and P0 <= S0 * 1.05:
        sig("position", 2 if C > O else 1, f"触及支撑位 {S0:.2f}")
        tags.append("触及支撑位")
    res_c = [x for x in swing_hi + lv + [bu] if x and x > C * 1.003]
    sup_c = [x for x in swing_lo + lv + [bl] if x and x < C * 0.997]
    resist = min(res_c) if res_c else float(np.max(h[-look:]))
    support = max(sup_c) if sup_c else float(np.min(l[-look:]))

    # ── 6. 外部加成 ──
    bp = ctx.get("board_pct")
    if bp is not None:
        if bp > 2:
            sig("extra", 2, f"所属板块强势({bp:+.1f}%)")
        elif bp < -2:
            sig("extra", -2, f"所属板块弱势({bp:+.1f}%)")
    ln = ctx.get("lhb_net")
    if ln:
        sig("extra", 3 if ln > 0 else -3, f"龙虎榜净{'买入' if ln > 0 else '卖出'} {abs(ln) / 1e8:.2f}亿")

    # ── 主力/阶段识别 ──
    phases = []
    rng20 = (np.max(h[-20:]) - np.min(l[-20:])) / max(np.min(l[-20:]), 1e-9)
    if pos120 < 0.4 and rng20 < (0.08 if is_etf else 0.18) and udr > 1.2 and ob_s > 0:
        phases.append("主力吸筹")
    if pos120 > 0.75 and g60 > 25 * lim and abs(g10) < 6 * lim and udr < 0.9:
        phases.append("主力派筹")
    if vr >= 1.8 and pct > (1.5 if is_etf else 4) and body / rng > 0.5:
        prior_up = n > 6 and max((c[i] / c[i - 1] - 1) for i in range(-6, -1)) > (0.03 if is_etf else 0.07)
        phases.append("主力接力" if prior_up and C > m20 else "主力介入")
    if vr >= 1.8 and pct < -(1.5 if is_etf else 4) and -body / rng > 0.5:
        phases.append("主力离场")
    if m5 > m10 > m20 and g10 > (3 if is_etf else 8):
        phases.append("拉升阶段")
    elif 0 < m5 < m10 < m20 and g10 < -(3 if is_etf else 8):
        phases.append("下跌阶段")
    if m20 > m60 > 0 and s20 > 0 and (L <= m10 * 1.01 or L <= m20 * 1.01) and C >= m20 and vr < 1.0 and g10 < 3:
        phases.append("回踩")
    if m20 < m60 and pos60 < 0.35 and np.min(l[-6:]) <= lo60 * 1.02 and pct > 0 and C > m5 \
            and C / np.min(l[-6:]) - 1 > (0.02 if is_etf else 0.05):
        phases.append("反弹")
    for t in tags:
        if t in ("突破压力位", "触及压力位", "跌破支撑位", "触及支撑位"):
            phases.append(t)
    phases = list(dict.fromkeys(phases))

    # ── 加权汇总 ──
    tot_w = sum(w.values()) or 1
    raw = 0.0
    parts = {}
    for key in ("trend", "momentum", "volume", "pattern", "position"):
        x = max(-1.0, min(1.0, P[key] / CAPS[key]))
        parts[key] = round((x + 1) * 50, 1)
        raw += x * w[key]
    score = 50 + 50 * raw / tot_w + P["extra"] * 1.5
    score = max(0.0, min(100.0, score))

    return dict(score=round(score, 1), parts=parts, phases=phases, tags=list(dict.fromkeys(tags)),
                signals=signals, support=round(support, 3), resist=round(resist, 3),
                vr=round(float(vr), 2), vz=round(float(vz), 2), bias20=round(bias20, 2),
                rsi6=round(float(r6[-1]), 1), j=round(float(j[-1]), 1), adx=round(adxv, 1),
                cmf=round(cmv, 3), mfi=round(mfv, 1), pos60=round(pos60, 2), g20=round(g20, 2),
                g5=round((C / c[-6] - 1) * 100, 2) if n > 6 else 0, atr_pct=round(_nz(a14[-1]) / C * 100, 2))
