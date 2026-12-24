"""Run with python3 analysis.py from the supplied directory (pandas, numpy)."""
import json
from statistics import NormalDist
import numpy as np
import pandas as pd

def read(i):
    return pd.read_csv(f'inputs/input-{i}.csv')
d,v,f,h=map(read,[1,3,4,5])
c=np.array([NormalDist().inv_cdf(1-a/2) for a in [.1,.05,.01]])
R={}
def put(name,rows):
    R[name]=rows.reset_index().to_json(orient='records',double_precision=8)
    R[name]=json.loads(R[name])
def valid(x):
    return x[np.isfinite(x.z)&(x.z>=0)].copy()
def summarize(x):
    y=valid(x)
    s={'rows':len(x),'papers':x.paper_id.nunique(),'members':len(x[['paper_id','method']].dropna().drop_duplicates()),'n':len(y)}
    for j,t in enumerate(c):
        s['r'+str(j)]=(y.z>=t).mean()
    s.update({str(q):y.z.quantile(q) for q in [.1,.5,.9]})
    return pd.Series(s)
def group(name,x,keys):
    rows=[]
    for key,a in x.groupby(keys,dropna=False):
        key=key if isinstance(key,tuple) else (key,)
        rows.append(dict(zip(keys,key))|summarize(a).to_dict())
    R[name]=json.loads(pd.DataFrame(rows).to_json(orient='records'))
d['z']=d.abs_test
for keys in [['method'],['year'],['top_group'],['year','journal_id'],['journal_id','year','method'],['method','top_group'],['year','method'],['report']]:
    group('_'.join(keys),d,keys)
R['total']=summarize(d).to_dict()
x=valid(d)
def local(a,t,w):
    b=a[(a.z>=t-w)&(a.z<t+w)]
    yes=b.z>=t
    n=len(b)
    if not n:return [0,0,None,None]
    u=(yes-yes.mean()).groupby(b.paper_id).sum()
    return [n,int(yes.sum()),yes.mean(),np.linalg.norm(u)/n]
for j,t in enumerate(c):
 for w in [.1,.25,.5]:
    R[f'local{j}_{w}']=[local(a,t,w) for _,a in x.groupby('method')]
for k,a in x.groupby('method'):
    tab=a.groupby(['paper_id','table_local'],dropna=False).z.transform('size')
    pap=a.groupby('paper_id').z.transform('size')
    R[f'weights{k}']=[np.average(a.z>=c[1],weights=1/n) for n in [tab,pap]]
    R[f'ties{k}']=[[int((a.z==t).sum()),int((abs(a.z-t)<.005).sum())] for t in c]
groups=[[4,5,18,22,23],[12,13,14,25],[3,11,16],[1,2,6,7,9,21,24],[10],[8],[15,17],[19],[20]]
team=['team_size','team_female_share','team_career_years','team_editor','team_top_affiliation_share','team_top_doctorate_share']
def fit(a,cats,nums):
    a=a.dropna(subset=cats+nums)
    X=pd.concat([pd.Series(1,index=a.index,name='constant'),pd.get_dummies(a[cats].astype(int).astype(str),drop_first=True),a[nums]],axis=1)
    M=X.to_numpy(dtype=float)
    y=(a.z>=c[1]).to_numpy(dtype=float)
    inv=np.linalg.pinv(M.T@M)
    b=inv@M.T@y
    score=pd.DataFrame(M*(y-M@b)[:,None]).groupby(a.paper_id.to_numpy()).sum().to_numpy()
    se=np.linalg.norm(score@inv,axis=0)
    return dict(n=len(a),papers=a.paper_id.nunique(),coef=dict(zip(X.columns,b)),se=dict(zip(X.columns,se)))
for label,a in [('all',x),('local',x[abs(x.z-c[1])<.25])]:
    cats=['method','journal_id','year','report']
    common=a.dropna(subset=cats+team)
    for name,s,cs,ns in [('raw',a,['method'],[]),('common',common,['method'],[]),('context',a,cats,[]),('context_common',common,cats,[]),('full',common,cats,team),('tier',a,['method','top_group','year','report'],[])]:
        R[label+name]=fit(s,cs,ns)
    for i,s in enumerate([a[a.table_local==a.paper_id.map(x.groupby('paper_id').table_local.min())],a[a.coding_ambiguity==0],a[a.paper_methods==1],a[a.team_papers>1],a[a.team_designs>1]]+[a[~a.journal_id.isin(g)] for g in groups]):
        R[f'{label}subset{i}']=fit(s,['method'],[])
