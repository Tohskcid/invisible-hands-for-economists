"""Run with Python 3, numpy and pandas in the released directory."""
import json, math
from statistics import NormalDist
import numpy as np
import pandas as pd
def read(i):
    return pd.read_csv(f'inputs/input-{i}.csv')
a,v,f,h=map(read,[1,3,4,5])
cuts=np.array([NormalDist().inv_cdf(1-p/2) for p in [.1,.05,.01]])
R={}
def put(name,rows):
    R[name]=rows
def valid(d):
    return d[np.isfinite(d.z)&(d.z>=0)].copy()
def summarize(d):
    x=valid(d)
    return [len(d),d.paper_id.nunique(),len(d[['paper_id','method']].drop_duplicates()),len(x),*x.z.quantile([.25,.5,.75]).round(3),*[(x.z>=c).mean() for c in cuts]]
def groups(name,d,cols):
    put(name,{str(k):summarize(g) for k,g in d.groupby(cols)})
a=a.assign(z=a.abs_test)
groups('design',a,'method')
for col in ['journal_id','year','top_group','report']:
    groups(col,a,col)
    groups(col+'_design',a,[col,'method'])
groups('outlet_year_design',a,['journal_id','year','method'])
A=valid(a)
def local(d,c,w):
    q=d[(d.z>=c-w)&(d.z<c+w)]
    y=(q.z>=c).astype(float)
    s=(y-y.mean()).groupby(q.paper_id).sum()
    se=np.linalg.norm(s)/len(y)*math.sqrt(len(s)/(len(s)-1)) if len(s)>1 else None
    return [len(y)-int(y.sum()),int(y.sum()),y.mean(),se]
for w in [.1,.25,.5]:
    for i,c in enumerate(cuts):
        put(f'local{i}_{w}',{str(k):local(g,c,w) for k,g in A.groupby('method')})
put('tierlocal',{str(k):local(g,cuts[1],.25) for k,g in A.groupby(['method','top_group'])})
def regression(d,cat,num):
    q=d.dropna(subset=cat+num).copy()
    X=pd.concat([pd.Series(1.,index=q.index,name='constant'),pd.get_dummies(q[cat].astype(str),drop_first=True,dtype=float),q[num]],axis=1)
    M=X.to_numpy(float); y=(q.z>=cuts[1]).astype(float)
    inv=np.linalg.pinv(M); b=inv@y
    scores=pd.DataFrame(inv.T*(y-M@b).to_numpy()[:,None]).groupby(q.paper_id.to_numpy()).sum()
    return [len(q),q.paper_id.nunique(),dict(zip(X.columns,zip(b,np.linalg.norm(scores,axis=0))))]
team=[c for c in a if c.startswith('team_') and c not in ['team_designs','team_papers']]
for label,d in [('full',A),('window',A[abs(A.z-cuts[1])<.25])]:
    for tag,cat,num in [('raw',['method'],[]),('common',['method'],[]),('tier',['method','top_group','year','report'],[]),('fixed',['method','journal_id','year','report'],team)]:
        put(label+tag,regression(d.dropna(subset=team) if tag=='common' else d,cat,num))
fields=[[4,5,18,22,23],[12,13,14,25],[3,11,16],[1,2,6,7,9,21,24],[10],[8],[15,17],[19],[20]]
for i,ids in enumerate(fields):
    groups('omit'+str(i),A[~A.journal_id.isin(ids)],'method')
for k,d in dict(first=A[A.table_local==A.groupby('paper_id').table_local.transform('min')],clear=A[A.coding_ambiguity==0],single=A[A.paper_methods==1],repeat=A[A.team_papers>1],multiple=A[A.team_designs>1]).items():
    groups(k,d,'method')
    put(k+'local',{str(m):local(g,cuts[1],.25) for m,g in d.groupby('method')})
for m,g in A.groupby('method'):
    y=g.assign(y=g.z>=cuts[1])
    t=y.groupby(['paper_id','table_local']).y.mean()
    put('weights'+str(m),[y.y.mean(),t.mean(),y.groupby('paper_id').y.mean().mean(),t.groupby(level=0).mean().mean()])
    ratio=(g.estimate/g.standard_error).abs()
    ok=(g.standard_error>0)&np.isfinite(ratio)
    put('measurement'+str(m),[ok.sum(),(abs(ratio[ok]-g.z[ok])>.01).sum(),*[sum(g.z==round(c,2)) for c in cuts]])
h=h.rename(columns={'historical_paper':'paper_id','abs_test':'z'})
for name,d in [('old',h),('oldsingle',h[h.historical_flag_multi==1]),('recent',A[A.journal_id.isin(h.journal_id)])]:
    groups(name,d,'method');put(name+'all',summarize(d))
