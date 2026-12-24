"""Run python3 analysis.py from the supplied directory (NumPy and pandas)."""
import json, math
from statistics import NormalDist
import numpy as np
import pandas as pd
D,V,F,H=[pd.read_csv(f'inputs/input-{i}.csv') for i in (1,3,4,5)]
N=NormalDist()
cuts=np.array([N.inv_cdf(1-a/2) for a in (.1,.05,.01)])
c=cuts[1]
R={}
def summary(x):
    z=x.abs_test.dropna()
    return [len(x),x.paper_id.nunique(),len(z),*np.quantile(z,[.25,.5,.75,.95]),*[(z>=k).mean() for k in cuts]] if len(z) else [len(x),x.paper_id.nunique(),0]
def groups(x,cols,fn=summary):
    return {str(k):fn(g) for k,g in x.groupby(cols,dropna=False)}
for k in ['method','year','top_group','journal_id','report',['method','year'],['method','top_group'],['journal_id','year','method']]:
    R[str(k)]=groups(D,k)
R['total']=summary(D)
def local(g,k,h):
    t=g[abs(g.abs_test-k)<=h]; y=(t.abs_test>=k).astype(float)
    s=(y-y.mean()).groupby(t.paper_id).sum(); n=len(s)
    return [len(y),int(y.sum()),n,float(np.linalg.norm(s)/len(y)*math.sqrt(n/(n-1))) if n>1 else None]
for k in cuts:
    for h in [.1,.25,.5]:
        R[f'window{k:.3f}/{h}']=groups(D,'method',lambda g:local(g,k,h))
R['tierlocal']=groups(D,['top_group','method'],lambda g:local(g,c,.25))
def weighted(g):
    y=(g.abs_test>=c)
    tbl=y.groupby([g.paper_id,g.table_local]).mean()
    return [y.mean(),tbl.mean(),y.groupby(g.paper_id).mean().mean(),tbl.groupby(level=0).mean().mean()]
R['weights']=groups(D,'method',weighted)
fields=[[4,5,18,22,23],[12,13,14,25],[3,11,16],[1,2,6,7,9,21,24],[10],[8],[15,17],[19],[20]]
def fit(g,terms):
    cat=[v for v in terms if v in ['method','journal_id','year','report']]
    X=pd.get_dummies(g[terms],columns=cat,drop_first=True,dtype=float)
    X.insert(0,'constant',1.)
    A=X.to_numpy(float); y=(g.abs_test>=c).to_numpy(float)
    P=np.linalg.pinv(A); b=P@y
    scores=pd.DataFrame(A*(y-A@b)[:,None]).groupby(g.paper_id.values).sum().values
    se=np.linalg.norm((P@P.T)@scores.T,axis=1)
    return [len(g),g.paper_id.nunique(),dict(zip(X.columns,zip(b,se)))]
terms=['method','journal_id','year','report','team_size','team_female_share','team_career_years','team_editor','team_top_affiliation_share','team_top_doctorate_share']
for name,g in [('full',D),('local',D[abs(D.abs_test-c)<=.25])]:
    x=g.dropna(subset=terms)
    R[name]={}
    for label,sub,ts in [('raw',g,['method']),('common',x,['method']),('outlets',x,terms[:4]),('adjusted',x,terms),('tier',x,['method','top_group','year']),('first',x[x.table_local==x.groupby('paper_id').table_local.transform('min')],terms),('clear',x[x.coding_ambiguity==0],terms),('single',x[x.paper_methods==1],terms),('repeat',x[x.team_papers>1],terms),('multiple',x[x.team_designs>1],terms)]+[(f'omit{i}',x[~x.journal_id.isin(ids)],terms) for i,ids in enumerate(fields)]:
        if label=='first': sub=x[x.table_local==x.paper_id.map(D.groupby('paper_id').table_local.min())]
        R[name][label]=fit(sub,ts)
G=D[D.method==1]
R['graph']=groups(G,'parallel_graph')
R['graphmodel']=fit(G.dropna(subset=terms+['parallel_graph']),['parallel_graph']+terms[1:])
for key,g in [('historical',H),('exclusive',H[H.historical_flag_multi==1]),('modern3',D[D.journal_id.isin(H.journal_id)])]:
    if 'historical_paper' in g:g=g.rename(columns={'historical_paper':'paper_id'})
    R[key]=groups(g,'method');R[key]['all']=summary(g)
iv=D[D.method==2]; f=F[F.first_f.ge(0)]
R['diagnostics']=[iv.paper_id.nunique(),len(set(iv.paper_id)&set(f.paper_id)),len(f),*[(f.first_f<k).sum() for k in (8,10,12)],f.first_f.median()]
R['linked']=groups(iv.assign(strength=np.select([iv.linked_first_f.between(0,10,inclusive='left'),iv.linked_first_f>=10],['weak','strong'],'absent')),'strength')
R['context']=groups(D[D.method.isin([2,3])].assign(both=lambda x:x.paper_id.isin(set(iv.paper_id)&set(D[D.method==3].paper_id))),['method','both'])
v=V.assign(abs_test=V.version_abs_test,method=V.version_method)
ids=set(v[v.draft_record==1].paper_id)
R['draft_ids']=sorted(ids)
for key,x in [('versions',v),('paired',v[v.paper_id.isin(ids)])]:
    for col in [[],['method'],['top_group']]:R[key+str(col)]=groups(x,['draft_record']+col)
