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
with open('results.json','w') as out:json.dump(R,out,default=conv,indent=1,allow_nan=False)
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
with open('results.json','w') as out:json.dump(R,out,default=conv,indent=1,allow_nan=False)

# Joint paper resamples. A zero paper weight removes all its designs together.
papers, pid = np.unique(D.paper_id, return_inverse=True)
weights = rng.multinomial(len(papers), np.full(len(papers), 1/len(papers)), size=499)
weights = np.vstack([np.ones(len(papers), dtype=int), weights])
z = D.abs_test.to_numpy()
method = D.method.to_numpy()
valid = np.isfinite(z) & (z >= 0)
def weighted_median(values, ids, w):
    mass = np.cumsum(w[ids])
    if not mass[-1]:
        return np.nan
    ranks = [(mass[-1]+1)//2, mass[-1]//2+1]
    return values[np.searchsorted(mass, ranks)].mean()

def scales(mask, low):
    ix = np.flatnonzero(mask & valid & ((z < cuts[0]) if low else True))
    ix = ix[np.argsort(z[ix])]
    vals, ids = z[ix], pid[ix]
    res = []
    for w in weights:
        m = weighted_median(vals, ids, w)
        if not low:
            res.append(max(1.,m/N.inv_cdf(.75)) if np.isfinite(m) else np.nan)
            continue
        # Inverse scale ranges from zero (uniform limit) to one.
        if not np.isfinite(m) or m >= cuts[0]/2:
            res.append(np.nan)
            continue
        a,b = 0.,1.
        for _ in range(45):
            t = (a+b)/2
            if math.erf(m*t/math.sqrt(2)) < .5*math.erf(cuts[0]*t/math.sqrt(2)):
                a=t
            else:
                b=t
        res.append(1/b)
    return np.array(res)

def intervals(a):
    ok = np.isfinite(a).all(axis=1)
    return np.quantile(a[ok],[.025,.975],axis=0).tolist() if ok.any() else None

R['calibration']={}
for low in [False,True]:
    pooled=scales(valid,low)
    for m in range(1,5):
        mask=valid & (method==m)
        bins=np.searchsorted(cuts,z[mask],side='right')
        tab=np.zeros((len(papers),4),int)
        np.add.at(tab,(pid[mask],bins),1)
        counts=weights@tab
        shares=counts/counts.sum(axis=1)[:,None]
        for kind,s in [('shared',pooled),('specific',scales(mask,low))]:
            q=np.array([np.diff([0,*[math.erf(k/(v*math.sqrt(2))) for k in cuts],1]) for v in s])
            ratio=shares/q
            data=np.column_stack([s,shares-q,ratio-1,ratio/ratio[:,[-1]],
                (shares[:,2:].sum(1)/q[:,2:].sum(1))/(shares[:,:2].sum(1)/q[:,:2].sum(1))])
            sample=z[mask & (z<cuts[0])]
            R['calibration'][str((low,kind,m))]=dict(point=data[0].tolist() if np.isfinite(s[0]) else None,
                interval=intervals(data[1:]),failed=int(np.isnan(s[1:]).sum()),boundary=int(np.isclose(s[1:],1).sum()),
                observed=np.quantile(sample,[.25,.75]).tolist(), fitted=[s[0]*N.inv_cdf(.5+p*(N.cdf(cuts[0]/s[0])-.5)) for p in [.25,.75]] if np.isfinite(s[0]) else None)

            tail = np.flatnonzero(mask & (z >= cuts[2]))
            tail = tail[np.argsort(z[tail])]
            observed = np.array([weighted_median(z[tail], pid[tail], w) for w in weights])
            predicted = np.array([v*N.inv_cdf((1+N.cdf(cuts[2]/v))/2) if np.isfinite(v) else np.inf for v in s])
            gap = observed-predicted
            # Order-statistic endpoints admit an infinite limiting quantile.
            def endpoints(draws):
                return np.quantile(draws, [.025,.975], method='inverted_cdf')
            bounds = endpoints(gap[1:])
            cell = R['calibration'][str((low,kind,m))]
            cell['tail_median'] = [observed[0],predicted[0], *[float(t) if np.isfinite(t) else '-infinity' for t in bounds]]
            if low and kind=='specific' and m==2:
                ix=np.flatnonzero(mask & (z<cuts[0]))
                ix=ix[np.argsort(z[ix])]
                med=[weighted_median(z[ix], pid[ix], w) for w in weights]
                cell['low_median']=[med[0], *endpoints(med[1:]), cuts[0]/2]
                cell['extended_binary_interval']=endpoints(np.where(np.isfinite(s),data[:,-1],0)[1:]).tolist()

R['paired_design']={}
for m,g in v[v.abs_test.notna()].groupby('method'):
    margins=g.assign(reject=g.abs_test>=c).pivot_table(index='paper_id',columns='draft_record',values='reject')
    paired=margins.dropna()
    delta=paired[0]-paired[1]
    R['paired_design'][str(m)]=[len(delta),delta.mean(),delta.sem()]

def categories(values,k,h):
    return np.select([values<k-h,values<k,values<=k+h],[0,1,2],3)
R['movement']={}
R['paired_changes']={}
for alpha,k in zip([.1,.05,.01],cuts):
    for h in [.1,.25,.5]:
        arch=categories(z,k,h)
        for label in ['p','ratio']:
            if label=='p':
                values=D.test_p.to_numpy()
                ok=valid & (values>=0) & (values<=1)
                lo,hi=[math.erfc(t/math.sqrt(2)) for t in [k-h,k+h]]
                alt=np.select([values>lo,values>alpha,values>=hi],[0,1,2],3)
                edges=[lo,alpha,hi]
            else:
                values=abs(D.estimate/D.standard_error).to_numpy()
                ok=valid & np.isfinite(values) & D.standard_error.gt(0).to_numpy()
                alt=categories(values,k,h)
                edges=[k-h,k,k+h]
            for fmt in [0,*sorted(D.report.unique())]:
                changes=[]
                for m in range(1,5):
                    base=valid & (method==m) & ((D.report.to_numpy()==fmt) if fmt else True)
                    common=base & ok
                    tab=np.bincount(4*arch[common]+alt[common],minlength=16).reshape(4,4)
                    rates=[]
                    titles=[]
                    for scope,cat in [(base,arch),(common,arch),(common,alt)]:
                        inside=scope & np.isin(cat,[1,2])
                        n=np.bincount(pid[inside],minlength=len(papers))
                        y=np.bincount(pid[inside & (cat==2)],minlength=len(papers))
                        den=weights@n
                        rates.append(np.divide(weights@y,den,out=np.full(len(den),np.nan),where=den>0))
                        titles.append(int((n>0).sum()))
                    key=str((alpha,h,label,int(fmt),m))
                    R['movement'][key]=dict(matrix=tab.tolist(),invalid=int((base & ~ok).sum()),papers=titles,
                        ties=[int((common & (values==t)).sum()) for t in edges],
                        archived_ties=[int((common & (z==t)).sum()) for t in [k-h,k,k+h]],
                        upper=[a[0] if np.isfinite(a[0]) else None for a in rates])
                    changes.append(rates[2]-rates[1])
                for i in range(4):
                    for j in range(i):
                        d=changes[i]-changes[j]
                        R['paired_changes'][str((alpha,h,label,int(fmt),i+1,j+1))]=[d[0] if np.isfinite(d[0]) else None,intervals(d[1:,None]),int(np.isfinite(d[1:]).sum())]
with open('results.json','w') as out:json.dump(R,out,default=conv,indent=1,allow_nan=False)