D=A[A.method==1];groups('graph',D,'parallel_graph')
put('graphfit',regression(D,['journal_id','year','report'],['parallel_graph']+team))
iv=A[A.method==2];F=f[f.first_f.ge(0)]
put('strength',[iv.paper_id.nunique(),iv.paper_id.isin(F.paper_id).groupby(iv.paper_id).max().sum(),len(F),*(F.first_f.quantile([.25,.5,.75])),sum(F.first_f<10),sum(F.first_f.between(8,10,inclusive='left')),sum(F.first_f.between(10,12,inclusive='left'))])
groups('linked',iv.assign(b=np.select([iv.linked_first_f.between(0,10,inclusive='left'),iv.linked_first_f>=10],['weak','strong'],default='unknown')),'b')
groups('context',A[A.method.isin([2,3])].assign(b=lambda x:x.paper_id.isin(A[A.method==3].paper_id)&x.paper_id.isin(iv.paper_id)),['method','b'])
v=v.assign(z=v.version_abs_test,method=v.version_method)
paired=set(v[v.draft_record==1].paper_id)&set(v[v.draft_record==0].paper_id)
put('draft_ids',sorted(paired))
for name,d in [('versions',v),('paired',v[v.paper_id.isin(paired)])]:
    for col in [[],['method'],['top_group']]:
        groups(name+''.join(col),d,['draft_record']+col)
q=valid(v);p=q.assign(y=q.z>=cuts[1]).groupby(['paper_id','draft_record']).y.mean().unstack().dropna()
diff=p[0]-p[1];put('pairedchange',[len(diff),diff.mean(),diff.sem()])
put('matches',v[v.draft_record==1][['table_match','test_match']].sum().tolist())
# Conditional tail median calibration of a half-normal; estimation uses tail only.
legacy_grid = np.geomspace(.3, 100, 801)
bounded_grid = np.r_[1., legacy_grid[legacy_grid > 1]]
def scale(z):
    tail=z[z>=cuts[-1]]
    grid=bounded_grid
    med=tail.median()
    distance=[abs(math.erfc(med/(s*math.sqrt(2)))/math.erfc(cuts[-1]/(s*math.sqrt(2)))-.5) for s in grid]
    return grid[np.argmin(distance)]
for m,g in A.groupby('method'):
    obs=np.bincount(np.searchsorted(cuts,g.z,side='right'),minlength=4)/len(g)
    for label,s in [('own',scale(g.z)),('pool',scale(A.z)),('null',1.)]:
        ref=np.diff([0,*[math.erf(c/s/math.sqrt(2)) for c in cuts],1])
        ratios=obs/ref
        put(label+str(m),[s,ref.tolist(),(obs-ref).tolist(),(ratios-1).tolist(),(ratios/ratios[-1]).tolist(),(obs[2:].sum()/ref[2:].sum())/(obs[:2].sum()/ref[:2].sum())])
for col,g in A.groupby('report'):
    pv=g.test_p.between(0,1)
    put('reportaudit'+str(col),[len(g),pv.sum(),sum((g.test_p[pv]<=.05)!=(g.z[pv]>=cuts[1])),sum(abs(g.z-cuts[1])<=.005)])
for m,g in A.groupby('method'):
    good=g[(g.standard_error>0)&np.isfinite(g.estimate)].copy()
    good['z']=abs(good.estimate/good.standard_error)
    put('units'+str(m),summarize(good))
    put('extent'+str(m),[g.z.min(),g.z.max(),g.z.quantile(.95)])
for i,ids in enumerate(fields):
    put('omitlocal'+str(i),{str(m):local(g,cuts[1],.25) for m,g in A[~A.journal_id.isin(ids)].groupby('method')})
for i,c in enumerate(cuts):
    for w in [.1,.25,.5]:
        d=A[(A.z>=c-w)&(A.z<c+w)].copy()
        # Recenter so regression's common cutoff gives the requested outcome.
        d['z']=np.where(d.z>=c,3.,0.)
        put(f'contrast{i}_{w}',regression(d,['method'],[]))
for m,g in A.groupby('method'):
    g=g[(g.standard_error>0)&np.isfinite(g.estimate)].copy()
    # One paper-specific reference unit; repeat with two assumed effect scales.
    u=g.standard_error/g.groupby('paper_id').standard_error.transform('median')
    z=abs(g.estimate/g.standard_error)
    for tau in [1,2]:
        sd=np.sqrt(1+(tau/u)**2)
        Fmat=np.column_stack([np.zeros(len(g)),*[[math.erf(c/s/math.sqrt(2)) for s in sd] for c in cuts],np.ones(len(g))])
        Q=np.diff(Fmat,axis=1)
        category=np.searchsorted(cuts,z,side='right')
        for binary in [False,True]:
            probs=np.column_stack([Q[:,:2].sum(1),Q[:,2:].sum(1)]) if binary else Q
            cats=(category>=2).astype(int) if binary else category
            counts=np.bincount(cats,minlength=probs.shape[1])
            w=np.ones(len(counts))
            for _ in range(500):
                pred=probs*w
                fitted=(pred/pred.sum(1)[:,None]).sum(0)
                w*=counts/fitted
                w/=w[-1]
                if max(abs(counts-fitted))<1e-7:break
            put(f'precision{m}_{tau}_{binary}',[len(g),w.tolist()])
