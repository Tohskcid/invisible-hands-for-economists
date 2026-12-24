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
# Conditional tail median calibration of a half-normal.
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
        put(label+str(m),[s,ref.tolist(),(obs-ref).tolist(),(ratios-1).tolist(),(ratios/ratios[-1]).tolist(),(obs[:2].sum()/ref[:2].sum())/(obs[2:].sum()/ref[2:].sum())])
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
# Common-row references. Resample paper identifiers jointly across designs.
common=A.assign(ratio=(A.estimate/A.standard_error).abs())
common=common[(common.standard_error>0)&np.isfinite(common.standard_error)&np.isfinite(common.ratio)].reset_index(drop=True)
for m,g in common.groupby('method'):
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
            pred=probs*w
            pred/=pred.sum(axis=1,keepdims=True)
            residual=np.eye(len(w))[cats]-pred
            def info(P):
                return np.diag(P.sum(0))-P.T@P
            inverse=np.linalg.pinv(info(pred))
            bands={}
            for label,mask in [('low',u<1),('median',u==1),('high',u>1)]:
                mask=mask.to_numpy()
                score=residual*mask[:,None]-residual@inverse@info(pred[mask])
                clusters=pd.DataFrame(score).groupby(g.paper_id.to_numpy()).sum()
                bands[label]=dict(n=mask.sum(),observed=(pred+residual)[mask].mean(0),
                    fitted=pred[mask].mean(0),se=np.linalg.norm(clusters,axis=0)/mask.sum())
            put(f'bands{m}_{tau}_{binary}',bands)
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
grid=np.geomspace(.3,100,801)
tail_denom=np.array([math.erfc(cuts[-1]/s/math.sqrt(2)) for s in grid])
normal=NormalDist()
def calibrate(z):
    tail=z[z>=cuts[-1]]
    med=np.median(tail)
    survival=np.array([math.erfc(med/s/math.sqrt(2)) for s in grid])
    return [grid[np.argmin(abs(survival/tail_denom-.5))],np.median(z)/normal.inv_cdf(.75)]

def reference_stats(z,s):
    obs=np.bincount(np.searchsorted(cuts,z,side='right'),minlength=4)/len(z)
    ref=np.diff([0,*[math.erf(c/s/math.sqrt(2)) for c in cuts],1])
    ratio=obs/ref
    binary=(obs[:2].sum()/ref[:2].sum())/(obs[2:].sum()/ref[2:].sum())
    tail=z[z>=cuts[-1]]
    tailfit=[s*normal.inv_cdf(1-(1-p)*math.erfc(cuts[-1]/s/math.sqrt(2))/2) for p in [.25,.75]]
    return dict(scale=s,observed=obs,expected=ref,difference=obs-ref,proportional=ratio-1,
                weights=ratio/ratio[-1],below_over_above=binary,
                tail_quartile_residual=np.quantile(tail,[.25,.75])-tailfit)

indices=list(common.groupby('paper_id').indices.values())
rng=np.random.default_rng(20261224)
reps={}
for b in range(400):
    ix=np.arange(len(common)) if b==0 else np.concatenate([indices[j] for j in rng.integers(len(indices),size=len(indices))])
    sub=common.iloc[ix]
    for measurement in ['ratio','z']:
        pooled=calibrate(sub[measurement].to_numpy())
        for m,g in sub.groupby('method'):
            z=g[measurement].to_numpy()
            for scope,scales in [('shared',pooled),('own',calibrate(z))]:
                for kind,s in zip(['tail','median'],scales):
                    key=f'{measurement}_{m}_{scope}_{kind}'
                    stats=reference_stats(z,s)
                    if b==0:
                        R.setdefault('common_reference',{})[key]=stats
                        reps[key]={k:[] for k in stats}
                    else:
                        for k,val in stats.items():reps[key][k].append(val)
put('reference_percentiles',{key:{k:np.quantile(vals,[.025,.975],axis=0) for k,vals in ds.items()} for key,ds in reps.items()})

