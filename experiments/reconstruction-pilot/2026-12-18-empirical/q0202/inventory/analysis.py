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
zv=v.version_abs_test
valid_version=zv.ge(0)&np.isfinite(zv)
R['version_validity']={}
for stage,g in v.groupby('draft_record'):
 z=g.version_abs_test
 R['version_validity']['draft' if stage else 'published']=dict(rows=len(g),missing=z.isna().sum(),
      invalid=(z.notna()&~valid_version.loc[g.index]).sum(),valid=valid_version.loc[g.index].sum())
v=v[valid_version].copy()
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
pr=published.version_abs_test.ge(c).groupby([published.paper_id,published.table_local]).mean()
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
# Independent one-sided linear density projections. Bootstrap the full article frame.
R['bootstrap']['full_I_minus_T']=ci(b[:,1]-b[:,2])
R['bootstrap']['local_I_minus_T']=ci(bl[:,1]-bl[:,2])
titles=np.sort(d.paper_id.unique())
def article_draws(n):
 return rng.multinomial(n,np.full(n,1/n),size=1500)
draws=article_draws(len(titles))
# The full and local gaps use identical article multiplicities, including local zeros.
columns=[]
for method in [2,3]:
 m=d.method.eq(method)
 near=d.abs_test.ge(c-.25)&d.abs_test.lt(c+.25)
 for mask in [m,m&near]:
  for indicator in [mask,mask&d.abs_test.ge(c)]:
   columns.append(indicator.groupby(d.paper_id).sum().reindex(titles))
a=np.column_stack(columns)
def gap_contrasts(counts):
 rates=100*counts[...,1::2]/counts[...,::2]
 full,local_gap=rates[...,0]-rates[...,2],rates[...,1]-rates[...,3]
 return np.stack([full,local_gap,full-local_gap],axis=-1)
R['bootstrap']['joint_IV_trial']=dict(order=['full','local','full_minus_local'],
  points=gap_contrasts(a.sum(axis=0)),interval=ci(gap_contrasts(draws@a)))

# Columns in a are full and nearby totals/crossings, first IV then trials.
R['gap_path']={}
def gap_path(mult):
 rates=[]
 for offset in [0,4]:
  n,y,m,k=a[:,offset:offset+4].T
  hit=m>0
  def ratio(num,den):return 100*(mult@num)/(mult@den)
  rates.append(np.array([ratio(y,n),ratio(y*hit,n*hit),ratio(k,m),
    ratio(np.divide(y,n,out=np.zeros(len(n)),where=hit),hit),
    ratio(np.divide(k,m,out=np.zeros(len(n)),where=hit),hit)]))
 gap=rates[0]-rates[1]
 changes=[gap[0]-gap[1],gap[1]-gap[2],gap[0]-gap[2],gap[3]-gap[4]]
 np.testing.assert_allclose(changes[0]+changes[1],changes[2],atol=1e-12)
 return np.array([*gap,*changes]).T
R['gap_path'].update(point=gap_path(np.ones(len(a))),interval=ci(gap_path(draws)),
 article_counts=a,columns=['IV_n','IV_y','IV_near','IV_near_y','trial_n','trial_y','trial_near','trial_near_y'])
for off in [0,4]:
 n,y,m,k=a[:,off:off+4].T
 hit=m>0
 R['gap_path'][str(off)]=[hit.sum(),m.sum()/n[hit].sum(),*np.quantile(m[hit]/n[hit],[.25,.5,.75])]
def boundary(x,z,t,w,return_draws=False):
 left=(z>=t-w)&(z<t)
 right=(z>=t)&(z<t+w)
 # Integrals of K and u*K on [0,1] equal one and zero respectively.
 weights=np.zeros(len(x))
 inside=left|right
 weights[inside]=(4-6*abs(z[inside]-t)/w)/w
 stats=pd.DataFrame({'n':1,'left':weights*left,'right':weights*right},index=x.index)
 a=stats.groupby(x.paper_id).sum().reindex(titles,fill_value=0).to_numpy()
 n,L,H=a.sum(axis=0)
 ns,ls,hs=(draws@a).T
 if return_draws:return (hs-ls)/ns
 return dict(tests=[left.sum(),right.sum()],articles=[x.paper_id[left].nunique(),x.paper_id[right].nunique()],
             density=[L/n,H/n],jump=(H-L)/n,interval=ci((hs-ls)/ns),
             count_ratio=right.sum()/left.sum() if left.any() else None)

