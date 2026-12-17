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
def fit(u,d,y,p,mu,r,variant,scales):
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
            corrections.append((diff-delta[:,None]-h[:,None]*(np.where(d[:,None],a1,a0)-mm[:,None])).mean(0))
        logw=np.concatenate(logweights,axis=1);con=np.concatenate(contrasts);corr=np.concatenate(corrections)
        for s,lg in zip(ss,logw):
            prob=np.exp(lg-lg.max());prob/=prob.sum()
            ids=r.choice(5000,5000,p=prob)
            for c in ([0,1] if s else [0]):
                draws=(con-c*corr)[ids]
                out[("C" if c else "B")+str(s)]=[draws.mean(),*np.quantile(draws,[.025,.975]),1/(prob@prob)]
    return out
def run(x,d,y,r,sim,other=None):
    allidx=np.arange(len(y)); result={}; retained={}
    for mode in (["full","split"] if sim else ["full"]):
        a=b=allidx
        if mode=="split":
            t=r.permutation(allidx[d==1]); c=r.permutation(allidx[d==0])
            a=np.r_[t[:92],c[:1245]];b=np.r_[t[92:],c[1245:]]
        u=features(x,a);p,mu=pilots(u,d,y,a)
        for trim in ([.1,.05,.01] if sim else [.1,.05,.01,0]):
            k=b[(p[b]>=trim)&(p[b]<=1-trim)]
            res=fit(u[k],d[k],y[k],p[k],mu[:,k],r,mode,([0,.2,.5,1,2,5] if sim else [0,1]))
            key=mode+str(trim)
            retained[key]=k
            result[key]={"n":len(k),"nt":int(d[k].sum()),"truth":None,"est":res}
    if sim:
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
def worker_mc_check():
    f=pd.read_csv(DIR/"inputs/input-001.csv")
    x,d,y=data(f[f.sample_source!=3]);i=np.arange(len(y))
    u=features(x,i);p,mu=pilots(u,d,y,i)
    r=np.random.default_rng(483)
    out={}
    for t in [.1,.05,.01,0]:
        k=i[(p>=t)&(p<=1-t)]
        out["full"+str(t)]=fit(u[k],d[k],y[k],p[k],mu[:,k],r,"check",[0,1])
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
    save(out)
    with ProcessPoolExecutor(max_workers=4,initializer=init) as ex:
        rows=[]
        for row in ex.map(rep,range(1000),chunksize=1):
            rows.append(row)
            if len(rows) in (2,10,25,50,100,200,400,600,800,1000):
                out.update(reps=len(rows),simulation=summarize(rows));save(out)
                print(len(rows),flush=True)
