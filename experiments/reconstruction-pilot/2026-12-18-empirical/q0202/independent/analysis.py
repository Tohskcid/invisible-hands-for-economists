"""Run python3 analysis.py in the packet directory (numpy and pandas)."""
from pathlib import Path
import json, math
from statistics import NormalDist
import numpy as np
import pandas as pd

# Analysis inventory, written before estimation. Each entry names the required evidence.
plan = {
 'Frame and extraction':'Counts of rows, titles and design memberships by venue/year/tier; apply documented main-specification rules. Retained positives only for outlet-year audit.',
 'Measurement':'Compare harmonized values to ratio and p reconstructions, ties and rounding. No printed precision, degrees of freedom or screening ledger.',
 'Distribution and dependence':'Region shares and quantiles; signed neighborhood counts at three cutoffs and widths, paper-cluster uncertainty and cross-design contrasts. Reweight by table/title and vary title composition.',
 'Composition':'Raw and conditional local/full-range comparisons; team aggregates, outlet group omissions, field proxies, first table, ambiguity and design restrictions. No person histories.',
 'Time and disciplines':'Compare separate historical IDs on common support, alternate overlapping flags and contemporary years. Other disciplines require missing comparable counts.',
 'References and publication':'Design-specific/shared extrapolated region masses and relative selection weights; use precision only on usable pairs, state identification and unit assumptions.',
 'Design contexts':'IV diagnostics by reporting and strength, joint trial/IV papers versus single-context proxies, DID graphical check and conditional association.',
 'Versions and interpretation':'Draft coverage and matched-paper, table and test scope by tier/design; no rejected manuscripts, verified coefficient contexts or unique pair key.'}
D,V,F,H=[pd.read_csv(f'inputs/input-{i}.csv') for i in (1,3,4,5)]
C=np.array([NormalDist().inv_cdf(1-a/2) for a in (.10,.05,.01)])
G={'Five':[4,5,18,22,23],'Finance':[12,13,14,25],'Macro':[3,11,16],'General':[1,2,6,7,9,21,24],'Development':[10],'Experimental':[8],'Labor':[15,17],'Public':[19],'Urban':[20]}
D['field']=D.journal_id.map({j:k for k,v in G.items() for j in v})
def valid(z): return np.isfinite(z)&(z>=0)
def describe(x):
 z=x.abs_test[valid(x.abs_test)]
 return dict(rows=len(x),papers=x.paper_id.nunique(),members=len(x[['paper_id','method']].drop_duplicates()),n=len(z),bins=np.bincount(np.searchsorted(C,z,side='right'),minlength=4),q=z.quantile([0,.25,.5,.75,.9,1]).tolist())
def grouped(x,cols,fn):
 return {'/'.join(map(str,k if isinstance(k,tuple) else (k,))):fn(v) for k,v in x.groupby(cols)}
R={'plan':plan,'cutoffs':C,'frame':{},'groups':G}
for key in ['method','year','top_group','journal_id','report',['year','method'],['top_group','method'],['journal_id','year'],['journal_id','year','method']]:
 R['frame'][str(key)]=grouped(D,key,describe)
R['frame']['all']=describe(D)
R['tables']=D[['paper_id','table_local']].drop_duplicates().shape[0]
# A cluster's score is its centered numerator divided by the total denominator.
def score(x,c,w=None,unit='test',tie='right'):
 z=x.abs_test
 x=x[valid(z)] if w is None else x[valid(z)&(z>=c-w)&(z<c+w)]
 if tie=='drop': x=x[x.abs_test!=c]
 y=(x.abs_test>=c).astype(float)
 if tie=='left': y=(x.abs_test>c).astype(float)
 a=pd.Series(1.,index=x.index)
 if unit in ('table','hier'): a/=x.groupby(['paper_id','table_local']).paper_id.transform('size')
 if unit=='hier': a/=a.groupby(x.paper_id).transform('sum')
 if unit in ('paper','source'): a/=x.groupby('paper_id' if unit=='paper' else 'source_group').paper_id.transform('size')
 if x.empty: return [0,0,np.nan,np.nan],pd.Series(dtype=float)
 p=(a*y).sum()/a.sum()
 s=(a*(y-p)/a.sum()).groupby(x.paper_id).sum()
 return [int(y.size-y.sum()),int(y.sum()),p,np.linalg.norm(s)*np.sqrt(len(s)/max(1,len(s)-1))],s
