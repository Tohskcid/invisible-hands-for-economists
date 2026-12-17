"""Run python3 analysis.py from the packet directory. Requires numpy and pandas."""
import os
for key in ["VECLIB_MAXIMUM_THREADS","OPENBLAS_NUM_THREADS","OMP_NUM_THREADS"]:
    os.environ[key]="1"
import json
import numpy as np
import pandas as pd
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
DIR=Path(__file__).resolve().parent
rng=np.random.default_rng(382)
cols=["age","education","black","hispanic","married","earnings_1974","earnings_1975"]
def data(f):
    x=f[cols].to_numpy(dtype=float)
    x=np.column_stack((x,x[:,-2:]==0))
    x[:,5:7]/=10000
    y=f.earnings_1978.to_numpy()
    assert np.isfinite(x).all() and np.isfinite(y).all()
    return x,f.treated.to_numpy(dtype=int), (y>0).astype(float)
def expit(z):
    return 1/(1+np.exp(-np.clip(z,-45,45)))
def logistic(x,y,pen):
    b=np.zeros(x.shape[1])
    for _ in range(35):
        m=expit(x@b)
        H=x.T@((m*(1-m))[:,None]*x)+np.diag(pen)
        db=np.linalg.solve(H,x.T@(y-m)-pen*b)
        # Damp large changes to observed logits.
        step=min(1,5/max(1,np.max(abs(x@db))))
        b+=step*db
        if max(abs(db))<1e-8: break
    m=expit(x@b)
    return b,x.T@((m*(1-m))[:,None]*x)+np.diag(pen)
def features(x,a):
    u=(x[:,0:9]-x[a].mean(0))/np.maximum(x[a].std(0),.001)
    return np.column_stack((np.ones(len(u)),u))
def pilots(u,d,y,a):
    pen=np.ones(u.shape[1])
    b,_=logistic(u[a],d[a],pen)
    p=np.clip(expit(u@b),.001,.999)
    mu=[]
    for arm in (0,1):
        i=a[d[a]==arm]
        b,_=logistic(u[i],y[i],pen)
        mu.append(expit(u@b))
    return p,np.array(mu)
def nearest(p,d):
    j=np.zeros(len(p),int)
    for arm in (0,1):
        k=np.flatnonzero(d==arm)
        k=k[np.argsort(p[k],kind="stable")]
        z=np.flatnonzero(d!=arm)
        h=np.searchsorted(p[k],p[z])
        l=k[np.maximum(0,h-1)]
        r=k[np.minimum(len(k)-1,h)]
        j[z]=np.where(abs(p[z]-p[l])<=abs(p[z]-p[r]),l,r)
    return j
