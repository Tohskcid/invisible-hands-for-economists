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

# Profile the transition intercept and the capital mix at each total share.
def transition(u, G, D, X, level):
    def profile(m, alpha=None):
        # Normalize q by the raw-labor share for a continuous boundary limit.
        t = 1-m
        w = -np.expm1(-25*D*t)/t if t else 25*D
        target = G-.5+w*t*u
        if X.shape[1] == 2:
            target -= w*m*X[:,1]
            mix = w*(X[:,0]-X[:,1])
            if alpha is None:
                residualize = lambda v: v-w*(w@v)/(w@w)
                z = residualize(mix)
                alpha = np.clip(z@target/(z@z),0,m)
        else:
            alpha, mix = m, w*X[:,0]
        target -= alpha*mix
        residual = target-w*(w@target)/(w@w)
        return np.mean(residual**2), alpha
    lo, hi = 0., 1.
    for _ in range(36):
        l, r = (2*lo+hi)/3,(lo+2*hi)/3
        if profile(l)[0] < profile(r)[0]: hi = r
        else: lo = l
    m = min([0.,(lo+hi)/2,1.],key=lambda x:profile(x)[0])
    mse, alpha = profile(m)
    shares = np.array([alpha,m-alpha])[:X.shape[1]]
    fixed = profile(sum(level),level[0])[0]
    return shares, np.sqrt([fixed,mse])

def row_fit(data, kh):
    u,y,D,k,h = data.T
    X = np.column_stack([k,h])[:,:1+kh]-np.log(D[:,None])
    slopes = np.linalg.lstsq(X-X.mean(0),y-y.mean(),rcond=None)[0]
    level = slopes/(1+sum(slopes))
    free, errors = transition(u,y-u,D,X,level)
    return level,free,errors

def projected_ratio(num,den,B,V,critical):
    # Invert the quadratic inequality for a ratio of affine slope functions.
    a,b = den@B,num@B
    coeff = [a*a-critical*(den@V@den),-2*a*b+2*critical*(den@V@num),b*b-critical*(num@V@num)]
    roots = sorted(x.real for x in np.roots(coeff) if abs(x.imag)<1e-9 and x.real>0)
    cuts = [0,*roots,float('inf')]
    return [[lo,None if np.isinf(hi) else hi] for lo,hi in zip(cuts,cuts[1:])
            if np.polyval(coeff,lo+1 if np.isinf(hi) else (lo+hi)/2)<=0]

rng=np.random.default_rng(101)
for group in range(1,4):
    r=np.array([[float(x) for x in row[4:]] for row in rows if row[group]=='1'])
    initial,final,_,n,i,h=r.T
    data=np.column_stack([np.log(initial),np.log(final),.05+n/100,np.log(i/100),np.log(h/100)])
    draws=rng.integers(len(r),size=(999,len(r)))
    for kh in [0,1]:
        level,free,errors=row_fit(data,kh)
        delta=[]
        for idx in draws:
            a,b,_=row_fit(data[idx],kh)
            delta.append(b-a)
        o=dict(level=level.tolist(),transition=free.tolist(),rmse=errors.tolist(),
               difference_ci=np.quantile(delta,[.025,.975],axis=0).tolist())
        results[f'profile{group}-{kh}']=o
        print('A',group,kh,o)
    u,y,D,k,h=data.T
    X=np.column_stack([np.ones(len(y)),k,h,np.log(D)])
    B=np.linalg.lstsq(X,y,rcond=None)[0]
    df=len(y)-4
    V=np.linalg.inv(X.T@X)*sum((y-X@B)**2)/df
    B[0]=1
    V[0,:]=V[:,0]=0
    # 2 F(2,df) critical value from its closed-form survival function.
    critical=df*(.05**(-2/df)-1)
    b=np.array([0,-1,0,-1])
    eta=projected_ratio(np.array([0,0,1,0]),b,B,V,critical)
    beta=projected_ratio(b,np.array([1,0,0,-1]),B,V,critical)
    results[f'region{group}']=dict(eta_projection=eta,beta_projection=beta,critical=critical,
        slope_order=['investment','schooling','dilution'],covariance=V[1:,1:].tolist())
    examples=[]
    for elasticity in [.5,1.,2.]:
        w=np.array([0,elasticity,1,elasticity])
        coeff=B-V@w*(w@B)/(w@V@w)
        examples.append(dict(eta=elasticity,beta=(b@coeff)/(1-coeff[3]),
                             F=(w@B)**2/(w@V@w)))
    results[f'region{group}']['profiles']=examples
    print('B',group,eta,beta,examples)
with open('results.json','w') as output:
    json.dump(results,output,indent=2)

