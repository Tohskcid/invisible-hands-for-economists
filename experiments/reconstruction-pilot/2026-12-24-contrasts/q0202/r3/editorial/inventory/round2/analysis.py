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
        for tau in np.r_[np.geomspace(.2,30,45),np.geomspace(30,30000,61)[1:]]:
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
            if tau==30:R[f'precision{k}{label}']=best
        R[f'wide{k}{label}']=best
for key,a in [('econ',x),('ecoTier',x)]:
    for g,b in a.groupby(['method'] if key=='econ' else ['method','top_group']):
        R[key+str(g)]=local(b,c[1],.25)
R['forms']={}
for k,a in x.groupby('report'):
    b=a[a.standard_error.gt(0)&a.estimate.notna()]
    R['forms'][int(k)]=[len(a),len(b),int((abs(abs(b.estimate/b.standard_error)-b.z)>.01).sum()),int((a.test_p.between(0,1)).sum())]

# Conditional truncated-normal score matches the low-region second moment.
def low_scale(m):
    t=c[0]
    if m>=t*t/3:return math.inf
    def moment(b):
        if b<1e-5:return t*t/3-2*b*t**4/45
        u=t*math.sqrt(b)
        return (1-math.sqrt(2/math.pi)*u*math.exp(-u*u/2)/math.erf(u/math.sqrt(2)))/b
    if m<=moment(1):return 1.
    lo,hi=0.,1.
    for _ in range(50):
        mid=(lo+hi)/2
        if moment(mid)>m:lo=mid
        else:hi=mid
    return mid**-.5

def scales(a):
    low=a.z[a.z<c[0]]
    return [max(1,a.z.median()/NormalDist().inv_cdf(.75)),low_scale((low**2).mean())]

eligible=x[x.estimate.notna() & x.standard_error.gt(0) & x.report.eq(1)]
rng=np.random.default_rng(202)
for sample,data in [('all',x),('eligible',eligible),('ratio',eligible.assign(z=abs(eligible.estimate/eligible.standard_error)))]:
    pooled=scales(data)
    for k,a in [(0,data),*data.groupby('method')]:
        counts=np.histogram(a.z,[0,*c,np.inf])[0]
        p=counts/counts.sum()
        low=a.assign(low=a.z.lt(c[0]),ss=a.z.pow(2).where(a.z.lt(c[0]),0))
        totals=low.groupby('paper_id')[['low','ss']].sum().to_numpy()
        draws=totals[rng.integers(len(totals),size=(499,len(totals)))].sum(axis=1)
        bs=np.array([1/low_scale(ss/n) for n,ss in draws])
        out={'counts':counts.tolist(),'bootstrap_inverse_scale_interval':np.quantile(bs,[.025,.975]).tolist(),'boundary_counts':[int((bs==i).sum()) for i in [0,1]]}
        for name,s in zip(['median','conditional','shared_median','shared_conditional'],scales(a)+pooled):
            row={'scale':s if np.isfinite(s) else None}
            if np.isfinite(s):
                F=np.array([0,*[math.erf(t/s/math.sqrt(2)) for t in c],1])
                q=np.diff(F)
                r=p/q
                row.update(expected=q.tolist(),gap=(p-q).tolist(),proportional=(r-1).tolist(),weights=(r/r[0]).tolist(),binary=(p[2:].sum()/p[:2].sum())/(q[2:].sum()/q[:2].sum()))
            residual=[]
            for j,(l,h) in enumerate(zip([0,*c],[*c,np.inf])):
                mid=a.z[a.z.ge(l)&a.z.lt(h)].median()
                if np.isfinite(s):value=(math.erf(mid/s/math.sqrt(2))-F[j])/q[j]
                elif np.isfinite(h):value=(mid-l)/(h-l)
                else:
                    residual.append(None)
                    continue
                residual.append(float(value-.5))
            row['conditional_cdf_at_observed_medians_minus_half']=residual
            out[name]=row
        R[f'cal_{sample}_{k}']=out

linked=valid(v[v.paper_id.isin(both)]).assign(hit=lambda b:b.z.ge(c[1]))
for tier,b in [('all',linked),*linked.groupby('top_group')]:
    for k,g in b.groupby(b.method.fillna(-1)):
        cells=g.groupby(['paper_id','draft_record']).hit.agg(['size','sum']).unstack()
        shared=cells.dropna()
        row={}
        for name,block in [('shared',shared),('only',cells.loc[cells.isna().any(axis=1)])]:
            row[name]=[[int(block['size'][i].count()),int(block['size'][i].sum()),int(block['sum'][i].sum())] if i in block['size'] else [0,0,0] for i in [1,0]]
        if len(shared) and len(shared['size'].columns)==2:
            change=shared['sum']/shared['size']
            diff=change[0]-change[1]
            row['paired']=[diff.mean(),diff.sem() if len(diff)>1 else None]
        elif len(cells['size'].columns)==1:row['only'],row['shared']=row['shared'],[[0,0,0]]*2
        R[f'version_{tier}_{k}']=row