R['boundary']={}
R['migration']={}
for method,x in d.groupby('method'):
 good=x.test_p.between(0,1)
 paired=x[good]
 probs=paired.test_p.to_numpy()
 zp=np.array([-N.inv_cdf(p/2) if p>0 else np.inf for p in probs])
 for alpha,t in zip([.1,.05,.01],cuts):
  zp[probs==alpha]=t
 for name,t in zip(['10','5','1','1.35','2.25','2.90'],[*cuts,1.35,2.25,2.90]):
  for w in [.10,.20]:
   key=f'{method}/{name}/{w}'
   R['boundary'][key]=boundary(x,x.abs_test.to_numpy(),t,w)
   if name in ['10','5','1']:
    zb=paired.abs_test.to_numpy()
    # Four exhaustive regions: far below, near below, near above, far above.
    edges=[t-w,t,t+w]
    before=np.searchsorted(edges,zb,side='right')
    after=np.searchsorted(edges,zp,side='right')
    M=np.bincount(4*before+after,minlength=16).reshape(4,4)
    assert M.sum()==len(paired)
    R['migration'][key]=dict(matrix=M,archive=boundary(paired,zb,t,w),
                             probability=boundary(paired,zp,t,w))
    nearby=x.abs_test[(x.abs_test>=t-w)&(x.abs_test<t+w)]
    peak=nearby.value_counts().idxmax()
    keep=x.abs_test!=peak
    R['boundary'][key].update(peak=peak,frequency=(~keep).sum(),
                              omit_peak=boundary(x[keep],x.abs_test[keep].to_numpy(),t,w))

trial=d[d.method==3]
z=trial.abs_test.to_numpy()
R['trial_jump_difference']={}
for width in [.20,.035]:
 estimates=[boundary(trial,z,t,width) for t in [c,2.25]]
 reps=[boundary(trial,z,t,width,True) for t in [c,2.25]]
 R['trial_jump_difference'][str(width)]=dict(cutoff=estimates[0],comparison=estimates[1],
      difference=estimates[0]['jump']-estimates[1]['jump'],interval=ci(reps[0]-reps[1]))
 keep=z!=2.25
 out=R['trial_jump_difference'][str(width)]
 out['at_comparison']=int((~keep).sum())
 out['articles_at_comparison']=trial.paper_id[~keep].nunique()
 out['omitting_comparison_ties']=[boundary(trial[keep],z[keep],t,width)['jump'] for t in [c,2.25]]

# Match table groups, never individual rows. Keep labels optional for overall results.
table_keys=['paper_id','locator']
pub=published.assign(locator=published.table_local)
work=dt.assign(locator=dt.published_table)
common=work[table_keys].drop_duplicates().merge(pub[table_keys].drop_duplicates(),on=table_keys)
assert len(common)==len(mapped)
table_rows=pd.concat([x.merge(common,on=table_keys,validate='many_to_one') for x in [work,pub]])
fixed=v[v.paper_id.isin(common.paper_id)]
coverage={}
for name,x,keys in [('all',fixed,['paper_id']),('mapped',table_rows,table_keys)]:
 cols=[*keys,'version_method']
 valid=x.dropna(subset=['version_method'])
 pairs=valid[valid.draft_record==1][cols].drop_duplicates().merge(
       valid[valid.draft_record==0][cols].drop_duplicates(),on=cols)
 kept=x.merge(pairs,on=cols,validate='many_to_one')
 coverage[name]=dict(articles=kept.paper_id.nunique(),groups=len(pairs[keys].drop_duplicates()),
                     rows=kept.groupby('draft_record').size().to_dict())
 if name=='mapped': common_design_rows=kept