versions=valid(v[v.paper_id.isin(paired)]).assign(y=lambda d:d.z>=cuts[1])
def paired_summary(g):
    wide=g.groupby(['paper_id','draft_record']).y.mean().unstack().dropna()
    delta=wide[0]-wide[1]
    base=g[g.paper_id.isin(wide.index)]
    def stages(d):
        return [[len(x),x.paper_id.nunique(),x.y.mean()] for stage in [1,0] for x in [d[d.draft_record==stage]]]
    return dict(before=stages(g),common=stages(base),change=delta.mean(),se=delta.sem())
for tier,subset in [('all',versions),*versions.groupby('top_group')]:
    for m,g in [('all',subset),*subset.groupby('method')]:
        key=f'{tier}_{m}'
        R.setdefault('stage_intersection',{})[key]=paired_summary(g)
        draft=g[(g.draft_record==1)&(g.table_match==1)].dropna(subset=['draft_table','published_table'])
        pub=g[g.draft_record==0]
        keys=['paper_id','published_table']
        dt=draft.groupby(keys).y.mean()
        pt=pub.rename(columns={'published_table':'archive_locator','table_local':'published_table'}).groupby(keys).y.mean()
        matched=pd.concat([dt,pt],axis=1,join='inner')
        delta=(matched.iloc[:,1]-matched.iloc[:,0]).groupby(level=0).mean()
        R.setdefault('stage_tables',{})[key]=[len(matched),len(delta),delta.mean(),delta.sem()]
put('missing_stage_labels',[[len(g),g.paper_id.nunique()] for _,g in versions[versions.method.isna()].groupby('draft_record')])
draft=versions[versions.draft_record==1]
pub=versions[versions.draft_record==0]
trial=pub[(pub.method==3)&~pub.paper_id.isin(draft[draft.method==3].paper_id)]
for label,g in trial.groupby(trial.paper_id.isin(draft[draft.method.notna()].paper_id)):
    put('excluded_trial_other_label_'+str(label),[g.paper_id.nunique(),len(g),g.y.mean()])
links=draft[draft.table_match==1].dropna(subset=['draft_table','published_table'])
dest=links.groupby(['paper_id','published_table']).draft_table.nunique()
dest=dest[dest.index.isin(pub.groupby(['paper_id','table_local']).size().index)]
ids=dest.index.get_level_values(0).unique()
means=[]
for g,col in [(draft,'draft_table'),(pub,'table_local')]:
    g=g[g.paper_id.isin(ids)]
    means.append(g.groupby(['paper_id',col]).y.mean().groupby(level=0).mean())
    put('missing_locator_'+col,g[col].isna().sum())
delta=means[1]-means[0]
put('all_located_tables',[len(ids),delta.mean(),delta.sem(),len(dest),sum(dest>1),dest.max()])
# Compare ordered interval classifications directly on the p scale, retaining endpoints.
c=cuts[1]
def archived_bin(z):
    return np.searchsorted([c-.1,c,c+.1],z,side='right')
def probability_bin(p):
    limits=[math.erfc((c+.1)/math.sqrt(2)),.05,math.erfc((c-.1)/math.sqrt(2))]
    return sum((p<=limit).astype(int) for limit in limits)
for key,g in A[A.test_p.between(0,1)].groupby(['report','method',A.test_p.eq(.05).rename('tie')]):
    ix=4*archived_bin(g.z)+probability_bin(g.test_p)
    R.setdefault('window_transitions',{})[str(key)]=np.bincount(ix,minlength=16).reshape(4,4)
put('clear_display',[str(round(100*(g.z>=c).mean())) for _,g in A[A.coding_ambiguity==0].groupby('method')])
def clean(x):
    if isinstance(x,np.ndarray):return clean(x.tolist())
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [clean(y) for y in x]
    if isinstance(x,(float,np.floating)):return round(float(x),7) if np.isfinite(x) else None
    if isinstance(x,np.integer):return int(x)
    return x
with open('results.json','w') as out:json.dump(clean(R),out,indent=1)
