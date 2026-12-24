"""Run in the task directory with Python 3 and NumPy."""
import csv,json
from pathlib import Path
import numpy as np
rows=list(csv.reader(open('inputs/input-1.csv')))[1:]
results={}
lines=[]
def pair(v,e): return f'{v:.3f} ({e:.3f})'
for j,group in enumerate(['Broad','Intermediate','OECD'],1):
    data=np.array([[float(x) for x in r[4:]] for r in rows if r[j]=='1'])
    y0,y1,agg,n,s,h=data.T
    d=.05+n/100
    z,x,w,q=np.log([y0,s/100,h/100,d])
    ret=d/(3*s/100)-.03
    results[group]={'N':len(n),'net_return':[ret.mean(),ret.std(ddof=1)]}
    for growth in [False,True]:
        y=np.log(y1)-growth*z
        models={'P':[x,q],'P*':[x-q],'H':[x,w,q],'H*':[x-q,w-q]}
        if growth: models={'Raw':[],**models}
        for name,cols in models.items():
            X=np.column_stack([np.ones(len(y)),*([z] if growth else []),*cols])
            b=np.linalg.lstsq(X,y,rcond=None)[0]
            u=y-X@b
            df=len(y)-len(b)
            scale=np.sqrt(u@u/df)
            V=scale**2*np.linalg.inv(X.T@X)
            se=np.sqrt(V.diagonal())
            key=('growth' if growth else 'level')+name
            out=dict(b=b.tolist(),se=se.tolist(),cov=V.tolist(),rmse=scale,adj=1-(scale/y.std(ddof=1))**2)
            derived=[]
            if growth and b[1]>-1:
                derived.append(('speed',lambda a:-4*np.log1p(a[1])))
            if name.endswith('*'):
                for k in range(1+growth,len(b)):
                    derived.append(('share'+str(k),lambda a,k=k:a[k]/(sum(a[1+growth:])+(-a[1] if growth else 1))))
            for label,f in derived:
                grad=np.array([(f(b+v)-f(b-v))/2e-6 for v in np.eye(len(b))*1e-6])
                out[label]=[f(b),np.sqrt(grad@V@grad)]
            if name in ['P','H']:
                c=np.ones(len(b));c[:1+growth]=0
                out['F']=(c@b)**2/(c@V@c)
            results[group][key]=out
            lines.append(' '.join([group[:1],key.ljust(9),*(pair(v,e) for v,e in zip(b,se)),f"| {out['adj']:.3f} {scale:.3f}",*( [f"F={out['F']:.2f}"] if 'F' in out else []),*(pair(*out[k]) for k,f in derived)]))
Path('results.json').write_text(json.dumps(results,indent=2))
print('\n'.join(lines))
print(results['Intermediate']['net_return'])
# Plot group means at within-sample quartiles, raw and partial regression.
for j,group in enumerate(results,1):
    a=np.array([[float(v) for v in r[4:]] for r in rows if r[j]=='1'])
    z=np.log(a[:,0]); G=np.log(a[:,1])-z
    C=np.column_stack([np.ones(len(z)),np.log(a[:,4]/100),np.log(a[:,5]/100),np.log(.05+a[:,3]/100)])
    for key,v in [('raw',np.column_stack([z,G])),('partial',np.column_stack([z,G])-C@np.linalg.lstsq(C,np.column_stack([z,G]),rcond=None)[0])]:
        results[group][key+'bins']=[v[idx].mean(axis=0).tolist() for idx in np.array_split(np.argsort(v[:,0]),4)]
        print(group,key,np.round(results[group][key+'bins'],2))
