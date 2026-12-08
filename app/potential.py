# -*- coding: utf-8 -*-
"""
潜在机会 / 潜在风险 评分 (0~100，未过位置门槛记 0)

潜在机会 = 低位门槛(120日区间位置<35% 或 距年内高点回撤>35%)
          + 低位深度 + 贴近近期低点(未明显反弹) + 低波动/缩量收敛(“安静的底”)
          + 止跌/转折触发(假跌破收回 Spring、KDJ/MACD 低位金叉、止跌K线)
          - 仍在急跌 / 放量杀跌 / 已明显反弹
潜在风险 = 高位门槛(120日区间位置>80% 且 60日涨幅>25%/偏离60日线>15%，或 距年内低点>80%)
          + 透支程度(偏离60日线、20日涨幅、20日线斜率、波动率)
          + 见顶触发(RSI 超买回落、MACD 高位死叉、看跌吞没、跌破10日线、KDJ 高位死叉、向下跳空、顶背离)
          + 量价背离/派发(新高缩量、放量滞涨、派发日、OBV 走弱)

参考：威科夫 Spring/派发、欧奈尔派发日、Minervini VCP(波动收敛)、MACD/RSI 背离、A股短期反转效应、低波动异象。
各项权重经本地全市场日K walk-forward 回测(约20万样本，前/后半段分别检验方向一致)调整；
CALIB 为各分数段的历史 20 日表现(相对同期全市场的超额)，仅供参考，不构成投资建议。
"""
import numpy as np
from analysis import sma, macd, rsi, kdj, obv, atr, _nz, _cross_up, _cross_dn

# 榜单最低分（回测：个股机会≥50 跑赢全市场≈61%；风险≥30 跑输≈81%；ETF 机会≥40 跑赢全部ETF≈56%）
MIN_SHOW = dict(opp=50, risk=30, etf_opp=40, etf_risk=30)
# 回测校准(2026 年全市场日K walk-forward，步长3日，约20万样本；ETF 单独统计约2.5万样本)
# (分数下限, 上限, 未来20日相对同期均值的超额%, 跑赢概率%)
CALIB = {
    "opp": [(0, 20, -0.94, 41.3), (20, 30, 0.19, 45.0), (30, 40, 1.26, 49.9), (40, 50, 2.39, 54.3),
            (50, 60, 3.77, 61.1), (60, 70, 5.48, 70.2), (70, 101, 5.50, 71.0)],
    "risk": [(0, 20, -7.79, 27.2), (20, 30, -10.40, 24.5), (30, 40, -13.64, 19.1), (40, 50, -18.59, 14.6),
             (50, 60, -23.02, 8.8), (60, 101, -21.95, 13.4)],
    "etf_opp": [(0, 20, -1.07, 42.9), (20, 30, -0.04, 45.4), (30, 40, 1.16, 53.0), (40, 50, 1.84, 56.5),
                (50, 60, 3.67, 66.3), (60, 101, 4.29, 69.6)],
    "etf_risk": [(0, 20, -2.85, 38.5), (20, 30, -5.77, 33.6), (30, 40, -12.58, 16.2), (40, 50, -24.10, 3.9),
                 (50, 60, -28.64, 0.0), (60, 101, -32.28, 0.0)],
}


def _pivots(x, w, kind):
    out = []
    for i in range(w, len(x) - w):
        seg = x[i - w:i + w + 1]
        if (kind == "lo" and x[i] == seg.min()) or (kind == "hi" and x[i] == seg.max()):
            if not out or i - out[-1][0] > w:
                out.append((i, float(x[i])))
    return out


class _Acc:
    def __init__(self):
        self.s, self.why, self.tags = 0.0, [], []

    def add(self, pts, text, tag=None, info=False):
        if abs(pts) < 0.5 and not info:
            return
        self.s += pts
        self.why.append(dict(text=text, pts=round(pts, 1)))
        if tag:
            self.tags.append(tag)


def calib(kind, score):
    for lo, hi, ex, win in CALIB.get(kind, []):
        if lo <= score < hi:
            return dict(ex=ex, win=win)
    return None


