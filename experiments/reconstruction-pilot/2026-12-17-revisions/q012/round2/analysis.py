"""Run python3 -I analysis.py beside inputs/ (Python 3 and NumPy)."""
import os
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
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

def prefixes(post):
    order = np.argsort(-post, kind="stable")
    err = np.cumsum(1-post[order])/np.arange(1,len(y)+1)
    lists = {}
    for g in levels:
        k = int(np.sum(err <= g))
        lists[g] = dict(names=[names[i] for i in sorted(order[:k])],
                        mean_error=float(err[k-1]) if k else None,
                        worst_error=float(1-post[order[k-1]]) if k else None,
                        last=names[order[k-1]] if k else None,
                        next=names[order[k]] if k<len(y) else None,
                        next_error=float(err[k]) if k<len(y) else None)
    return lists

def mixture(h, omit=None, fixed_cutoff=None):
    v = h*h + s[:, None]**2
    kernel = np.exp(-.5*(y[:, None]-grid)**2/v) / np.sqrt(2*np.pi*v)
    training = kernel if omit is None else np.delete(kernel, omit, axis=0)
    w = np.full(len(grid), 1/len(grid))
    old = -math.inf
    for it in range(100000):
        dens = training @ w
        ll = np.log(dens).sum()
        if ll-old < 1e-9*len(training):
            break
        old = ll
        w *= (training.T @ (1/dens))/len(training)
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
    weights = kernel*w / (kernel @ w)[:, None]
    post = np.clip((weights*phi((mean-q)/sd)).sum(axis=1), 0, 1)
    fit = dict(cutoff=q, iterations=it, loglik=ll, probabilities=post.tolist(),lists=prefixes(post))
    if fixed_cutoff is not None:
        i = names.index("Madison")
        fit["madison_fixed_cutoff"] = float(weights[i] @ phi((mean[i]-fixed_cutoff)/sd[i]))
    return fit, (weights, mean, sd)

def realized_scores(posterior, step):
    weights, mean, sd = posterior
    # Common quadrature nodes spanning every posterior component to ten SDs.
    x = np.arange((mean-10*sd).min(), (mean+10*sd).max()+step, step)
    above = np.empty((len(y), len(x)))
    density = np.empty_like(above)
    for i in range(len(y)):
        z = (mean[i]-x[:,None])/sd[i]
        above[i] = np.clip(phi(z) @ weights[i], 0, 1)
        density[i] = (np.exp(-.5*z*z) @ weights[i])/(math.sqrt(2*math.pi)*sd[i,0])
    probs = []
    for i in range(len(y)):
        counts = np.zeros((10, len(x)))
        counts[0] = 1
        for j, chance in enumerate(above):
            if j != i:
                counts[1:] = counts[1:]*(1-chance) + counts[:-1]*chance
                counts[0] *= 1-chance
        probs.append(np.trapezoid(density[i]*counts.sum(axis=0), x))
    return np.clip(probs, 0, 1)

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

def interval_ranks():
    output = {}
    for g in levels:
        critical = NormalDist().inv_cdf(1 - g / (2 * len(y)))
        left, right = y - critical * s, y + critical * s
        separated = left[:, None] > right[None, :]
        lower = 1 + separated.sum(axis=1)
        upper = len(y) - separated.sum(axis=0)
        output[g] = dict(critical=critical, lower=lower.tolist(), upper=upper.tolist(),
                         names=[names[i] for i in np.flatnonzero(lower > 90)])
    return output


primary, posterior = mixture(.004)
sensitivity, _ = mixture(.008)
omissions = {}
for i, name in enumerate(names):
    fit, _ = mixture(.004, omit=i, fixed_cutoff=primary["cutoff"])
    fit["omitted_name"] = name
    omissions[rows[i]["zone_id"]] = fit
assert len(omissions) == len(y)
coarse = realized_scores(posterior, .0002)
realized = realized_scores(posterior, .0001)
difference = float(max(abs(coarse-realized)))
assert difference < 1e-8 and abs(realized.sum()-10) < 1e-8
rank_lists = prefixes(realized)
for selected in rank_lists.values():
    size = len(selected["names"])
    selected["minimum_false_count"] = max(0, size - 10)
    selected["minimum_false_fraction"] = selected["minimum_false_count"] / max(1, size)
    assert selected["mean_error"] >= selected["minimum_false_fraction"]
result = dict(interval_rank=interval_ranks(), names=names, estimates=y.tolist(), se=s.tolist(), primary=primary,
              sensitivity=sensitivity, rank=ranks(), omissions=omissions,
              realized=dict(probabilities=realized.tolist(), lists=rank_lists,
                            sum=float(realized.sum()), refinement_difference=difference))
(root/"results.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
