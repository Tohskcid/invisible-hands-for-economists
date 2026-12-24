"""Run python3 analysis.py in the released directory (numpy, pandas)."""
import json, math
from statistics import NormalDist
import numpy as np
import pandas as pd
def read(i):
    return pd.read_csv(f'inputs/input-{i}.csv')
d,v,f,h=map(read,[1,3,4,5])
normal=NormalDist()
cuts=np.array([normal.inv_cdf(p) for p in [.95,.975,.995]])
c=cuts[1]
groups=[[4,5,18,22,23],[12,13,14,25],[3,11,16],[1,2,6,7,9,21,24],[10],[8],[15,17],[19],[20]]
d['field']=d.journal_id.map({j:i for i,g in enumerate(groups) for j in g})
R={}
def put(k,*x): R[k]=[None if pd.isna(a) else float(a) for a in x]
def stats(k,g,z='abs_test',id='paper_id'):
    g=g[g[z].ge(0)&np.isfinite(g[z])]
    if g.empty:return
    a=g[z]; y=a.ge(c); u=(y-y.mean()).groupby(g[id]).sum(); G=len(u)
    put(k,len(g),G,a.quantile(.25),a.median(),a.quantile(.75),*(a.ge(t).mean() for t in cuts),u.pow(2).sum()**.5/len(g)*(G/max(G-1,1))**.5)
def grouped(k,g,cols,**kw):
    stats(k,g,**kw)
    for key,s in g.groupby(cols):stats(k+str(key),s,**kw)
def reg(k,g,y,cat,num=[],w=None):
    s=g.dropna(subset=cat+num+[y]); X=pd.get_dummies(s[cat].astype(str),drop_first=True,dtype=float) if cat else pd.DataFrame(index=s.index)
    X=pd.concat([pd.Series(1,index=s.index,name='const'),X,s[num]],axis=1)
    a=X.to_numpy(float); b=s[y].to_numpy(); wt=np.ones(len(s)) if w is None else w.loc[s.index].to_numpy()
    bread=np.linalg.pinv(a.T@(a*wt[:,None])); coef=bread@(a.T@(wt*b))
    scores=pd.DataFrame(a*(wt*(b-a@coef))[:,None]).groupby(s.paper_id.to_numpy()).sum().to_numpy()
    se=np.sqrt(np.maximum(0,np.diag(bread@scores.T@scores@bread)*len(scores)/(len(scores)-1)))
    R[k]=dict(n=len(s),papers=len(scores),coeff=dict(zip(X.columns,zip(coef,se))))
d['hit']=(d.abs_test>=c).astype(float)
grouped('main',d,'method')
for cols in [['year'],['top_group'],['journal_id'],['journal_id','year','method'],['method','top_group'],['method','year'],['report']]:grouped(str(cols),d,cols)
for m,s in d.groupby('method'):
    for j,t in enumerate(cuts):
        for w in [.05,.1,.25,.5]:
            a=s[(s.abs_test-t).abs()<=w].copy();a['above']=(a.abs_test>=t).astype(float)
            reg(f'local{j},{w},{m}',a,'above',[])
    a=s.dropna(subset=['table_local']).copy()
    tab=a.groupby(['paper_id','table_local']).hit
    for k,weights in [('tests',None),('tables',1/tab.transform('size')),('papers',1/a.groupby('paper_id').hit.transform('size')),('nested',1/(tab.transform('size')*a.groupby('paper_id').table_local.transform('nunique')))]:
        reg(k+str(m),a,'hit',[],w=weights)
num=['team_size','team_female_share','team_career_years','team_editor','team_top_affiliation_share','team_top_doctorate_share']
for prefix,s in [('full',d),('near',d[(d.abs_test-c).abs()<=.25])]:
    for k,cat,ns in [('raw',['method'],[]),('tier',['method','top_group','year'],[]),('field',['method','field','year','report'],[]),('adj',['method','journal_id','year','report'],num)]:
        reg(prefix+k,s,'hit',cat,ns)
        reg(prefix+k+'common',s.dropna(subset=num), 'hit',cat,ns)
    for k,mask in [('first',d.table_local==d.groupby('paper_id').table_local.transform('min')),('clear',d.coding_ambiguity==0),('single',d.paper_methods==1),('repeat',d.team_papers>1),('multi',d.team_designs>1)]+[(f'omit{i}',d.field!=i) for i in range(9)]:
        reg(prefix+k,s.loc[s.index.intersection(d.index[mask])],'hit',['method','journal_id','year','report'],num)
iv=d[d.method==2]; rct=set(d[d.method==3].paper_id)
for m,ids in [(2,rct),(3,set(iv.paper_id))]:
    grouped('context'+str(m),d[d.method==m],d[d.method==m].paper_id.isin(ids))
F=f[f.first_f.ge(0)]
put('diag',len(F),F.paper_id.nunique(),iv.paper_id.nunique(),len(set(F.paper_id)&set(iv.paper_id)),F.first_f.lt(10).sum(),F.first_f.eq(10).sum(),F.first_f.between(8,10,inclusive='left').sum(),F.first_f.between(10,12,inclusive='left').sum(),*F.first_f.quantile([.25,.5,.75]))
grouped('linked',iv[iv.linked_first_f.ge(0)],iv.linked_first_f.ge(10))
did=d[d.method==1]; grouped('graph',did,'parallel_graph');reg('graphadj',did,'hit',['journal_id','year','report'],num+['parallel_graph'])
for k,g in [('history',h),('histSingle',h[h[['historical_flag_did','historical_flag_iv','historical_flag_rct','historical_flag_rdd']].sum(axis=1).eq(1)]),('currentCommon',d[d.journal_id.isin(h.journal_id)])]:
    grouped(k,g,'method',id='historical_paper' if k!='currentCommon' else 'paper_id')
