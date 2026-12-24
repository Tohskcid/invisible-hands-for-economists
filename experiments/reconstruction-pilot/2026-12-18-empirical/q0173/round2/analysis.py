"""Run with Python 3, NumPy 2.x: python3 analysis.py. All paths are local."""
import json
from pathlib import Path
import numpy as np
from itertools import combinations
from math import erfc
def ndtr(x):
    return .5*np.vectorize(erfc,otypes=[float])(-x/np.sqrt(2))
def null_space(a):
    return np.linalg.svd(a,full_matrices=True)[2][np.linalg.matrix_rank(a):].T
def constrained_ls(A,y,H,g):
    best=None
    for k in range(min(len(g),A.shape[1])+1):
        for ids in combinations(range(len(g)),k):
            E=H[list(ids)]
            base=np.linalg.lstsq(E,-g[list(ids)],rcond=None)[0] if k else np.zeros(A.shape[1])
            N=null_space(E) if k else np.eye(A.shape[1])
            u=base+N@np.linalg.lstsq(A@N,y-A@base,rcond=None)[0]
            if min(H@u+g)>=-1e-8 and (best is None or np.linalg.norm(A@u-y)<best[0]):
                best=(np.linalg.norm(A@u-y),u)
    return best[1]
def dual(H,l):
    # Active-set nonnegative least squares on the dual Gram matrix.
    u=np.zeros(len(l)); free=np.zeros(len(l),bool)
    for _ in range(5*len(l)+10):
        score=l-H@u
        if np.all(free) or np.max(score[~free])<1e-10:break
        free[np.argmax(np.where(free,-np.inf,score))]=True
        for _ in range(len(l)+1):
            trial=np.zeros_like(u)
            trial[free]=np.linalg.lstsq(H[np.ix_(free,free)],l[free],rcond=1e-13)[0]
            bad=free&(trial<=0)
            if not np.any(bad):u=trial;break
            step=np.min(u[bad]/np.maximum(u[bad]-trial[bad],1e-100))
            u+=step*(trial-u); free[bad&(u<1e-13)]=False
    return u
import os
RNG=np.random.default_rng(173)
a=np.loadtxt("inputs/input-001.csv",delimiter=",",skiprows=1)
assert np.isfinite(a).all() and (a[:,2]>0).all() and np.isin(a[:,1],[0,1]).all()
raw=a[:,0]
x,ix,n=np.unique(raw,return_inverse=True,return_counts=True)
z=np.c_[np.log(a[:,2]),a[:,1]]
def group(m):
    return np.array([np.bincount(ix,weights=v)/n for v in m.T]).T
mu=group(z)
res=z-mu[ix]
V=group(np.c_[res[:,0]**2,res[:,0]*res[:,1],res[:,1]**2])*n[:,None]/(n[:,None]-1)
out=dict(N=len(a),cells=np.c_[x,n,mu,V])
def dump():
    Path('results.json').write_text(json.dumps(out,default=lambda v: v.tolist(),indent=1))
def curvature():
    # Empirical normal equations from score powers, shared random numbers across noise levels
    rng=np.random.default_rng(68)
    tab=[]
    for f in range(2):
        bags=[]
        for block in range(100):
            u=rng.uniform(-1,1,(100,1000));e=rng.normal(size=u.shape)
            vals=[]
            for sign in (-1,1):
                t=sign*u; mask=t>=0; v=np.stack([t**k for k in range(9)],axis=-1)
                gram=np.sum(v*mask[:,:,None],axis=1)
                eps=np.einsum('bij,bi->bj',v,e*mask)
                lo=np.min(np.where(mask,t,2),axis=1);hi=np.max(np.where(mask,t,0),axis=1)
                pair=[]
                for p in (2,4):
                    i=np.arange(p+1)
                    G=gram[:,i[:,None]+i]
                    b=np.linalg.solve(G,np.stack([gram[:,i+2]-f*gram[:,i+4],eps[:,i]],axis=-1))
                    c=b[:,:,0,None]+b[:,:,1,None]*np.sqrt(np.arange(11)/10)
                    if p==2: val=4*abs(c[:,2])
                    else:
                        with np.errstate(divide='ignore',invalid='ignore'):
                            vertex=np.clip(-c[:,3]/(4*c[:,4]),lo[:,None],hi[:,None])
                        vertex=np.nan_to_num(vertex)
                        val=np.maximum.reduce([abs(2*c[:,2]+6*c[:,3]*point+12*c[:,4]*point**2) for point in (lo[:,None],hi[:,None],vertex)])
                    pair.append(val)
                vals.append(pair)
            bags.append(np.maximum(*vals))
        v=np.concatenate(bags,axis=1)
        tab.append(np.stack([v.mean(axis=1),*np.quantile(v,[.25,.75],axis=1),v.std(axis=1)/100],axis=-1))
    return np.array(tab)
