"""Run with python3 -I analysis.py from the supplied directory (pandas and numpy)."""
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
def threshold_check(z,u,paper,bounds,tau,weights,multiplicities):
 # Each half-window lies within a category for both specifications (h=.10).
 sd=np.hypot(1,tau/u)
 def survival(t):
  return np.fromiter((math.erfc(t/v/math.sqrt(2)) for v in sd),float)
 mass=-np.diff(np.column_stack([np.ones(len(z)),*[survival(t) for t in bounds],np.zeros(len(z))]),axis=1)
 edges=[(t+offset,t+offset+.10) for t in cuts for offset in [-.10,0]]
 raw=np.column_stack([survival(lo)-survival(hi) for lo,hi in edges])
 categories=np.searchsorted(bounds,[.5*(lo+hi) for lo,hi in edges])
 ob=np.column_stack([np.bincount(paper,weights=mask) for t in cuts
                     for mask in [(z>=t-.10)&(z<t),(z>=t)&(z<t+.10)]])
 obs=multiplicities@ob
 pred=[]
 for w,m in zip(weights,multiplicities):
  pred.append(((m[paper]/(mass@w))@raw)*w[categories])
 pred=np.asarray(pred)
 def balance(count):
  return 100*count[:,1::2]/(count[:,::2]+count[:,1::2])
 return obs,pred,balance(obs)-balance(pred)

def binary_refits(mass,logbase,j,paper,draws,start):
 # Fully solve the binary intercept score separately in each title resample.
 mult=draws[:,paper]
 offset=np.log(mass[:,0]/mass[:,1])
 target=mult@(j==0)
 eta=np.full(len(draws),np.log(start))
 for _ in range(50):
  odds=np.exp(eta[:,None]+offset)
  q=odds/(1+odds)
  residual=target-(mult*q).sum(axis=1)
  if np.max(abs(residual))<1e-7:break
  eta+=residual/(mult*q*(1-q)).sum(axis=1)
 else:raise ValueError('binary resample score failed to converge')
 logden=np.log(mass[:,1])+np.logaddexp(0,eta[:,None]+offset)
 adjust=eta*target-(mult*logden).sum(axis=1)
 return np.exp(eta),{m:mult@base+adjust for m,base in logbase.items()}

