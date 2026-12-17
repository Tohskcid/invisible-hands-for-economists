"""Run with python3 analysis.py from the supplied directory (pandas and numpy)."""
import json, math
from statistics import NormalDist
import numpy as np
import pandas as pd

read=lambda i:pd.read_csv(f'inputs/input-{i}.csv')
d,v,f,h=map(read,[1,3,4,5])
N=NormalDist()
cuts=np.array([N.inv_cdf(1-p/2) for p in [.1,.05,.01]])
c=cuts[1]
R={}
groups=[[4,5,18,22,23],[12,13,14,25],[3,11,16],[1,2,6,7,9,21,24],[10],[8],[15,17],[19],[20]]
d['field']=d.journal_id.map({j:i for i,g in enumerate(groups) for j in g})
d['y']=(d.abs_test>=c).astype(float)
d['first']=d.table_local==d.groupby('paper_id').table_local.transform('min')
def counts(x):
 return [len(x),x.paper_id.nunique(),len(x[['paper_id','method']].drop_duplicates())]
for name,keys in [('method',['method']),('outlet_year',['journal_id','year']),('tier_year',['top_group','year']),('detailed',['journal_id','year','method'])]:
 R[name]={str(k):counts(x) for k,x in d.groupby(keys)}
def summary(x):
 z=x.abs_test.dropna()
 return [len(x),len(z),*(z.quantile([.1,.5,.9]).tolist()),*((z>=t).mean()*100 for t in cuts)]
def local(x,t,w):
 return x[(x.abs_test>=t-w)&(x.abs_test<t+w)].assign(y=lambda s:(s.abs_test>=t).astype(float))
def fit(x,cats=(),nums=(),target=None):
 x=x.dropna(subset=['y','paper_id',*cats,*nums])
 X=pd.concat([pd.Series(1.,index=x.index,name='const'),* [pd.get_dummies(x[k].astype(int),prefix=k,drop_first=True,dtype=float) for k in cats],x[list(nums)]],axis=1)
 a=X.to_numpy(dtype=float); b=np.linalg.lstsq(a,x.y,rcond=None)[0]; e=x.y-a@b
 scores=pd.DataFrame(a*e.to_numpy()[:,None],index=x.index).groupby(x.paper_id).sum().to_numpy()
 bread=np.linalg.pinv(a.T@a); g=len(scores); n=len(x); rank=np.linalg.matrix_rank(a)
 se=np.sqrt(np.maximum(0,np.diag(bread@scores.T@scores@bread)*g/(g-1)*(n-1)/(n-rank)))
 return dict(n=n,papers=g,coef={k:[100*u,100*s] for k,u,s in zip(X,b,se) if target is None or k in target})
def side(x):
 if x.empty:return [0,0,None,None]
 u=fit(x);return [int((x.y==0).sum()),int(x.y.sum()),*u['coef']['const']]
R['distribution']={i:summary(x) for i,x in d.groupby('method')}
R['local']={};R['local_contrasts']={}
for ti,t in enumerate(cuts):
 for w in [.10,.25,.50]:
  s=local(d,t,w); key=f'{ti}-{w}'
  R['local'][key]=[side(x) for _,x in s.groupby('method')]
  R['local_contrasts'][key]=fit(s,['method'])
R['measurement']={}
for i,x in d.groupby('report'):
 p=x.test_p; good=p.between(0,1); a=x.estimate.abs()/x.standard_error; ok=x.standard_error.gt(0)&a.notna()
 R['measurement'][i]=[len(x),int(ok.sum()),int(((a>=c)!=x.y.astype(bool))[ok].sum()),int(good.sum()),int(((p<=.05)!=x.y.astype(bool))[good].sum()),int((p>1).sum()),int((x.standard_error<=0).sum())]
