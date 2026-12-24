"""Run with python3 analysis.py in the released directory (pandas and numpy)."""
import json, math
from statistics import NormalDist
import numpy as np
import pandas as pd
def read(i):
    return pd.read_csv(f'inputs/input-{i}.csv')
d,v,f,h=map(read,[1,3,4,5])
N=NormalDist()
c=np.array([N.inv_cdf(1-a/2) for a in [.1,.05,.01]])
d['y']=(d.abs_test>=c[1]).astype(float)
R={}
def groups(x,key):
    return [('all',x),*list(x.groupby(key))]
def summary(x,z='abs_test',id='paper_id'):
    x=x.loc[x[z].ge(0)&np.isfinite(x[z])]; t=x[z]; n=len(x)
    if not n:return [0,0]
    y=t.ge(c[1]); p=y.mean(); u=(y-p).groupby(x[id]).sum(); g=len(u)
    return [n,g,*[round(100*k,2) for k in [t.ge(c[0]).mean(),p,t.ge(c[2]).mean(),np.sqrt((u*u).sum()*g/max(g-1,1))/n]],*t.quantile([.1,.5,.9]).round(3).tolist()]
def block(name,x,key,**kw):
    R[name]={str(k):summary(b,**kw) for k,b in groups(x,key)}
block('current',d,'method')
for key in ['journal_id','year','top_group','report']:
    block(key,d,key)
    R[key+'_design']={str(k):[summary(b[b.method==m]) for m in range(1,5)] for k,b in d.groupby(key)}
def fit(x,cols,cats,w=None):
    x=x.dropna(subset=cols+cats+['y']); X=pd.concat([pd.Series(1.,index=x.index),pd.get_dummies(x[cats].astype(str),drop_first=True,dtype=float),x[cols]],axis=1).to_numpy(float)
    w=np.ones(len(x)) if w is None else w.loc[x.index].to_numpy()
    y=x.y.to_numpy(); A=np.linalg.pinv(X.T@(w[:,None]*X)); b=A@(X.T@(w*y)); u=pd.DataFrame((w*(y-X@b))[:,None]*X).groupby(x.paper_id.to_numpy()).sum().to_numpy(); G=len(u)
    se=np.sqrt(np.maximum(0,np.diag(A@u.T@u@A.T)*G/(G-1)))
    return [len(x),G,*np.round(100*b[:4],2),*np.round(100*se[:4],2)]
team=['team_size','team_female_share','team_career_years','team_editor','team_top_affiliation_share','team_top_doctorate_share']
def models(x):
    cats=['method','journal_id','year','report']; b=x.dropna(subset=team+cats)
    return [fit(x,[],['method']),fit(b,[],['method']),fit(b,[],cats),fit(b,team,cats)]
R['models']=models(d)
R['local']={}
for a in c:
    for width in [.1,.25,.5]:
        x=d[(d.abs_test-a).abs()<=width].copy(); x.y=x.abs_test.ge(a)
        R['local'][str((float(a),width))]=[fit(x,[],['method']),[[len(b),round(100*b.y.mean(),1)] for _,b in x.groupby('method')]]
        if a==c[1] and width==.25:R['local_models']=models(x)
outlets=[[4,5,18,22,23],[12,13,14,25],[3,11,16],[1,2,6,7,9,21,24],[10],[8],[15,17],[19],[20]]
R['sensitivity']={}
for k,mask in [('first',d.table_local==d.groupby('paper_id').table_local.transform('min')),('clear',d.coding_ambiguity==0),('single',d.paper_methods==1),('repeat',d.team_papers>1),('multiuser',d.team_designs>1)]+[(f'omit{i}',~d.journal_id.isin(j)) for i,j in enumerate(outlets)]:
    R['sensitivity'][k]=models(d[mask])[-1]
for key in [['paper_id'],['paper_id','table_local']]:
    R[str(key)]=fit(d,[],['method'],1/d.groupby(key,dropna=False).y.transform('size'))
for name,x in [('old',h),('oldsingle',h[h.historical_flag_multi==1]),('common',d[d.journal_id.isin(h.journal_id.unique())])]:
    block(name,x,'method',id='historical_paper' if name.startswith('old') else 'paper_id')