draft=linked[linked.draft_record.eq(1)]
keys=['paper_id','draft_table','published_table']
edges=draft.loc[draft.table_match.eq(1),keys].dropna().drop_duplicates()
edges=edges[~edges.duplicated(keys[:2],False)&~edges.duplicated(keys[::2],False)]
tab=draft.merge(edges,on=keys).query('table_match==1').groupby(keys).hit.agg(['size','mean']).reset_index()
pub=linked[linked.draft_record.eq(0)].groupby(['paper_id','table_local']).hit.agg(['size','mean']).reset_index().rename(columns={'table_local':'published_table'})
tab=tab.merge(pub,on=keys[::2],suffixes=('_draft','_pub'))
R['table_links']=[len(tab),tab.paper_id.nunique(),int(tab.size_draft.sum()),int(tab.size_pub.sum()),(tab.mean_pub-tab.mean_draft).mean()]

# Common paper multiplicities preserve covariance across designs and windows.
from itertools import combinations
rng=np.random.default_rng(20202)
papers=np.sort(x.paper_id.unique())
B=1999
weights=rng.multinomial(len(papers),np.full(len(papers),1/len(papers)),size=B)
def interval(point,draws):
    return [float(point),*np.quantile(draws,[.025,.975]).tolist()]
for j,t in enumerate(c):
    for w in [None,.1,.25,.5]:
        sub=x if w is None else x[x.z.ge(t-w)&x.z.lt(t+w)]
        rates={}
        for k,g in sub.groupby('method'):
            cells=g.z.ge(t).groupby(g.paper_id).agg(['sum','size']).reindex(papers,fill_value=0)
            n,total=(weights@cells.to_numpy()).T
            rates[k]=np.r_[cells['sum'].sum()/len(g),n/total]
        if w is None: full=rates
        for k,l in combinations(rates,2):
            gap=rates[k]-rates[l]
            delta=gap-(full[k]-full[l])
            R[f'contrast_{j}_{w}_{k}_{l}']={'gap':interval(gap[0],gap[1:]),'local_minus_full':interval(delta[0],delta[1:])}

for k in [2,3]:
    g=x[x.method.eq(k)]
    clusters=[a.z.to_numpy() for _,a in g.groupby('paper_id')]
    residuals=[]
    tally=dict(infinite=0,unit=0,below=0,equal=0,above=0)
    for ids in rng.integers(len(clusters),size=(B,len(clusters))):
        z=np.concatenate([clusters[i] for i in ids])
        s=low_scale(np.mean(z[z<c[0]]**2))
        if not np.isfinite(s):
            tally['infinite']+=1
            continue
        if s==1:tally['unit']+=1
        if k==2 and s!=1:
            q=math.erf(c[1]/s/math.sqrt(2))
            ratio=np.sum(z>=c[1])/np.sum(z<c[1])*q/(1-q)
            tally['below' if ratio<1 else 'above' if ratio>1 else 'equal']+=1
        if k==3:
            mid=np.median(z[z>=c[2]])
            residuals.append(.5-math.erfc(mid/s/math.sqrt(2))/math.erfc(c[2]/s/math.sqrt(2)))
    R[f'refit_{k}']=dict(counts=tally,median_residual_interval=np.quantile(residuals,[.025,.975]).tolist() if residuals else None)

alltab=draft.groupby(keys[:2]).hit.agg(n_all='size',rate_all='mean').reset_index()
tab=tab.merge(alltab,on=keys[:2],validate='one_to_one')
def cluster_mean(values):
    m=values.mean()
    scores=(values-m).groupby(tab.paper_id).sum()
    return [m,np.linalg.norm(scores)/len(values)]
R['link_sensitivity']=dict(n=int(tab.n_all.sum()),flagged=cluster_mean(tab.mean_pub-tab.mean_draft),
    all_rows=cluster_mean(tab.mean_pub-tab.rate_all),movement=cluster_mean(tab.mean_draft-tab.rate_all))
flags=draft[draft.test_match.eq(1)&draft.table_match.eq(1)].groupby(keys).hit.agg(n_flag='size',hits='sum').reset_index()
audit=tab.merge(flags,on=keys,how='left').fillna({'n_flag':0,'hits':0})
audit['draft_candidates']=np.minimum(audit.n_flag,2).astype(int)
audit['pub_candidates']=np.minimum(audit.size_pub,2).astype(int)
put('candidate_table_counts',audit.groupby(['draft_candidates','pub_candidates']).size().rename('tables'))
unique=audit[audit.n_flag.eq(1)&audit.size_pub.eq(1)]
R['unique_crossings']={'pairs':len(unique),'up':int(((unique.hits==0)&(unique.mean_pub==1)).sum()),'down':int(((unique.hits==1)&(unique.mean_pub==0)).sum()),'single_draft_row':int(unique.n_all.eq(1).sum())}
with open('results.json','w') as out:json.dump(R,out,indent=1,allow_nan=False)