def polybounds(x,n,mu):
    ans=[]
    for deg in (4,2):
        vals=[]
        for s in (-1,1):
            ok=(x>=0)==(s==1); t=s*x[ok];b=np.polynomial.polynomial.polyfit(t,mu[ok],deg,w=np.sqrt(n[ok]))
            if deg==2: val=4*abs(b[2])
            else:
                v=np.clip(-b[3]/(4*b[4]+1e-100),min(t),max(t))
                val=np.maximum.reduce([abs(2*b[2]+6*b[3]*y+12*b[4]*y*y) for y in (min(t),max(t),v)])
            vals.append(val)
        ans.append(np.max(vals,axis=0))
    return np.array(ans)
def fits():
    models=[]
    for j in range(3):
        knots=([10,20,30] if j==0 else [5,15,30])
        sides=[]
        for s in (-1,1):
            ok=(x>=0)==(s==1); t=abs(x[ok]); D=basis(t,knots); W=np.sqrt(n[ok]); co=[]
            for k in range(2):
                target=mu[ok,k]; b=np.linalg.lstsq(D*W[:,None],target*W,rcond=None)[0]
                # flat propensity beyond 30, fixed third intercept from nearest cell
                equal=[]; rhs=[]
                if j==2: equal.append(basis(np.array([0]),knots)[0]);rhs.append(target[t.argmin()])
                if k==1:
                    equal.extend([basis(np.array([30]),knots)[0],slope(30,knots),np.r_[0,0,1,np.ones(3)]])
                    rhs.extend([int(s==1),0,0])
                if equal:
                    E=np.array(equal); b0=np.linalg.lstsq(E,rhs,rcond=None)[0]; N=null_space(E)
                    A=(D@N)*W[:,None]; y=(target-D@b0)*W
                    u=np.linalg.lstsq(A,y,rcond=None)[0]
                    if k==1:
                        G=np.stack([s*slope(v,knots) for v in [0,*knots[:-1]]]+[s*basis(np.array([0]),knots)[0]])
                        g=G@b0; g[-1]+=int(s==-1)
                        H=G@N
                        u=constrained_ls(A,y,H,g);assert min(g+H@u)>-1e-6
                    b=b0+N@u
                co.append(b)
            sides.append(np.array(co).T)
        models.append((knots,sides))
    return models
def basis(t,knots):
    t=np.asarray(t)/30
    return np.stack([np.ones_like(t),t,t*t,*[np.maximum(t-k/30,0)**2 for k in knots]],axis=-1)
def slope(t,knots):return np.array([0,1,2*t/30,*[2*max(t-k,0)/30 for k in knots]])
def evaluate(model,x,k):
    knots,sides=model
    return np.where(x>=0,basis(abs(x),knots)@sides[1][:,k],basis(abs(x),knots)@sides[0][:,k])
def mat(x,n,h,p=1):
    w=np.zeros(len(x))
    for s in (-1,1):
        ok=((x>=0)==(s==1))&(abs(x)<h); t=x[ok]/h
        D=np.vander(t,p+1,increasing=True); v=n[ok]*(1-abs(t))
        w[ok]=np.linalg.solve((D.T*v)@D,np.eye(p+1)[0])@D.T*v*s
    return w
def geo(x,n):
    d=max(np.sort(abs(x[x<0]))[2],np.sort(x[x>=0])[2])
    hs=np.unique(np.maximum(d+.01,np.geomspace(1.5,max(4,max(abs(x))+1),25)))
    W=np.stack([mat(x,n,h) for h in hs])
    return hs,W,abs(W@(np.sign(np.where(x==0,1,x))*x*x))/2