for key,g in [('all',v)]+list(v.groupby('top_group'))+[(f'm{m}',g) for m,g in v.groupby('version_method')]:
    grouped('version'+str(key),g,'draft_record',z='version_abs_test')
    pivot=g.assign(y=g.version_abs_test.ge(c)).groupby(['paper_id','draft_record']).y.mean().unstack().dropna()
    diff=pivot[0]-pivot[1];put('paired'+str(key),len(diff),diff.mean(),diff.sem())
R['draftIDs']=sorted(map(int,v[v.draft_record==1].paper_id.unique()))
for m,s in d.groupby('method'):
    for k,g in [('archive',s),('units',s[(s.standard_error>0)&s.estimate.notna()])]:
        a=g.abs_test if k=='archive' else abs(g.estimate/g.standard_error)
        # Profile categorical selection weights: conditional folded-normal likelihood within bins.
        region=np.searchsorted(cuts,a,side='right');freq=np.bincount(region,minlength=4)/len(a)
        def fit(scale):
            prob=np.diff([0,*[2*normal.cdf(t/scale)-1 for t in cuts],1])
            return (-np.log(scale)-np.mean(np.minimum(a/scale,1e100)**2)/2-np.sum(freq*np.log(prob))),prob
        scales=np.geomspace(1,1e7,600); scale=max(scales,key=lambda s:fit(s)[0]); prob=fit(scale)[1];ratio=freq/prob
        put(k+'model'+str(m),len(a),scale,*freq,*prob,*ratio/ratio[0])
    scale=s.abs_test.median()/normal.inv_cdf(.75)
    for key,sc in [('own',scale),('shared',d.abs_test.median()/normal.inv_cdf(.75))]:
        p=np.diff([0,*[2*normal.cdf(t/sc)-1 for t in cuts],1]);obs=np.bincount(np.searchsorted(cuts,s.abs_test,side='right'),minlength=4)/len(s);put(key+str(m),sc,*p,*(obs-p),*(obs/p-1))
json.dump(R,open('results.json','w'),allow_nan=False,indent=1)
for j,t in enumerate(cuts):
    for w in [.05,.1,.25,.5]:
        s=d[(d.abs_test-t).abs()<=w].copy();s['above']=s.abs_test.ge(t).astype(float)
        reg(f'contrast{j},{w}',s,'above',['method'])
    put(f'ties{j}',d.abs_test.eq(t).sum(),d.abs_test.round(2).eq(round(t,2)).sum(),d.abs_test.round(2).ge(round(t,2)).sum()-d.abs_test.ge(t).sum())
for form,s in d.groupby('report'):
    q=s[s.standard_error.gt(0)&s.estimate.notna()]
    put(f'form{form}',len(s),len(q),((abs(q.estimate/q.standard_error)>=c)!=q.hit).sum(),s.test_p.between(0,1).sum(),((s.test_p<=.05)!=s.hit)[s.test_p.between(0,1)].sum())
for m,s in d.groupby('method'):
    q=s[s.standard_error.gt(0)&s.estimate.notna()]
    a=abs(q.estimate/q.standard_error);p=(a>=c).mean()
    sc=s.abs_test.median()/normal.inv_cdf(.75); ref=2*(1-normal.cdf(c/sc))
    put(f'binary{m}',len(q),p,ref,p/(1-p)*(1-ref)/ref)
    for label,sc in [('own',sc),('shared',d.abs_test.median()/normal.inv_cdf(.75))]:
        ref=np.diff([0,*[2*normal.cdf(t/sc)-1 for t in cuts],1]);o=np.bincount(np.searchsorted(cuts,a,side='right'),minlength=4)/len(a)
        put(f'pub{label}{m}',*(o/ref/(o/ref)[0]))
for k,g in [('year',d.groupby('year')),('tier',d.groupby('top_group')),('outlet',d.groupby('journal_id')),('outletyear',d.groupby(['journal_id','year']))]:
    for name,s in g:put(k+str(name),len(s),s.paper_id.nunique(),len(s[['paper_id','method']].drop_duplicates()))
json.dump(R,open('results.json','w'),allow_nan=False,indent=1)
for m in range(1,5):
    s=d[(d.method==m)&((d.abs_test-c).abs()<=.1)]
    grouped('tierLocal'+str(m),s,'top_group')
s=iv[iv.linked_first_f.ge(0)].copy()
s['strong']=s.linked_first_f.ge(10).astype(float)
s=s[s.groupby('paper_id').strong.transform('nunique')>1].copy()
for y in ['hit','strong']:s[y]-=s.groupby('paper_id')[y].transform('mean')
reg('withinF',s,'hit',[],['strong'])
s=h.copy()
flags=['historical_flag_'+k for k in ['did','iv','rct','rdd']]
for i,k in enumerate(flags): stats('flag'+str(i+1),s[s[k].eq(1)],id='historical_paper')
json.dump(R,open('results.json','w'),allow_nan=False,indent=1)
