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
    return dict(b=b,se=np.sqrt(v.diagonal()),cov=v,hc3_cov=hc,hc3=np.sqrt(hc.diagonal()),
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


def enrollment_profile(model, robust=False):
    b, V = model['b'][1:], model['cov'][1:,1:]
    # t=theta/(1+theta) includes both limiting cases on a compact interval.
    lo,hi = 0.,20.
    for _ in range(52):
        mid = (lo+hi)/2
        if fprob(mid,model['df'])>.05: lo=mid
        else: hi=mid
    crit = (lo+hi)/2
    if robust:
        V = model['hc3_cov'][1:,1:]
        crit = 3.841458820694124  # asymptotic Wald cutoff
    r0, dr = np.array([0.,0.,1.]),np.array([1.,1.,-1.])
    poly = np.array([(dr@b)**2-crit*(dr@V@dr),
                     2*((r0@b)*(dr@b)-crit*(r0@V@dr)),
                     (r0@b)**2-crit*(r0@V@r0)])
    cuts = sorted([0.,1.]+[z.real for z in np.roots(poly) if np.isreal(z) and 0<z.real<1])
    intervals, values = [], []
    for a,z in zip(cuts,cuts[1:]):
        if np.polyval(poly,(a+z)/2)>0: continue
        intervals.append([a/(1-a),None if z==1 else z/(1-z)])
        if robust: continue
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
    if robust: return intervals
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

def elasticity_fits(t, y, l, d, S, N, E):
    """Rows index t=theta/(1+theta). School coefficient is v/(1-t)."""
    t = np.asarray(t)[:, None]
    x = S-N
    z = t*E-(1-t)*N
    xc, zc, yc = x-x.mean(), z-z.mean(axis=1, keepdims=True), y-y.mean()
    xx, zz, xz = xc@xc, (zc*zc).sum(1), (zc*xc).sum(1)
    xy, zy = xc@yc, (zc*yc).sum(1)
    den = xx*zz-xz*xz
    p, w = (zz*xy-xz*zy)/den, (xx*zy-xz*xy)/den
    axis_p, axis_w = max(0,xy/xx), np.maximum(0,zy/zz)
    use_p = axis_p*xy >= axis_w*zy
    inner = (p>=0)&(w>=0)
    p,w = np.where(inner,p,np.where(use_p,axis_p,0)), np.where(inner,w,np.where(use_p,0,axis_w))
    level_v = w*(1-t[:,0])
    level_D = 1/(1+p+level_v)
    shift = t*E-(1-t)*S
    growth = y-l-.5

    def profile(D):
        D = np.asarray(D).reshape(-1,1)
        c = -np.expm1(-25*d*D)
        total = 1/D-1
        target = growth+c*(l-total*x)
        # Weighted partial regression of target/c on shift after the intercept.
        weights = c*c
        mean = lambda a: (weights*a).sum(1,keepdims=True)/weights.sum(1,keepdims=True)
        centered = shift-mean(shift)
        w = np.maximum(0,mean(centered*(target/c))/mean(centered**2))
        v = np.minimum(total,(1-t)*w)
        w = np.minimum(w,total/np.maximum(1-t,1e-200))
        gap = total*x+w*shift+mean(target/c-w*shift)-l
        return ((growth-c*gap)**2).sum(1), ((total-v)*D)[:,0], (v*D)[:,0]

    grid = np.linspace(.00001,.99999,33)
    best = np.argmin(np.stack([profile(D)[0] for D in grid]),axis=0)
    lo,hi = grid[np.maximum(0,best-1)],grid[np.minimum(len(grid)-1,best+1)]
    for _ in range(35):
        a,b = (2*lo+hi)/3,(lo+2*hi)/3
        left = profile(a)[0] < profile(b)[0]
        lo,hi = np.where(left,lo,a),np.where(left,b,hi)
    _,alpha,beta = profile((lo+hi)/2)
    return np.column_stack([alpha-p*level_D,p,level_v,alpha,beta])


def elasticity_search(model, y, l, d, S, N, E):
    # Fixed search grid for simultaneous inference. Inversion endpoints also
    # get point fits, but are not included in the confidence claim.
    grid = np.arange(1,101)/100
    data = (y,l,d,S,N,E)
    point = elasticity_fits(grid,*data)
    jack = []
    for i in range(len(y)):
        keep = np.arange(len(y))!=i
        jack.append(elasticity_fits(grid,*(x[keep] for x in data))[:,0])
    centered = np.asarray(jack)-np.mean(jack,axis=0)
    influence = centered*np.sqrt((len(y)-1)/len(y))
    se = np.sqrt((influence**2).sum(0))
    rng = np.random.default_rng(503)
    maxima = []
    for _ in range(20):
        z = rng.standard_normal((500,len(y)))@(influence/se)
        maxima.extend(np.abs(z).max(1))
    crit = np.quantile(maxima,.95)
    cut = enrollment_profile(model)['theta_95']
    bounds = np.array([[a/(1+a),1 if b is None else b/(1+b)] for a,b in cut])
    dense = np.unique(np.concatenate([np.linspace(a,b,801) for a,b in bounds]))
    detailed = elasticity_fits(dense,*data)
    return dict(columns=['delta_alpha','level_p','level_v','growth_alpha','growth_beta'],
                grid_t=grid,point=point,jack_se=se,simultaneous_critical=crit,
                admitted_t=dense,admitted_point=detailed)


def gap_fit(par, data, exact):
    l, growth, d, x, h = data
    a, m, f = par
    D = 1/(1+m)
    J = a+m*(x+f*(h-x))-l
    decay = -25*d*D
    c = -np.expm1(decay)
    change = m*np.logaddexp(decay,np.log(c)+J/m) if exact else c*J
    return J,growth-.5-change


def transition_fit(data, level, local, human, fixed, exact=True):
    # Projected Gauss-Newton with backtracking, multiple initial scales, and
    # explicit mix faces. At fixed shares only the destination intercept moves.
    a,alpha,beta = local
    ml = sum(level)
    m0 = (alpha+beta)/(1-alpha-beta)
    starts = [(ml,level[1]/ml)] if fixed else [(m0,beta/(alpha+beta)),(ml,level[1]/ml),(1.,.5)]
    best = None
    for m,f in starts:
        for face in ([f] if fixed else ([None,0.,1.] if human else [0.])):
            par = np.array([a,m,f if face is None else face])
            active = [0] if fixed else ([0,1,2] if face is None else [0,1])
            for _ in range(100):
                gap,err = gap_fit(par,data,exact)
                jac = np.column_stack([(gap_fit(par+v,data,exact)[1]-gap_fit(par-v,data,exact)[1])/2e-6
                                       for v in np.eye(3)[active]*1e-6])
                step = np.linalg.lstsq(jac,-err,rcond=None)[0]
                rss = err@err
                for j in range(30):
                    trial = par.copy()
                    trial[active] += step*2.**(-j)
                    if trial[1] < .0001 or not 0<=trial[2]<=1: continue
                    e = gap_fit(trial,data,exact)[1]
                    if e@e < rss: break
                else: break
                par = trial
                if rss-e@e < 1e-13: break
            gap,err = gap_fit(par,data,exact)
            if best is None or err@err < best[0]:
                best = (err@err,par)
    return best[1]


def gap_summary(par,data,exact):
    J,e = gap_fit(par,data,exact)
    a,m,f = par
    ix = np.array_split(np.argsort(J),5)
    return dict(intercept=a,alpha=m*(1-f)/(1+m),beta=m*f/(1+m),
                rms=np.sqrt(e@e/len(e)),slope=fit(e,[np.ones(len(J)),J])['b'][1],
                bins=[[J[i].mean(),e[i].mean()] for i in ix])


def finite_comparison(R,human,l,y,d,x,h):
    num = str(1+int(human))
    slopes = list(R['models']['L'+num+'R']['b'][1:])
    local = list(R['vary'+num]['par'])
    if not human:
        slopes.append(0.)
        local.append(0.)
    data = l,y-l,d,x,h
    a,ak,ah = local
    m = sum(slopes)
    fixed = np.array([R['paired'+num]['point'][-1],m,slopes[1]/m])
    free = np.array([a,(ak+ah)/(1-ak-ah),ah/(ak+ah)])
    out = dict(local_transfer=gap_summary(fixed,data,False),local_free=gap_summary(free,data,False))
    for tag,hold in [('exact_transfer',True),('exact_free',False)]:
        par = transition_fit(data,slopes,local,human,hold)
        out[tag] = gap_summary(par,data,True)
    out['change_in_discrepancy'] = out['exact_free']['alpha']-ak
    if not human:
        deletions = []
        for i in range(len(l)):
            keep = np.arange(len(l))!=i
            sub = tuple(z[keep] for z in data)
            slope = fit(y[keep],[np.ones(keep.sum()),x[keep]])['b'][1]
            assert slope > 0
            level = [slope,0.]
            local_par = transition_fit(sub,level,local,False,False,False)
            exact_par = transition_fit(sub,level,local,False,False)
            transfer = transition_fit(sub,level,local,False,True)
            delta = exact_par[1]/(1+exact_par[1])-slope/(1+slope)
            change = exact_par[1]/(1+exact_par[1])-local_par[1]/(1+local_par[1])
            deletions.append([delta,change,gap_summary(transfer,sub,True)['slope']])
        deletions = np.asarray(deletions)
        out['jack_columns'] = ['exact_discrepancy','change_in_discrepancy','transfer_slope']
        out['jack_se'] = deletions.std(axis=0,ddof=0)*np.sqrt(len(l)-1)
        out['delete_one_range'] = [deletions.min(0),deletions.max(0)]
    return out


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
    if name == 'OECD':
        school_slopes = []
        for i in range(len(l)):
            keep = np.arange(len(l)) != i
            school_slopes.append(fit(y[keep],[one[keep],S[keep],N[keep],H[keep]])['b'][-1])
        R['oecd_school_delete_range'] = [min(school_slopes),max(school_slopes)]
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
    R['hc3_theta_95'] = enrollment_profile(M['L2'],robust=True)
    R['elasticity_search'] = elasticity_search(M['L2'],y,l,d,S,N,H)
    search = R['elasticity_search']
    t = search['grid_t']
    point = search['point']
    margin = search['simultaneous_critical']*search['jack_se']
    search['band'] = np.column_stack([point[:,0]-margin,point[:,0]+margin])
    rental = 10**(1/point[:,1:3].sum(axis=1))
    search['grid_rental'] = rental
    search['admitted_rental'] = 10**(1/search['admitted_point'][:,1:3].sum(axis=1))
    for method,intervals in [('ols',R['enrollment_profile']['theta_95']),('hc3',R['hc3_theta_95'])]:
        admitted = np.zeros(len(t),dtype=bool)
        for lo,hi in intervals:
            admitted |= (t>=lo/(1+lo))&(t<=(1 if hi is None else hi/(1+hi)))
        compatible = admitted & (np.abs(point[:,0])<=margin)
        search[method+'_compatible_t'] = t[compatible]
        search[method+'_compatible_rental_range'] = (
            [rental[compatible].min(),rental[compatible].max()] if compatible.any() else [])
    unit = search['point'][49]
    assert np.allclose(unit[1:3],M['L2R']['b'][1:],atol=1e-7)
    assert np.allclose(unit[3:],R['vary2']['par'][1:],atol=1e-7)
    for human in (False,True):
        R['finite'+str(1+int(human))] = finite_comparison(R,human,l,y,d,S-N,H-N)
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