def critical(b,s):
    # quantile of |N(b,s^2)|; extreme noncentrality is effectively one-sided
    lo=b.copy() if isinstance(b,np.ndarray) else b
    hi=b+1.96*s
    for _ in range(21):
        m=(lo+hi)/2
        ok=ndtr((m-b)/np.maximum(s,1e-100))-ndtr((-m-b)/np.maximum(s,1e-100))>=.95
        hi=np.where(ok,m,hi);lo=np.where(ok,lo,m)
    return hi
def globals_():
    ans=[]
    for D in (np.column_stack([np.ones(len(x)),x>=0,*[(x/50)**k for k in range(1,5)]]),np.c_[np.ones(len(x)),x>=0,x/50,x/50*(x>=0)]):
        w=np.linalg.solve((D.T*n)@D,np.eye(D.shape[1])[1])@D.T*n
        jumps=w@mu;c=jumps[0]/jumps[1]; rr=z[:,0]-c*z[:,1];beta=np.linalg.lstsq(D[ix],rr,rcond=None)[0]
        se=np.linalg.norm((rr-D[ix]@beta)*(w/n)[ix])/abs(jumps[1]);ans.append([*jumps,c,c-1.96*se,c+1.96*se])
    return ans
def window(x,n,h,k):
    return max(h,max(np.sort(abs(x[x<0]))[k-1],np.sort(x[x>=0])[k-1])+.01)
def compare(x,n,m,V,bounds,cs,details=False):
    hs,W,L=geo(x,n);J=W@m;S=(W**2)@(V/n[:,None])
    # pilot ratio from middle window; all slopes and SE use same design
    ip=len(hs)//2;c0=J[ip,0]/(J[ip,1]+1e-15)
    results=[]; stats=[]
    for B in bounds:
        def pick(c):return np.argmin((L*(B[0]+abs(c)*B[1]))**2+S[:,0]-2*c*S[:,1]+c*c*S[:,2])
        def calc(c,i,bias,w=None):
            j=J[i] if w is None else w@m
            v=S[i] if w is None else (w*w)@(V/n[:,None])
            return abs(j[0]-c*j[1])<=critical(bias,np.sqrt(np.maximum(0,v[0]-2*c*v[1]+c*c*v[2])))
        def linear(w,b):
            j=w@m;r=j[0]/(j[1]+1e-15);s2=(w*w)@(V/n[:,None]);sd=np.sqrt(max(0,s2@[1,-2*r,r*r]));rad=critical(b,sd)/max(1e-15,abs(j[1]))
            return (abs(r-cs)<=rad),[r-rad,r+rad]
        # vectorize inversion over candidate effects
        beta=B[0]+abs(cs)*B[1];vm=S[:,0,None]-2*S[:,1,None]*cs+S[:,2,None]*cs**2
        ids=np.argmin((L[:,None]*beta)**2+vm,axis=0)
        b=L[ids]*beta;v=np.sqrt(np.maximum(0,vm[ids,np.arange(len(cs))]))
        test=abs(J[ids,0]-cs*J[ids,1])<=critical(b,v)
        i=pick(c0);r=J[i,0]/(J[i,1]+1e-15)
        lin,ci=linear(W[i],L[i]*(B[0]+abs(r)*B[1]))
        results.append([test,lin]);stats.append([hs[ids[0]],hs[i],*ci])
    # non-bias-aware variants at a pilot curvature estimate
    B=bounds[-1]
    def aux(c,mode):
        i=np.argmin((L*(B[0]+abs(c)*B[1]))**2+S[:,0]-2*c*S[:,1]+c*c*S[:,2])
        h=window(x,n,hs[i]*(n.sum()**(-.05) if mode==1 else 1),3)
        g=window(x,n,1.5*h,4);w=mat(x,n,h)
        if mode==2:
            for s in (-1,1):
                ok=((x>=0)==(s==1))&(abs(x)<g)
                t=x[ok]/g;D=np.vander(t,3,increasing=True);v=n[ok]*(1-abs(t))
                same=(x>=0)==(s==1)
                w[ok]-=(w[same]@(x[same]/g)**2)*(np.linalg.solve((D.T*v)@D,[0,0,1])@D.T*v)
        return w,[h,g,*[np.sum(((x>=0)==side)&(abs(x)<v)) for v in (h,g) for side in (False,True)]]
    for mode in range(3):
        cache={};test=[];ws=[]
        for c in cs:
            i=np.argmin((L*(B[0]+abs(c)*B[1]))**2+S[:,0]-2*c*S[:,1]+c*c*S[:,2])
            if i not in cache:cache[i]=aux(c,mode)
            w,ss=cache[i];ws.append(ss);j=w@m;v=(w*w)@(V/n[:,None]);test.append(abs(j[0]-c*j[1])<=1.959964*np.sqrt(max(0,v@[1,-2*c,c*c])))
        w,ss=aux(c0,mode);lin,ci=linear(w,0);results.append([test,lin]);stats.append([ws[0][0],ss[0],*ci,ws[0],ss])
    return np.asarray(results),stats