R['ties']=[[int((d.abs_test==t).sum()),int((abs(d.abs_test-t)<=.005).sum()),int((d.abs_test==r).sum()),int(((d.abs_test>=t)!=(d.abs_test>=r)).sum())] for t,r in zip(cuts,[1.645,1.96,2.576])]
num=['team_size','team_female_share','team_career_years','team_editor','team_top_affiliation_share','team_top_doctorate_share']
R['models']={};R['weights']={};R['subsets']={}
for label,s in [('full',d),('local',local(d,c,.25))]:
 common=s.dropna(subset=num); R['models'][label]={}
 for nam,x,cats,ns in [('raw',s,['method'],[]),('tier',s,['method','top_group','year'],[]),('field',s,['method','field','year','report'],[]),('journal',s,['method','journal_id','year','report'],[]),('raw_common',common,['method'],[]),('journal_common',common,['method','journal_id','year','report'],[]),('team',common,['method','journal_id','year','report'],num)]:
  R['models'][label][nam]=fit(x,cats,ns)
 R['weights'][label]={}
 for i,x in s.groupby('method'):
  rows=[]
  for keys in [[],['paper_id','table_local'],['paper_id'],['source_group']]:
   w=np.ones(len(x)) if not keys else 1/x.groupby(keys).y.transform('size').to_numpy()
   m=np.average(x.y,weights=w); score=pd.Series(w*(x.y-m),index=x.index).groupby(x.paper_id).sum(); g=len(score)
   rows.append([m*100,100*np.linalg.norm(score)/sum(w)*math.sqrt(g/(g-1))])
  R['weights'][label][i]=rows
 R['subsets'][label]={}
 for name,x in [('first',s[s['first']]),('clear',s[s.coding_ambiguity==0]),('single',s[s.paper_methods==1]),('repeat',s[s.team_papers>1]),('multiple',s[s.team_designs>1])]+[(f'omit{i}',s[s.field!=i]) for i in range(9)]:
  R['subsets'][label][name]=fit(x,['method'])
R['year']={str(k):summary(x) for k,x in d.groupby(['year','method'])}
def period(x,id):
 return {'all':summary(x),'design':{i:[x.loc[x.method==i,id].nunique(),*summary(g)] for i,g in x.groupby('method')}}
R['period']={str(y):period(x,'paper_id') for y,x in d.groupby('year')}
R['period']['common']=period(d[d.journal_id.isin(h.journal_id)],'paper_id')
R['period']['old']=period(h,'historical_paper')
R['period']['old_single']=period(h[h.historical_flag_multi==1],'historical_paper')
hf=pd.concat([h[h['historical_flag_'+k]==1].assign(method=i) for i,k in enumerate(['did','iv','rct','rdd'],1)])
R['period']['old_memberships']=period(hf,'historical_paper')
R['tierlocal']={str(k):side(local(x,c,.25)) for k,x in d.groupby(['top_group','method'])}
# Reference CDF interpolates across windows, leaving outside mass fixed.
def regions(x):
 F=np.array([(x.abs_test<t).mean() for t in cuts])
 smooth=np.array([((x.abs_test<t-.2).mean()+(x.abs_test<t+.2).mean())/2 for t in cuts])
 return [np.diff(np.r_[0,u,1]) for u in [F,smooth]]
R['reference']={}
shared=regions(d)[1]
for i,x in d.groupby('method'):
 obs,ref=regions(x);R['reference'][i]=[obs,ref,shared,(obs-ref)*100,obs/ref-1,(obs-shared)*100,obs/shared-1]