R['local']={}; R['contrasts']={};R['weights']={}
for ci,c in enumerate(C):
 for w in [None,.05,.1,.2]:
  key=f'{ci}/{w}'; vals=[score(x,c,w) for _,x in D.groupby('method')]
  R['local'][key]=[a for a,s in vals]
  R['contrasts'][key]={f'{i+1}-{j+1}':[vals[i][0][2]-vals[j][0][2],np.linalg.norm(vals[i][1].sub(vals[j][1],fill_value=0))] for i in range(4) for j in range(i)}
for unit in ('test','table','hier','paper','source'):
 R['weights'][unit]=[[score(x,C[1],w,unit)[0] for _,x in D.groupby('method')] for w in (None,.1)]
R['measurement']={}
for r,x in D.groupby('report'):
 ratio=abs(x.estimate/x.standard_error).where(x.standard_error>0)
 pp=x.test_p.map(lambda p: NormalDist().inv_cdf(1-p/2) if 0<p<1 and 1-p/2<1 else (0 if p==1 else np.nan))
 R['measurement'][r]=[len(x),ratio.notna().sum(),((ratio-x.abs_test).abs()>.01).sum(),pp.notna().sum(),((pp-x.abs_test).abs()>.01).sum(),((x.test_p<0)|(x.test_p>1)).sum(),(x.standard_error<=0).sum()]
R['ties']=[[int((D.abs_test==k).sum()) for k in (c,round(c,2))] for c in C]
R['rounding']={str(c):grouped(D,'method',lambda x:[int((abs(x.abs_test-c)<=.005).sum()),score(x,round(c,2),.1)[0],score(x,round(c,2),.1,tie='drop')[0]]) for c in C}
teams=['team_size','team_female_share','team_career_years','team_editor','team_top_affiliation_share','team_top_doctorate_share']
def regress(x,local=False,spec='journal',extra=None):
 x=x[valid(x.abs_test)].copy()
 if local:x=x[abs(x.abs_test-C[1])<.1]
 cats=['method'] if spec=='raw' else ['method','year','report',spec if spec!='journal' else 'journal_id']
 cols=[] if spec=='raw' else teams
 x=x.dropna(subset=cats+cols+([extra] if extra else []))
 A=pd.get_dummies(x[cats].astype(str),drop_first=True,dtype=float)
 for k in cols+([extra] if extra else []): A[k]=x[k]
 A.insert(0,'intercept',1.)
 a=A.to_numpy(); y=(x.abs_test>=C[1]).to_numpy(float); b=np.linalg.lstsq(a,y,rcond=None)[0]
 u=pd.DataFrame(a*(y-a@b)[:,None]).groupby(x.paper_id.to_numpy()).sum().values
 influence=u@np.linalg.pinv(a.T@a)
 return dict(n=len(x),g=len(u),coef=dict(zip(A.columns,b)),se=dict(zip(A.columns,np.sqrt((influence**2).sum(0)*len(u)/(len(u)-1)))))
R['reg']={f'{s}/{l}':regress(D,l,s) for s in ('raw','top_group','field','journal') for l in (False,True)}
R['raw_cov']={}
for k in ['top_group','field','journal_id','year','report']+teams:
 cat=D[k] if k not in teams or D[k].nunique()<5 else (D[k]>D[k].median()).where(D[k].notna())
 R['raw_cov'][k]=grouped(D.assign(cat=cat),'cat',lambda x:[score(x,C[1],w)[0] for w in (None,.1)])
samples={'all':D,'first':D[D.table_local==D.groupby('paper_id').table_local.transform('min')],'clear':D[D.coding_ambiguity==0],'single':D[D.paper_methods==1],'repeat':D[D.team_papers>1],'cross':D[D.team_designs>1]}
samples.update({k:D[D.field!=k] for k in G})
R['sens']={k:[[score(x,C[1],w)[0][2] for _,x in d.groupby('method')] for w in (None,.1)] for k,d in samples.items()}
R['tier_local']=grouped(D,['method','top_group'],lambda x:score(x,C[1],.1)[0])
H=H.rename(columns={'historical_paper':'paper_id'})
flags=['historical_flag_'+v for v in ('did','iv','rct','rdd')]
expanded=pd.concat([H[H[f]==1].assign(method=i+1) for i,f in enumerate(flags)])
R['history']={}
for k,d in [('assigned',H),('exclusive',H[H[flags].sum(axis=1)==1]),('expanded',expanded),('common',D[D.journal_id.isin(H.journal_id.unique())])]:
 R['history'][k]={'all':describe(d),'design':grouped(d,'method',describe)}