x=v[v.paper_id.isin(ids)].copy();x['reject']=x.abs_test>=c
a=x.pivot_table(index='paper_id',columns='draft_record',values='reject').dropna()
diff=a[0]-a[1];R['within']=[len(diff),diff.mean(),diff.sem()]
R['match']=[(v[t]==1).sum() for t in ['table_match','test_match']]
def audit(x):
    z=x.abs_test;p=x.test_p;e=x.standard_error
    ok=e.gt(0)&x.estimate.notna()
    return [len(x),ok.sum(),((abs(x.estimate/e)-z).abs()[ok]>1e-5).sum(),p.between(0,1).sum(),((p<=.05)!=(z>=c))[p.between(0,1)].sum(),(abs(z-c)<=.005).sum()]
R['audit']=groups(D,'report',audit)
# Folded normal reference with median-calibrated scale, plus pooled reference.
def ref(g,scale):
    q=np.diff([0,*[2*N.cdf(k/scale)-1 for k in cuts],1])
    p=np.bincount(np.searchsorted(cuts,g.abs_test,side='right'),minlength=4)/len(g)
    r=p/q
    return [scale,list(p),list(q),list(p-q),list(r-1),list(r/r[-1]),(p[2:].sum()/q[2:].sum())/(p[:2].sum()/q[:2].sum())]
for key in ['shared','specific']:
    R[key]=groups(D,'method',lambda g:ref(g,(D if key=='shared' else g).abs_test.median()/N.inv_cdf(.75)))
def conv(x):
    return x.item() if isinstance(x,np.generic) else list(x)

# Repeated-paper bootstrap holds the design panel together across methods.
rng=np.random.default_rng(202)
for k in cuts:
    for h in [.1,.25,.5]:
        x=D[abs(D.abs_test-k)<=h].copy()
        x['above']=x.abs_test>=k
        tab=x.groupby(['paper_id','method']).above.agg(['size','sum']).unstack(fill_value=0).reindex(D.paper_id.unique(),fill_value=0)
        w=rng.multinomial(len(tab),np.ones(len(tab))/len(tab),size=999)
        frac=(w@tab['sum'].values)/(w@tab['size'].values)
        R[f'interval{k:.3f}/{h}']={'side':np.quantile(frac,[.025,.975],axis=0).tolist(),'vs_DID':np.quantile(frac[:,1:]-frac[:,[0]],[.025,.975],axis=0).tolist()}
R['weighted_intervals']={}
for m,g in D.groupby('method'):
    t=g.assign(y=g.abs_test>=c).groupby(['paper_id','table_local']).y.agg(['sum','size','mean'])
    a=t.groupby(level=0).agg({'sum':'sum','size':'sum','mean':['sum','count']}).values
    w=rng.multinomial(len(a),np.ones(len(a))/len(a),size=999)
    sums=w@a
    R['weighted_intervals'][str(m)]=np.quantile(np.column_stack([sums[:,0]/sums[:,1],sums[:,2]/sums[:,3],w@(a[:,0]/a[:,1])/len(a),w@(a[:,2]/a[:,3])/len(a)]),[.025,.975],axis=0).tolist()
R['exact_counts']=groups(D,['journal_id','year'],lambda x:[len(x),x.paper_id.nunique(),len(x[['paper_id','method']].drop_duplicates())])

# The conditional quantile increases with scale, approaching a uniform limit.
def cq(scale, prob):
    return scale*N.inv_cdf(.5+prob*(N.cdf(cuts[0]/scale)-.5))

def calibration(median, lower):
    if not lower:
        scale=median/N.inv_cdf(.75)
        return scale if scale>=1 else None
    if not cq(1,.5)<=median<cuts[0]/2:
        return None
    lo,hi=1.,2.
    while cq(hi,.5)<median:
        hi*=2
    for _ in range(48):
        mid=(lo+hi)/2
        if cq(mid,.5)<median:lo=mid
        else:hi=mid
    return hi

papers,pi=np.unique(D.paper_id,return_inverse=True)
panels={}
for m in range(5):
    mask=np.ones(len(D),bool) if m==0 else D.method==m
    idx=np.flatnonzero(mask)
    idx=idx[np.argsort(D.abs_test.values[idx])]
    z=D.abs_test.values[idx]
    panels[m]=(z,pi[idx],np.searchsorted(z,cuts))