def optimum(x,n,v,B):
    # Cutting planes of the exact Peano norm. Project out reproduction constraints.
    # A positive numerical variance floor only enters weight choice.
    inv=n/np.maximum(v,1e-6); design=np.c_[x<0,(x<0)*x,x>=0,(x>=0)*x]
    A=design.T*inv; M=np.linalg.inv(A@design);w0=A.T@(M@[-1,0,1,0])
    def proj(g):return inv*g-A.T@(M@(A@g))
    sides=[np.flatnonzero((x>=0)==s)[np.argsort(abs(x[(x>=0)==s]))] for s in [False,True]]
    def grad(w):
        g=np.zeros_like(x)
        for idx in sides:
            t=np.r_[0,abs(x[idx])];d=np.diff(t);wx=w[idx]
            k=np.r_[np.cumsum((wx*t[1:])[::-1])[::-1]-t[:-1]*np.cumsum(wx[::-1])[::-1],0]
            # integrals of sign(K) and u sign(K), for gradient at each node
            a=k[:-1];b=k[1:];f=np.where(a*b<0,abs(a)/(abs(a)+abs(b)+1e-300),1.)
            sg=np.where(a!=0,np.sign(a),np.sign(b));I=d*sg*(2*f-1);J=t[:-1]*I+d*d*sg*(f*f-.5)
            g[idx]=t[1:]*np.cumsum(I)-np.cumsum(J)
        return g*B
    w=w0.copy();G=[];P=[];bias=0.;err=np.inf
    for _ in range(60):
        g=grad(w);bound=g@w; err=max(0,bound-bias)
        if err<2e-6:break
        G.append(g);P.append(proj(g));H=np.array(G)@np.array(P).T+1;l=np.array(G)@w0
        scale=max(np.max(abs(l)),1e-10)
        lam=dual(H,l);w=w0-lam@np.array(P);bias=sum(lam)
        # Drop inactive cuts
        active=lam>1e-13
        G=[v for v,b in zip(G,active) if b];P=[v for v,b in zip(P,active) if b];lam=lam[active]
    bound=max(0,grad(w)@w)
    return w,bound/max(B,1e-30),max(0,bound-bias)
def optcompare(x,n,m,V,B,c,pilot):
    r=[];errs=[]
    for i,t in enumerate([c,pilot]):
        vv=V@[1,-2*t,t*t];w,l,e=optimum(x,n,vv,B@[1,abs(t)])
        j=w@m;v=(w*w)@(V/n[:,None]);u=t if i==0 else j[0]/(j[1]+1e-15)
        sd=np.sqrt(max(0,v@[1,-2*u,u*u]));rad=critical(l*(B@[1,abs(u)]),sd)
        r.append(abs(j[0]-c*j[1])<=rad);errs.append(e)
    return r,errs
def ranges(cs,mask):
    on=np.flatnonzero(mask)
    return [[cs[g[0]],cs[g[-1]]] for g in np.split(on,np.flatnonzero(np.diff(on)>1)+1) if len(g)]
