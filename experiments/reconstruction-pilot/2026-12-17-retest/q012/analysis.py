"""Run python3 analysis.py beside inputs/ (Python 3 and NumPy)."""
import csv
import json
import math
from pathlib import Path
from statistics import NormalDist
import numpy as np

root = Path(__file__).resolve().parent
with (root / "inputs/input-001.csv").open() as f:
    rows = list(csv.DictReader(f))
assert len(rows) == len({r["zone_id"] for r in rows}) == 100
assert all(all(r.values()) and int(r["population_2000"]) > 0 for r in rows)
rows.sort(key=lambda r: -float(r["mobility_estimate"]))
y = np.array([float(r["mobility_estimate"]) for r in rows])
s = np.array([float(r["mobility_standard_error"]) for r in rows])
assert np.isfinite(y).all() and np.isfinite(s).all() and (s > 0).all()
names = [r["zone_name"] for r in rows]
levels = [.05, .10, .20]
phi = np.vectorize(NormalDist().cdf)
grid = np.arange(60, 211) / 400

def mixture(h):
    v = h*h + s[:, None]**2
    kernel = np.exp(-.5*(y[:, None]-grid)**2/v) / np.sqrt(2*np.pi*v)
    w = np.full(len(grid), 1/len(grid))
    # EM stops at a likelihood increment per observation.
    old = -math.inf
    for it in range(100000):
        dens = kernel @ w
        ll = np.log(dens).sum()
        if ll-old < 1e-9*len(y):
            break
        old = ll
        w *= (kernel.T @ (1/dens))/len(y)
    else:
        raise RuntimeError("EM iteration limit")
    lo, hi = grid[0]-10*h, grid[-1]+10*h
    for _ in range(60):
        mid = (lo+hi)/2
        if w @ phi((mid-grid)/h) < .90:
            lo = mid
        else:
            hi = mid
    q = (lo+hi)/2
    mean = (h*h*y[:, None]+s[:, None]**2*grid)/v
    sd = h*s[:, None]/np.sqrt(v)
    post = ((kernel*w)*phi((mean-q)/sd)).sum(axis=1)/dens
    order = np.argsort(-post, kind="stable")
    err = np.cumsum(1-post[order])/np.arange(1,len(y)+1)
    lists = {}
    for g in levels:
        k = int(np.sum(err <= g))
        lists[g] = dict(names=[names[i] for i in sorted(order[:k])],
                        mean_error=float(err[k-1]) if k else None,
                        next_error=float(err[k]) if k<len(y) else None)
    return dict(cutoff=q, iterations=it, loglik=ll, probabilities=post.tolist(),lists=lists)

def ranks():
    pairs = []
    for i in range(len(y)):
        for j in range(i+1,len(y)):
            z = (y[i]-y[j])/math.hypot(s[i],s[j])
            pairs.append((math.erfc(z/math.sqrt(2))/2,i,j))
            pairs.append((math.erfc(-z/math.sqrt(2))/2,j,i))
    pairs.sort()
    output = {}
    for g in levels:
        wins = np.zeros(len(y),dtype=int)
        losses = wins.copy()
        for k,(pv,i,j) in enumerate(pairs):
            if pv > g/(len(pairs)-k):
                break
            wins[i] += 1
            losses[j] += 1
        output[g] = dict(names=[names[i] for i in np.flatnonzero(wins>=90)],
                         lower=(1+wins).tolist(),upper=(100-losses).tolist(),
                         rejections=int(wins.sum()))
    return output

result = dict(names=names, estimates=y.tolist(),se=s.tolist(),
              primary=mixture(.004), sensitivity=mixture(.008),rank=ranks())
(root/"results.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