for m,g in A.groupby('method'):
    n=g.groupby('paper_id').z.transform('size')
    t=g.groupby(['paper_id','table_local']).z.transform('size')
    k=g.groupby('paper_id').table_local.transform('nunique')
    out=[]
    for weight in [n**0,1/t,1/n,1/(k*t)]:
        y=(g.z>=cuts[1]).astype(float)
        avg=np.average(y,weights=weight)
        score=(weight*(y-avg)).groupby(g.paper_id).sum()
        out.append(np.linalg.norm(score)/weight.sum())
    put('weightse'+str(m),out)
# Refit both moment calibrations after resampling entire contributing papers.
normal = NormalDist()
grid = bounded_grid
tail_base = np.array([math.erfc(cuts[-1]/s/math.sqrt(2)) for s in grid])
def calibrations(z):
    tail = z[z >= cuts[-1]]
    median = np.median(tail)
    surv = np.array([math.erfc(median/s/math.sqrt(2)) for s in grid])
    best = grid[np.argmin(abs(surv/tail_base-.5))]
    # Above the boundary the conditional survival ratio is monotone in scale.
    assert best > bounded_grid[1]  # legacy grid then has the identical optimum
    return [best,
            max(1., np.median(z)/normal.inv_cdf(.75))]

def comparison(z, method):
    shared = calibrations(z)
    rows = []
    for m in range(1,5):
        x = z[method == m]
        obs = np.bincount(np.searchsorted(cuts,x,side='right'), minlength=4)/len(x)
        for s in calibrations(x) + shared:
            ref = np.diff([0,*[math.erf(c/s/math.sqrt(2)) for c in cuts],1])
            weight = obs/ref
            survival = math.erfc(cuts[-1]/s/math.sqrt(2))
            error = [np.quantile(x[x>=cuts[-1]],p)-s*normal.inv_cdf(1-(1-p)*survival/2)
                     for p in [.25,.75]]
            rows.append([s,*obs,*ref,*(obs-ref),*(weight/weight[-1]),*error])
    return np.array(rows)

ratio = abs(A.estimate/A.standard_error)
usable = (A.standard_error>0)&np.isfinite(ratio)&np.isfinite(A.standard_error)
for label,data in [('all',A),('subset',A[usable]),('ratio',A[usable].assign(z=ratio[usable]))]:
    z = data.z.to_numpy()
    method = data.method.to_numpy()
    blocks = list(data.groupby('paper_id').indices.values())
    estimate = comparison(z,method)
    rng = np.random.default_rng(202)
    draws = []
    for _ in range(399):
        idx = np.concatenate([blocks[j] for j in rng.integers(len(blocks),size=len(blocks))])
        draws.append(comparison(z[idx],method[idx]))
    put('calibration_'+label,dict(point=estimate.tolist(),percentiles=np.quantile(draws,[.025,.975],axis=0).tolist()))

versions = valid(v[v.paper_id.isin(paired)]).assign(y=lambda d:d.z>=cuts[1])
def stage_counts(g):
    return [g.paper_id.nunique(),len(g),int(g.y.sum())]
for m in [0,1,2,3,4]:
    g = versions if not m else versions[versions.method==m]
    draft,pub = [g[g.draft_record==k] for k in [1,0]]
    ids = set(draft.paper_id)&set(pub.paper_id)
    d,p = [x[x.paper_id.isin(ids)] for x in [draft,pub]]
    change = p.groupby('paper_id').y.mean()-d.groupby('paper_id').y.mean()
    left = d[d.table_match==1].groupby(['paper_id','published_table']).y.agg(['size','sum'])
    right = p.groupby(['paper_id','table_local']).y.agg(['size','sum'])
    right.index.names = left.index.names
    tables = left.join(right,how='inner',lsuffix='_d',rsuffix='_p')
    tc = (tables.sum_p/tables.size_p-tables.sum_d/tables.size_d).groupby(level=0).mean()
    all_tables = []
    missing = []
    for rows, key in [(d,'draft_table'),(p,'table_local')]:
        rows = rows[rows.paper_id.isin(tc.index)]
        missing.append(int(rows[key].isna().sum()))
        all_tables.append(rows.groupby(['paper_id',key]).y.mean().groupby(level=0).mean())
    all_change = all_tables[1]-all_tables[0]
    loo = (tc.sum()-tc)/(len(tc)-1)
    put('table_sensitivity'+str(m),[len(tc),all_change.count(),all_change.mean(),all_change.sem(),
                                      missing,loo.min(),loo.max(),tc.loc[all_change.dropna().index].mean(),
                                      tc.loc[all_change.dropna().index].sem()])
    put('stage_intersection'+str(m),dict(before=list(map(stage_counts,[draft,pub])),
        after=list(map(stage_counts,[d,p])),change=[change.mean(),change.sem()],
        tables=[len(tables),len(tc),tc.mean(),tc.sem()]))
