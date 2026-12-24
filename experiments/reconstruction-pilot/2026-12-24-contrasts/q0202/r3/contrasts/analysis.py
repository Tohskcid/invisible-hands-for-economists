"""Run from the release directory with Python, pandas and numpy."""
import json
from statistics import NormalDist
import numpy as np
import pandas as pd

def read(i):
    return pd.read_csv(f'inputs/input-{i}.csv')
p,v,f,h=map(read,[1,3,4,5])
N=NormalDist()
cuts=np.array([N.inv_cdf(1-a/2) for a in [.1,.05,.01]])
c=cuts[1]
def clean(d,z):
    return d.loc[np.isfinite(d[z]) & d[z].ge(0)].assign(z=lambda a:a[z], y=lambda a:a.z.ge(c).astype(float))
R={}
def counts(d):
    return [len(d),d.paper_id.nunique(),len(d[['paper_id','method']].drop_duplicates())]
for keys in [['method'],['year'],['top_group'],['journal_id','year','method']]:
    R['frame_'+','.join(keys)]={str(k):counts(g) for k,g in p.groupby(keys)}
R['frame']=counts(p)
d=clean(p,'abs_test')
def mean(g,y=None,w=None):
    if y is None:y=g.y
    if w is None:w=np.ones(len(g))
    m=np.average(y,weights=w)
    u=pd.Series(np.asarray(w*(y-m)),index=g.index).groupby(g.paper_id).sum()/np.sum(w)
    return [len(g),len(u),m,np.sqrt(sum(u*u)*len(u)/(len(u)-1)) if len(u)>1 else None]
def profile(g):
    return dict(main=mean(g),quantiles=g.z.quantile([0,.25,.5,.75,.95,1]).tolist(),reject=[mean(g,g.z.ge(t)) for t in cuts])
def groups(g,keys,fn):
    return {str(k):fn(a) for k,a in g.groupby(keys,dropna=False) if len(a)}
for key in ['method','year','top_group','report',['method','year'],['method','top_group']]:
    R[str(key)]=groups(d,key,profile)
def local(g,t,b):
    a=g[g.z.ge(t-b)&g.z.lt(t+b)]
    return mean(a,a.z.ge(t)) if len(a) else []
R['local']={str((i,j,b)):local(g,t,b) for i,g in d.groupby('method') for j,t in enumerate(cuts) for b in [.1,.25,.5]}
R['localtier']=groups(d,['method','top_group'],lambda g:local(g,c,.25))
R['weights']={}
for i,g in d.groupby('method'):
    tab=g.groupby(['paper_id','table_local'],dropna=False).y.transform('size')
    pap=g.groupby('paper_id').y.transform('size')
    nt=g.groupby('paper_id').table_local.transform(lambda x:x.nunique(dropna=False))
    R['weights'][str(i)]=[mean(g,w=w) for w in [1/tab,1/pap,1/(tab*nt)]]
fields=[[4,5,18,22,23],[12,13,14,25],[3,11,16],[1,6,7,9,21,24],[10],[8],[15,17],[2,19],[20]]
d['field']=np.select([d.journal_id.isin(ls) for ls in fields],range(9),default=-1)
team=['team_size','team_female_share','team_career_years','team_editor','team_top_affiliation_share','team_top_doctorate_share']
def fit(g,cats,nums):
    g=g.dropna(subset=cats+nums)
    X=pd.concat([pd.Series(1.,index=g.index),pd.get_dummies(g[cats].astype(str),drop_first=True),g[nums]],axis=1).astype(float)
    x=X.to_numpy()
    inv=np.linalg.pinv(x.T@x)
    beta=inv@x.T@g.y
    scores=pd.DataFrame(x*(g.y-x@beta).to_numpy()[:,None],index=g.index).groupby(g.paper_id).sum().to_numpy()
    se=np.sqrt(np.sum((scores@inv)**2,axis=0)*len(scores)/(len(scores)-1))
    return [len(g),len(scores),dict(zip(map(str,X.columns),zip(beta,se)))]
R['fits']={}
for name,g in [('full',d),('near',d[abs(d.z-c)<.25])]:
    for label,a in dict(all=g,first=g[g.table_local.eq(d.groupby('paper_id').table_local.transform('min').reindex(g.index))],clear=g[g.coding_ambiguity.eq(0)],single=g[g.paper_methods.eq(1)],repeat=g[g.team_papers.gt(1)],multiauthor=g[g.team_designs.gt(1)],**{f'omit{k}':g[g.field.ne(k)] for k in range(9)}).items():
        if len(a):
            R['fits'][name+label]=fit(a,['method','journal_id','year','report'],team)
    for label,cat,num in [('raw',['method'],[]),('common',['method'],[]),('tier',['method','year','top_group','report'],[]),('field',['method','year','field','report'],[])]:
        R['fits'][name+label]=fit(g if label=='raw' else g.dropna(subset=team),cat,num)
hh=clean(h.rename(columns={'historical_paper':'paper_id'}),'abs_test')
for k,g in [('old',hh),('oldsingle',hh[hh.iloc[:,5:9].eq(1).sum(axis=1).eq(1)]),('matchedoutlets',d[d.journal_id.isin(h.journal_id)])]:
    R[k]=groups(g,'method',profile);R[k]['overall']=profile(g)
