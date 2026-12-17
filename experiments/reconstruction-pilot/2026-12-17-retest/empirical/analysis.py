"""Run with python3 analysis.py (requires NumPy). Paths relative to this file."""
import json
import re
from pathlib import Path
import numpy as np

root = Path(__file__).resolve().parent
book = (root / 'input/codebook').read_text(encoding='latin1')
rows = (root / 'input/observations.dat').read_text().splitlines()
fields = re.findall(r'^([A-Z][A-Z0-9_]*)\s+(\d+)\s+(\d+)\s+\d+\.\d+', book, re.M)
assert len(fields) == 46 and len(rows) == 410
def read_field(a, b):
    raw = [row[int(a)-1:int(b)].strip() for row in rows]
    return np.array([np.nan if v in ('', '.') else float(v) for v in raw])
d = {name: read_field(a, b) for name, a, b in fields}
s, c, status = (d[k] for k in ('STATE','CHAIN','STATUS2'))
allrows = np.ones(len(s), bool)
nj, pa = s == 1, s == 0
answered, closed = status == 1, status == 3
controls = [c == j for j in (2,3,4)] + [d['CO_OWNED']]
def fit(y, x, cov=(), mask=allrows):
    X = np.column_stack([np.ones(len(s)), x, *cov])
    ok = mask & np.isfinite(y) & np.isfinite(X).all(axis=1)
    X, Y = X[ok], y[ok]
    n, k = X.shape
    assert np.linalg.matrix_rank(X) == k
    inv = np.linalg.inv(X.T @ X)
    beta = np.linalg.lstsq(X, Y, rcond=None)[0]
    resid = Y-X @ beta
    scores = X * resid[:, None]
    se = np.sqrt(np.diag(inv @ (scores.T @ scores) @ inv)*n/(n-k))
    return dict(n=n,nj=int(nj[ok].sum()),pa=int(pa[ok].sum()),b=beta[1],
                se=se[1],ci=[beta[1]-1.96*se[1],beta[1]+1.96*se[1]])
def summary(x, mask):
    v=x[mask & np.isfinite(x)]
    return dict(n=len(v),mean=v.mean(),sd=v.std(ddof=1),q=np.quantile(v,[.25,.5,.75]).tolist())
def pair(name, name2=None):
    return d[name],d[name2 or name+'2']
def labor(w=.5, managers=1):
    return tuple(d['EMPFT'+t]+w*d['EMPPT'+t]+managers*d['NMGRS'+t] for t in ('','2'))
pre,post=labor()
change=post-pre
baseline,wage2=pair('WAGE_ST')
gap=100*np.maximum(5.05-baseline,0)/baseline
r={}
r['audit']={}
for label,mask in [('NJ',nj),('PA',pa)]:
    r['audit'][label]=dict(status=[int(sum(mask & (status==j))) for j in range(6)],
        chains=[int(sum(mask & (c==j))) for j in range(1,5)],company=d['CO_OWNED'][mask].mean(),
        personal=int(sum(mask & (d['TYPE2']==2))),fte=[summary(x,mask) for x in (pre,post,change)],
        pairlevels=[summary(x,mask & np.isfinite(change)) for x in (pre,post)])
r['sheet_duplicates']=[int(i) for i,n in zip(*np.unique(d['SHEET'],return_counts=True)) if n>1]
r['employment']={}
for label,mask,conf in [('raw',allrows,[]),('adjust',allrows,controls),('raw_common',np.isfinite(baseline),[]),
                       ('adjust_common',np.isfinite(baseline),controls),('wage_control',allrows,controls+[baseline]),
                       ('operating',answered,controls)]:
    r['employment'][label]=fit(change,s,conf,mask)