put('unlabeled_draft',stage_counts(versions[versions.method.isna()&(versions.draft_record==1)]))

# Common-row classification, directional crossings, and narrow-window weighting.
common = A[A.test_p.between(0,1)].assign(za=lambda x:x.z>=cuts[1],pa=lambda x:x.test_p<=.05)
for (m,r),g in common.groupby(['method','report']):
    put(f'cross_{m}_{r}',[len(g),int((g.za&~g.pa).sum()),int((~g.za&g.pa).sum())])
for rule in ['za','pa']:
    put('common_'+rule,regression(common.assign(z=3*common[rule]),['method'],[]))
for gap in [0,.005]:
    g=A[(abs(A.z-cuts[1])<.1)&(abs(A.z-cuts[1])>=gap)].copy()
    for equal in [False,True]:
        scores={}
        for m,x in g.groupby('method'):
            y=x.z>=cuts[1]
            w=1/x.groupby('paper_id').z.transform('size') if equal else np.ones(len(x))
            avg=np.average(y,weights=w)
            sc=(w*(y-avg)).groupby(x.paper_id).sum()/sum(w)
            scores[m]=sc
            put(f'narrow_{gap}_{equal}_{m}',[len(sc),len(y),avg,np.linalg.norm(sc)])
        for m in [2,3,4]:
            sc=scores[m].sub(scores[1],fill_value=0)
            put(f'narrow_contrast_se_{gap}_{equal}_{m}',np.linalg.norm(sc))
paper=A.assign(y=A.z>=cuts[1],retrieved=A.paper_id.isin(paired)).groupby(['method','top_group','retrieved','paper_id']).y.mean()
for key,g in paper.groupby(level=[0,1,2]):
    put('retrieval'+str(key),[len(g),g.mean(),g.sem()])

# Fixed precision strata preserve within-paper median ties. Refit in each paper bootstrap.
for m,g in A[usable].groupby('method'):
    u=(g.standard_error/g.groupby('paper_id').standard_error.transform('median')).to_numpy()
    low=u<=1
    cat=np.searchsorted(cuts,ratio[g.index],side='right')
    actual=np.eye(4)[cat]
    ids,idx=np.unique(g.paper_id,return_inverse=True)
    rng=np.random.default_rng(203)
    reps=[np.ones(len(ids)),*rng.multinomial(len(ids),np.ones(len(ids))/len(ids),size=199)]
    for tau in [1,2]:
        sd=np.sqrt(1+(tau/u)**2)
        Q=np.diff(np.column_stack([np.zeros(len(g)),*[[math.erf(c/s/math.sqrt(2)) for s in sd] for c in cuts],np.ones(len(g))]),axis=1)
        weights=np.array(R[f'precision{m}_{tau}_False'][1])
        draws=[]
        for rep in reps:
            n=rep[idx]
            w=weights.copy()
            for step in range(30):
                prob=Q*w
                prob/=prob.sum(1)[:,None]
                sub=prob[:,:3]
                score=(n[:,None]*(actual-prob)).sum(0)[:3]
                if np.max(abs(score))<1e-6:break
                info=np.diag((n[:,None]*sub).sum(0))-sub.T@(n[:,None]*sub)
                w[:3]*=np.exp(np.clip(np.linalg.solve(info,score),-2,2))
            else: raise RuntimeError('precision fit failed')
            draws.append([[np.average(arr[mask],axis=0,weights=n[mask]) for arr in (actual,prob,actual-prob)] for mask in (low,~low)])
        put(f'precision_check_{m}_{tau}',dict(n=[int(low.sum()),int((~low).sum())],point=draws[0],interval=np.quantile(draws[1:],[.025,.975],axis=0)))
def clean(x):
    if isinstance(x,np.ndarray):return clean(x.tolist())
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [clean(y) for y in x]
    if isinstance(x,(float,np.floating)):return round(float(x),7) if np.isfinite(x) else None
    if isinstance(x,np.integer):return int(x)
    return x
with open('results.json','w') as out:json.dump(clean(R),out,indent=1)