h=h.rename(columns={'historical_paper':'paper_id','abs_test':'z'})
for name,a in [('historic',h),('unique',h[h.historical_flag_multi==1]),('recent',d[d.journal_id.isin(h.journal_id)])]:
    group(name,a,['method'])
did=x[x.method==1]
group('graph',did,['parallel_graph'])
R['graphfit']=fit(did,['parallel_graph','journal_id','year','report'],team)
iv=x[x.method==2].copy()
iv['strength']=np.select([iv.linked_first_f.between(0,10,inclusive='left'),iv.linked_first_f>=10],['low','high'],default='unknown')
group('strength',iv,['strength'])
f=f[f.first_f.ge(0)&np.isfinite(f.first_f)]
R['diagnostics']=[len(f),int(d[d.method==2].paper_id.isin(f.paper_id).groupby(d[d.method==2].paper_id).any().sum()),*[int(((f.first_f>=a)&(f.first_f<b)).sum()) for a,b in [(0,8),(8,10),(10,12),(12,np.inf)]]]
x['trialpaper']=x.paper_id.isin(d[d.method==3].paper_id)
group('trialproxy',x,['method','trialpaper'])
v['method']=v.version_method
v['z']=v.version_abs_test
both=set(v[v.draft_record==1].paper_id)&set(v[v.draft_record==0].paper_id)
R['both']=sorted(map(int,both))
for name,a in [('versions',v),('linked',v[v.paper_id.isin(both)])]:
 for keys in [['draft_record'],['draft_record','method'],['draft_record','top_group']]:
    group(name+'_'.join(keys),a,keys)
a=valid(v[v.paper_id.isin(both)])
pairs=(a.z>=c[1]).groupby([a.paper_id,a.draft_record]).mean().unstack().dropna()
diff=pairs[0]-pairs[1]
R['paired']=[len(diff),diff.mean(),diff.sem()]
# Reference: folded normal Z with centered Gaussian noncentralities.
def reference(a):
    scale=max(1,a.z.median()/NormalDist().inv_cdf(.75))
    return np.diff([0,*[2*NormalDist().cdf(t/scale)-1 for t in c],1])
for k,a in x.groupby('method'):
    obs=np.histogram(a.z,[0,*c,np.inf])[0]/len(a)
    for name,q in [('own',reference(a)),('shared',reference(x))]:
        ratio=obs/q
        R[f'{name}{k}']=[q.tolist(),(obs-q).tolist(),(ratio-1).tolist(),(ratio/ratio[0]).tolist(),(obs[2:].sum()/q[2:].sum())/(obs[:2].sum()/q[:2].sum())]

# Scale-invariant conditional likelihood. Integrate a centered Gaussian effect
# using a numerical grid for its SD in units of the paper's median SE.
import math
cdf=np.vectorize(NormalDist().cdf)
for k,a in x.groupby('method'):
    b=a[a.estimate.notna() & (a.standard_error>0) & (a.report==1)].copy()
    z=abs(b.estimate/b.standard_error).to_numpy()
    s=(b.standard_error/b.groupby('paper_id').standard_error.transform('median')).to_numpy()
    for label,cuts in [('binary',c[1:2]),('four',c)]:
        ix=np.searchsorted(cuts,z,side='right')
        counts=np.bincount(ix,minlength=len(cuts)+1)
        best=None
        for tau in np.geomspace(.2,30,45):
            sd=np.hypot(1,tau/s)
            bounds=np.column_stack([np.zeros(len(s)),*[2*cdf(t/sd)-1 for t in cuts],np.ones(len(s))])
            q=np.diff(bounds)
            w=np.ones(len(counts))
            for step in range(150):
                pred=(q*w)/(q@w)[:,None]
                upd=counts/pred.sum(axis=0)
                w*=upd/upd[0]
                if np.max(abs(upd-1))<1e-9:break
            ll=np.sum(-np.log(sd)-.5*(z/sd)**2+np.log(w[ix])-np.log(q@w))
            if best is None or ll>best[0]:best=[ll,tau,w.tolist(),len(s)]
        R[f'precision{k}{label}']=best
        # Extend the upper profile, reoptimizing inclusion weights on deletion.
        levels, si=np.unique(s,return_inverse=True)
        papers, pi=np.unique(b.paper_id,return_inverse=True)
        grid=np.r_[15.,30.*2.**np.arange(12)]
        profiles=[]
        for tau in grid:
            sd=np.hypot(1,tau/levels)
            q=np.diff(np.column_stack([np.zeros(len(sd)),*[2*cdf(t/sd)-1 for t in cuts],np.ones(len(sd))]))
            base=-np.log(sd[si])-.5*(z/sd[si])**2
            scores=[]
            for omit in range(-1,len(papers)):
                keep=pi!=omit
                ns=np.bincount(si[keep],minlength=len(sd))
                cnt=np.bincount(ix[keep],minlength=len(counts))
                w=np.r_[1.,np.repeat(1.,len(cnt)-2),1/tau]
                for _ in range(150):
                    den=q@w
                    pred=w*(q.T@(ns/den))
                    upd=cnt/pred
                    if np.max(abs(cnt-pred))<1e-6:break
                    w*=upd/upd[0]
                scores.append(base[keep].sum()+cnt@np.log(w)-ns@np.log(q@w))
                if omit==-1:
                    profiles.append(dict(tau=tau,ll=scores[0],weights=w.tolist(),
                        residual=(cnt-w*(q.T@(ns/(q@w)))).tolist()))
            profiles[-1]['deletion_ll']=scores[1:]
        deleted=np.array([row.pop('deletion_ll') for row in profiles])
        R[f'extended{k}{label}']=dict(profile=profiles,
            deletion_optima=np.bincount(deleted.argmax(axis=0),minlength=len(grid)).tolist(),
            deletion_gains=(deleted.max(axis=0)-deleted[1]).tolist())