# Conditional precision-stratified centered Gaussian random-effects selection model.
# Scale each paper by its median valid SE; fit one effect SD in these units.
# Conditional on each observed s, profile the category weights by iterative scaling.
def select(x,bounds,censor=False):
 s=x.standard_error.to_numpy(); a=s/x.groupby('paper_id').standard_error.transform('median').to_numpy()
 z=(x.estimate.abs()/s).to_numpy(); j=np.searchsorted(bounds,z,side='right'); K=len(bounds)+1
 freq=np.bincount(j,minlength=K); best=None
 for tau in np.r_[0,np.geomspace(.12,128,65)]:
  sd=np.hypot(1,tau/a)
  tail=np.column_stack([np.ones(len(z)),*[np.fromiter((math.erfc(float(t/u)/math.sqrt(2)) for u in sd),float) for t in bounds],np.zeros(len(z))])
  mass=-np.diff(tail,axis=1); w=np.ones(K)
  for _ in range(300):
   pred=mass*w; denom=pred.sum(axis=1); expect=(pred/denom[:,None]).sum(axis=0)
   if max(abs(expect/freq-1))<1e-8:break
   w*=freq/expect;w/=w[-1]
  density=np.log(math.sqrt(2/math.pi))-np.log(sd)-.5*(z/sd)**2
  if censor:
   large=z>=8
   density[large]=np.log([math.erfc(8/u/math.sqrt(2)) for u in sd[large]])
  ll=(density+np.log(w[j])-np.log(mass@w)).sum()
  if best is None or ll>best[0]:best=[ll,tau,w.tolist()]
 return [len(x),x.paper_id.nunique(),freq.tolist(),*best]
R['selection']={}
for i,x in d[(d.standard_error>0)&d.estimate.notna()].groupby('method'):
 R['selection'][i]=[select(x,[c]),select(x,cuts),select(x,[c],True),select(x,cuts,True)]
iv=d[d.method==2]; ids=set(iv.paper_id); ff=f[f.first_f.ge(0)]; fl=ff[ff.paper_id.isin(ids)]
R['F']=[len(ids),len(set(f.paper_id)&ids),fl.paper_id.nunique(),iv.loc[iv.first_f_count>0,'paper_id'].nunique(),iv.loc[iv.linked_first_f>=0,'paper_id'].nunique()]
R['Fdist']={}
for k,x in [('all',ff),('linked',fl)]:
 z=x.first_f;R['Fdist'][k]=[len(z),*z.quantile([.1,.5,.9]).tolist(),int((z<10).sum()),int((z==10).sum()),*[int((z.ge(l)&z.lt(r)).sum()) for l,r in [(8,10),(10,12),(5,10),(10,15)]]]
def brief(x):
 return [len(x),x.paper_id.nunique(),x.abs_test.median(),x.y.mean()*100]
R['strength']={k:brief(x) for k,x in [('weak',iv[iv.linked_first_f<10]),('strong',iv[iv.linked_first_f>=10]),('missing',iv[iv.linked_first_f.isna()])]}
both=ids&set(d.loc[d.method==3,'paper_id'])
R['trial']={str((i,b)):brief(x) for (i,b),x in d[d.method.isin([2,3])].groupby(['method',d.paper_id.isin(both)])}
did=d[d.method==1];R['graph']={str(k):summary(x) for k,x in did.groupby('parallel_graph',dropna=False)}
R['graph_reg']=[fit(did,[],['parallel_graph']),fit(did,['journal_id','year','report'],['parallel_graph',*num])]
draft=v[v.draft_record==1]; published=v[v.draft_record==0]; linked=set(draft.paper_id)
R['draft_ids']=sorted(linked);R['flag_ids']=sorted(published.loc[published.draft_available==1,'paper_id'].unique())
R['versions']={}
for name,x in [('pub',published),('linked_pub',published[published.paper_id.isin(linked)]),('draft',draft)]:
 x=x.assign(abs_test=x.version_abs_test,y=(x.version_abs_test>=c)*1.)
 R['versions'][name]={str(k):brief(g) for k,g in [('all',x),*x.groupby('version_method',dropna=False),*[(f'tier{t}',g) for t,g in x.groupby('top_group')]]}
R['paired']={}
for name,sub in [('all',v),*[(f'm{i}',v[v.version_method==i]) for i in range(1,5)],*[(f'tier{i}',v[v.top_group==i]) for i in range(2)]]:
 a=(sub.version_abs_test>=c).groupby([sub.paper_id,sub.draft_record]).mean().unstack().dropna()
 delta=a[0]-a[1];R['paired'][name]=[len(a),*list(100*a.mean()),100*delta.mean(),100*delta.sem()]