def fit(u,d,y,p,mu,r,variant,scales,inner=None,broader_scale=None, influence=False):
    n=len(y); i=np.arange(n); h1=1/p; h0=-1/(1-p)
    h=np.where(d==1,h1,h0); mm=mu[d,i]; delta=mu[1]-mu[0]
    # Unit prior SD on the largest retained logit displacement.
    scale=1/max(max(h1),max(-h0))
    out={}
    def regular(name,val,score):
        se=score.std(ddof=1)/np.sqrt(n)
        out[name]=[val,val-1.96*se,val+1.96*se]
    if variant=="full":
        # Two-fold stratified, out-of-fold predictions, fixed retained set.
        cf=np.zeros(n)
        perm=np.empty(n,int)
        for v in (0,1):
            idx=r.permutation(i[d==v]);perm[idx]=np.arange(len(idx))%2
        for k in (0,1):
            pc,mc=pilots(u,d,y,i[perm!=k])
            w=perm==k
            cf[w]=(mc[1]-mc[0]+np.where(d==1,1/pc,-1/(1-pc))*(y-mc[d,i]))[w]
        regular("orth",cf.mean(),cf)
        eta=np.log(mm/(1-mm))
        t=0.
        for _ in range(40):
            g=expit(eta+t*h)
            dt=np.dot(h,y-g)/max(1e-12,np.dot(h*h,g*(1-g)))
            t+=np.clip(dt,-1.,1.)
            if abs(dt)<1e-10:break
        g0=expit(np.log(mu[0]/(1-mu[0]))+t*h0)
        g1=expit(np.log(mu[1]/(1-mu[1]))+t*h1)
        regular("tmle",(g1-g0).mean(),g1-g0+h*(y-np.where(d,g1,g0)))
        j=nearest(p,d)
        count=np.bincount(j,minlength=n)
        for adj in (0,1):
            v=(2*d-1)*(y-y[j]-adj*(mu[1-d,i]-mu[1-d,j]))
            se=np.sqrt((np.mean((1+count)**2*mm*(1-mm))+delta.var())/n)
            out["match"+str(adj)]=[v.mean(),v.mean()-1.96*se,v.mean()+1.96*se]
    # Gaussian random linear field, separate arms, same joint coefficients
    z0=np.column_stack((u,np.zeros_like(u),h0*scale))
    z1=np.column_stack((np.zeros_like(u),u,h1*scale))
    z=np.where(d[:,None],z1,z0)
    # Importance sampling from a mixture of local Gaussian proposals.
    # Joint nonlinear predictions and population weights are shared within a draw.
    for ss in ([0],[q for q in scales if q]):
        keep=slice(None) if ss[0] else slice(None,-1)
        zz=z[:,keep];l=z0[:,keep];v=z1[:,keep]
        modes=[];roots=[];norms=[]
        for s in ss:
            pen=np.ones(zz.shape[1])
            if s:pen[-1]=1/s**2
            beta,H=logistic(zz,y,pen)
            modes.append(beta)
            root=np.linalg.cholesky(H)
            roots.append(root);norms.append(np.log(np.diag(root)).sum())
        logweights=[]; contrasts=[]; corrections=[]
        fixed=[]; on_inner=[]; scalar=[]; added_adjustments=[]
        for batch in range(20):
            sel=r.integers(len(ss),size=250)
            b=np.empty((zz.shape[1],250))
            for j,(beta,root) in enumerate(zip(modes,roots)):
                mask=sel==j
                b[:,mask]=beta[:,None]+np.linalg.solve(root.T,r.standard_normal((len(beta),mask.sum())))
            qlog=np.array([norm-.5*np.sum((root.T@(b-beta[:,None]))**2,axis=0)
                       for norm,root,beta in zip(norms,roots,modes)])
            mix=np.logaddexp.reduce(qlog,axis=0)-np.log(len(ss))
            e0=l@b;e1=v@b
            eta=np.where(d[:,None],e1,e0)
            lik=-np.logaddexp(0,(1-2*y[:,None])*eta).sum(0)
            base=lik-.5*np.sum((b[:-1] if ss[0] else b)**2,axis=0)-mix
            logweights.append(np.array([base-.5*(b[-1]/s)**2 if s else base for s in ss]))
            a0=expit(e0);a1=expit(e1)
            w=r.exponential(size=(n,250))
            diff=a1-a0
            contrasts.append((w*diff).sum(0)/w.sum(0))
            adjustment=diff-delta[:,None]-h[:,None]*(np.where(d[:,None],a1,a0)-mm[:,None])
            corrections.append(adjustment.mean(0))
            if ss[0]:
                # Integrate the independent Dirichlet weights analytically for means.
                fixed.append(np.stack((diff.mean(0), (diff-adjustment).mean(0))))
                if inner is not None:
                    on_inner.append(np.stack((diff[inner].mean(0),
                                              (diff-adjustment)[inner].mean(0))))
                if influence:
                    added_adjustments.append(-adjustment[(~inner) & (d==1)])
                scalar.append(b[-1].copy())
        logw=np.concatenate(logweights,axis=1);con=np.concatenate(contrasts);corr=np.concatenate(corrections)
        for s,lg in zip(ss,logw):
            prob=np.exp(lg-lg.max());prob/=prob.sum()
            ids=r.choice(5000,5000,p=prob)
            for c in ([0,1] if s else [0]):
                draws=(con-c*corr)[ids]
                out[("C" if c else "B")+str(s)]=[draws.mean(),*np.quantile(draws,[.025,.975]),1/(prob@prob)]
            if s==1:
                fx=np.concatenate(fixed,axis=1)
                out["fixed"]=fx@prob
                if inner is not None:
                    out["inner"]=np.concatenate(on_inner,axis=1)@prob
                if influence:
                    vals=np.concatenate(added_adjustments,axis=1)@prob
                    mean_adjust=out["fixed"][1]-out["fixed"][0]
                    out["deletion_changes"]=np.sort((mean_adjust-vals)/(n-1)).tolist()
                if broader_scale is not None:
                    ratio=broader_scale/scale
                    new_lg=lg+.5*np.concatenate(scalar)**2*(1-1/ratio**2)
                    new_prob=np.exp(new_lg-new_lg.max())
                    new_prob/=new_prob.sum()
                    out["changed_scale"]=fx@new_prob
                    out["scale_ess"]=float(1/(new_prob@new_prob))
    return out