for key,a in [('econ',x),('ecoTier',x)]:
    for g,b in a.groupby(['method'] if key=='econ' else ['method','top_group']):
        R[key+str(g)]=local(b,c[1],.25)
R['forms']={}
for k,a in x.groupby('report'):
    b=a[a.standard_error.gt(0)&a.estimate.notna()]
    R['forms'][int(k)]=[len(a),len(b),int((abs(abs(b.estimate/b.standard_error)-b.z)>.01).sum()),int((a.test_p.between(0,1)).sum())]

# Both calibration samples use one statistic per row, including at cutoffs.
rng=np.random.default_rng(20261224)
def calibrate(z,conditional):
    low=z[z<c[0]]
    if not conditional:
        return 1/max(1,np.median(z)/NormalDist().inv_cdf(.75))
    m=np.median(low)
    def prob(t,r):
        return math.erf(t*r/math.sqrt(2))/math.erf(c[0]*r/math.sqrt(2))
    if m>=c[0]/2:return 0.
    if prob(m,1)<=.5:return 1.
    lo,hi=0.,1.
    for _ in range(50):
        mid=(lo+hi)/2
        if prob(m,mid)<.5:lo=mid
        else:hi=mid
    return (lo+hi)/2

def metrics(z,r):
    obs=np.bincount(np.searchsorted(c,z,side='right'),minlength=4)/len(z)
    q=np.diff([0,*[math.erf(t*r/math.sqrt(2)) for t in c],1])
    # Limiting ratios use the widths of the finite bins as r tends to zero.
    rel=obs/q/(obs[0]/q[0]) if r else np.r_[obs[:3]/np.diff([0,*c])/(obs[0]/c[0]),0.]
    rel5=obs[2:].sum()/obs[:2].sum()*q[:2].sum()/q[2:].sum()
    low=z[z<c[0]]
    quant=np.quantile(low,[.25,.75])
    pits=[math.erf(t*r/math.sqrt(2))/math.erf(c[0]*r/math.sqrt(2)) if r else t/c[0] for t in quant]
    return dict(inverse_scale=r,observed=obs.tolist(),expected=q.tolist(),excess=(obs-q).tolist(),
                proportional=[o/e-1 if e else None for o,e in zip(obs,q)],relative=rel.tolist(),
                binary=rel5,quartiles=quant.tolist(),conditional_cdf=pits)
R['calibration']={}
for sample,b in [('all',x),('precision',x[(x.report==1)&x.estimate.notna()&(x.standard_error>0)].assign(z=lambda a:abs(a.estimate/a.standard_error)))]:
    z=b.z.to_numpy()
    methods=b.method.to_numpy()
    blocks=list(b.groupby('paper_id').indices.values())
    runs={}
    for rep in range(401):
        idx=np.arange(len(b)) if rep==0 else np.concatenate([blocks[i] for i in rng.integers(len(blocks),size=len(blocks))])
        for name,cond in [('median',False),('low',True)]:
            shared=calibrate(z[idx],cond)
            for k in range(1,5):
                zs=z[idx[methods[idx]==k]]
                for scope,r in [('own',calibrate(zs,cond)),('shared',shared)]:
                    key=f'{sample}_{name}_{scope}_{k}'
                    rec=metrics(zs,r)
                    if rep==0:R['calibration'][key]=rec
                    else:runs.setdefault(key,[]).append([r,rec['binary'],*rec['conditional_cdf']])
    for key,draws in runs.items():
        arr=np.array(draws)
        R['calibration'][key].update(interval=np.quantile(arr,[.025,.975],axis=0).tolist(),
            infinite=int(sum(arr[:,0]==0)),unit=int(sum(arr[:,0]==1)),failed=int((~np.isfinite(arr).all(axis=1)).sum()))
