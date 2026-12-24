import csv,json,math
import numpy as np
from pathlib import Path
rows=list(csv.reader(open('inputs/input-1.csv')))[1:]
results={}
lines=[]
def fmt(x):return f'{x:.3f}'.replace('-0.000','0.000')
def pair(x,s):return fmt(x)+' ('+fmt(s)+')'
def fit(X,y,model):
    X=np.column_stack([np.ones(len(y)),*X])
    b=np.linalg.lstsq(X,y,rcond=None)[0]
    e=y-X@b
    df=len(y)-len(b)
    v=e@e/df
    V=v*np.linalg.inv(X.T@X)
    out=dict(b=b.tolist(),se=np.sqrt(V.diagonal()).tolist(),df=df,scale=v**.5,adj=1-v/y.var(ddof=1))
    if model in ['K','KH']:
        w=np.zeros(len(b)); w[1:]=1
        if growth:w[1]=0
        t=w@b/(w@V@w)**.5
        out['F']=t*t
        # two-sided Student probability via angle integration
        z=np.linspace(math.atan(abs(t)/math.sqrt(df)),math.pi/2,2001)
        out['p']=float(np.trapezoid(np.cos(z)**(df-1),z)*2*math.exp(math.lgamma((df+1)/2)-math.lgamma(df/2))/math.sqrt(math.pi))
    if model.endswith('*') or (growth and model=='raw'):
        def transform(c):
            q=-c[1] if growth else 1
            a=c[(2 if growth else 1):]
            return np.r_[(-math.log1p(-q)/25 if growth else []),a/(q+sum(a))]
        h=1e-6
        J=np.stack([(transform(b+d*h)-transform(b-d*h))/(2*h) for d in np.eye(len(b))],axis=1)
        out['derived']=transform(b).tolist();out['dse']=np.sqrt((J@V@J.T).diagonal()).tolist()
    return out
for group in range(1,4):
    r=np.array([[float(x) for x in row[4:]] for row in rows if row[group]=='1'])
    initial,final,agg,n,i,h=r.T
    u,y=np.log(initial),np.log(final)
    d,k,s=np.log(.05+n/100),np.log(i/100),np.log(h/100)
    for growth in [False,True]:
        dep=y-u if growth else y
        for name,cols in [('raw',[]),('K',[k,d]),('K*',[k-d]),('KH',[k,s,d]),('KH*',[k-d,s-d])]:
            if not growth and name=='raw':continue
            o=fit(([u] if growth else [])+cols,dep,name)
            results[f'{group}-{int(growth)}-{name}']=o
            print(group,int(growth),name,' '.join(pair(x,se) for x,se in zip(o['b'],o['se'])),fmt(o['adj']),fmt(o['scale']), ('F='+fmt(o['F'])+' p='+fmt(o['p']) if 'F' in o else ''),' '.join(pair(x,se) for x,se in zip(o.get('derived',[]),o.get('dse',[]))))
    bins=np.array_split(np.argsort(u),4)
    results[f'bins{group}']=[[u[b].mean(),(y-u)[b].mean()] for b in bins]
    print('bins',results[f'bins{group}'])
    if group==2:
        ret=(.05+n/100)/(3*i/100)-.03
        results['return']=[ret.mean(),ret.std(ddof=1)]
        print('returns',results['return'])
json.dump(results,open('results.json','w'),indent=2)
def tab(growth):
    lines=[r'\begin{center}\scriptsize\begin{tabular}{lllr rr}Group&Model&Coefficients (SE)&Adjusted $R^2$&Scale&$p$\\\hline']
    for group in range(1,4):
        for name in (['raw'] if growth else [])+['K','K*','KH','KH*']:
            o=results[f'{group}-{growth}-{name}']
            coef=', '.join(pair(x,s) for x,s in zip(o['b'],o['se']))
            lines.append(' & '.join([str(group),name,coef,fmt(o['adj']),fmt(o['scale']),fmt(o['p']) if 'p' in o else ''])+r'\\')
    return '\n'.join(lines+[r'\end{tabular}\end{center}'])
if __name__=='__main__':
    for outcome in [0,1]:
        print(tab(outcome))