def run(x,d,y,r,sim,other=None,repeat_case=None):
    allidx=np.arange(len(y)); result={}; retained={}
    rules={}
    for mode in (["full","split"] if sim else ["full"]):
        a=b=allidx
        if mode=="split":
            t=r.permutation(allidx[d==1]); c=r.permutation(allidx[d==0])
            a=np.r_[t[:92],c[:1245]];b=np.r_[t[92:],c[1245:]]
        u=features(x,a);p,mu=pilots(u,d,y,a)
        if other is not None:
            beta,_=logistic(u[a],d[a],np.ones(u.shape[1]))
            coef=beta[1:]/np.maximum(x[a].std(0),.001)
            rules[mode]=(coef,beta[0]-x[a].mean(0)@coef)
        trims=[.1,.05,.01] if sim else [.1,.05,.01,0]
        for pos,trim in enumerate(trims):
            k=b[(p[b]>=trim)&(p[b]<=1-trim)]
            inner=(p[k]>=trims[pos-1])&(p[k]<=1-trims[pos-1]) if pos else None
            wider_scale=None
            if pos+1<len(trims):
                larger=b[(p[b]>=trims[pos+1])&(p[b]<=1-trims[pos+1])]
                wider_scale=min(p[larger].min(),1-p[larger].max())
            res=fit(u[k],d[k],y[k],p[k],mu[:,k],r,mode,([0,.2,.5,1,2,5] if sim else [0,1]),inner,wider_scale,influence=not sim and trim==0)
            key=mode+str(trim)
            retained[key]=k
            result[key]={"n":len(k),"nt":int(d[k].sum()),"truth":None,"est":res}
            result[key]["nested"]={name:np.asarray(res.pop(name)).tolist() for name in
                                   ("fixed","inner","changed_scale","scale_ess","deletion_changes") if name in res}
            if repeat_case is not None and key==repeat_case[0]:
                repeat=fit(u[k],d[k],y[k],p[k],mu[:,k],
                           np.random.default_rng(repeat_case[1]),"check",[0,.2,.5,1,2,5])
                result[key]["repeat"]={m:v for m,v in repeat.items() if m[0] in ("B","C")}
    if other is not None:
        for mode,(coef,intercept) in rules.items():
            score=pool[0]@coef+intercept
            sizes=(2490,185) if mode=="full" else (1245,93)
            for trim in (.1,.05,.01):
                limit=np.log((1-trim)/trim)
                eligible=np.abs(score)<=limit
                mass=[];total=[]
                for arm in (0,1):
                    j=arms[arm]
                    kept=j[eligible[j]]
                    weight=sizes[arm]/len(j)
                    mass.append(weight*len(kept))
                    effect=(2*arm-1)*(pool[2][kept]-(other_y[kept]>0))
                    total.append(weight*effect.sum())
                result[mode+str(trim)]["pool_truth"]=sum(total)/sum(mass)
        for key,k in retained.items():
            result[key]["truth"]=np.mean((2*d[k]-1)*(y[k]-other(k)))
    return result
def init():
    global pool,other_y,arms
    f=pd.read_csv(DIR/"inputs/input-002.csv");pool=data(f)
    other_y=f.other_state_earnings_1978.to_numpy()
    arms=[np.flatnonzero(pool[1]==v) for v in (0,1)]
def rep(seed):
    r=np.random.default_rng(10000+seed)
    idx=np.r_[r.choice(arms[1],185,False),r.choice(arms[0],2490,False)]
    def opposite(k):
        value=other_y[idx[k]]
        assert np.isfinite(value).all()
        return (value>0).astype(float)
    return run(*(q[idx] for q in pool),r,True,opposite)
def save(out):
    (DIR/"results.json").write_text(json.dumps(out,indent=1,allow_nan=False))