# Compare rates using paired paper totals and their joint influence functions.
a=valid(v[v.paper_id.isin(both)]).assign(hit=lambda b:b.z>=c[1])
draft=a[a.draft_record==1]
pub=a[a.draft_record==0]
keys=['paper_id','draft_table','published_table']
marked=draft[draft.table_match==1].dropna(subset=keys)
edges=marked[keys].drop_duplicates()
amb=edges.duplicated(keys[:2],False)|edges.duplicated(['paper_id','published_table'],False)
edges=edges[~amb]
R['table_coverage']=[len(marked),len(edges),int(amb.sum()),int((marked.groupby(keys).size()>1).sum())]
td=marked.merge(edges,on=keys)
tp=pub.drop(columns=['draft_table','published_table']).merge(edges,left_on=['paper_id','table_local'],right_on=['paper_id','published_table'])
def compare(d0,p0,table):
    ids=keys if table else ['paper_id']
    def counts(b):return [len(b),int(b.hit.sum()),b.paper_id.nunique()]
    def agg(b):return b.groupby(ids).hit.agg(['sum','size'])
    d1,p1=agg(d0).align(agg(p0),join='inner',axis=0)
    def summary(t):return [int(t['size'].sum()),int(t['sum'].sum()),t.reset_index().paper_id.nunique()]
    def influence(t):
        rate=t['sum'].sum()/t['size'].sum()
        return rate,(t['sum']-rate*t['size'])/t['size'].sum()
    rp,ip=influence(p1)
    rd,idr=influence(d1)
    u=(ip-idr).groupby(level='paper_id').sum()
    delta=(p1['sum']/p1['size']-d1['sum']/d1['size']).groupby(level='paper_id').mean()
    return dict(before=[counts(d0),counts(p0)],after=[summary(d1),summary(p1)],keys=len(d1),
                pooled=rp-rd,paired_se=np.linalg.norm(u)*np.sqrt(len(u)/(len(u)-1)),equal=delta.mean(),se=delta.sem())
for label,ds,ps in [('paper',draft,pub),('table',td,tp)]:
    for k in range(5):
        R[f'{label}_change{k}']=compare(ds if not k else ds[ds.method==k],ps if not k else ps[ps.method==k],label=='table')
# Restore identifiable draft rows using only the source locator.
full= draft.drop(columns='published_table').merge(edges,on=['paper_id','draft_table'])
common=td[keys].drop_duplicates().merge(tp[keys].drop_duplicates())
R['table_flagged']=compare(td.merge(common),tp.merge(common),True)
R['table_all']=compare(full.merge(common),tp.merge(common),True)
R['table_unknown_source']=int(draft.draft_table.isna().sum())

# Joint resampling retains covariance for overlapping windows and designs.
blocks=list(x.groupby('paper_id').indices.values())
rng=np.random.default_rng(20261224)
z=x.z.to_numpy()
methods=x.method.to_numpy()
draws={}
for rep in range(401):
    idx=np.arange(len(x)) if not rep else np.concatenate([blocks[i] for i in rng.integers(len(blocks),size=len(blocks))])
    shares={}
    for k in range(1,5):
        zs=z[idx[methods[idx]==k]]
        for j,t in enumerate(c):
            for width in [.1,.25,.5]:
                win=zs[(zs>=t-width)&(zs<t+width)]
                rate=np.mean(win>=t)
                for other in range(1,k):
                    key=f'contrast_{k}_{other}_{j}_{width}'
                    draws.setdefault(key,[]).append(rate-shares[other,j,width])
                shares[k,j,width]=rate
        if k==1:
            t=c[2]
            for ties in [True,False]:
                vals=zs if ties else zs[zs!=t]
                r=calibrate(vals,True)
                fit0=metrics(vals,r)
                G=lambda u: math.erf(u*r/math.sqrt(2))
                w=fit0['relative']
                below=w[2]*(G(t)-G(t-.1))
                above=w[3]*(G(t+.1)-G(t))
                predicted=above/(above+below) if r else 0.
                win=vals[(vals>=t-.1)&(vals<t+.1)]
                obs=np.mean(win>=t)
                draws.setdefault(f'shape_{ties}',[]).append([obs,predicted,obs-predicted])
for key,vals in draws.items():
    R[key]=[np.asarray(vals[0]).tolist(),np.quantile(vals[1:],[.025,.975],axis=0).tolist()]
with open('results.json','w') as out:json.dump(R,out,indent=1,allow_nan=False)