def select(x,bounds,draws,exact=False,refine=False):
 # Category weights have the same scores for all three information sets.
 s=x.standard_error.to_numpy()
 u=s/x.scale_se.to_numpy()
 z=x.estimate.abs().to_numpy()/s
 paper=pd.factorize(x.paper_id,sort=True)[0]
 G=paper.max()+1
 j=np.searchsorted(bounds,z,side='right')
 K=len(bounds)+1
 freq=np.bincount(j,minlength=K)
 strata=np.searchsorted(np.quantile(u,[.25,.5,.75]),u,side='right')
 modes=['region','censored']+(['exact'] if exact else [])
 profiles={m:[] for m in modes}
 # Resample whole papers; linearize the weight scores at each grid point.
 # Use a quadratic likelihood expansion to reprofile dispersion in each draw.
 boot={m:[] for m in modes[:2]}
 bootweights=[]
 diagnostics=[]
 grid=np.r_[0,np.geomspace(1e-10,.12,40,endpoint=False),np.geomspace(.12,128,65)]
 validation=[]
 if refine:
  grid=np.unique(np.r_[grid,np.arange(2.5,6.51,.05),np.arange(3.8,4.301,.005)])
 for tau in grid:
  sd=np.hypot(1,tau/u)
  tail=np.column_stack([np.ones(len(z)),*[np.fromiter((math.erfc(t/v/math.sqrt(2)) for v in sd),float) for t in bounds],np.zeros(len(z))])
  mass=-np.diff(tail,axis=1)
  w=np.ones(K)
  for _ in range(600):
   weighted=mass*w
   prob=weighted/weighted.sum(axis=1)[:,None]
   expected=prob.sum(axis=0)
   if max(abs(expected/freq-1))<1e-8:break
   w*=freq/expected
   w/=w[-1]
  else:raise ValueError("category scores failed to converge")
  q=prob[:,:-1]
  info=np.diag(q.sum(axis=0))-q.T@q
  score=np.column_stack([np.bincount(paper,weights=(j==k)-q[:,k]) for k in range(K-1)])
  shock=draws@score
  step=shock@np.linalg.inv(info)
  gain=.5*(shock*step).sum(axis=1)
  bootweights.append(np.exp(np.log(w[:-1])+step))
  diagnostics.append([dict(n=int((strata==t).sum()),observed=np.bincount(j[strata==t],minlength=K),
                            predicted=prob[strata==t].sum(axis=0)) for t in range(4)])
  density=np.log(math.sqrt(2/math.pi))-np.log(sd)-.5*(z/sd)**2
  selection=np.log(w[j])-np.log(mass@w)
  cens=density.copy()
  large=z>=8
  cens[large]=np.log([math.erfc(8/v/math.sqrt(2)) for v in sd[large]])
  if refine:
   validation.append(binary_refits(mass,{'region':np.log(mass[np.arange(len(j)),j]),
                           'censored':cens},j,paper,draws[:40],w[0]))
  for m in modes:
   base={'region':np.log(mass[np.arange(len(j)),j]),'censored':cens,'exact':density}[m]
   bypaper=np.bincount(paper,weights=base+selection)
   profiles[m].append([tau,bypaper.sum(),w.copy()])
   if m in boot:boot[m].append(draws@bypaper+gain)
 out={}
 for m,profile in profiles.items():
  idx=np.argmax([r[1] for r in profile])
  tau,ll,w=profile[idx]
  out[m]=dict(tau=tau,ll=ll,weights=w,profile=[[t,l-ll] for t,l,_ in profile],
              strata=diagnostics[idx])
  if m in boot:
   winner=np.argmax(boot[m],axis=0)
   draws_w=np.asarray(bootweights)[winner,np.arange(len(draws))]
   out[m]['weight_ci']=np.quantile(draws_w,[.025,.975],axis=0).T
   if refine:
    winners=np.argmax([scores[m] for _,scores in validation],axis=0)
    full_w=np.array([validation[k][0][b] for b,k in enumerate(winners)])
    out[m]['validation']=dict(refit=full_w,approx=draws_w[:len(full_w),0],
                              refit_tau=grid[winners],approx_tau=grid[winner[:len(full_w)]])
   if not exact:
    obs,pred,gap=threshold_check(z,u,paper,bounds,tau,w[None,:],np.ones((1,G)))
    # Re-evaluate the count discrepancy at each draw's reprofiled parameters.
    gaps=np.empty((len(draws),len(cuts)))
    for k in np.unique(winner):
     take=winner==k
     ws=np.column_stack([draws_w[take],np.ones(take.sum())])
     gaps[take]=threshold_check(z,u,paper,bounds,grid[k],ws,draws[take])[2]
    out[m]['local_fit']=dict(width=.10,observed=obs[0].reshape(-1,2),
                           predicted=pred[0].reshape(-1,2),gap=gap[0],
                           ci=np.quantile(gaps,[.025,.975],axis=0).T)
   out[m]['tau_ci']=np.quantile([profile[k][0] for k in winner],[.025,.975])
 return dict(rows=len(x),papers=G,counts=freq,u_quartiles=np.quantile(u,[.25,.5,.75]),fits=out)

R['selection']={}
R['selection_information']={}
selection_rng=np.random.default_rng(20261219)
pairs=d[np.isfinite(d.estimate)&np.isfinite(d.standard_error)&d.standard_error.gt(0)]
pairs=pairs.assign(scale_se=pairs.groupby(['method','paper_id']).standard_error.transform('median'))
for label,sample in [('coefficient',pairs[pairs.report==1]),('all',pairs)]:
 R['selection_information'][label]={}
 for i,x in sample.groupby('method'):
  G=x.paper_id.nunique()
  draws=selection_rng.multinomial(G,np.full(G,1/G),size=999).astype(float)
  fits={name:select(x,bounds,draws,label=='all',label=='all' and i==2 and name=='binary') for name,bounds in [('binary',[c]),('four',cuts)]}
  R['selection_information'][label][i]=fits
  if label=='all':
   legacy=[]
   for mode in ['exact','censored']:
    for a in fits.values():
     m=a['fits'][mode]
     legacy.append([a['rows'],G,a['counts'],m['ll'],m['tau'],m['weights']])
   R['selection'][i]=legacy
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
valid_version=np.isfinite(v.version_abs_test)&v.version_abs_test.ge(0)
R['version_invalid']={str(k):int((~valid_version[g.index]).sum()) for k,g in v.groupby('draft_record')}
v['y']=v.version_abs_test.ge(c).where(valid_version)
draft=v[v.draft_record==1]; published=v[v.draft_record==0]; linked=set(draft.paper_id)
R['draft_ids']=sorted(linked);R['flag_ids']=sorted(published.loc[published.draft_available==1,'paper_id'].unique())
R['versions']={}
for name,x in [('pub',published),('linked_pub',published[published.paper_id.isin(linked)]),('draft',draft)]:
 x=x.assign(abs_test=x.version_abs_test.where(valid_version))
 R['versions'][name]={str(k):brief(g) for k,g in [('all',x),*x.groupby('version_method',dropna=False),*[(f'tier{t}',g) for t,g in x.groupby('top_group')]]}
