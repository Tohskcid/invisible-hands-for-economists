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
def scale(z):
    tail=z[z>=cuts[-1]]
    grid=np.geomspace(.3,100,801)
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
            fitted = probs*w
            fitted /= fitted.sum(axis=1)[:,None]
            residual = np.eye(len(w))[cats]-fitted
            def information(p):
                return np.diag(p.sum(axis=0))-p.T@p
            info_inv = np.linalg.pinv(information(fitted))
            for band,mask in [('low',u<=1),('high',u>1)]:
                # Cluster influence includes the estimation of common log weights.
                delta = residual[mask].mean(axis=0)
                scores = mask.to_numpy()[:,None]*(residual-delta)
                scores -= residual@info_inv@information(fitted[mask])
                clusters = pd.DataFrame(scores).groupby(g.paper_id.to_numpy()).sum()
                se = np.linalg.norm(clusters,axis=0)/mask.sum()
                put(f'band{m}_{tau}_{binary}_{band}',dict(n=mask.sum(),
                    observed=(fitted+residual)[mask].mean(0).tolist(),
                    predicted=fitted[mask].mean(0).tolist(),se=se.tolist()))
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
grid = np.geomspace(.3, 100, 801)
tail_base = np.array([math.erfc(cuts[-1]/s/math.sqrt(2)) for s in grid])
def calibrations(z):
    tail = z[z >= cuts[-1]]
    median = np.median(tail)
    surv = np.array([math.erfc(median/s/math.sqrt(2)) for s in grid])
    return [grid[np.argmin(abs(surv/tail_base-.5))],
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
    put('stage_intersection'+str(m),dict(before=list(map(stage_counts,[draft,pub])),
        after=list(map(stage_counts,[d,p])),change=[change.mean(),change.sem()],
        retained_all=[change.loc[tc.index].mean(),change.loc[tc.index].sem()],
        tables=[len(tables),len(tc),tc.mean(),tc.sem()]))
put('unlabeled_draft',stage_counts(versions[versions.method.isna()&(versions.draft_record==1)]))

for m,g in A.groupby('method'):
    med = g.z.median()
    j = np.searchsorted(cuts,med,side='right')
    row = R['calibration_all']['point'][(m-1)*4+1]
    obs,ref = np.array(row[1:5]),np.array(row[5:9])
    predicted = obs[:j].sum()+obs[j]/ref[j]*(.5-ref[:j].sum())
    put('median_cdf'+str(m),[predicted,(g.z<med).mean(),(g.z<=med).mean()])
near = A[abs(A.z-cuts[1])<.1]
keep = near[abs(near.z-cuts[1])>.005]
groups('round_removed',near.drop(keep.index),'method')
put('trimmed_local',{str(m):local(g,cuts[1],.1) for m,g in keep.groupby('method')})
put('trimmed_contrast',regression(keep,['method'],[]))
draft_rows = versions[versions.draft_record==1]
by_flag = draft_rows.groupby(['paper_id','draft_table','test_match']).y.mean().unstack().dropna()
gap = by_flag[1]-by_flag[0]
score = (gap-gap.mean()).groupby(level=0).sum()
put('mixed_tables',[len(gap),len(score),*by_flag.mean(),gap.mean(),np.linalg.norm(score)/len(gap)])
def clean(x):
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [clean(y) for y in x]
    if isinstance(x,(float,np.floating)):return round(float(x),7) if np.isfinite(x) else None
    if isinstance(x,np.integer):return int(x)
    return x
with open('results.json','w') as out:json.dump(clean(R),out,indent=1)