# Profile the total share. At fixed m the physical fraction of m enters
# linearly; separate intercepts absorb each equation's mean efficiency.
def structural(u,v,D,X,joint):
    def evaluate(m):
        q=-np.expm1(-25*D*(1-m))
        mult=m/(1-m)
        target=X[:,-1]*mult
        response=v-u-.5-q*(target-u)
        mix=q*mult*(X[:,0]-X[:,-1])
        def remove(z,w):
            return z-w*((z@w)/(w@w))
        r=remove(response,q)
        h=remove(mix,q)
        rl=v-target
        hl=mult*(X[:,0]-X[:,-1])
        rl=rl-rl.mean()
        hl=hl-hl.mean()
        den=h@h+(hl@hl if joint else 0)
        frac=np.clip((h@r+(hl@rl if joint else 0))/den,0,1) if den else 1.
        err=r-frac*h
        loss=err@err
        if joint:
            el=rl-frac*hl
            loss+=el@el
        return loss,np.array([m*frac,m*(1-frac)])[:X.shape[1]],np.sqrt(err@err/len(u))
    grid=np.linspace(.00001,.999,17)
    idx=np.argmin([evaluate(t)[0] for t in grid])
    lo,hi=grid[max(0,idx-1)],grid[min(16,idx+1)]
    for _ in range(30):
        a,b=(2*lo+hi)/3,(lo+2*hi)/3
        if evaluate(a)[0]<evaluate(b)[0]:hi=b
        else:lo=a
    return evaluate((lo+hi)/2)[1:]

rng=np.random.default_rng(101)
for group in range(1,4):
    r=np.array([[float(x) for x in row[4:]] for row in rows if row[group]=='1'])
    u,v=np.log(r[:,:2]).T
    D=.05+r[:,3]/100
    controls=np.log(r[:,4:6]/100/D[:,None])
    for count in (1,2):
        X=controls[:,:count]
        def compare(ix):
            xx=X[ix]
            a=np.linalg.lstsq(xx-xx.mean(0),v[ix]-v[ix].mean(),rcond=None)[0]
            level=a/(1+sum(a))
            free,ef=structural(u[ix],v[ix],D[ix],xx,False)
            common,ec=structural(u[ix],v[ix],D[ix],xx,True)
            return np.r_[free-level,free,common,ef,ec-ef]
        point=compare(np.arange(len(u)))
        draws=np.array([compare(rng.integers(len(u),size=len(u))) for _ in range(399)])
        results[f'joint{group}-{count}']=dict(columns=([f'difference_{j}' for j in ('physical','human')[:count]] + [f'growth_{j}' for j in ('physical','human')[:count]] + [f'common_{j}' for j in ('physical','human')[:count]] + ['growth_rmse','increase_rmse']),point=point.tolist(),ci=np.percentile(draws,[2.5,97.5],axis=0).tolist())
    for name,cols in [('raw',[]),('K*',[controls[:,0]]),('KH*',list(controls.T)),('K',[np.log(r[:,4]/100),np.log(D)]),('KH',[*np.log(r[:,4:6]/100).T,np.log(D)])]:
        Z=np.column_stack([np.ones(len(u)),*cols])
        W=np.column_stack([Z,u])
        P=np.linalg.pinv(W)
        G=v-u
        b=P@G
        e=G-W@b
        se=np.linalg.norm(P[-1]*e/(1-(W*P.T).sum(1)))
        def residual(z):return z-Z@np.linalg.lstsq(Z,z,rcond=None)[0]
        x,t=residual(u),residual(G)
        assert np.isclose(x@t/(x@x),b[-1])
        # Each occupied cell gives the location of one or more observations.
        cells=np.unique(np.round( np.column_stack([x-x.min(),t-t.min()])/[np.ptp(x),np.ptp(t)]*[30,16]),axis=0)
        speed=-np.log1p(b[-1])/25
        ci=-np.log1p(b[-1]+np.array([1,-1])*1.96*se)/25
        results[f'partial{group}-{name}']=dict(slope=b[-1],hc3=se,speed=speed,ci=ci.tolist(),half=math.log(2)/speed if speed>0 else None,cells=cells.astype(int).tolist(),extent=[x.min(),x.max(),t.min(),t.max()])
json.dump(results,open('results.json','w'),indent=2)

