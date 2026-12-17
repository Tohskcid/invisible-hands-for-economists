"""Rebuild results.json from the released cross section. Requires Python and NumPy."""
import csv
import json
import math
from pathlib import Path
import numpy as np

base = Path(__file__).resolve().parent
with (base/'inputs/input-1.csv').open() as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)
res = {}
def fit(y, X):
    X = np.column_stack(X)
    b = np.linalg.lstsq(X,y,rcond=None)[0]
    e = y-X@b
    df = len(y)-len(b)
    rss = e@e
    inv = np.linalg.inv(X.T@X)
    v = rss/df*inv
    lev = np.sum((X@inv)*X,axis=1)
    score = X*(e/(1-lev))[:,None]
    hc = inv@score.T@score@inv
    return dict(b=b,se=np.sqrt(v.diagonal()),cov=v,hc3=np.sqrt(hc.diagonal()),
                df=df,scale=np.sqrt(rss/df),rss=rss,adj=1-rss/df/np.var(y,ddof=1))
def fprob(F,df):
    # Integrate the equivalent two-sided Student tail via t=sqrt(df)*tan(theta).
    x,w=np.polynomial.legendre.leggauss(64)
    a=math.atan(math.sqrt(F/df))
    z=(math.pi/2-a)/2
    norm=math.exp(math.lgamma((df+1)/2)-math.lgamma(df/2))/math.sqrt(math.pi)
    return 2*norm*z*(w@np.cos(a+z*(x+1))**(df-1))
def delta(f, b, v):
    j=np.array([(f(b+d)-f(b-d))/2e-6 for d in np.eye(len(b))*1e-6])
    return [f(b),np.sqrt(j@v@j)]
for flag,name in zip(fields[1:4],['Broad','Intermediate','OECD']):
    selected=[r for r in rows if r[flag]=='1']
    assert all(all(r[k] for k in fields[4:]) for r in selected)
    y0,y1,agg,n,s,E=np.array([[float(r[k]) for k in fields[4:]] for r in selected]).T
    l=np.log(y0); y=np.log(y1); G=y-l
    d=.05+n/100
    S,N,H=np.log(s/100),np.log(d),np.log(E/100)
    one=np.ones(len(l))
    R=res[name]=dict(n=len(l),sd_logs=[l.std(ddof=1),y.std(ddof=1)],models={})
    M=R['models']
    M['raw']=fit(G,[one,l])
    aux=fit(H,[one,S,N])
    R['school_projection']=aux['b']
    for growth in (False,True):
        for human in (False,True):
            tag=('G' if growth else 'L')+('2' if human else '1')
            lhs=G if growth else y
            pre=[one,l] if growth else [one]
            u=M[tag]=fit(lhs,pre+[S,N]+([H] if human else []))
            r=M[tag+'R']=fit(lhs,pre+[S-N]+([H-N] if human else []))
            F=(r['rss']-u['rss'])/(u['rss']/u['df'])
            r['test']=[F,fprob(F,u['df'])]
            def denom(b):
                return sum(b[len(pre):])+(-b[1] if growth else 1)
            r['shares']=[delta(lambda b,i=i:b[i]/denom(b),r['b'],r['cov']) for i in range(len(pre),len(r['b']))]
    for tag,m in M.items():
        if tag=='raw' or tag.startswith('G'):
            m['speed']=delta(lambda b:-100*np.log1p(b[1])/25,m['b'],m['cov'])
    # Profile over the unproduced-factor share, imposing each country's speed.
    for human in (False,True):
        def profile(D):
            c=-np.expm1(-25*d*D)
            target=G-.5+c*l-c*(1/D-1)*(S-N)
            cols=[c]
            if human: cols.append(c*(H-S))
            X=np.column_stack(cols)
            b=np.linalg.lstsq(X,target,rcond=None)[0]
            if human:
                b[1]=np.clip(b[1],0,1/D-1)
                b[0]=c@(target-X[:,1]*b[1])/(c@c)
            e=target-X@b
            return e@e,b
        grid=np.linspace(.00001,.99999,501)
        index=min(range(len(grid)),key=lambda i:profile(grid[i])[0])
        lo,hi=grid[max(0,index-1)],grid[min(500,index+1)]
        for _ in range(60):
            a,z=(2*lo+hi)/3,(lo+2*hi)/3
            if profile(a)[0]<profile(z)[0]: hi=z
            else: lo=a
        D=(lo+hi)/2
        rss,b=profile(D)
        beta=b[1]*D if human else 0.
        alpha=1-D-beta
        par=np.array([b[0],alpha]+([beta] if human else []))
        def pred(p):
            A0,ak=p[:2]
            ah=p[2] if human else 0
            D=1-ak-ah
            return .5-np.expm1(-25*d*D)*(A0-l+(ak*(S-N)+ah*(H-N))/D)
        J=np.column_stack([(pred(par+v)-pred(par-v))/2e-6 for v in np.eye(len(par))*1e-6])
        df=len(l)-len(par)
        cov=rss/df*np.linalg.inv(J.T@J)
        R['vary'+str(1+int(human))]=dict(par=par,se=np.sqrt(cov.diagonal()),scale=np.sqrt(rss/df),
            speed=100*d.mean()*D,speed_se=100*d.mean()*np.sqrt(cov[1:,1:].sum()))
    ret=d/(3*s/100)-.03
    R['net_return_pct']=[100*np.mean(ret),100*np.std(ret,ddof=1),100*min(ret),100*max(ret)]
    # Equal-count bins and partial regression using the unrestricted augmented controls.
    X=np.column_stack([one,S,N,H])
    def residual(z):return z-X@np.linalg.lstsq(X,z,rcond=None)[0]
    for tag,x,z in [('raw_bins',l,G),('partial_bins',residual(l),residual(G))]:
        R[tag]=[[np.mean(x[ix]),np.mean(z[ix])] for ix in np.array_split(np.argsort(x),5)]
def encode(a):
    if isinstance(a,np.ndarray):return a.tolist()
    return float(a)
(base/'results.json').write_text(json.dumps(res,indent=2,default=encode,allow_nan=False)+'\n')
