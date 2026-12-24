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
    grid = np.linspace(0,1,41)
    values = [profile(v)[0] for v in grid]
    candidates = [0.,1.]
    for j in range(1,len(grid)-1):
        if values[j] > min(values[j-1],values[j+1]):
            continue
        lo, hi = grid[j-1],grid[j+1]
        for _ in range(32):
            l, r = (2*lo+hi)/3,(lo+2*hi)/3
            if profile(l)[0] < profile(r)[0]: hi = r
            else: lo = l
        candidates.append((lo+hi)/2)
    m = min(candidates,key=lambda x:profile(x)[0])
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

def exact(data, indices, kh, start):
    # Simultaneous bounded nonlinear least squares across paired country draws.
    u,y,D,k,h = data[indices].transpose(2,0,1)
    X = k-np.log(D)
    Z = h-k
    G = y-u-.5
    def residual(p):
        m,c = p[:,:2].T[:,:,None]
        t = 1-m
        v = c+X-t/m*u
        if kh:
            v = v+p[:,2,None]*Z
        return m/t*np.log1p(-np.expm1(-25*D*t)*np.expm1(np.clip(v,-80,80)))-G
    def solve(m0):
        p = np.tile([m0,(1-m0)/m0*8-1]+([.4] if kh else []),(len(indices),1))
        damping = np.full(len(p),.01)
        eye=np.eye(p.shape[1])
        for _ in range(100):
            r=residual(p)
            J=np.stack([(residual(p+e*1e-6)-residual(p-e*1e-6))/2e-6 for e in eye],axis=2)
            JT=J.transpose(0,2,1)
            grad=(JT@r[:,:,None])[:,:,0]
            H=JT@J+damping[:,None,None]*eye
            for col,low,high in ([(0,.01,.99999),(2,0,1)] if kh else [(0,.01,.99999)]):
                active=((p[:,col]==low)&(grad[:,col]>0))|((p[:,col]==high)&(grad[:,col]<0))
                H[active,col,:]=0
                H[active,:,col]=0
                H[active,col,col]=1
                grad[active,col]=0
            trial=p-np.linalg.solve(H,grad[:,:,None])[:,:,0]
            trial[:,0]=np.clip(trial[:,0],.01,.99999)
            if kh: trial[:,2]=np.clip(trial[:,2],0,1)
            ok=(residual(trial)**2).sum(1)<(r*r).sum(1)
            p=np.where(ok[:,None],trial,p)
            damping=np.clip(damping*np.where(ok,.4,4),1e-8,1e9)
        return p,(residual(p)**2).mean(1)
    p,err=solve(start)
    alt, ae=solve(.8)
    p=np.where((ae<err)[:,None],alt,p)
    m=p[:,0]
    shares=np.column_stack([m*(1-p[:,2]),m*p[:,2]]) if kh else m[:,None]
    return shares,np.sqrt(np.minimum(err,ae))

def wage_region(slopes, covariance, df):
    # Map the joint slope ellipsoid to (physical slope, human slope, school slope).
    M=np.array([[1,0,0],[-1,0,-1],[0,1,0]])
    center=M@slopes
    cov=M@covariance@M.T
    angles=np.linspace(0,np.pi/2,50001)
    mass=np.sin(angles)**2*np.cos(angles)**(df-1)
    cdf=np.cumsum((mass[1:]+mass[:-1])/2)
    cutoff=df*np.tan(np.interp(.95*cdf[-1],cdf,angles[1:]))**2
    ix=[0,2]
    S=cov[np.ix_(ix,ix)]-np.outer(cov[ix,1],cov[ix,1])/cov[1,1]
    def slice_at(b):
        mu=center[ix]+cov[ix,1]*(b-center[1])/cov[1,1]
        budget=cutoff-(b-center[1])**2/cov[1,1]
        return mu,budget
    mu0,r0=slice_at(0)
    witness=mu0.tolist() if r0>0 and min(mu0)>0 else None
    ranges={}
    for fixed in [False,True]:
        points=[]
        for b in np.linspace(1,7/3,12001):
            mu,r=slice_at(b)
            if r<0: continue
            candidates=[]
            if not fixed:
                for j in range(2):
                    step=S[:,j]*np.sqrt(r/S[j,j])
                    candidates.extend([mu-step,mu+step])
            for j,v in ([(0,(1+b)/2)] if fixed else [(0,0),(1,0)]):
                i=1-j
                left=r-(v-mu[j])**2/S[j,j]
                if left<0: continue
                mid=mu+S[:,j]*(v-mu[j])/S[j,j]
                step=np.eye(2)[i]*np.sqrt(left*(S[i,i]-S[i,j]**2/S[j,j]))
                candidates.extend([mid-step,mid+step])
            for x,z in candidates:
                if min(x,z)>=-1e-12: points.append([z/b,x/(1+x+b)])
        ranges[str(fixed)]=[np.min(points,axis=0).tolist(),np.max(points,axis=0).tolist()] if points else None
    return dict(cutoff=cutoff,ranges=ranges,zero_human_slope_witness=witness,
                witness_stat=(center[1]**2/cov[1,1]))

rng=np.random.default_rng(101)
for group in range(1,4):
    r=np.array([[float(x) for x in row[4:]] for row in rows if row[group]=='1'])
    initial,final,_,n,i,h=r.T
    data=np.column_stack([np.log(initial),np.log(final),.05+n/100,np.log(i/100),np.log(h/100)])
    draws=rng.integers(len(r),size=(999,len(r)))
    for kh in [0,1]:
        level,free,errors=row_fit(data,kh)
        delta=[]
        levels=[]
        for idx in draws:
            a,b,_=row_fit(data[idx],kh)
            delta.append(b-a)
            levels.append(a)
        o=dict(level=level.tolist(),transition=free.tolist(),rmse=errors.tolist(),
               difference_ci=np.quantile(delta,[.025,.975],axis=0).tolist())
        indices=np.vstack([np.arange(len(r)),draws])
        shares,rmse=exact(data,indices,kh,sum(free))
        diff=shares[1:]-levels
        o['exact']=dict(shares=shares[0].tolist(),rmse=float(rmse[0]),
                        delta=(shares[0]-level).tolist(),ci=np.quantile(diff,[.025,.975],axis=0).tolist())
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
    results[f'region{group}']['wage']=wage_region(B[1:],V[1:,1:],df)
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