def exact_physical(u, v, D, x):
    # Common initial log efficiency; parameterize it relative to mean income.
    def prediction(params):
        share, offset = params
        ratio = share / (1 - share)
        gap = offset + u.mean() - u + ratio * (x - x.mean())
        decay = -25 * D * (1 - share)
        return .5 + ratio * np.logaddexp(decay, np.log(-np.expm1(decay)) + gap / ratio)

    params = np.array([.65, 0.])
    for _ in range(100):
        fitted = prediction(params)
        error = v - u - fitted
        jac = np.column_stack([(prediction(params + step) - prediction(params - step)) / 2e-5
                               for step in np.eye(2) * 1e-5])
        step = np.linalg.lstsq(jac, error, rcond=None)[0]
        if np.max(abs(step)) < 1e-8:
            break
        for _ in range(40):
            trial = params + step
            if .0001 < trial[0] < .9999 and np.linalg.norm(v-u-prediction(trial)) <= np.linalg.norm(error):
                params = trial
                break
            step *= .5
        else:
            break
    return params[0], np.sqrt(np.mean((v-u-prediction(params))**2))

rng = np.random.default_rng(102)
for group in range(1,4):
    data = np.array([[float(x) for x in row[4:]] for row in rows if row[group]=='1'])
    u,v = np.log(data[:,:2]).T
    D = .05 + data[:,3]/100
    k,h = np.log(data[:,4:6]/100).T
    x = k-np.log(D)
    def exact_compare(ix):
        share, rmse = exact_physical(u[ix],v[ix],D[ix],x[ix])
        slope = np.cov(x[ix],v[ix])[0,1]/x[ix].var(ddof=1)
        return [share,rmse,share-slope/(1+slope)]
    point = exact_compare(np.arange(len(u)))
    ci = np.percentile([exact_compare(rng.integers(len(u),size=len(u))) for _ in range(399)], [2.5,97.5],axis=0)
    results[f'exact{group}'] = dict(columns=['alpha','rmse','difference'],point=point,ci=ci.tolist())
    Z = np.column_stack([np.ones(len(u)),k,h,np.log(D)])
    coef = np.linalg.lstsq(Z,v,rcond=None)[0]
    cov = np.linalg.inv(Z.T@Z)*sum((v-Z@coef)**2)/(len(u)-4)
    def mapping(c):
        _,a,hcoef,d = c
        b = -d-a
        return np.array([a/(1-d),b/(1-d),hcoef/b,b])
    J = np.column_stack([(mapping(coef+t)-mapping(coef-t))/2e-6 for t in np.eye(4)*1e-6])
    V = J@cov@J.T
    est = mapping(coef)
    results[f'proxy{group}'] = dict(columns=['alpha','beta','eta','b'],point=est.tolist(),cov=V.tolist())
    print('REV',group,point,ci[:,-1],est,np.sqrt(V.diagonal()))
json.dump(results,open('results.json','w'),indent=2)
# Invert the t test on the linear contrast H_slope - eta*b.
for group in range(1,4):
    o = results[f'proxy{group}']
    alpha,beta,eta,b = o['point']
    V = np.array(o['cov'])
    df = results[f'{group}-0-KH']['df']
    lo,hi = 1.,3.
    for _ in range(40):
        t = (lo+hi)/2
        z = np.linspace(math.atan(t/math.sqrt(df)),math.pi/2,2001)
        p = np.trapezoid(np.cos(z)**(df-1),z)*2*math.exp(math.lgamma((df+1)/2)-math.lgamma(df/2))/math.sqrt(math.pi)
        if p > .05: lo=t
        else: hi=t
    # h = eta*b; the inverse differential recovers its exact OLS covariance.
    grad = np.array([0,0,b,eta])
    co = [b*b-t*t*V[3,3],-2*(eta*b*b-t*t*(grad@V[:,3])),(eta*b)**2-t*t*(grad@V@grad)]
    roots = np.roots(co)
    o['fieller95'] = dict(outer=bool(co[0]<0),roots=sorted(roots.real.tolist()) if np.isreal(roots).all() else [])
    print('Fieller',group,o['fieller95'])
json.dump(results,open('results.json','w'),indent=2)