R['label_coverage']=coverage
R['version_regions']={}
nd=common.paper_id.nunique()
paired_draws=article_draws(nd)
for name,x in [('all',fixed),('mapped_rows',table_rows),('mapped_tables',table_rows)]:
 for level,t in zip(['10','5','1'],cuts):
  out={}; simulations={}
  for stage,g in x.groupby('draft_record'):
   region=np.searchsorted([t-.25,t,t+.25],g.version_abs_test,side='right')
   indicators=pd.DataFrame(np.eye(4)[region],index=g.index)
   series=indicators.groupby([g.paper_id,g.locator]).mean().groupby(level=0).mean() if name=='mapped_tables' else indicators.groupby(g.paper_id).mean()
   assert list(series.index)==sorted(common.paper_id.unique())
   rejection=g.version_abs_test.ge(t)
   binary=(rejection.groupby([g.paper_id,g.locator]).mean().groupby(level=0).mean()
           if name=='mapped_tables' else rejection.groupby(g.paper_id).mean())
   np.testing.assert_allclose(series.sum(axis=1),1.)
   np.testing.assert_allclose(series[2]+series[3],binary)
   shares=series.mean().to_numpy()
   samples=paired_draws@series.to_numpy()/nd
   def with_balance(arr):
    return 100*np.concatenate([arr,(arr[...,2]/(arr[...,1]+arr[...,2]))[...,None]],axis=-1)
   label='draft' if stage else 'published'
   out[label]=dict(rows=len(g),counts=np.bincount(region,minlength=4),
                   articles=[g.paper_id[region==j].nunique() for j in range(4)],
                   percent=with_balance(shares))
   simulations[label]=with_balance(samples)
  out['change']=out['published']['percent']-out['draft']['percent']
  out['interval']=ci(simulations['published']-simulations['draft'])
  R['version_regions'][f'{name}/{level}']=out

# Condition within article using common equal article weights. For the last
# specification first require local support in each matched table-design cell.
def paired_local(x,group_keys,cell_pairs=False):
 g=x.copy()
 g['near']=g.version_abs_test.ge(c-.25)&g.version_abs_test.lt(c+.25)
 g['above']=g.near&g.version_abs_test.ge(c)
 cells=g.groupby([*group_keys,'draft_record'])[['near','above']].mean()
 if cell_pairs:
  local_cells=cells.near.unstack().gt(0)
  common_cells=local_cells.all(axis=1)
  cells=cells[cells.index.droplevel('draft_record').isin(common_cells.index[common_cells])]
  ratios=(cells.above/cells.near).groupby(level=['paper_id','draft_record']).mean().unstack()
 else:
  article=cells.groupby(level=['paper_id','draft_record']).mean()
  ratios=(article.above/article.near).unstack()
 support=ratios.notna()
 both=ratios.dropna()
 delta=100*(both[0]-both[1])
 out=dict(both=len(delta),draft=100*both[1].mean(),published=100*both[0].mean(),
          change=delta.mean(),interval=ci(article_draws(len(delta))@delta.to_numpy()/len(delta)))
 if cell_pairs:
  out.update(paired_cells=common_cells.sum(),draft_only_cells=(local_cells[1]&~local_cells[0]).sum(),
             published_only_cells=(local_cells[0]&~local_cells[1]).sum(),
             neither_cells=(~local_cells.any(axis=1)).sum())
 else:
  out.update(draft_only=(support[1]&~support[0]).sum(),published_only=(support[0]&~support[1]).sum(),
             neither=(~support.any(axis=1)).sum())
 return out
R['paired_local']={
 'mapped':paired_local(table_rows,table_keys),
 'common_design':paired_local(common_design_rows,table_keys+['version_method']),
 'common_local_cells':paired_local(common_design_rows,table_keys+['version_method'],True)}
np.testing.assert_allclose(R['version_regions']['mapped_tables/5']['change'][2:4].sum(),R['table_pairs'][2])