def paired(model,B,c,dependent=False):
    from statistics import NormalDist
    normal=NormalDist()
    prob=np.clip(evaluate(model,x,1),0,1)
    threshold=np.array([normal.inv_cdf(float(t)) if 0<t<1 else (-np.inf if t==0 else np.inf) for t in prob])
    limit=np.sqrt(V[:,0]/(2*np.pi))*np.exp(-threshold**2/2)
    cov=np.clip(V[:,1],-limit,limit) if dependent else np.zeros_like(limit)
    mixed_radius=None
    rng=np.random.default_rng(624)
    decisions=[]
    example=None
    sparse=[]
    for rep in range(1024):
        ids=rng.choice(len(x),1000,p=n/n.sum())
        cells,inv,ns=np.unique(ids,return_inverse=True,return_counts=True)
        xx=x[cells]; p=np.clip(evaluate(model,xx,1),0,1)
        noise=rng.normal(size=len(ids))
        y=evaluate(model,xx,0)[inv]+np.sqrt(V[ids,0])*noise
        t=(rng.random(len(ids))<p[inv]).astype(float)
        m=np.stack([np.bincount(inv,weights=v)/ns for v in (y,t)],axis=1)
        if dependent:
            mix=np.divide(abs(cov),limit,out=np.zeros_like(limit),where=limit>0)
            aligned=np.where(cov[ids]<0,noise,-noise)<threshold[ids]
            t=np.where(rng.random(len(ids))<mix[ids],aligned,t).astype(float)
        dy=y-m[inv,0];dt=t-m[inv,1]
        est=np.stack([np.bincount(inv,weights=v)/np.maximum(1,ns-1) for v in (dy**2,dy*dt,dt**2)],axis=1)
        # Borrow the closest replicated same-side covariance for singleton cells.
        for i in np.flatnonzero(ns==1):
            pool=np.flatnonzero((ns>1)&((xx>=0)==(xx[i]>=0)))
            est[i]=est[pool[np.argmin(abs(xx[pool]-xx[i]))]]
        sparse.append([sum(ns==1),sum((ns>1)&(est[:,2]==0))])
        h,w,L=geo(xx,ns);J=w@m;pilot=J[len(h)//2,0]/J[len(h)//2,1]
        matrices=[w**2@(v/ns[:,None]) for v in (np.c_[V[cells,0],cov[cells],p*(1-p)],est)]
        row=[];detail=[]
        for method,u in enumerate([c,pilot]):
            seq=[]; records=[]
            for select,scale in [(0,0),(0,1),(1,1)]:
                idx=np.argmin((L*(B@[1,abs(u)]))**2+matrices[select]@[1,-2*u,u*u])
                jy,jt=J[idx];r=jy/jt if method else c
                v=matrices[scale][idx];bias=L[idx]*(B@[1,abs(r)])
                rad=critical(bias,np.sqrt(max(0,v@[1,-2*r,r*r])))
                if rep==106 and method==0 and (select,scale)==(0,1):
                    diag=matrices[0][idx]
                    mixed_radius=float(critical(bias,np.sqrt(diag[0]+r*r*diag[2]-2*r*v[1])))
                seq.append(bool(abs(jy-c*jt)<=rad))
                records.append([h[idx],jy,jt,-2*r*v[1],sum((xx<0)&(abs(xx)<h[idx])),sum((xx>=0)&(abs(xx)<h[idx])),float(rad)])
            row.append(seq);detail.append(records)
        if example is None and any(len(set(s))>1 for s in row):
            example=dict(rep=rep+1,pilot=pilot,decisions=row,records=detail)
        decisions.append(row)
    direct=[]
    for seq in np.array(decisions).transpose(1,0,2):
        d=seq[:,-1].astype(int)-seq[:,0]
        direct.append([int(sum(d==1)),int(sum(d==-1)),*(d.mean()+np.array([-1,1])*1.96*d.std(ddof=1)/np.sqrt(len(d)))])
    return dict(direct=direct, mixed_radius=mixed_radius, covariance=cov,attainable=limit,R=len(decisions),truth=c,B=B,accepted=np.sum(decisions,axis=0),
                transitions=[[[int(np.sum((u==a)&(v==b))) for a,b in [(0,1),(1,0)]]
                for u,v in zip(s.T,s.T[1:])] for s in np.array(decisions).transpose(1,0,2)],
                example=example,sparse_means=np.mean(sparse,axis=0))

def gap(model,B,jump):
    centers=[]
    for k in (0,1):
        def intercept(s):
            v=evaluate(model,s*np.array([1.,2.]),k)
            return 2*v[0]-v[1]
        centers.append(intercept(1)-intercept(-1))
    return dict(bounds=2*B,outer=np.stack([centers-4*B,centers+4*B],axis=1),
                inner=np.stack([jump-B/6,jump+B/6],axis=1))

def coarse_gap(model,B):
    # A linear curvature on each unit interval, joined to the smoothed
    # spline at 31 with zero curvature and its original value and slope.
    nodes=np.array([0,1,7,13,19,25])
    H=np.zeros((len(nodes),32))
    for row,u in enumerate(nodes):
        for k in range(u,31):
            H[row,k]+=(k-u)/2+1/6
            H[row,k+1]+=(k-u)/2+1/3
    H=H[:,:31]
    P=np.linalg.pinv(H)
    witnesses=[]
    for side in [-1,1]:
        coef=model[1][int(side>0)][:,0]
        endpoint=evaluate(model,side*31.,0)
        derivative=slope(31,model[0])@coef/30
        target=np.r_[9.827,evaluate(model,side*nodes[1:],0)]-endpoint-(nodes-31)*derivative
        v=np.zeros(31)
        for _ in range(10000):
            w=np.clip(v,-B[0],B[0])
            corrected=w+P@(target-H@w)
            if max(abs(corrected))<B[0]:break
            v+=P@(target-H@(2*w-v))+w-v
        assert max(abs(corrected))<B[0] and max(abs(H@corrected-target))<1e-10
        witnesses.append(corrected)
    center=(7*(evaluate(model,1.,1)-evaluate(model,-1.,1))-(evaluate(model,7.,1)-evaluate(model,-7.,1)))/6
    return dict(intercept=9.827,curvatures=witnesses,treatment_outer=center+np.array([-7,7])*B[1])

def main():
    models=fits();out['coefficients']=models
    jumps=np.array([s[1][0]-s[0][0] for _,s in models]);out['jumps']=jumps
    CB=np.array([np.max([np.abs(2*np.cumsum(b[2:],axis=0)/900) for b in sides],axis=(0,1)) for _,sides in models]);out['B']=CB
    out['coarse_gap']=coarse_gap(models[1],2*CB[1])
    out['gap']=gap(models[1],CB[1],jumps[1])
    out['paired']=paired(models[1],2*CB[1],jumps[1,0]/jumps[1,1])
    out['dependent']=paired(models[1],2*CB[1],jumps[1,0]/jumps[1,1],True)
    pol=polybounds(x,n,mu);out['application_bounds']=pol;out['global']=globals_()
    cs=np.arange(-1000,1001)/1000
    acc,st=compare(x,n,mu,V,pol,cs);out['application']=[[ranges(cs,r[0]),s[2:4]] for r,s in zip(acc,st)]
    out['application_aux']=st[-3:]
    hs,W,L=geo(x,n);pilot=(W[len(hs)//2]@mu);pilot=pilot[0]/pilot[1]
    opt=[]
    for B in pol:
        w,l,e=optimum(x,n,V@[1,-2*pilot,pilot**2],B@[1,abs(pilot)])
        j=w@mu;v=(w*w)@(V/n[:,None]);r=j[0]/j[1]
        rad=critical(l*(B@[1,abs(r)]),np.sqrt(v@[1,-2*r,r*r]))/abs(j[1])
        test=abs(j[0]-cs*j[1])<=critical(l*(B[0]+abs(cs)*B[1]),np.sqrt(v[0]-2*cs*v[1]+cs**2*v[2]))
        opt.append([ranges(cs,test),r-rad,r+rad,e])
        tail_margin=abs(j[1])-l*B[1]-1.96*np.sqrt(v[2])-abs(j[0])-l*B[0]-1.96*np.sqrt(v[0])
        # Normalize the contrast by 1+|c| to keep extreme candidates well scaled.
        def candidate(c):
            a=1/(1+abs(c)); b=c*a
            coeff=np.array([a*a,-2*a*b,b*b])
            w,l,e=optimum(x,n,V@coeff,a*B[0]+abs(b)*B[1])
            j=w@mu; sd=np.sqrt((w*w)@((V@coeff)/n))
            return bool(abs(a*j[0]-b*j[1])<=critical(l*(a*B[0]+abs(b)*B[1]),sd))
        grid=np.arange(-100,101)/100
        tails=np.r_[-np.geomspace(1,1e8,41),np.geomspace(1,1e8,41)]
        opt[-1].extend([tail_margin,ranges(grid,[candidate(c) for c in grid]),tails[[candidate(c) for c in tails]]])
    out['opt_app']=opt
    out['curvature']=curvature()
    from concurrent.futures import ProcessPoolExecutor
    reps=int(os.getenv('LOCAL_REPS','192'));oreps=int(os.getenv('OPT_REPS','32'))
    tasks=[(i,j,law,models,jumps,CB,reps,oreps) for i in range(3) for j in range(3) for law in range(4)]
    with ProcessPoolExecutor(6) as pool:
        out['simulation']=list(pool.map(population,tasks))
    out["diagnostics"]=diagnostics()
    dump()
def population(args):
    i,j,law,models,jumps,CB,reps,oreps=args
    RNG=np.random.default_rng(173+100*i+10*j+law)
    N=1000
    truth=jumps[i,0]/jumps[j,1];C=np.array([CB[i,0],CB[j,1]])
    candidates=truth+np.array([0,-1,-.5,-.25,.25,.5,1]) if (i,j,law)==(0,0,1) else np.array([truth])
    counts=np.zeros((8,2,len(candidates)));win=np.zeros((8,2));oc=np.zeros((5,2));err=0.;support=[];main_info=[]
    for rep in range(max(reps,oreps)):
        orig=RNG.choice(len(x),N,p=n/n.sum());score=x[orig].copy()
        if law==1:score+=RNG.random(N)
        if law>=2:
            d=(3,6)[law-2];score=np.sign(score)*(1+d*np.floor((abs(score)-1)/d+.5))
        xs,inv,ns=np.unique(score,return_inverse=True,return_counts=True)
        my=evaluate(models[i],xs,0);pt=np.clip(evaluate(models[j],xs,1),0,1)
        y=my[inv]+np.sqrt(V[orig,0])*RNG.normal(size=N);t=RNG.random(N)<pt[inv]
        m=np.stack([np.bincount(inv,weights=v)/ns for v in (y,t)],axis=1)
        # Known generator variances at generating scores, averaged over coincident draws.
        var=np.c_[np.bincount(inv,weights=V[orig,0])/ns,np.zeros(len(xs)),pt*(1-pt)]
        Bs=np.vstack([C,.5*C,2*C,polybounds(xs,ns,m)])
        if rep<reps:
            ac,st=compare(xs,ns,m,var,Bs,candidates);counts+=ac;win+=np.array([row[:2] for row in st]);support.append([row[4:] for row in st[-3:]]);main_info.append([[[h,int(np.sum((xs<0)&(abs(xs)<h))),int(np.sum((xs>=0)&(abs(xs)<h)))] for h in row[:2]] for row in st[:5]])
        if rep<oreps:
            hs,W,_=geo(xs,ns);jj=W[len(W)//2]@m;pilot=jj[0]/(jj[1]+1e-15)
            for b,B in enumerate(Bs):
                v,ee=optcompare(xs,ns,m,var,B,truth,pilot);oc[b]+=v;err=max(err,*ee)
    return dict(pair=[i+1,j+1],law=law,candidates=candidates,local=counts/reps,h=win/reps,optimized=oc/oreps,local_R=reps,opt_R=oreps,max_cut_gap=err,aux_windows_counts=support,main_windows_counts=main_info)

def numerical_tables(j):
    """Render all survey simulation cells. Coverage in percent, windows in years."""
    sim=j['simulation']
    labels=['E','J','3','6']
    tex=[r'\def\populationrows{%']
    def pairs(row,fmt):
        return '&'.join('/'.join(format(float(x),fmt) for x in pair) for pair in row)
    for population in sim:
        i,k=population['pair'];label=f'{i}{k}-{labels[population["law"]]}'
        cov=np.asarray(population['local'])[:,:,0]*100
        tex.append(r'\pop{'+label+'}{'+pairs(cov,'.0f')+'}{'+pairs(population['h'],'.1f')+'}{'+pairs(np.array(population['optimized'])*100,'.0f')+'}%')
    tex.append('}')
    for index,title in enumerate(['Local coverage in percent','Average local window in years','Optimized coverage in percent']):
        arg=index+2;opt=index==2
        tex.extend([r'\begin{table}[p]\centering\small',r'\caption{'+title+r'. Entries give inversion/linearization.}',
                    r'\def\pop#1#2#3#4{#1&#'+str(arg)+r'\\}',
                    r'\begin{tabular}{l*{'+('5' if opt else '8')+r'}{c}}\toprule',
                    r'Pair-law&True&Half&Double&Quartic&Twice quad.'+('' if opt else r'&Ignore&Shrink&Correct')+r'\\\midrule',
                    r'\populationrows\bottomrule\end{tabular}\end{table}'])
    return '\n'.join(tex)

def diagnostics():
    years=abs(raw)<=5
    t=raw[years]/5
    z5=z[years]
    common=[]
    for D in [np.c_[np.ones(len(t)),t>=0],
              np.column_stack([np.ones(len(t)),t>=0,*[t**k for k in range(1,5)]]),
              np.c_[np.ones(len(t)),t>=0,t,t*(t>=0)]]:
        b=np.linalg.lstsq(D,z5,rcond=None)[0]
        j=b[1]; r=j[0]/j[1];u=(z5-D@b)@[1,-r]
        w=np.linalg.solve(D.T@D,np.eye(D.shape[1])[1])@D.T
        common.append([*j,r,np.linalg.norm(w*u)/abs(j[1])])
    opt=[]
    hs,W,L=geo(x,n);v=W**2@(V/n[:,None]);j=W@mu
    for B in polybounds(x,n,mu):
        i=np.argmin(L**2*B[0]**2+v[:,0]);h=hs[i];w=W[i]
        tails=[]
        for sign in [-1,1]:
            Q=np.c_[L**2*B[1]**2+v[:,2],2*L**2*B[0]*B[1]-2*sign*v[:,1],L**2*B[0]**2+v[:,0]]
            roots=[1.]
            for k in range(len(Q)):
                for q in Q[:k]:
                    roots.extend(t.real for t in np.roots(Q[k]-q) if abs(t.imag)<1e-10 and t.real>1)
            roots=np.sort(roots);ts=np.r_[(roots[1:]+roots[:-1])/2,roots[-1]+1,roots]
            ids=np.unique(np.argmin(Q@np.stack([ts**2,ts,np.ones_like(ts)]),axis=0))
            assert np.all(abs(j[ids,1])-L[ids]*B[1]-1.96*np.sqrt(v[ids,2])>abs(j[ids,0])+L[ids]*B[0]+1.96*np.sqrt(v[ids,0]))
            tails.append(hs[ids])
        opt.append(dict(h=h,positive_n=sum(n[abs(x)<h]),jumps=j[i],se=np.sqrt(v[i,[0,2]]),
                        max_leverage=np.max((w/n)**2)/np.sum(w*w/n),
                        max_variance_share=np.max((w/n)**2*V[:,0])/v[i,0],tail_windows=tails))
    diff=np.diff(mu[abs(x)==1],axis=0)[0]; ratio=diff[0]/diff[1]
    var=(V/n[:,None])[abs(x)==1].sum(0)
    return dict(common_five=common,adjacent_quantiles=[np.quantile(z[raw==t,0],[.25,.5,.75]) for t in [-1,1]],
                adjacent_ratio=ratio,adjacent_se=np.sqrt(var@[1,-2*ratio,ratio**2])/abs(diff[1]),local_null_zero=opt)

if __name__=='__main__':
    main()