r['employment']['temporaries_zero']=fit(np.where(np.isin(status,[2,4,5]),0,post)-pre,s,controls)
r['unpaired']=(np.nanmean(post[nj])-np.nanmean(pre[nj]))-(np.nanmean(post[pa])-np.nanmean(pre[pa]))
r['leave_chain_out']=[fit(change,s,controls[-1:],c!=j) for j in range(1,5)]
r['distribution']={}
for label,mask in [('NJ',nj),('PA',pa)]:
    z=mask & answered & np.isfinite(wage2-baseline)
    r['distribution'][label]=[dict(n=int(z.sum()),mean=x[z].mean(),
        old=int(sum(z & (x==4.25))),below=int(sum(z & (x<5.05))),at=int(sum(z & (x==5.05))),
        quartiles=np.quantile(x[z],[.25,.5,.75]).tolist()) for x in (baseline,wage2)]
r['gap']={}
for key,y,mask in [('jobs',change,allrows),('wage',wage2-baseline,answered)]:
    r['gap'][key]={}
    for label,z in [('NJ',nj),('PA',pa)]:
        r['gap'][key][label]=fit(y,gap,controls,mask & z)
    r['gap'][key]['pooled']=fit(y,np.where(nj,gap,0),[s]+controls,mask & np.isfinite(gap))
r['operations']={}
def outcome(label,levels,mask=answered):
    a,b=levels
    dy=b-a
    raw=fit(dy,s,mask=mask)
    adj=fit(dy,s,controls,mask)
    means=[summary(dy,mask & z)['mean'] for z in (nj,pa)]
    r['operations'][label]=dict(raw=raw,adj=adj,means=means)
for key in ('EMPFT','EMPPT','NMGRS'):
    outcome(key,pair(key),np.isfinite(change))
outcome('headcount',labor(1),allrows)
outcome('wage',pair('WAGE_ST'))
prices=[pair(k) for k in ('PSODA','PFRY','PENTREE')]
basket=np.sum(prices,axis=0)
outcome('basket',basket)
outcome('log_basket',100*np.log(basket))
for label,levels in zip(('soda','fries','entree'),prices):
    outcome(label,levels)
for key,key2 in [('HRSOPEN',None),('NREGS',None),('NREGS11','NREGS112'),('FIRSTINC','FIRSTIN2'),('INCTIME',None)]:
    outcome(key,pair(key,key2))
for name, codes in [('free',[1,3]),('discount',[2,3])]:
    outcome(name,tuple(np.where(np.isfinite(v),100*np.isin(v,codes),np.nan) for v in pair('MEALS')))
r['closure']=fit(100*closed,s,mask=status!=0)
r['gap_groups']={}
for label,z in [('NJ low',nj & (baseline==4.25)),('NJ middle',nj & (baseline>4.25)&(baseline<5.05)),('NJ high',nj & (baseline>=5.05))]:
    r['gap_groups'][label]=summary(change,z)
r['dates']=[int(np.nanmin(d['DATE2'])),int(np.nanmax(d['DATE2']))]
# Diagnostics use the same definitions as the main estimates.
r['size_control'] = fit(change,s,controls+[pre])
r['no_shore'] = fit(change,s,controls,d['SHORE']==0)
r['employment']['region_gap'] = fit(change,gap,controls+[d['CENTRALJ'],d['NORTHJ'],d['SHORE']],nj)
r['common_price_parts'] = [fit(b-a,s,controls,answered & np.isfinite(basket).all(axis=0))
                          for a,b in prices]
r['missing'] = {label: int(sum(z & ~np.isfinite(change))) for label,z in [('NJ',nj),('PA',pa)]}
# Delta from the observed NJ change among missing NJ units needed for a null
# full-cohort contrast, holding missing PA units at the observed PA change.
r['missing_nj_offset_for_null'] = -r['employment']['raw']['b']*sum(nj)/r['missing']['NJ']
for label,z in [('NJ',nj),('PA',pa)]:
    raw = r['audit'][label]
    raw['affected_report'] = summary(d['PCTAFF'],z)
    raw['complete_change_median'] = float(np.nanmedian(change[z]))
assert np.isclose(r['employment']['raw']['b'],
                  r['operations']['EMPFT']['raw']['b']+
                  .5*r['operations']['EMPPT']['raw']['b']+r['operations']['NMGRS']['raw']['b'])
assert np.isclose(sum(a['b'] for a in r['common_price_parts']),r['operations']['basket']['adj']['b'])
(root/'results.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n')