R['calibration']={}
samples={}
quartile_errors=[]
iv_medians=[]
for draw in range(500):
    errors=[]
    w=np.ones(len(papers),int) if draw==0 else rng.multinomial(len(papers),np.full(len(papers),1/len(papers)))
    for m,(z,idx,edges) in panels.items():
        counts=np.r_[0,np.cumsum(w[idx])]
        scales=[]
        for lower,end in [(False,len(z)),(True,edges[0])]:
            n=counts[end]
            ranks=np.array([(n-1)//2,n//2])+1
            med=z[np.searchsorted(counts[1:],ranks)].mean()
            scales.append(calibration(med,lower))
        if m==0:
            pooled=scales
            continue
        if m==2:
            iv_medians.append(med)
        for u in (.25,.75):
            rank=(counts[edges[0]]-1)*u
            ends=np.array([math.floor(rank),math.ceil(rank)])
            values=z[np.searchsorted(counts[1:],ends+1)]
            errors.append(values[0]+(rank-ends[0])*(values[1]-values[0])-cq(pooled[1],u))
        p=np.diff(counts[np.r_[0,edges,len(z)]])/counts[-1]
        for i,scale in enumerate(pooled+scales):
            key=f'{m}/{["shared","lower_shared","specific","lower_specific"][i]}'
            arr=samples.setdefault(key,[])
            if scale is None:continue
            q=np.diff([0,*[2*N.cdf(k/scale)-1 for k in cuts],1])
            ratio=(p[2:].sum()/p[:2].sum())/(q[2:].sum()/q[:2].sum())
            if draw:
                arr.append([scale,ratio,*(p-q)])
            else:
                R['calibration'][key]=dict(scale=scale,observed=p,reference=q,excess=p-q,relative=p/q-1,binary=ratio,quartiles=np.quantile(z[:edges[0]],[.25,.75]),predicted=[cq(scale,u) for u in [.25,.75]])
    quartile_errors.append(errors)
errors=np.array(quartile_errors)
se=errors[1:].std(axis=0,ddof=1)
observed=np.max(abs(errors[0])/se)
centered=np.max(abs(errors[1:]-errors[0])/se,axis=1)
R['shared_shape']=dict(errors=errors[0],se=se,max_stat=observed,p=(1+sum(centered>=observed))/500,
                       iv_median_interval=np.quantile(iv_medians[1:],[.025,.975]))
for key,a in samples.items():
    row=R['calibration'].setdefault(key,{})
    row['failed']=499-len(a)
    if a:row['conditional_interval']=np.quantile(a,[.025,.975],axis=0)

R['stage_overlap']={}
for tier,g in [('all',v),*v.groupby('top_group')]:
    for m,h in g.groupby('method',dropna=False):
        key=f'{tier}/{m}'
        valid=h[h.abs_test.ge(0)&np.isfinite(h.abs_test)].assign(y=lambda t:t.abs_test>=c)
        tab=valid.groupby(['paper_id','draft_record']).y.agg(['size','sum'])
        row={'versions':groups(valid,'draft_record',lambda t:[t.paper_id.nunique(),len(t),t.y.sum()])}
        if tab.index.get_level_values(1).nunique()==2:
            a=tab.unstack().dropna()
            rates=a['sum']/a['size']
            delta=rates[0]-rates[1]
            row['fixed_changes']=[np.average(delta,weights=a['size'][j]) for j in (1,0)]
            row.update(pairs=len(a),counts=a['size'].sum().tolist(),reject=a['sum'].sum().tolist(),difference=delta.mean(),se=delta.sem() if len(a)>1 else None)
        R['stage_overlap'][key]=row
R['flags']=v.groupby(['draft_record','table_match','test_match'],dropna=False).size().rename_axis(['version','table','test']).reset_index(name='count').fillna('missing').to_dict('records')
# Marginal bounds on pooled published minus draft rates among draft-linked titles.
linked=v[v.paper_id.isin(ids)&v.abs_test.ge(0)&np.isfinite(v.abs_test)].copy()
linked['y']=linked.abs_test>=c
published=linked[linked.draft_record==0]
members=published.groupby('paper_id').method.agg(set)
R['assignment_bounds']={}
for tier,g in [('all',linked),*linked.groupby('top_group')]:
    missing=g[(g.draft_record==1)&g.method.isna()]
    for m in range(1,5):
        known=g[(g.draft_record==1)&(g.method==m)].y
        pub=g[(g.draft_record==0)&(g.method==m)].y.mean()
        for restricted in (False,True):
            forced=missing.iloc[:0]
            optional=missing
            if restricted:
                choices=missing.paper_id.map(members)
                forced=missing[choices.map(lambda x:x=={m})]
                optional=missing[choices.map(lambda x:m in x and len(x)>1)]
            base=pd.concat([known,forced.y])
            high=(base.sum()+optional.y.sum())/(len(base)+optional.y.sum())
            low=base.sum()/(len(base)+(~optional.y).sum())
            R['assignment_bounds'][f'{tier}/{m}/{restricted}']=[pub-high,pub-low]
did=D[(D.method==1)&(abs(D.abs_test-c)<=.1)]
R['did_format']={str(k):[int((g.abs_test<c).sum()),int((g.abs_test>=c).sum()),int((g.abs_test==2).sum())] for k,g in did.groupby('report')}
with open('results.json','w') as out:json.dump(R,out,default=conv,indent=1,allow_nan=False)