R['matches']=[int(draft.table_match.sum()),int(draft.test_match.sum()),int(draft.version_method.isna().sum())]

# Within the same manually mapped published table, compare available sets of rows.
dt=draft[draft.table_match.eq(1)&draft.published_table.notna()]
dr=dt.assign(y=dt.version_abs_test.ge(c)).groupby(['paper_id','published_table']).y.mean()
pr=d.groupby(['paper_id','table_local']).y.mean()
mapped=pd.concat([dr.rename('draft'),pr.rename('published')],axis=1,join='inner')
td=(mapped.published-mapped.draft).groupby(level=0).mean()
R['table_pairs']=[len(mapped),len(td),100*td.mean(),100*td.sem()]
R['ks']={}
for i in range(1,5):
 for j in range(i+1,5):
  z1=np.sort(d[d.method==i].abs_test);z2=np.sort(d[d.method==j].abs_test)
  grid=np.unique(np.r_[z1,z2]);diff=np.searchsorted(z1,grid,'right')/len(z1)-np.searchsorted(z2,grid,'right')/len(z2)
  ix=abs(diff).argmax(); R['ks'][f'{i}-{j}']=[grid[ix],diff[ix]]
R['raw_covariates']={}
for name,x in [('full',d),('local',local(d,c,.25))]:
 R['raw_covariates'][name]={k:fit(x,[k]) for k in ['field','year','report','top_group','journal_id']}
 R['raw_covariates'][name].update({k:fit(x,[],[k]) for k in num})
R['discipline_windows']={}
for w in [.05,.10,.25]:
 R['discipline_windows'][str(w)]={str(k):side(local(x,c,w)) for k,x in d.groupby(['top_group','method'])}

# Draw complete titles with replacement, jointly for all designs within a cohort.
rng=np.random.default_rng(20261218)
def bootstrap(x,id):
 x=x.dropna(subset=['abs_test']).copy()
 methods=sorted(x.method.unique()); tied=[]
 for i in methods:
  mask=x.method.eq(i)
  for z in [mask,mask & x.abs_test.ge(c)]:
   tied.append(z.groupby(x[id]).sum())
 a=np.column_stack(tied); G=len(a)
 draws=rng.multinomial(G,np.full(G,1/G),size=1500)@a
 return 100*draws[:,1::2]/draws[:,::2]
def ci(a):
 return np.quantile(a,[.025,.975],axis=0).T
b=bootstrap(d,'paper_id')
R['bootstrap']={'full':ci(b),'full_T_minus_D':ci(b[:,2]-b[:,0])}
bl=bootstrap(local(d,c,.25),'paper_id')
R['bootstrap']['local_T_minus_D']=ci(bl[:,2]-bl[:,0])
R['bootstrap']['history_change']=ci(bootstrap(d[d.journal_id.isin(h.journal_id)],'paper_id')-bootstrap(h,'historical_paper'))
R['p_sensitivity']={}
for i,x in d[d.test_p.between(0,1)].groupby('method'):
 p=x.test_p; band=(p<=math.erfc((c-.25)/math.sqrt(2)))&(p>math.erfc((c+.25)/math.sqrt(2)))
 reference=local(x,c,.25)
 R['p_sensitivity'][i]=[len(x),100*x.y.mean(),100*p.le(.05).mean(),len(reference),100*reference.y.mean(),int(band.sum()),100*p[band].le(.05).mean(),int(p.eq(.05).sum())]
def clean(o):
 if isinstance(o,dict):return {str(k):clean(v) for k,v in o.items()}
 if isinstance(o,(np.ndarray,list,tuple)):return [clean(v) for v in o]
 if isinstance(o,(int,np.integer)):return int(o)
 if isinstance(o,(float,np.floating)):return float(o) if np.isfinite(o) else None
 return o
with open('results.json','w') as file:json.dump(clean(R),file,indent=1,allow_nan=False)