def summarize(rows):
    ans={}
    for key in rows[0]:
        records=[q[key] for q in rows];res={}
        for m in records[0]["est"]:
            z=np.array([q["est"][m] for q in records]);truth=np.array([q["truth"] for q in records])
            vals=np.column_stack(([q["n"] for q in records],z[:,0]-truth,(z[:,1]<=truth)&(truth<=z[:,2]),z[:,2]-z[:,1]))
            res[m]=[vals.mean(0).tolist(),(vals.std(0,ddof=1)/np.sqrt(len(z))).tolist()]
            if z.shape[1]>3:res[m].append(np.quantile(z[:,3],[0,.5,1]).tolist())
        res["truth_mean_se"]=[truth.mean(),truth.std(ddof=1)/np.sqrt(len(truth))]
        ans[key]=res
    return ans
def coverage_targets(rows):
    out={}
    for key,record in rows[0].items():
        out[key]={}
        for method in record["est"]:
            values=[]
            for row in rows:
                rec=row[key]
                lo,hi=rec["est"][method][1:3]
                sample=int(lo<=rec["truth"]<=hi)
                eligible=int(lo<=rec["pool_truth"]<=hi)
                values.append([sample,eligible,eligible-sample])
            vals=np.array(values)
            out[key][method]=[vals.mean(0).tolist(),(vals.std(0,ddof=1)/np.sqrt(len(vals))).tolist()]
    return out

def endpoint_check():
    f=pd.read_csv(DIR/"inputs/input-001.csv")
    x,d,y=data(f[f.sample_source!=3])
    i=np.arange(len(y))
    u=features(x,i);p,mu=pilots(u,d,y,i)
    k=(p>=.1)&(p<=.9)
    endpoints=[]
    for seed in range(7200,7224):
        res=fit(u[k],d[k],y[k],p[k],mu[:,k],np.random.default_rng(seed),"check",[0,1])
        endpoints.append(res["B1"][1:3])
    return dict(endpoints=endpoints,mean=np.mean(endpoints,axis=0).tolist(),
                sd=np.std(endpoints,axis=0,ddof=1).tolist())

def worker_mc_check():
    f=pd.read_csv(DIR/"inputs/input-001.csv")
    x,d,y=data(f[f.sample_source!=3]);i=np.arange(len(y))
    u=features(x,i);p,mu=pilots(u,d,y,i)
    r=np.random.default_rng(483)
    out={}
    for t in [.1,.05,.01,0]:
        k=i[(p>=t)&(p<=1-t)]
        out["full"+str(t)]=fit(u[k],d[k],y[k],p[k],mu[:,k],r,"check",[0,1]); out["full"+str(t)].pop("fixed")
    return out
def decomposition(row, narrow, broad):
    a,b=row[narrow],row[broad]
    na,nb=a["n"],b["n"]
    fa=np.array(a["nested"]["fixed"])
    fb=np.array(b["nested"]["fixed"])
    fi=np.array(b["nested"]["inner"])
    changed=np.array(a["nested"]["changed_scale"])
    nt=b["nt"]-a["nt"]
    vals={"added_treated":nt,"added_controls":nb-na-nt,
          "scale_ess":a["nested"]["scale_ess"]}
    for j,method in enumerate(("B","C")):
        pieces=[fa[j],changed[j]-fa[j],fi[j]-changed[j],fb[j]-fi[j],fb[j],
                (nb*fb[j]-na*fi[j])/(nb-na)]
        for key,v in zip(("narrow","scale","fit","composition","broad","added"),pieces):
            vals[method+"_"+key]=v
    if a["truth"] is not None:
        change=b["truth"]-a["truth"]
        added=(nb*b["truth"]-na*a["truth"])/(nb-na)
        vals.update(truth_change=change,added_truth=added)
        for method in ("B","C"):
            vals[method+"_composition_error"]=vals[method+"_composition"]-change
            vals[method+"_added_error"]=vals[method+"_added"]-added
    vals["composition_adjustment"]=vals["C_composition"]-vals["B_composition"]
    vals["added_adjustment"]=vals["C_added"]-vals["B_added"]
    if a["truth"] is not None:
        vals["added_abs_error_change"]=abs(vals["C_added_error"])-abs(vals["B_added_error"])
    return vals

def paired_summary(rows):
    ans={}
    for mode in ("full","split"):
        for narrow,broad in ((0.1,0.05),(0.05,0.01)):
            key=mode+str(narrow)+"_to_"+str(broad)
            records=[decomposition(row,mode+str(narrow),mode+str(broad)) for row in rows]
            ans[key]={}
            for name in records[0]:
                values=[rec[name] for rec in records]
                ans[key][name]=[np.mean(values),np.std(values,ddof=1)/np.sqrt(len(values))]
    return ans