# Reconstruct the trial vector explicitly, independent of later working variables.
zt=trial.abs_test.to_numpy()
keep=zt!=2.25
rep=[boundary(trial[keep],zt[keep],t,.035,True) for t in [c,2.25]]
R['trial_jump_difference']['0.035']['tie_free_interval']=ci(rep[0]-rep[1])
g=v[v.version_method.eq(2)].copy()
g=g[g.groupby('paper_id').draft_record.transform('nunique').eq(2)]
g['cross']=g.version_abs_test.ge(c)
R['paired_iv']={i:[len(x),x.cross.sum(),x.groupby('paper_id').cross.mean().mean()] for i,x in g.groupby('draft_record')}

# Refine a shared coarse grid separately for each objective and article draw.
from functools import lru_cache
def paired_selection(x):
 z=(x.estimate.abs()/x.standard_error).to_numpy()
 u=(x.standard_error/x.groupby('paper_id').standard_error.transform('median')).to_numpy()
 ids,idx=np.unique(x.paper_id,return_inverse=True)
 j=np.searchsorted(cuts,z,side='right')
 rows=np.arange(len(j))
 def survival(t,sd):
  return np.fromiter((math.erfc(q) for q in t/(np.sqrt(2)*sd)),float)
 @lru_cache(maxsize=160)
 def terms(tau):
  sd=np.hypot(1,tau/u)
  H=-np.diff(np.column_stack([np.ones(len(j)),*[survival(t,sd) for t in cuts],np.zeros(len(j))]),axis=1)
  den=-np.log(sd)+.5*np.log(2/np.pi)-.5*(np.minimum(z,8)/sd)**2
  den[z>=8]=np.log(survival(8,sd[z>=8]))
  return H,np.log(H[rows,j]),den
 def refit(mult):
  obs=np.bincount(j,weights=mult,minlength=4)
  memo={}
  def profile(tau):
   if tau not in memo:
    H,cat,mag=terms(tau)
    w=np.ones(4)
    for _ in range(300):
     den=H@w
     pred=((mult/den)@H)*w
     if max(abs(pred/obs-1))<1e-8:break
     w*=obs/pred
     w/=w[-1]
    common=obs@np.log(w)-mult@np.log(H@w)
    memo[tau]=([common+mult@cat,common+mult@mag],w)
   return memo[tau]
  grid=np.r_[0,np.geomspace(.025,128,22)]
  result=[]
  for mode in range(2):
   nodes=grid
   for step in range(3):
    i=np.argmax([profile(t)[0][mode] for t in nodes])
    best=nodes[i]
    nodes=np.linspace(nodes[max(i-1,0)],nodes[min(i+1,len(nodes)-1)],7)
   result.append([best,*profile(best)[1]])
  return np.array(result)
 fit=refit(np.ones(len(x)))
 reps=[refit(rng.multinomial(len(ids),np.full(len(ids),1/len(ids)))[idx]) for _ in range(99)]
 checks=[]
 for tau,*w in fit:
  sd=np.hypot(1,tau/u)
  denom=terms(tau)[0]@w
  cells=[]
  for mask in [u<1,u>=1]:
   for k,t in enumerate(cuts):
    for lo,hi,weight in [(t-.1,t,w[k]),(t,t+.1,w[k+1])]:
     expected=(survival(lo,sd)-survival(hi,sd))*weight/denom
     cells.append([np.sum(mask&(z>=lo)&(z<hi)),expected[mask].sum()])
  checks.append(cells)
 return dict(rows=len(x),titles=len(ids),fits=fit,intervals=np.quantile(reps,[.025,.975],axis=0),cells=checks)
eligible=d.report.eq(1)&np.isfinite(d.estimate)&np.isfinite(d.standard_error)&d.standard_error.gt(0)
R['paired_selection']={i:paired_selection(x) for i,x in d[eligible].groupby('method')}

def clean(o):
 if isinstance(o,dict):return {str(k):clean(v) for k,v in o.items()}
 if isinstance(o,(np.ndarray,list,tuple)):return [clean(v) for v in o]
 if isinstance(o,(int,np.integer)):return int(o)
 if isinstance(o,(float,np.floating)):return float(o) if np.isfinite(o) else None
 return o
with open('results.json','w') as file:json.dump(clean(R),file,indent=1,allow_nan=False)