Path('results.json').write_text(json.dumps(results,indent=2))
# Impose the country-specific local transition, including its speed restriction.
for j,group in enumerate(results,1):
    data=np.array([[float(x) for x in r[4:]] for r in rows if r[j]=='1'])
    z=np.log(data[:,0]); G=np.log(data[:,1])-z
    d=.05+data[:,3]/100
    W=np.log(data[:,4:6]/100/d[:,None])
    for count in (1,2):
        def fitted(t):
            return .5-np.expm1(-25*d/(1+t[1:].sum()))*(t[0]-z+W[:,:count]@t[1:])
        t=np.ones(count+1);t[0]=7
        def jac(t):
            return np.column_stack([(fitted(t+v)-fitted(t-v))/2e-5 for v in np.eye(len(t))*1e-5])
        for it in range(100):
            step=np.linalg.lstsq(jac(t),G-fitted(t),rcond=None)[0]
            t+=step
            if max(abs(step))<1e-9:break
        u=G-fitted(t); sig=np.sqrt(u@u/(len(G)-len(t)))
        J=jac(t); V=sig**2*np.linalg.inv(J.T@J)
        shares=t[1:]/(1+t[1:].sum())
        grad=(np.eye(count)-shares[:,None])/(1+t[1:].sum())
        se=np.sqrt(np.diag(grad@V[1:,1:]@grad.T))
        results[group]['country_speed'+str(count)]=dict(parameters=t.tolist(),shares=shares.tolist(),share_se=se.tolist(),rmse=sig)
        print(group,count,np.round(shares,3),np.round(se,3),round(sig,3))
Path('results.json').write_text(json.dumps(results,indent=2))

# Both equations use the same flagged row indices and independent intercepts.
def transition_shares(z, G, d, W, start):
    t = start.copy()
    for _ in range(100):
        denom = 1 + sum(t[1:])
        rate = 25*d/denom
        m = -np.expm1(-rate)
        gap = t[0] - z + W@t[1:]
        residual = G - .5 - m*gap
        J = np.column_stack([m, m[:,None]*W -
                             (np.exp(-rate)*rate/denom*gap)[:,None]])
        step = np.linalg.lstsq(J,residual,rcond=None)[0]
        if max(abs(step)) < 1e-8:
            return t[1:]/denom
        t += step
    raise ArithmeticError("transition fit did not converge")

rng = np.random.default_rng(101)
for j, (group, out) in enumerate(results.items(), 1):
    data = np.array([[float(x) for x in r[4:]] for r in rows if r[j]=='1'])
    z, final = np.log(data[:,:2]).T
    G = final-z
    d = .05+data[:,3]/100
    N = len(z)
    assert N == out['N'] and np.isfinite(data).all()
    draws = rng.integers(N, size=(1999,N))
    for k, name in [(1,'P'),(2,'H')]:
        W = np.log(data[:,4:4+k]/100/d[:,None])
        m = -np.expm1(-25*d*(1-k/3))
        X = m[:,None]*np.column_stack([np.ones(N),z,W])
        inv = np.linalg.pinv(X)
        coef = inv@(G-.5)
        leverage = np.sum(X*inv.T,axis=1)
        influence = inv*((G-.5-X@coef)/(1-leverage))
        cov = influence@influence.T
        dep = coef[1:]-np.r_[-1,np.full(k,1/(3-k))]
        stat = dep@np.linalg.solve(cov[1:,1:],dep)
        out['benchmark'+name] = dict(coef=coef.tolist(),se=np.sqrt(cov.diagonal()).tolist(),
                                      departures=dep.tolist(),wald=stat,df=k+1)
        L = np.column_stack([np.ones(N),W])
        start = np.array(out['country_speed'+str(k)]['parameters'])
        def difference(i):
            slopes = np.linalg.lstsq(L[i],final[i],rcond=None)[0][1:]
            return transition_shares(z[i],G[i],d[i],W[i],start)-slopes/(1+sum(slopes))
        diff = difference(np.arange(N))
        assert np.allclose(diff, np.array(out['country_speed'+str(k)]['shares']) -
                           [out['level'+name+'*']['share'+str(h+1)][0] for h in range(k)])
        accepted = []
        for i in draws:
            try:
                accepted.append(difference(i))
            except ArithmeticError:
                continue
        boot = np.array(accepted)
        cov = np.atleast_2d(np.cov(boot.T))
        metric = np.linalg.inv(cov)
        stat = diff@metric@diff
        centered = boot-diff
        pval = (1+sum(np.sum((centered@metric)*centered,axis=1)>=stat))/(1+len(boot))
        out['paired'+name] = dict(difference=diff.tolist(),cov=cov.tolist(),wald=stat,
                                    p=pval,draws=len(boot), df=k)
        print(group,name, np.round(dep,3),np.round(out['benchmark'+name]['se'][1:],3),
              round(out['benchmark'+name]['wald'],2),np.round(diff,3),
              np.round(np.sqrt(cov.diagonal()),3),round(stat,2),pval)
Path('results.json').write_text(json.dumps(results,indent=2))