# Fit the exact proportional-stock law in batches of country bootstrap samples.
def exact_fit(data, indices, kh, start):
    u,y,D,k,h=data[indices].transpose(2,0,1)
    X=k-np.log(D)
    Z=h-np.log(D)
    def predict(p):
        c,a=p[:,:2].T
        b=p[:,2] if kh else np.zeros_like(a)
        m=(a+b)[:,None]
        t=1-m
        # c is (1-m) times the initial log efficiency intercept.
        v=(c[:,None]+a[:,None]*X+b[:,None]*Z-t*u)/m
        q=-np.expm1(-25*D*t)
        return .5+m/t*np.logaddexp(-25*D*t,np.log(q)+v)
    p=np.tile([1.,*start],(len(indices),1))
    t=1-sum(start)
    q=-np.expm1(-25*D*t)
    p[:,0]=(t*(u+(y-u-.5)/q)-start[0]*X-(start[-1]*Z if kh else 0)).mean(1)
    eye=np.eye(p.shape[1])
    for _ in range(65):
        f=predict(p)
        e=y-u-f
        J=np.stack([(predict(p+d*1e-7)-f)/1e-7 for d in eye],axis=-1)
        JT=J.transpose(0,2,1)
        step=np.linalg.solve(JT@J+1e-7*eye,(JT@e[:,:,None]))[:,:,0]
        err=np.sum(e*e,axis=1)
        best=p.copy()
        for scale in 2.**-np.arange(12):
            trial=p+scale*step
            trial[:,1:]=np.maximum(.00001,trial[:,1:])
            trial[:,1:]/=np.maximum(1,trial[:,1:].sum(1)/.99999)[:,None]
            loss=np.sum((y-u-predict(trial))**2,axis=1)
            ok=loss<err
            best[ok]=trial[ok]
            err[ok]=loss[ok]
        if np.max(abs(best-p))<1e-7: break
        p=best
    return p[:,1:],np.sqrt(np.mean((y-u-predict(p))**2,axis=1))

rng=np.random.default_rng(101)
for group in range(1,4):
    r=np.array([[float(x) for x in row[4:]] for row in rows if row[group]=='1'])
    initial,final,_,n,i,h=r.T
    data=np.column_stack([np.log(initial),np.log(final),.05+n/100,np.log(i/100),np.log(h/100)])
    ids=np.vstack([np.arange(len(r)),rng.integers(len(r),size=(999,len(r)))])
    for kh in [0,1]:
        shares,rmse=exact_fit(data,ids,kh,results[f'profile{group}-{kh}']['transition'])
        alternate,other_rmse=exact_fit(data,ids,kh,[.5] if not kh else [.3,.3])
        better=other_rmse<rmse
        shares[better]=alternate[better]
        rmse[better]=other_rmse[better]
        X=data[ids,3:4+kh]-np.log(data[ids,2:3])
        X-=X.mean(axis=1,keepdims=True)
        slopes=(np.linalg.pinv(X)@data[ids,1:2])[:,:,0]
        level=slopes/(1+slopes.sum(1,keepdims=True))
        diff=shares-level
        results[f'exact{group}-{kh}']=dict(shares=shares[0].tolist(),rmse=rmse[0],difference=diff[0].tolist(),ci=np.quantile(diff[1:],[.025,.975],axis=0).tolist())
    V=np.array(results[f'region{group}']['covariance'])
    B=np.array(results[f'{group}-0-KH']['b'][1:])
    for profile in results[f'region{group}']['profiles']:
        eta=profile['eta']
        w=np.array([eta,1,eta])
        C=B-V@w*(w@B)/(w@V@w)
        # Ellipse for (x,z/eta) conditional on the conversion restriction.
        S=(V-np.outer(V@w,V@w)/(w@V@w))[:2,:2]/np.outer([1,eta],[1,eta])
        center=C[:2]/[1,eta]
        P=np.linalg.inv(S)
        def loss(x):
            v=x-center
            return v@P@v
        candidates=[]
        for z in [1,7/3,np.clip(center[1],1,7/3)]:
            candidates.append([max(0,center[0]-P[0,1]/P[0,0]*(z-center[1])),z])
        candidates.append([0,np.clip(center[1]+P[1,0]/P[1,1]*center[0],1,7/3)])
        profile.update(alpha=center[0]/(1+sum(center)),wage_distance=min(map(loss,candidates)))
    u,y=data[:,:2].T
    sign=(u[:,None]-u)*( (y-u)[:,None]-(y-u))
    results[f'pairs{group}']=[int(np.triu(sign>0,1).sum()),int(np.triu(u[:,None]!=u,1).sum())]
results['audit']=dict(rows=len(rows),blanks=[sum(not r[j] for r in rows) for j in range(4,10)],complete_excluded=sum(all(r[4:]) and r[1]=='0' for r in rows))
with open('results.json','w') as output:
    json.dump(results,output,indent=2)