def repeat_simulation(rows):
    # Rank unique fits (B and C share weights) without examining outcomes of repeats.
    cases=sorted((v[3],j,key,m) for j,row in enumerate(rows) for key,rec in row.items()
                 for m,v in rec["est"].items() if m.startswith("B"))
    init()
    checks=[]
    for rank in (0,len(cases)//2,len(cases)-1):
        ess,j,key,m=cases[rank]
        r=np.random.default_rng(10000+j)
        idx=np.r_[r.choice(arms[1],185,False),r.choice(arms[0],2490,False)]
        replay=run(*(q[idx] for q in pool),r,True,repeat_case=(key,90000+rank))[key]
        original=rows[j][key]["est"]
        assert np.allclose(replay["est"][m],original[m],rtol=1e-10)
        repeat=replay["repeat"]
        names=[m] if m=="B0" else [m,"C"+m[1:]]
        movement={name:(np.array(repeat[name][:3])-original[name][:3]).tolist()
                  for name in names}
        checks.append(dict(replication=j+1,design_trim=key,prior=m,ess=ess,
                           repeat_ess=repeat[m][3],repeat_minus_original=movement))
    return checks

def paired_performance(rows):
    # Same replication in both terms, with each fit evaluated against its own truth.
    def metrics(record,method):
        point,lo,hi=record["est"][method][:3]
        truth=record["truth"]
        return [record["n"],point-truth,float(lo<=truth<=hi),hi-lo]
    def difference(key,m,ref_key,ref_method):
        z=np.array([np.subtract(metrics(q[key],m),metrics(q[ref_key],ref_method))
                    for q in rows])
        return [z.mean(0).tolist(),(z.std(0,ddof=1)/np.sqrt(len(z))).tolist()]
    out={}
    for key,record in rows[0].items():
        ref="full"+key[5:] if key.startswith("split") else key
        for m in record["est"]:
            if m.startswith("C"):
                out[key+"_"+m+"-B"+m[1:]]=difference(key,m,key,"B"+m[1:])
            if m[0] in ("B","C") and m[1:] not in ("0","1"):
                out[key+"_"+m+"-"+m[0]+"1"]=difference(key,m,key,m[0]+"1")
            if ref!=key:
                out[key+"_"+m+"-full"]=difference(key,m,ref,m)
    return out

if __name__=="__main__":
    f=pd.read_csv(DIR/"inputs/input-001.csv");x,d,y=data(f)
    groups={int(k):[len(g),int((g.earnings_1978>0).sum())] for k,g in f.groupby("sample_source")}
    k=f.sample_source!=3
    out={"groups":groups,"workers":run(x[k],d[k],y[k],rng,False)}
    p,mu=pilots(features(x[k],np.arange(k.sum())),d[k],y[k],np.arange(k.sum()))
    for trim in [.10,.05,.01,0]:
        v=(p>=trim)&(p<=1-trim);dt=d[k][v];yt=y[k][v]
        out["workers"]["full"+str(trim)]["diagnostics"]=[yt[dt==1].mean()-yt[dt==0].mean(),(mu[1,v]-mu[0,v]).mean(),x[k][v,6].mean()*10000,x[k][v,7].mean(),p[v].min(),p[v].max()]
    p1=groups[1][1]/groups[1][0];p0=groups[3][1]/groups[3][0]
    se=np.sqrt(p1*(1-p1)/groups[1][0]+p0*(1-p0)/groups[3][0])
    out["randomized"]=[p1-p0,p1-p0-1.96*se,p1-p0+1.96*se]
    out["worker_mc_repeat"]=worker_mc_check()
    out["worker_endpoint_check"]=endpoint_check()
    trims=[0.1,0.05,0.01,0]
    out["worker_decomposition"]={str(a)+"_to_"+str(b):decomposition(
        out["workers"],"full"+str(a),"full"+str(b)) for a,b in zip(trims,trims[1:])}
    with ProcessPoolExecutor(max_workers=6,initializer=init) as ex:
        rows=[]
        for row in ex.map(rep,range(1000),chunksize=1):
            rows.append(row)
            if len(rows)%100==0: print(len(rows),flush=True)
    out.update(reps=len(rows),simulation=summarize(rows),paired=paired_summary(rows),
               paired_performance=paired_performance(rows),coverage_targets=coverage_targets(rows),
               simulation_mc_repeat=repeat_simulation(rows))
    save(out)
