# -*- coding: utf-8 -*-
"""ETF 专项：潜在机会/风险 分数段 vs 未来20日超额(相对同期全部ETF均值)"""
import os, sys, gzip, pickle, glob
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import potential as PT
fn = sorted(glob.glob(os.path.join(os.environ["LOCALAPPDATA"], "AShareEagle", "cache", "hist_*.pkl.gz")))[-1]
H = pickle.load(gzip.open(fn))
STEP = int(sys.argv[1]) if len(sys.argv) > 1 else 2
rows = []
for s, a in H.items():
    if len(a) < 200 or s[2:4] not in ("51", "15", "56", "58", "52", "16", "50"):
        continue
    if np.median(a[-60:, 4] / a[-61:-1, 4] - 1) == 0 and np.std(a[-60:, 4]) / a[-1, 4] < 0.003:
        continue  # 货币/债券类
    bars = [dict(open=r[1], high=r[2], low=r[3], close=r[4], vol=r[5]) for r in a]
    c = a[:, 4]
    for t in range(130, len(a) - 20, STEP):
        p = PT.potential(bars[:t + 1], 1.0, True)
        if p and p["atr_p"] >= 0.5:
            rows.append((t, p["opp"], p["risk"], c[t + 20] / c[t] - 1))
R = np.array(rows)
T, OP, RK, F20 = R.T
ex = F20.copy()
for t in np.unique(T):
    m = T == t; ex[m] -= F20[m].mean()
print("etf samples", len(R))
for nm, S in (("opp", OP), ("risk", RK)):
    print(nm, "gate n=%d ex20=%+.2f%%" % ((S > 0).sum(), ex[S > 0].mean() * 100))
    for lo, hi in ((0.01, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 101)):
        m = (S >= lo) & (S < hi)
        if m.sum() > 10:
            print(f"  {lo:.0f}-{hi}: n={int(m.sum()):6d} ex20={ex[m].mean()*100:+.2f}% win={np.mean(ex[m] > 0)*100:.1f}%")