iv=d[d.method==2]; ids=set(d.loc[d.method==3,'paper_id']); trial=d[d.method==3]
for k,x in [('ivtrial',iv[iv.paper_id.isin(ids)]),('ivother',iv[~iv.paper_id.isin(ids)]),('trialwithiv',trial[trial.paper_id.isin(iv.paper_id)]),('lowF',iv[iv.linked_first_f<10]),('highF',iv[iv.linked_first_f>=10])]:
    R[k]=summary(x)
ff=f[f.paper_id.isin(iv.paper_id)&f.first_f.ge(0)]
R['F']=[iv.paper_id.nunique(),ff.paper_id.nunique(),len(ff),*[(ff.first_f.between(a,b,inclusive='left')).sum() for a,b in [(0,9),(9,10),(10,11),(11,np.inf)]],*ff.first_f.quantile([.25,.5,.75])]
g=d[d.method==1];block('graph',g,'parallel_graph');R['graphfit']=fit(g,team+['parallel_graph'],['year','report','journal_id'])
R['graphcoef']=fit(g,[],['parallel_graph','journal_id','year','report'])
v['y']=v.version_abs_test.ge(c[1]); v['m']=v.version_method.fillna(v.method)
R['version']={}
for k,x in [('all',v),*list(v.groupby('m')),*[(f'tier{i}',b) for i,b in v.groupby('top_group')]]:
    p=x.groupby(['paper_id','draft_record']).y.mean().unstack().dropna(); diff=p[0]-p[1]
    R['version'][str(k)]=[summary(b,'version_abs_test') for _,b in x.groupby('draft_record')]+[[len(p),100*diff.mean(),100*diff.sem()]]
R['draft_ids']=sorted(v.loc[v.draft_record==1,'paper_id'].unique().tolist())
R['measure']={}
for k,b in d.groupby('report'):
    r=(b.estimate/b.standard_error).abs(); ok=b.standard_error.gt(0)&r.notna()
    R['measure'][str(k)]=[len(b),int(ok.sum()),int((ok&(r.ge(c[1])!=b.y)).sum()),*[int((b.abs_test==a).sum()) for a in [1.645,1.96,2.576]]]
# Extrapolate a half-normal calibrated by the lower-region conditional median.
def scale(t):
    med=t[t<c[0]].median(); lo,hi=.05,100
    for _ in range(70):
        s=(lo+hi)/2
        if (N.cdf(med/s)-.5)/(N.cdf(c[0]/s)-.5)>.5:lo=s
        else:hi=s
    return (hi+lo)/2
R['reference']={}
for k,b in d.groupby('method'):
    obs=np.bincount(np.searchsorted(c,b.abs_test,side='right'),minlength=4)/len(b)
    for label,s in [('shared',scale(d.abs_test)),('own',scale(b.abs_test))]:
        q=np.diff([0,*[2*N.cdf(a/s)-1 for a in c],1]); ratio=obs/q
        R['reference'][str((int(k),label))]=[s,q.tolist(),(100*(obs-q)).tolist(),(ratio-1).tolist(),(ratio/ratio[0]).tolist(),(obs[2:].sum()/q[2:].sum())/(obs[:2].sum()/q[:2].sum())]
with open('results.json','w') as fp:json.dump(R,fp,indent=1,default=lambda x:x.item(),allow_nan=False)
def paired(x,a,b):
    p=x.groupby(['paper_id','method']).y.mean().unstack()[[a,b]].dropna()
    delta=p[b]-p[a]
    return [len(p),100*delta.mean(),100*delta.sem()]
R['within']={str(m):paired(d,1,m) for m in [2,3,4]}
R['local_tier']={}
for k,b in d[(d.abs_test-c[1]).abs()<=.1].groupby(['top_group','method']):
    R['local_tier'][str(k)]=summary(b)
R['local_sensitivity']={}
x=d[(d.abs_test-c[1]).abs()<=.25]
for i,j in enumerate(outlets):
    R['local_sensitivity'][str(i)]=models(x[~x.journal_id.isin(j)])[-1]
R['ties']=[int(((d.abs_test.round(2)>=round(a,2))!=(d.abs_test>=a)).sum()) for a in c]
R['matchflags']=v.groupby(['draft_record','table_match','test_match'],dropna=False).size().to_string()
with open('results.json','w') as fp:json.dump(R,fp,indent=1,default=lambda x:x.item(),allow_nan=False)
