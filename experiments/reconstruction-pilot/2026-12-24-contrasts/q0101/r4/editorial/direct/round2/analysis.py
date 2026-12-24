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
# Fixed benchmark tests. Each column carries the same country gap fraction.
for j, (group, out) in enumerate(results.items(), 1):
    data = np.array([[float(x) for x in r[4:]] for r in rows if r[j]=='1'])
    initial, final, _, n, s, h = data.T
    d = .05+n/100
    z = np.log(initial)
    y = np.log(final)-z-.5
    for k in (1, 2):
        m = -np.expm1(-25*d*(1-k/3))
        inputs = [np.log(rate/100/d) for rate in (s,h)[:k]]
        X = m[:,None]*np.column_stack([np.ones(len(z)), z, *inputs])
        target = np.array([-1]+[1/(3-k)]*k)
        b = np.linalg.lstsq(X,y,rcond=None)[0]
        u = y-X@b
        gap = y-X[:,1:]@target
        ur = gap-m*(m@gap)/(m@m)
        df = len(y)-len(b)
        scale = np.sqrt(u@u/df)
        F = ((ur@ur-u@u)/(k+1))/scale**2
        bread = np.linalg.pinv(X)
        V = (bread*u)@(bread*u).T*len(y)/df
        diff = b[1:]-target
        robust = diff@np.linalg.solve(V[1:,1:],diff)/(k+1)
        out['fixed'+str(k)] = dict(b=b.tolist(),df=[k+1,df],F=F,HC1_F=robust,
            restricted_scale=np.sqrt(ur@ur/(len(y)-1)),free_scale=scale)
        print(group,k,df,F,robust,np.sqrt(ur@ur/(len(y)-1)),scale)
    slopes = np.array(out['levelH']['b'][1:])
    V = np.array(out['levelH']['cov'])[1:,1:]
    # Invert the large-sample two-sided contrast test for numerator/denominator.
    def ratio(num, den, intercept=0):
        a, b = num@slopes, intercept+den@slopes
        coeff = [b*b-1.96**2*(den@V@den),
                 -2*a*b+2*1.96**2*(num@V@den),a*a-1.96**2*(num@V@num)]
        roots = sorted(np.roots(coeff).real.tolist())
        assert np.all(np.isreal(np.roots(coeff)))
        return dict(point=a/b,roots=roots,region='inside' if coeff[0]>0 else 'outside')
    a,e,q = np.eye(3)
    human = -q-a
    out['conversion'] = dict(elasticity=ratio(e,human),alpha=ratio(a,-q,1),
                             beta=ratio(human,-q,1),human_slope=human@slopes,
                             human_se=np.sqrt(human@V@human))
    print(group,out['conversion'])
Path('results.json').write_text(json.dumps(results,indent=2))

# Fixed shares with separate enrollment conversion and fixed dilution loading.
for j, (group, out) in enumerate(results.items(), 1):
    data = np.array([[float(x) for x in r[4:]] for r in rows if r[j]=='1'])
    initial, final, _, n, s, h = data.T
    z, x, e, q = np.log([initial, s/100, h/100, .05+n/100])
    G = np.log(final)-z
    for key in ('levelH','levelH*'):
        model = out[key]
        contrast = np.array([0,-1,0,-1] if key=='levelH' else [0,0,1])
        b = contrast@model['b']
        se = np.sqrt(contrast@model['cov']@contrast)
        # Wage ratio = 1/(1+b), invert the confidence interval for b>0.
        model['wage_ratio'] = [1/(1+b), 1/(1+b+1.96*se), 1/(1+max(0,b-1.96*se))]
        print(group,key,model['wage_ratio'])
    m = -np.expm1(-25*np.exp(q)/3)
    C = np.column_stack([np.ones(len(z)),e])
    if group=='Broad':
        estimates, influences = [], []
        for X,y in [(C,np.log(final)-x+2*q),(m[:,None]*C,G-.5-m*(-z+x-2*q))]:
            inv = np.linalg.pinv(X)
            b = inv@y
            u = y-X@b
            estimates.append(b[1])
            influences.append(inv[1]*u*np.sqrt(len(z)/(len(z)-2)))
        paired_se = np.linalg.norm(influences[0]-influences[1])
        full = m[:,None]*np.column_stack([C,z,x,q])
        y = G-.5
        inv = np.linalg.pinv(full)
        b = inv@y
        u = y-full@b
        df = len(z)-5
        diff = b[2:]-[-1,1,-2]
        V = (inv*u)@(inv*u).T*len(z)/df
        out['free_conversion'] = dict(theta=estimates,paired_se=paired_se,
            se=[np.linalg.norm(v) for v in influences],df=[3,df])
        restricted = y-m*(-z+x-2*q)
        ur = restricted-(m[:,None]*C)@np.linalg.lstsq(m[:,None]*C,restricted,rcond=None)[0]
        out['free_conversion'].update(F=(ur@ur-u@u)/3/(u@u/df),HC1_F=diff@np.linalg.solve(V[2:,2:],diff)/3)
        print(out['free_conversion'])
    # Exact log growth. Scalar minimization by golden section in log efficiency.
    m = -np.expm1(-25*np.exp(q)*2/3)
    def exact(c):
        t = np.log(m)+2*(c-z)+x-q
        v = np.logaddexp(np.log1p(-m),t)
        return .5+v/2,np.exp(t-v)
    def loss(c):
        u = G-exact(c)[0]
        return u@u
    lo,hi = -10.,20.
    for _ in range(100):
        left = hi-(hi-lo)*.618033988749895
        right = lo+(hi-lo)*.618033988749895
        if loss(left)<loss(right): hi=right
        else: lo=left
    c=(hi+lo)/2
    pred,weight=exact(c)
    u=G-pred
    # HC score test for additive departures inside the steady-state log gap.
    D=weight[:,None]*np.column_stack([z,x-q])
    D-=np.outer(weight,weight@D/(weight@weight))
    score=D.T@u
    meat=(D*u[:,None]).T@(D*u[:,None])
    out['exactP']=dict(c=c,scale=np.sqrt(u@u/(len(z)-1)),score_chi2=score@np.linalg.solve(meat,score))
    print(group,out['exactP'])
Path('results.json').write_text(json.dumps(results,indent=2))

# Preserve the released appendix verbatim, including blank cells and units.
results['country_appendix'] = {
    'csv': Path('inputs/input-1.csv').read_text(),
    'definitions': Path('inputs/input-2.txt').read_text()
}
Path('results.json').write_text(json.dumps(results,indent=2))
