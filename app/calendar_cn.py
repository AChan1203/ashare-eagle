# -*- coding: utf-8 -*-
"""沪深北交易所交易日历与盘中状态（北京时间）"""
import datetime as dt

BJ = dt.timezone(dt.timedelta(hours=8))


def _rng(y, m1, d1, m2, d2, name):
    a, b = dt.date(y, m1, d1), dt.date(y, m2, d2)
    out = {}
    while a <= b:
        out[a] = name
        a += dt.timedelta(days=1)
    return out


# 国务院办公厅节假日安排；调休上班的周末交易所仍休市
CN_HOLI = {}
for _y, _items in {
    2025: [(1, 1, 1, 1, "元旦"), (1, 28, 2, 4, "春节"), (4, 4, 4, 6, "清明节"), (5, 1, 5, 5, "劳动节"),
           (5, 31, 6, 2, "端午节"), (10, 1, 10, 8, "国庆·中秋")],
    2026: [(1, 1, 1, 3, "元旦"), (2, 15, 2, 23, "春节"), (4, 4, 4, 6, "清明节"), (5, 1, 5, 5, "劳动节"),
           (6, 19, 6, 21, "端午节"), (9, 25, 9, 27, "中秋节"), (10, 1, 10, 7, "国庆节")],
    2027: [(1, 1, 1, 3, "元旦"), (2, 5, 2, 13, "春节"), (4, 3, 4, 5, "清明节"), (5, 1, 5, 5, "劳动节"),
           (6, 9, 6, 9, "端午节"), (9, 15, 9, 15, "中秋节"), (10, 1, 10, 7, "国庆节")],
}.items():
    for _it in _items:
        CN_HOLI.update(_rng(_y, *_it))


def now():
    return dt.datetime.now(BJ)


def is_trade_day(d):
    return d.weekday() < 5 and d not in CN_HOLI


def prev_trade_day(d):
    d -= dt.timedelta(days=1)
    while not is_trade_day(d):
        d -= dt.timedelta(days=1)
    return d


def next_trade_day(d):
    d += dt.timedelta(days=1)
    while not is_trade_day(d):
        d += dt.timedelta(days=1)
    return d


def _hm(t):
    return t.hour * 60 + t.minute + t.second / 60.0


def market_status(t=None):
    """返回 dict(code, text, trading(bool), detail)"""
    t = t or now()
    d = t.date()
    if not is_trade_day(d):
        why = CN_HOLI.get(d) or ("周末" if d.weekday() >= 5 else "休市")
        nd = next_trade_day(d)
        return dict(code="closed", text="休市", trading=False,
                    detail=f"{why}休市 · 下一交易日 {nd.month}月{nd.day}日")
    m = _hm(t)
    if m < 9 * 60 + 15:
        return dict(code="pre", text="未开盘", trading=False, detail="09:15 集合竞价")
    if m < 9 * 60 + 25:
        return dict(code="auction", text="集合竞价", trading=False, detail="开盘集合竞价中")
    if m < 9 * 60 + 30:
        return dict(code="auction", text="竞价撮合", trading=False, detail="09:30 连续竞价")
    if m < 11 * 60 + 30:
        return dict(code="open", text="交易中", trading=True, detail="上午连续竞价")
    if m < 13 * 60:
        return dict(code="break", text="午间休市", trading=False, detail="13:00 恢复交易")
    if m < 14 * 60 + 57:
        return dict(code="open", text="交易中", trading=True, detail="下午连续竞价")
    if m < 15 * 60:
        return dict(code="auction", text="收盘竞价", trading=True, detail="深市/北交所收盘集合竞价")
    return dict(code="after", text="已收盘", trading=False, detail="今日交易已结束")


def trade_minutes_elapsed(t=None):
    """当日已交易分钟数(0~240)"""
    t = t or now()
    if not is_trade_day(t.date()):
        return 240
    m = _hm(t)
    if m < 9 * 60 + 30:
        return 0
    if m <= 11 * 60 + 30:
        return m - (9 * 60 + 30)
    if m < 13 * 60:
        return 120
    if m < 15 * 60:
        return 120 + m - 13 * 60
    return 240


def session_date(t=None):
    """最近一个(含今日)已开盘的交易日"""
    t = t or now()
    d = t.date()
    if is_trade_day(d) and _hm(t) >= 9 * 60 + 15:
        return d
    return prev_trade_day(d) if not (is_trade_day(d) and _hm(t) >= 9 * 60 + 15) else d
