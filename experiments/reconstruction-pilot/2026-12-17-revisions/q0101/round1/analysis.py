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
def paired_transitions(y, l, d, x, h, human, rng):
    """Each row of a batch is one entire resampled cross section."""
    n = len(y)
    indices = np.vstack([np.arange(n), rng.integers(n, size=(1999, n))])
    draws = []
    for ix in np.array_split(indices, 20):
        final, initial, dilution, k, school = [z[ix] for z in (y, l, d, x, h)]
        growth = final-initial
        center = lambda z: z-z.mean(axis=1, keepdims=True)
        dot = lambda a,b: (a*b).sum(axis=1, keepdims=True)
        # Nonnegative level slopes, including both faces of the KH cone.
        X, H, Y = map(center, (k, school, final))
        xx, hh, xh = dot(X,X), dot(H,H), dot(X,H)
        xy, hy = dot(X,Y), dot(H,Y)
        p = np.maximum(0,xy/xx)
        v = np.zeros_like(p)
        if human:
            det = xx*hh-xh*xh
            pu, vu = (hh*xy-xh*hy)/det, (xx*hy-xh*xy)/det
            vh = np.maximum(0,hy/hh)
            use_h = vh*hy > p*xy
            inside = (pu>=0)&(vu>=0)
            p = np.where(inside,pu,np.where(use_h,0,p))
            v = np.where(inside,vu,np.where(use_h,vh,0))
        Dl = 1/(1+p+v)

        def profile(D, fixed_v=None):
            c = -np.expm1(-25*dilution*D)
            total = 1/D-1
            target = growth-.5+c*(initial-total*k)
            cc = dot(c,c)
            a0 = dot(c,target)/cc
            w = c*(school-k)
            if fixed_v is None and human:
                wp = w-c*dot(c,w)/cc
                vh = np.clip(dot(wp,target-c*a0)/dot(wp,wp),0,total)
            else:
                vh = 0 if fixed_v is None else fixed_v
            intercept = a0-vh*dot(c,w)/cc
            gap = intercept+total*k+vh*(school-k)-initial
            err = growth-.5-c*gap
            return dot(err,err), total-vh, vh, gap, err, intercept

        grid = np.linspace(.00001,.99999,65)
        best = np.argmin(np.column_stack([profile(z)[0] for z in grid]),axis=1)[:,None]
        lo, hi = grid[np.maximum(best-1,0)], grid[np.minimum(best+1,64)]
        for _ in range(42):
            a,b = (2*lo+hi)/3,(lo+2*hi)/3
            left = profile(a)[0]<profile(b)[0]
            lo,hi = np.where(left,lo,a),np.where(left,b,hi)
        D = (lo+hi)/2
        rss, pf, vf, _, _, _ = profile(D)
        fixed, _, _, gap, err, intercept = profile(Dl,v)
        rms = np.sqrt(rss/n)
        rms_l = np.sqrt(fixed/n)
        gap = center(gap)
        draws.append(np.column_stack([pf*D-p*Dl,vf*D-v*Dl,rms_l,rms,
                        rms_l-rms,dot(gap,err)/dot(gap,gap),intercept]))
    draws = np.vstack(draws)
    active = 2 if human else 1
    difference = draws[0,:active]
    errors = draws[1:,:active]-difference
    se = errors.std(axis=0,ddof=1)
    critical = np.quantile(np.max(np.abs(errors/se),axis=1),.95)
    joint_intervals = np.stack([difference-critical*se,difference+critical*se])
    return dict(joint_share_ci95=joint_intervals,columns=['delta_alpha','delta_beta','level_rms','free_rms','rms_penalty',
                         'error_on_initial_gap','refitted_intercept'],
                point=draws[0],ci95=np.quantile(draws[1:],[.025,.975],axis=0),
                difference_cov=np.cov(draws[1:,:2].T),replicates=len(draws)-1)


def enrollment_profile(model):
    b, V = model['b'][1:], model['cov'][1:,1:]
    # t=theta/(1+theta) includes both limiting cases on a compact interval.
    lo,hi = 0.,20.
    for _ in range(52):
        mid = (lo+hi)/2
        if fprob(mid,model['df'])>.05: lo=mid
        else: hi=mid
    crit = (lo+hi)/2
    r0, dr = np.array([0.,0.,1.]),np.array([1.,1.,-1.])
    poly = np.array([(dr@b)**2-crit*(dr@V@dr),
                     2*((r0@b)*(dr@b)-crit*(r0@V@dr)),
                     (r0@b)**2-crit*(r0@V@r0)])
    cuts = sorted([0.,1.]+[z.real for z in np.roots(poly) if np.isreal(z) and 0<z.real<1])
    intervals, values = [], []
    for a,z in zip(cuts,cuts[1:]):
        if np.polyval(poly,(a+z)/2)>0: continue
        intervals.append([a/(1-a),None if z==1 else z/(1-z)])
        t = np.linspace(a,z,10001)
        r = r0+t[:,None]*dr
        weights = r@V
        constrained = b-weights*((r@b)/(weights*r).sum(axis=1))[:,None]
        p = constrained[:,0]
        v = -p-constrained[:,1]
        valid = (p>=0)&(v>=-1e-12)
        total = (p+v)[valid]
        values.extend(np.column_stack([p[valid]/(1+total),v[valid]/(1+total),
                                      10**(1/total)]))
    p, bn, e = b
    # Joint linear confidence ellipse for (p,v), projected on the feasible quadrant.
    transform = np.array([[1,0,0],[-1,-1,0]])
    mean = transform@b
    cov = transform@V@transform.T
    radius2 = model['df']*(.05**(-2/model['df'])-1)
    root = np.linalg.cholesky(cov*radius2)
    angles = np.linspace(0,2*np.pi,20001)
    points = list(mean+np.column_stack([np.cos(angles),np.sin(angles)])@root.T)
    for j in (0,1):
        if mean[j]**2 <= radius2*cov[j,j]:
            k = 1-j
            shift = mean[k]-cov[k,j]*mean[j]/cov[j,j]
            spread = np.sqrt((cov[k,k]-cov[k,j]**2/cov[j,j])*
                             (radius2-mean[j]**2/cov[j,j]))
            for side in (-1,1):
                point = np.zeros(2)
                point[k] = shift+side*spread
                points.append(point)
    origin = mean@np.linalg.solve(cov,mean)<=radius2
    if origin: points.append(np.zeros(2))
    feasible = np.array(points)
    feasible = feasible[(feasible>=0).all(axis=1)]
    sums = feasible.sum(axis=1)
    shares = feasible/(1+sums[:,None])
    joint = dict(low=shares.min(axis=0), high=shares.max(axis=0),
                 rental=[10**(1/sums.max()),None if origin else 10**(1/sums.min())])
    return dict(joint_95=joint,theta_hat=e/(-bn-p),theta_95=intervals,
                profile_ranges=np.array([np.min(values,axis=0),np.max(values,axis=0)]),
                free_dilution_limits=[p/(1+p),10**(1/p)])

rng = np.random.default_rng(101)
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
        paired = paired_transitions(y,l,d,S-N,H-N,human,rng)
        assert abs(paired['point'][3]-np.sqrt(rss/len(l))) < 1e-7
        R['paired'+str(1+int(human))] = paired
    R['enrollment_profile'] = enrollment_profile(M['L2'])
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