iv=D[D.method==2]; f=F[valid(F.first_f)]; ids=set(iv.paper_id)
R['diagnostic']={'eligible':len(ids),'any_record':len(ids&set(F.paper_id)),'any_f':len(ids&set(f.paper_id)),'unmatched':len(set(f.paper_id)-ids),'all_f':len(f)}
ff=f[f.paper_id.isin(ids)].first_f
R['diagnostic'].update(n=len(ff),q=ff.quantile([0,.25,.5,.75,.9,1]).tolist(),bins=np.histogram(ff,[0,5,9,10,11,20,np.inf])[0],ties=(ff==10).sum())
R['linked']=grouped(iv.assign(group=np.select([iv.linked_first_f<10,iv.linked_first_f>=10],['low','high'],default='missing')),'group',describe)
both=set(iv.paper_id)&set(D[D.method==3].paper_id)
R['context']=grouped(D[D.method.isin([2,3])].assign(joint=lambda x:x.paper_id.isin(both)),['method','joint'],describe)
did=D[D.method==1];R['graph']=grouped(did,'parallel_graph',describe)
R['graph_model']=regress(did,extra='parallel_graph')
R['version']={}; drafts=V[V.draft_record==1]; pubs=V[V.draft_record==0]; linked=set(drafts.paper_id)&set(pubs.paper_id)
R['draft_ids']=sorted(linked);R['draft_flags']=len(set(pubs[pubs.draft_available==1].paper_id)^linked)
vv=V.assign(abs_test=V.version_abs_test,method=V.version_method)
for k,x in [('all',vv),('linked',vv[vv.paper_id.isin(linked)])]:
 R['version'][k]={str(cols):grouped(x,cols,describe) for cols in [['draft_record'],['method','draft_record'],['top_group','draft_record'],['method','top_group','draft_record']]}
R['paired']={}
for tag,mask in [('all',vv.year>0)]+[(f'm{i}',vv.method==i) for i in range(1,5)]+[(f't{i}',vv.top_group==i) for i in range(2)]:
 tab=vv[mask].assign(y=lambda x:x.abs_test>=C[1]).groupby(['paper_id','draft_record']).y.mean().unstack().dropna()
 diff=tab[0]-tab[1];R['paired'][tag]=[len(tab),tab[1].mean(),tab[0].mean(),diff.mean(),diff.sem()]
R['matches']=[drafts.table_match.sum(),drafts.test_match.sum(),drafts.version_method.isna().sum()]
keys=['paper_id','published_table']
dt=drafts[drafts.table_match==1].dropna(subset=keys).assign(y=lambda x:x.version_abs_test>=C[1]).groupby(keys).y.mean()
pt=pubs.assign(published_table=pubs.table_local,y=lambda x:x.version_abs_test>=C[1]).groupby(keys).y.mean()
delta=pt.sub(dt).dropna(); R['table_diff']=[len(delta),delta.mean()]
# Tail median identifies a half-normal scale conditional on the entire upper region.
def probs(s):
 return np.diff([0]+[math.erf(c/(s*math.sqrt(2))) for c in C]+[1])
def tail(x):
 z=x.abs_test; m=z[z>=C[2]].median(); lo=.3; hi=max(100,m*3)
 for _ in range(80):
  s=(lo+hi)/2
  if math.erfc(m/(s*math.sqrt(2)))<.5*math.erfc(C[2]/(s*math.sqrt(2))):lo=s
  else:hi=s
 return (lo+hi)/2
R['reference']={}
for i,x in D.groupby('method'):
 p=describe(x)['bins']/len(x)
 for name,s in [('own',tail(x)),('common',tail(D))]:
  q=probs(s);R['reference'][f'{i}/{name}']=[s,q,p-q,p/q-1]
