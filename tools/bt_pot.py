# -*- coding: utf-8 -*-
"""潜在机会/风险 walk-forward 回测：用本地日K缓存，在过去每N个交易日评估一次，统计未来10/20日表现"""
import sys, os, gzip, pickle, random, time, glob, re
from collections import defaultdict
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import potential as PT

fn = sorted(glob.glob(os.path.join(os.environ["LOCALAPPDATA"], "AShareEagle", "cache", "hist_*.pkl.gz")))[-1]
with gzip.open(fn, "rb") as f:
    H = pickle.load(f)
syms = [s for s, a in H.items() if len(a) >= 200]
random.seed(7)
NS = int(sys.argv[1]) if len(sys.argv) > 1 else 1200
STEP = int(sys.argv[2]) if len(sys.argv) > 2 else 5
pick = random.sample(syms, min(NS, len(syms)))
rows, FE = [], []
clean = lambda t: re.split(r"[(（\d]", t)[0].strip()  # noqa
t0 = time.time()
for s in pick:
    a = H[s]
    is_etf = s[2:4] in ("51", "15", "56", "58", "52", "16", "50")
    bars = [dict(open=r[1], high=r[2], low=r[3], close=r[4], vol=r[5]) for r in a]
    c = a[:, 4]
    for t in range(130, len(a) - 20, STEP):
        p = PT.potential(bars[:t + 1], 1.0, is_etf)
        if not p:
            continue
        rows.append((t, is_etf, p["opp"], p["risk"], p["pos120"], c[t + 10] / c[t] - 1, c[t + 20] / c[t] - 1,
                     a[t + 1:t + 21, 3].min() / c[t] - 1, a[t + 1:t + 21, 2].max() / c[t] - 1))
        FE.append(({clean(w["text"]) for w in p["opp_why"]}, {clean(w["text"]) for w in p["risk_why"]}))
print(f"samples {len(rows)} from {len(pick)} syms in {time.time()-t0:.0f}s")
R = np.array(rows, float)
T, E, OP, RK, POS, F10, F20, MN, MX = R.T
ex20 = F20.copy()
ex10 = F10.copy()
for t in np.unique(T):
    m = T == t
    ex20[m] -= F20[m].mean()
    ex10[m] -= F10[m].mean()


def show(name, m):
    k = int(m.sum())
    if k < 20:
        print(f"{name:24s} n={k}")
        return
    print(f"{name:24s} n={k:6d} f20={np.mean(F20[m])*100:+6.2f}% ex10={np.mean(ex10[m])*100:+6.2f}% ex20={np.mean(ex20[m])*100:+6.2f}% "
          f"win(ex20>0)={np.mean(ex20[m] > 0)*100:5.1f}% maxUp={np.mean(MX[m])*100:+5.1f}% maxDn={np.mean(MN[m])*100:+5.1f}%")


show("ALL", np.ones(len(R), bool))
show("pos<0.35", POS < 0.35)
show("opp>0", OP > 0)
for lo_, hi_ in ((0.01, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 101)):
    show(f"  opp {lo_:.0f}-{hi_}", (OP >= lo_) & (OP < hi_))
print()
show("pos>0.8", POS > 0.8)
show("risk>0", RK > 0)
for lo_, hi_ in ((0.01, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 101)):
    show(f"  risk {lo_:.0f}-{hi_}", (RK >= lo_) & (RK < hi_))

half = T < np.median(T)
print("\n== bucket by half (ex20 / win) ==")
for nm, S_, G_ in (("opp", OP, OP > 0), ("risk", RK, RK > 0)):
    print(nm, "gate mean H1 %.2f H2 %.2f" % (ex20[G_ & half].mean() * 100, ex20[G_ & ~half].mean() * 100))
    for lo_, hi_ in ((0.01, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 101)):
        m = (S_ >= lo_) & (S_ < hi_)
        cells = []
        for part in (half, ~half, np.ones(len(R), bool)):
            mm = m & part
            cells.append(f"n={int(mm.sum()):6d} {ex20[mm].mean()*100:+6.2f}% {np.mean(ex20[mm] > 0)*100:4.1f}%" if mm.sum() > 20 else f"n={int(mm.sum()):6d}  --")
        print(f"  {lo_:.0f}-{hi_}: " + " | ".join(cells))

for side, idx, gate in (("OPP", 0, OP > 0), ("RISK", 1, RK > 0)):
    gm = np.mean(ex20[gate])
    print(f"\n== {side} signal ex20 relative to gate mean {gm*100:+.2f}% (n={int(gate.sum())}) ==")
    acc = defaultdict(list)
    for i, fe in enumerate(FE):
        if gate[i]:
            for k in fe[idx]:
                acc[k].append(i)
    for k, ii in sorted(acc.items(), key=lambda kv: -np.mean(ex20[kv[1]])):
        if len(ii) >= 15:
            print(f"  {k:20s} n={len(ii):6d} d_ex10={(np.mean(ex10[ii])-np.mean(ex10[gate]))*100:+6.2f}% "
                  f"d_ex20={(np.mean(ex20[ii])-gm)*100:+6.2f}% win={np.mean(ex20[ii] > 0)*100:5.1f}%")