R['histflags']={k:profile(hh[hh[k].eq(1)]) for k in hh if k.startswith('historical_flag_') and not k.endswith('multi')}
R['historical_journals']=sorted(map(int,h.journal_id.unique()))
iv=d[d.method.eq(2)]
ff=f[f.first_f.ge(0)]
R['F']=[len(f),len(ff),ff.paper_id.nunique(),len(set(iv.paper_id)&set(ff.paper_id)),iv.paper_id.nunique(),ff.first_f.quantile([.25,.5,.75]).tolist(),[int(x) for x in np.histogram(ff.first_f,[0,8,10,12,np.inf])[0]]]
R['strength']=groups(iv[iv.linked_first_f.ge(0)].assign(strong=lambda a:a.linked_first_f.ge(10)),'strong',profile)
ids={i:set(d.loc[d.method.eq(i),'paper_id']) for i in [2,3]}
R['context']=groups(d[d.method.isin([2,3])].assign(other=lambda a:[x in ids[5-m] for x,m in zip(a.paper_id,a.method)]),['method','other'],profile)
di=d[d.method.eq(1)].dropna(subset=['parallel_graph'])
R['graph']=groups(di,'parallel_graph',profile)
R['graphfit']=fit(di,['journal_id','year','report'],team+['parallel_graph'])
vv=clean(v,'version_abs_test')
R['draftids']=sorted(map(int,v.loc[v.draft_record.eq(1),'paper_id'].unique()))
for key in ['draft_record',['draft_record','version_method'],['draft_record','top_group']]:
    R['version'+str(key)]=groups(vv,key,profile)
def paired(g):
    a=g.groupby(['paper_id','draft_record']).y.mean().unstack().dropna()
    delta=a[0]-a[1]
    return [len(a),delta.mean(),delta.sem()]
R['paired']=paired(vv)
for key in ['version_method','top_group']:
    R['paired'+key]=groups(vv.dropna(subset=[key]),key,paired)
R['measure']={}
for i,g in d.groupby('report'):
    ratio=abs(g.estimate/g.standard_error).where(g.standard_error.gt(0))
    R['measure'][str(i)]=[len(g),int(ratio.notna().sum()),int(((ratio-g.z).abs()>1e-5).sum()),int(g.z.round(2).eq(1.96).sum()),int((g.test_p.le(.05).ne(g.y)&g.test_p.between(0,1)).sum())]
# Calibrate folded normal scale using median below first cutoff (truncated median).
def masses(g):
    med=g.loc[g.z<cuts[0],'z'].median()
    def H(x,s):return 2*N.cdf(x/s)-1
    scales=np.geomspace(.05,100,4000)
    s=min(scales,key=lambda s:abs(H(med,s)/H(cuts[0],s)-.5))
    return s,np.diff([0,*[H(t,s) for t in cuts],1])
R['reference']={}
for i,g in d.groupby('method'):
    obs=np.histogram(g.z,[0,*cuts,np.inf])[0]/len(g)
    for key,a in [('shared',d),('own',g)]:
        s,q=masses(a);ratio=obs/q
        R['reference'][str(i)+key]=[s,q.tolist(),(obs-q).tolist(),(ratio-1).tolist(),(ratio/ratio[-1]).tolist(),(obs[2:].sum()/q[2:].sum())/(obs[:2].sum()/q[:2].sum())]
R['pairs']={}
for i in range(1,5):
    for j in range(i+1,5):
        cells=d.groupby(['paper_id','method']).y.mean().unstack()
        gap=(cells[i]-cells[j]).dropna()
        R['pairs'][str((i,j))]=[len(gap),gap.mean(),gap.sem()]
R['reconstructed']={}
for i,g in d[d.standard_error.gt(0)&d.estimate.notna()].groupby('method'):
    a=g.assign(z=abs(g.estimate/g.standard_error))
    s,q=masses(a)
    prob=np.histogram(a.z,[0,*cuts,np.inf])[0]/len(a)
    ratio=prob/q
    R['reconstructed'][str(i)]=[len(a),s,(ratio/ratio[-1]).tolist(),(prob[2:].sum()/q[2:].sum())/(prob[:2].sum()/q[:2].sum())]
def scalar(x):return x.item()
with open('results.json','w') as out:json.dump(R,out,default=scalar,indent=1)
R['local_contrasts']={}
for j,t in enumerate(cuts):
    for b in [.1,.25,.5]:
        a=d[d.z.ge(t-b)&d.z.lt(t+b)].assign(y=lambda a:a.z.ge(t).astype(float))
        R['local_contrasts'][str((j,b))]=fit(a,['method'],[])
R['measurement_invalid_p']=int((p.test_p.notna() & ~p.test_p.between(0,1)).sum())
R['median_F_papers']=iv.groupby('paper_id').median_first_f.max().ge(0).sum()
R['outlet']=groups(d,'journal_id',profile)
# Encode undefined standard errors and empty cells as JSON null.
encoded=json.dumps(R,default=scalar)
with open('results.json','w') as out:
    json.dump(json.loads(encoded,parse_constant=lambda _:None),out,indent=1,allow_nan=False)