# Conditional multinomial likelihood of region given precision. Paper-specific units
# defined by median positive SE; fixed common scale grid for normalized true effects.
R['publication']={}
for i,x in D.groupby('method'):
 x=x[(x.report==1)&(x.standard_error>0)&x.estimate.notna()].copy()
 z=abs(x.estimate/x.standard_error); med=x.groupby('paper_id').standard_error.transform('median')
 rel=med/x.standard_error
 for binary in [False,True]:
  category=(z>=C[1]).astype(int) if binary else np.searchsorted(C,z,side='right')
  counts=np.bincount(category)
  fits=[]
  for tau in [0,.01,.03,.1,.25,.5,1,2,4,8,16]:
   # Accumulate normal interval probabilities; lower bound only for numerical stability.
   s=np.hypot(1,tau*rel); cum=np.array([[math.erf(c/(v*math.sqrt(2))) for c in ([C[1]] if binary else C)] for v in s])
   q=np.maximum(np.diff(np.column_stack([np.zeros(len(s)),cum,np.ones(len(s))]),axis=1),1e-14)
   a=np.ones(len(counts))
   for it in range(2000):
    prob=q*a;prob/=prob.sum(1)[:,None]; factor=counts/prob.sum(0)
    if max(abs(factor-1))<1e-8:break
    a*=factor;a/=a[0]
   prob=q*a;prob/=prob.sum(1)[:,None];ll=np.log(prob[np.arange(len(s)),category]).sum()
   fits.append([ll,tau,a.tolist()])
  R['publication'][f'{i}/{binary}']=[len(x),max(fits,key=lambda t:t[0]),fits[0],fits[6]]
# Pre-window weighting preserves the original relative contributions of each paper.
R['preweight']={}
for i,x in D.groupby('method'):
 a=1/x.groupby('paper_id').paper_id.transform('size')
 j=abs(x.abs_test-C[1])<.1
 R['preweight'][i]=np.average(x.abs_test[j]>=C[1],weights=a[j])
R['diagnostic']['main_median']=iv[iv.median_first_f.notna()].paper_id.nunique()
R['diagnostic']['main_count_positive']=iv[iv.first_f_count>0].paper_id.nunique()
R['diagnostic']['union']=len((set(f.paper_id)&ids)|set(iv[iv.first_f_count>0].paper_id)|set(iv[iv.linked_first_f>=0].paper_id))
bad=(D.standard_error<=0)|(D.test_p>1)|(D.test_p<0)
R['validity']=grouped(D[~bad],'method',lambda x:[score(x,C[1],w)[0] for w in (None,.1)])
R['flagged_rows']=bad.sum()
R['near_round']=grouped(D,'method',lambda x:[[int((abs(x.abs_test-c)<=.005).sum()), int(np.isclose(x.abs_test,c,rtol=0,atol=1e-10).sum())] for c in C])
R['unique_tables']=len(dt); R['sources']=D.source_group.nunique()
single=D.groupby('paper_id').method.agg(lambda a:a.iloc[0] if a.nunique()==1 else np.nan)
proxy=drafts.assign(method=drafts.version_method.fillna(drafts.paper_id.map(single)),abs_test=drafts.version_abs_test)
R['draft_proxy']=grouped(proxy,'method',describe)
# Two experiments for sampling variability: keep titles fixed and resample rows
# within each title; or draw titles with replacement and take all their rows.
rng=np.random.default_rng(202)
R['resampling']={}
for i,x in D.groupby('method'):
 for w in (None,.1):
  xx=x if w is None else x[abs(x.abs_test-C[1])<w]
  g=xx.assign(y=xx.abs_test>=C[1]).groupby('paper_id').y.agg(['size','sum'])
  n=g['size'].to_numpy(); a=g['sum'].to_numpy()
  fix=rng.binomial(n,a/n,size=(2000,len(g))).sum(1)/n.sum()
  ix=rng.integers(len(n),size=(2000,len(n)))
  vary=a[ix].sum(1)/n[ix].sum(1)
  R['resampling'][f'{i}/{w}']=[np.std(fix,ddof=1),np.std(vary,ddof=1)]
def convert(x):
 if isinstance(x,dict):return {str(k):convert(v) for k,v in x.items()}
 if isinstance(x,(list,tuple,np.ndarray)):return [convert(v) for v in x]
 if isinstance(x,(float,np.floating)):return float(x) if np.isfinite(x) else None
 if isinstance(x,np.integer):return int(x)
 return x
Path('results.json').write_text(json.dumps(convert(R),indent=1,allow_nan=False)+'\n')