R['paired']={}
for name,sub in [('all',v),*[(f'm{i}',v[v.version_method==i]) for i in range(1,5)],*[(f'tier{i}',v[v.top_group==i]) for i in range(2)]]:
 a=sub.y.groupby([sub.paper_id,sub.draft_record]).mean().unstack().dropna()
 delta=a[0]-a[1];R['paired'][name]=[len(a),*list(100*a.mean()),100*delta.mean(),100*delta.sem()]
 if name=='m2':
  matched=sub[sub.paper_id.isin(a.index)]
  R['version_iv_bridge']={str(k):[int(g.y.count()),int(g.y.sum()),100*g.y.mean(),100*a[k].mean()] for k,g in matched.groupby('draft_record')}
R['matches']=[int(draft.table_match.sum()),int(draft.test_match.sum()),int(draft.version_method.isna().sum())]

# Within the same manually mapped published table, compare available sets of rows.
dt=draft[draft.table_match.eq(1)&draft.published_table.notna()]
dr=dt.groupby(['paper_id','published_table']).y.mean()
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
# The same title multiplicities apply across designs, widths and estimands.
papers=np.sort(d.paper_id.unique())
G=len(papers)
draws=rng.multinomial(G,np.full(G,1/G),size=1500)
multiplicity=np.vstack([np.ones(G),draws])
R['window_influence']={}
for hwidth in [.10,.25,.50]:
 for cohort in ['entering','fixed']:
  rows={}
  stats={}
  for i,x in d.groupby('method'):
   narrow=set(local(x,c,.10).paper_id)
   if cohort=='fixed':x=x[x.paper_id.isin(narrow)]
   band=local(x,c,hwidth)
   a=pd.concat([x.groupby('paper_id').size().rename('total'),
                band.groupby('paper_id').size().rename('near'),
                band.groupby('paper_id').y.sum().rename('right')],axis=1).reindex(papers).fillna(0)
   contributing=a.near.gt(0)
   after=(a.right/a.near).fillna(0)
   pre=(a.right/a.total).fillna(0)
   fraction=(a.near/a.total).fillna(0)
   cols=np.column_stack([a.right,a.near,after,contributing,pre,fraction])
   sums=multiplicity@cols
   rates=100*sums[:,::2]/sums[:,1::2]
   stats[i]=rates
   rows[i]=dict(papers=int(contributing.sum()),eligible=int(a.total.sum()),near=int(a.near.sum()),
                right=int(a.right.sum()),rates=rates[0],ci=ci(rates[1:]))
  contrast=stats[2]-stats[3]
  measures=np.column_stack([contrast,contrast[:,2]-contrast[:,1]])
  result=dict(designs=rows,IT=measures[0],ci=ci(measures[1:]))
  R['window_influence'][f'{cohort}-{hwidth}']=result
  if cohort=='entering':
   entering=measures.copy()
  else:
   difference=entering-measures
   result['entering_minus_fixed']=difference[0]
   result['entering_minus_fixed_ci']=ci(difference[1:])
# Compare the full and local test-weighted gaps in the same joint draws.
gaps={}
for i in [2,3]:
 x=d[d.method==i]
 band=local(x,c,.25)
 same=x[x.paper_id.isin(band.paper_id)]
 rates=[]
 for subset in [x,same,band]:
  totals=subset.groupby('paper_id').y.agg(['sum','count']).reindex(papers,fill_value=0)
  hits,n=(multiplicity@totals.to_numpy()).T
  rates.append(100*hits/n)
 gaps[i]=np.column_stack(rates)
all_gap,same_gap,local_gap=(gaps[2]-gaps[3]).T
R['full_local_bridge']={}
for name,value in [('full_all',all_gap),('full_same',same_gap),('local',local_gap),
                   ('narrow_all',all_gap-local_gap),('narrow_same',same_gap-local_gap),
                   ('membership',all_gap-same_gap)]:
 R['full_local_bridge'][name]=[value[0],*ci(value[1:])]
def clean(o):
 if isinstance(o,dict):return {str(k):clean(v) for k,v in o.items()}
 if isinstance(o,(np.ndarray,list,tuple)):return [clean(v) for v in o]
 if isinstance(o,(int,np.integer)):return int(o)
 if isinstance(o,(float,np.floating)):return float(o) if np.isfinite(o) else None
 return o
with open('results.json','w') as file:json.dump(clean(R),file,indent=1,allow_nan=False)