def potential(bars, vol_scale=1.0, is_etf=False):
    n = len(bars)
    if n < 70:
        return None
    o = np.array([b["open"] for b in bars], float)
    h = np.array([b["high"] for b in bars], float)
    l = np.array([b["low"] for b in bars], float)
    c = np.array([b["close"] for b in bars], float)
    v = np.array([b["vol"] or 0.0 for b in bars], float)
    v[-1] = v[-1] * max(1.0, vol_scale)
    v = np.where(v > 0, v, 1.0)
    C, O, H, L = c[-1], o[-1], h[-1], l[-1]
    if C <= 0:
        return None
    k_ = 0.5 if is_etf else 1.0
    ma5, ma10, ma20, ma60 = sma(c, 5), sma(c, 10), sma(c, 20), sma(c, 60)
    m5, m10, m20, m60 = _nz(ma5[-1]), _nz(ma10[-1]), _nz(ma20[-1]), _nz(ma60[-1])
    dif, dea, _ = macd(c)
    r6, r14 = rsi(c, 6), rsi(c, 14)
    kk, dd, _ = kdj(h, l, c)
    ob = obv(c, v)
    a14 = atr(h, l, c)
    look = min(n, 250)
    hiN, loN = np.max(h[-look:]), np.min(l[-look:])
    hi120, lo120 = np.max(h[-120:]), np.min(l[-120:])
    pos = (C - lo120) / (hi120 - lo120) if hi120 > lo120 else 0.5
    dd_hi = (C / hiN - 1) * 100
    up_lo = (C / loN - 1) * 100
    g5 = (C / c[-6] - 1) * 100
    g20 = (C / c[-21] - 1) * 100
    g60 = (C / c[-61] - 1) * 100
    pct = (C / c[-2] - 1) * 100
    vr = v[-1] / max(np.mean(v[-6:-1]), 1)
    bias60 = (C / m60 - 1) * 100 if m60 else 0
    atr_p = _nz(a14[-1]) / C * 100
    ob_s = (ob[-1] - ob[-21]) / max(np.sum(v[-20:]), 1)
    lo20 = np.min(l[-20:])
    up20 = (C / lo20 - 1) * 100                       # 距20日低点
    days_lo = int(np.argmin(l[-60:][::-1]))           # 60日最低点距今天数
    contr = (np.max(h[-10:]) - np.min(l[-10:])) / max(np.max(h[-40:]) - np.min(l[-40:]), 1e-9)
    vdry = np.mean(v[-5:]) / np.mean(v[-60:])
    body, rg = abs(C - O), max(H - L, 1e-9)
    res = dict(opp=0.0, risk=0.0, opp_why=[], risk_why=[], opp_tags=[], risk_tags=[],
               pos120=round(float(pos), 3), dd_hi=round(float(dd_hi), 1), up_lo=round(float(up_lo), 1),
               g60=round(float(g60), 1), bias60=round(float(bias60), 1), upside=0.0, downside=0.0,
               atr_p=round(atr_p, 2), up20=round(up20, 1))
    w1, w2 = slice(-15, None), slice(-45, -15)

    # ═════════════ 潜在机会 ═════════════
    if pos < 0.35 or (dd_hi < -35 * k_ and pos < 0.5):
        A = _Acc()
        A.add(min(25.0, max(0.0, 0.35 - pos) / 0.35 * 25), f"低位(120日区间{pos:.0%}·距年内高点{dd_hi:.0f}%)",
              "深度低位" if pos < 0.1 else None)
        u = up20 / k_
        if u < 3:
            A.add(18, f"贴近20日低点(+{up20:.1f}%)", "贴近低点")
        elif u < 6:
            A.add(12, f"贴近20日低点(+{up20:.1f}%)", "贴近低点")
        elif u < 10:
            A.add(5, f"离20日低点不远(+{up20:.1f}%)")
        elif u > 15:
            A.add(-8, f"已明显反弹(距20日低点+{up20:.0f}%)")
        if days_lo <= 5:
            A.add(6, f"近{days_lo}日刚探底" if days_lo else "今日探底")
        ap = atr_p / k_
        if ap < 3.2:
            A.add(12, f"波动收敛(ATR {atr_p:.1f}%)", "低波动")
        elif ap < 4.2:
            A.add(7, f"波动较低(ATR {atr_p:.1f}%)")
        elif ap > 6.5:
            A.add(-6, f"波动剧烈(ATR {atr_p:.1f}%)")
        if contr < 0.38:
            A.add(6, "区间收窄(VCP 收敛)", "底部收敛")
        if vdry < 0.75:
            A.add(2, f"地量(近5日量为60日均量{vdry:.0%})", "地量")
        # 转折触发
        if L < np.min(l[-25:-1]) and C > np.min(l[-25:-1]) and C > O:
            A.add(8, "假跌破后收回(Spring)", "假跌破")
        if _cross_up(kk, dd, 3) and kk[-1] < 40:
            A.add(6, "KDJ 低位金叉", "低位金叉")
        if _cross_up(dif, dea, 4) and dif[-1] < 0:
            A.add(4, "MACD 零轴下金叉", "低位金叉")
        lo_sh = min(C, O) - L
        if (lo_sh > 2 * body and lo_sh / rg > 0.55) or (c[-2] < o[-2] and C > O and C > o[-2] and O <= c[-2]):
            A.add(5, "止跌K线(锤子线/阳包阴)", "止跌K线")
        if c[w1].min() <= c[w2].min() * 1.02 and r14[w1].min() > r14[w2].min() + 3:
            A.add(3, "RSI 底背离", "底背离")
        # 扣分
        if vr > 2.5 and pct < -3 * k_:
            A.add(-8, "放量杀跌")
        if g5 > 12 * k_:
            A.add(-6, f"5日已涨{g5:.0f}%")
        res["opp"] = round(max(0.0, min(100.0, A.s)), 1)
        res["opp_why"], res["opp_tags"] = A.why, list(dict.fromkeys(A.tags))
        tgt = m60 if m60 > C * 1.02 else hi120
        res["upside"] = round((tgt / C - 1) * 100, 1)

    # ═════════════ 潜在风险 ═════════════
    if (pos > 0.8 and (g60 > 25 * k_ or bias60 > 15 * k_)) or (up_lo > 80 * k_ and pos > 0.7):
        R = _Acc()
        b60 = bias60 / k_
        R.add(min(18.0, max(0.0, b60 - 12) * 0.45), f"偏离60日线{bias60:+.0f}%", "严重超买" if b60 > 45 else None)
        R.add(min(10.0, max(0.0, g20 / k_ - 10) * 0.3), f"20日涨{g20:.0f}%")
        s20 = (m20 / _nz(ma20[-6], m20) - 1) * 100 / k_
        R.add(min(8.0, max(0.0, s20 - 2) * 1.2), f"20日线陡升({s20 * k_:.1f}%/周)")
        R.add(min(8.0, max(0.0, atr_p / k_ - 4.5) * 2.5), f"高波动(ATR {atr_p:.1f}%)")
        # 见顶触发
        if np.max(r6[-6:]) > 85 and r6[-1] < 70:
            R.add(10, "RSI 超买回落", "超买回落")
        if _cross_dn(dif, dea, 4) and dif[-1] > 0:
            R.add(10, "MACD 高位死叉", "高位死叉")
        if c[-2] > o[-2] and C < O and C < o[-2] and O >= c[-2]:
            R.add(8, "看跌吞没", "看跌吞没")
        if C < m10 and c[-4] > _nz(ma10[-4], 0):
            R.add(8, "跌破10日线", "破MA10")
        elif C < m5 and m5 < _nz(ma5[-2], m5):
            R.add(4, "跌破5日线且5日线拐头")
        if _cross_dn(kk, dd, 3) and kk[-1] > 70:
            R.add(6, "KDJ 高位死叉", "高位死叉")
        if H < l[-2] * 0.999:
            R.add(6, "向下跳空缺口", "跳空低开")
        if c[w1].max() >= c[w2].max() * 0.98 and dif[w1].max() < dif[w2].max() and dif[-1] < dif[-3]:
            R.add(5, "MACD 顶背离", "顶背离")
        # 量价背离/派发（回测显示单独效力较弱，低权重）
        his = _pivots(h[-80:], 4, "hi")
        if len(his) >= 2 and his[-1][1] >= his[-2][1] * 0.99:
            vv = v[-80:]
            i1, i2 = his[-2][0], his[-1][0]
            if np.mean(vv[max(0, i2 - 2):i2 + 3]) < np.mean(vv[max(0, i1 - 2):i1 + 3]) * 0.75:
                R.add(0, "新高缩量(价升量缩·参考)", "量价背离", info=True)
        if vr > 2 and abs(pct) < 1.5 * k_ and C >= np.max(c[-20:]) * 0.95:
            R.add(0, f"高位放量滞涨(量比{vr:.1f}·参考)", "放量滞涨", info=True)
        v50 = np.mean(v[-50:])
        dist = sum(1 for i in range(-15, 0) if c[i] < c[i - 1] * 0.998 and v[i] > v[i - 1] and v[i] > v50)
        if dist >= 4:
            R.add(min(6.0, dist * 1.2), f"近15日{dist}个放量下跌日(派发)", "派发")
        up_sh = H - max(C, O)
        if up_sh > 2 * body and up_sh / rg > 0.55 and H >= np.max(h[-20:]) * 0.98:
            R.add(1, "高位长上影", "长上影")
        if ob_s < -0.05:
            R.add(0, "OBV 走弱(参考)", "资金流出", info=True)
        res["risk"] = round(max(0.0, min(100.0, R.s)), 1)
        res["risk_why"], res["risk_tags"] = R.why, list(dict.fromkeys(R.tags))
        res["downside"] = round((m20 / C - 1) * 100, 1) if m20 else 0.0
    return res


OPP_TAGS = ["深度低位", "贴近低点", "低波动", "底部收敛", "地量", "假跌破", "低位金叉", "止跌K线", "底背离"]
RISK_TAGS = ["严重超买", "超买回落", "高位死叉", "看跌吞没", "破MA10", "跳空低开", "顶背离", "量价背离", "放量滞涨", "派发", "长上影"]
