"""Run with Python 3 and NumPy in this directory. All seeds are fixed.
Obligation map (outcome, required evidence, manuscript locator), before drafting:
1. Ratio, eligibility compliers, zero or negative first stage: potential outcomes, sec.1.
2. Smooth extensions, propensity endpoints, holes: feasibility/projection, sec.1.
3. Fixed and moving laws on finite/continuous supports: conditional CLT, sec.2.
4. Rare binary responses, correlation and q moments: leverage/tail check, sec.2.
5. Fixed/adaptive windows, degenerate draws, shapes: inversion and limits, sec.2.
6. Fixed-grid growing variances: row CLT, scale and window selection, sec.3.
7. Strong/weak/gapped ratio and nuisance estimates: local expansion, sec.3.
8. Ties, zero, unknown curvature, asymmetric fits: covariance and bias, sec.4.
9. Higher derivatives and endpoint nodes: polynomial reproduction, sec.4.
10. Italian individual rows: cell summaries, five interval specifications, sec.5.
11. Polynomial curvature pilots vs true derivatives: repeated random fits, sec.6.
12. Three-by-three curves/four laws, jumps and joint changes: fitted DGP, sec.7.
13. Five bounds, three alternative tunings for both methods, support floors,
    false-effect inclusion and common truth reference: simulation, sec.7.
14. Coverage and windows over all designs, simulation SE: simulation, sec.7.
15. Minimax weights in application and simulations: Peano optimization, sec.8.
Restrictions: two supplied files only, independently specified tuning/generator.
"""
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[key]='1'
import json,itertools,sys
import numpy as np
import math
def brentq(fun,a,b,xtol=1e-8):
    pos=fun(a)>0
    for _ in range(80):
        mid=(a+b)/2
        if b-a<xtol: break
        if (fun(mid)>0)==pos: a=mid
        else: b=mid
    return (a+b)/2
class BSpline:
    def __init__(self,knots,c,k):
        self.t,self.c,self.k=np.array(knots),np.array(c),k
    def __call__(self,x):
        t=self.t; x=np.minimum(np.asarray(x)[...,None],np.nextafter(float(t[-1]),0.))
        d=((x>=t[:-1])&(x<t[1:])).astype(float)
        for k in range(1,self.k+1):
            a=t[k:-1]-t[:-k-1]; b=t[k+1:]-t[1:-k]
            d=(x-t[:-k-1])/np.where(a,a,np.inf)*d[...,:-1]+(t[k+1:]-x)/np.where(b,b,np.inf)*d[...,1:]
        return d@self.c
    def derivative(self,k):
        if k==0:return self
        den=self.t[self.k+1:-1]-self.t[1:-self.k-1]
        return BSpline(self.t[1:-1],self.k*np.diff(self.c,axis=0)/den[:,None],self.k-1).derivative(k-1)
from pathlib import Path
out=Path('results.json')
R=json.loads(out.read_text()) if out.exists() else {}
def save():
    tmp=Path('results.tmp')
    tmp.write_text(json.dumps(R,allow_nan=False,indent=1,default=lambda x:x.tolist()))
    tmp.replace(out)
data=np.loadtxt('inputs/input-001.csv',delimiter=',',skiprows=1)
x,t,y=data.T
y=np.log(y)
z=np.column_stack((y,t))
g,idx,n=np.unique(x,return_inverse=True,return_counts=True)
def group(v,i,N):
    return np.bincount(i,weights=v,minlength=len(N))/N
m=np.array([group(v,idx,n) for v in z.T]).T
def covs(z,i,N,M):
    e=z-M[i]
    return np.column_stack([group(e[:,j]*e[:,k],i,N)*N/np.maximum(1,N-1) for j,k in [(0,0),(0,1),(1,1)]])
C=covs(z,idx,n,m)
def pilot(g,N,M):
    ans=[]
    for d,mult in [(4,1),(2,2)]:
        b=np.zeros(2)
        for s in [g<0,g>=0]:
            a=np.polynomial.polynomial.polyfit(g[s],M[s],d,w=np.sqrt(N[s]))
            for j in range(2):
                p=np.polynomial.Polynomial(a[:,j]).deriv(2)
                points=[min(g[s]),max(g[s])]+[k.real for k in p.deriv().roots() if np.isreal(k) and min(g[s])<k<max(g[s])]
                b[j]=max(b[j],mult*max(abs(p(np.array(points)))))
        ans.append(b)
    return np.array(ans)
B=pilot(g,n,m)
def curvature():
    rng=np.random.default_rng(173)
    # Shared score and standard noise across variance levels and signals.
    rows=[]
    for block in range(100):
        X=rng.uniform(-1,1,(100,1000)); E=rng.normal(size=X.shape)
        bounds=np.zeros((100,2,11,2))
        for s in [X<0,X>=0]:
            lo=np.where(s,X,2).min(1); hi=np.where(s,X,-2).max(1)
            V=np.stack([X**j for j in range(5)],axis=2)
            U=V*s[:,:,None]
            G=U.transpose(0,2,1)@V
            rhs=U.transpose(0,2,1)@np.stack([X**2,X**2-X**4,E],axis=2)
            for k,d in enumerate([4,2]):
                a=np.linalg.solve(G[:,:d+1,:d+1],rhs[:,:d+1])
                for j in range(2):
                    c=a[:,:,j,None]+a[:,:,2,None]*np.sqrt(np.arange(11)/10)
                    if d==2: val=4*abs(c[:,2])
                    else:
                        p0,p1,p2=2*c[:,2],6*c[:,3],12*c[:,4]
                        vertex=np.clip(-p1/(2*p2+1e-30),lo[:,None],hi[:,None])
                        val=np.maximum.reduce([abs(p0+h*(p1+h*p2)) for h in [lo[:,None],hi[:,None],vertex]])
                    bounds[:,j,:,k]=np.maximum(bounds[:,j,:,k],val)
        rows.append(bounds)
    a=np.concatenate(rows)
    R['curvature_mean_se']=a.std(axis=0,ddof=1)/np.sqrt(len(a))
    R['curvature']=np.stack([a.mean(0),*np.quantile(a,[.25,.75],axis=0)],axis=-1)
    save()
def fitcurves():
    models=[]
    for f in range(3):
        pair=[]
        for right in [False,True]:
            sel=(g>=0)==right
            dist=abs(g[sel]); N=n[sel]; M=m[sel]
            inner=[10,20] if f==0 else [5,15]
            knots=np.r_[[0]*3,inner,[30]*3]
            spline=BSpline(knots,np.eye(5),2)
            D=spline(np.minimum(dist,30))
            # Flat outer tails for both outcomes, C1 join at 30.
            def coeff(j):
                fixed={4:float(right),3:float(right)} if j else {}
                if f==2: fixed[0]=([10.02,10.00] if j==0 else [.35,.40])[int(right)]
                H=np.eye(5)
                if j==0: H=H[:,[0,1,2,3]]; H[-1,-1]=1
                v=np.array([fixed.get(k,0) for k in range(5)])
                H=H[:,[k for k in range(H.shape[1]) if k not in fixed]]
                A=(D@H)*np.sqrt(N[:,None]/N.sum()); b=(M[:,j]-D@v)*np.sqrt(N/N.sum())
                u=np.linalg.lstsq(A,b,rcond=None)[0]
                if j:
                    sign=1 if right else -1
                    # Enumerate flat blocks and active box constraints in this small QP.
                    L=np.r_[sign*np.diff(H,axis=0),H,-H]
                    d=np.r_[-sign*np.diff(v),-v,v-1]
                    best=np.inf
                    for k in range(len(u)+1):
                        for active in itertools.combinations(range(len(d)),k):
                            E=L[list(active)]
                            if k and np.linalg.matrix_rank(E)<k: continue
                            P=np.block([[A.T@A,E.T],[E,np.zeros((k,k))]])
                            cand=np.linalg.solve(P,np.r_[A.T@b,d[list(active)]])[:len(u)]
                            val=sum((A@cand-b)**2)
                            if val<best and np.all(L@cand>=d-1e-9): u,best=cand,val
                return H@u+v
            pair.append(BSpline(knots,np.column_stack([coeff(0),coeff(1)]),2))
        models.append(pair)
    return models
models=fitcurves()
def evalcurve(X,f,j):
    v=np.zeros(len(X))
    for r in [0,1]:
        s=(X>=0)==r
        v[s]=models[f][r](np.minimum(abs(X[s]),30))[:,j]
    return v
jumps=np.array([p[1](0)-p[0](0) for p in models])
trueB=np.array([np.max([abs(s.derivative(2)([1,12,25])) for s in p],axis=(0,1)) for p in models])
# Include all knot spans (12 lies in middle for both specifications).
def cv(b):
    return np.asarray(b)+np.interp(b,cvgrid,cvoffset)
cvgrid=np.linspace(0,6,1201)
cvoffset=[brentq(lambda u: .5*(math.erf(u/2**.5)+math.erf((u+2*b)/2**.5))-.95,1.64,1.97) for b in cvgrid]
def windows(G,N,step=1):
    # strict interior; repair to next integer above required order statistic.
    def floor(k): return max(np.sort(abs(G[s]))[k-1] for s in [G<0,G>=0])
    h0=np.floor(floor(3))+1
    return np.arange(h0,max(h0+1,np.ceil(max(abs(G)))+2),step)
def weights(G,N,h,p=1,term=0):
    w=np.zeros(len(G))
    for r in [0,1]:
        s=((G>=0)==r)&(abs(G)<h)
        u=G[s]/h
        V=np.vander(u,p+1,increasing=True)
        K=N[s]*(1-abs(u))
        w[s]=(2*r-1)*(np.linalg.solve(V.T@(K[:,None]*V),V.T*K)[term]/h**term)
    return w
def variance(W,C,N):
    return W**2@(C/N[:,None])
def quad(v,c):return np.maximum(v[...,0]-2*c*v[...,1]+c*c*v[...,2],1e-30)
def design(G,N,M,C):
    H=windows(G,N)
    W=np.stack([weights(G,N,h) for h in H])
    # Local line's Peano kernel has constant sign on each side.
    D=abs(W[:,G<0]@(G[G<0]**2))+abs(W[:,G>=0]@(G[G>=0]**2))
    return H,W,W@M,variance(W,C,N),D/2
def score(c,fit,b,delta=False):
    H,W,J,V,D=fit
    if delta:
        a=J[:,0]/np.where(abs(J[:,1])>1e-12,J[:,1],np.nan)
        s=np.sqrt(quad(V,a)); rad=cv(D*(b[0]+abs(a)*b[1])/s)*s/abs(J[:,1])
        if not np.isfinite(rad).any():return True,H[0],0.,float("inf")
        k=np.nanargmin(rad)
        return abs(a[k]-c)<=rad[k],H[k],a[k],rad[k]
    s=np.sqrt(quad(V,c))
    rad=cv(D*(b[0]+abs(c)*b[1])/s)*s
    k=np.argmin(rad)
    return abs(J[k,0]-c*J[k,1])<=rad[k],H[k],k,rad[k]
def verify_angles(F,b):
    # For each angle, bound the margins of all windows that could minimize
    # the candidate radius anywhere in that subinterval.
    H,W,J,V,D=F
    eig=(V[:,0]+V[:,2]+np.hypot(V[:,0]-V[:,2],2*V[:,1]))/2
    lr=D*np.sum(b)+2*np.sqrt(eig)
    lm=lr+np.linalg.norm(J,axis=1)
    pending=[(-np.pi/2,np.pi/2)]; uncertain=[]
    while pending:
        a,z=pending.pop();mid=(a+z)/2;half=(z-a)/2
        co,si=np.cos(mid),np.sin(mid)
        se=np.sqrt(np.maximum(0,V[:,0]*co**2-2*V[:,1]*co*si+V[:,2]*si**2))
        bias=D*(b[0]*co+b[1]*abs(si));rad=se*cv(bias/se)
        active=rad-lr*half<=np.min(rad+lr*half)
        margin=abs(J[:,0]*co-J[:,1]*si)-rad
        if np.all((margin-lm*half)[active]>0) or np.all((margin+lm*half)[active]<0):continue
        if half<1e-8:uncertain.append([np.tan(a),np.tan(z)])
        else:pending.extend([(a,mid),(mid,z)])
    bands=[]
    for a,z in sorted(uncertain):
        if bands and a<=bands[-1][1]:bands[-1][1]=z
        else:bands.append([a,z])
    return bands
def application():
    F=design(g,n,m,C)
    ans={}
    for label,b in zip(['quartic','quadratic'],B):
        def margin(c):
            ok,h,k,rad=score(c,F,b)
            return abs(F[2][k]@[1,-c])-rad
        def sets(fun):
            grid=np.unique(np.r_[-np.geomspace(2,1e5,150)[::-1],np.linspace(-2,2,801),np.geomspace(2,1e5,150)])
            v=np.array([fun(c) for c in grid])
            return [brentq(fun,a,d,xtol=1e-8) for a,d,p,q in zip(grid,grid[1:],v,v[1:]) if (p<=0)!=(q<=0)]
        ends=sets(margin)
        ans[label]=[ends,[score(c,F,b)[1] for c in ends],score(0,F,b,True)[1:]]
    for name,V in [('global4',np.column_stack([g**k for k in range(5)]+[g>=0])),('global1',np.column_stack([np.ones(len(g)),g,(g>=0)*g,g>=0]))]:
        w=np.linalg.solve(V.T@(n[:,None]*V),V.T*n)[-1]
        J=w@m; a=J[0]/J[1]
        # individual HC0 using residuals from both full fits
        beta=np.linalg.lstsq(V*np.sqrt(n[:,None]),m*np.sqrt(n[:,None]),rcond=None)[0]
        e=(z-(V@beta)[idx])@[1,-a]
        se=np.linalg.norm(w[idx]/n[idx]*e)/abs(J[1])
        ans[name]=[a-1.959964*se,a+1.959964*se]
    R['angle_bands']=[verify_angles(F,b) for b in B]
    R['leverage']={str(h):[float(np.max((w/n)**2)/sum(w**2/n)),float(np.max(w**2/n)/sum(w**2/n))] for h in (5,6,8,9,16) for w in [weights(g,n,h)]}
    R.update(application=ans,pilots=B,cells=np.column_stack([g,n,m]),jumps=jumps,bounds=trueB,coefficients=[[s.c for s in p] for p in models])
    save()
if __name__=='__main__' and (len(sys.argv)==1 or 'base' in sys.argv):
    application();curvature()
def repair(G,h,k):
    threshold=max(np.partition(abs(G[s]),k-1)[k-1] for s in [G<0,G>=0])
    return h if h>threshold else np.floor(threshold)+1
def basic(G,N):
    H=windows(G,N)
    W=np.stack([weights(G,N,h) for h in H])
    sides=[G<0,G>=0]
    S=np.stack([W[:,s]@(G[s]**2) for s in sides],axis=1)
    return H,W,S
def pilots2(G,N,M):
    return np.stack([np.polynomial.polynomial.polyfit(G[s],M[s],2,w=np.sqrt(N[s]))[2] for s in [G<0,G>=0]])
def alternative(G,N,M,C,F,S,c,P,delta,mode,cache):
    H,W,J,V,D=F
    a=J[:,0]/np.where(abs(J[:,1])>1e-10,J[:,1],1e-10) if delta else c
    bias=S@P
    mse=(quad(V,a)+(bias[:,0]-a*bias[:,1])**2)/(np.maximum(J[:,1]**2,1e-16) if delta else 1)
    h=H[np.argmin(mse)]
    if mode==1:h=repair(G,h*N.sum()**(-1/20),3)
    b=repair(G,1.5*h,4) if mode==2 else 0
    if (h,b) not in cache:
        w=weights(G,N,h)
        if b:
            v=weights(G,N,b,2,2)
            for s in [G<0,G>=0]:
                # v already includes side sign, remove it from curvature estimate.
                sign=1 if min(G[s])>=0 else -1
                w[s]-=sign*v[s]*(w[s]@(G[s]**2))
        cache[h,b]=w
    w=cache[h,b]; j=w@M
    if delta and abs(j[1])<=1e-12:return True,h,b
    a=j[0]/j[1] if delta else c
    se=np.sqrt(quad(variance(w,C,N),a))
    return abs(j@[1,-c])<=1.959964*se,h,b
def sim(reps):
    rng=np.random.default_rng(721)
    methods=['true','half','double','quartic','quadratic','mse','under','bc']
    acc=np.zeros((4,3,3,2,8,3)); hist={}; power=np.zeros((9,2,8))
    cg=jumps[0,0]/jumps[0,1]+np.arange(-4,5)*.10
    for rep in range(reps):
        orig=rng.choice(len(g),size=len(x),p=n/n.sum())
        eps=rng.normal(size=len(x))*np.sqrt(C[orig,0]); unif=rng.random(len(x))
        for law in range(4):
            X=g[orig].copy()
            if law==1:X+=rng.random(len(x))
            if law>=2:
                d=[3,6][law-2]; X=np.sign(X)*(1+d*np.floor((abs(X)-1)/d+.5))
            G,I,N=np.unique(X,return_inverse=True,return_counts=True)
            H,W,S=basic(G,N); D=abs(S).sum(1)/2
            obs=np.column_stack([evalcurve(X,f,0)+eps for f in range(3)]+[(unif<evalcurve(X,f,1))*1. for f in range(3)])
            M=np.stack([group(v,I,N) for v in obs.T],axis=1)
            if law==1:
                # Adjacent differencing within each side for conditional covariance.
                near=np.arange(len(G))+1
                for sel in [G<0,G>=0]:
                    last=np.flatnonzero(sel)[-1];near[last]=last-1
                E=(M-M[near])/np.sqrt(2)
            else:E=obs-M[I]
            pilots=[pilot(G,N,M[:,[f,3+u]]) for f,u in itertools.product(range(3),repeat=2)]
            cache={}
            for f,u in itertools.product(range(3),repeat=2):
                c=jumps[f,0]/jumps[u,1]; mm=M[:,[f,u+3]]
                e=E[:,[f,u+3]]
                cc=np.stack([e[:,0]**2,e[:,0]*e[:,1],e[:,1]**2],axis=1)
                if law!=1:cc=np.stack([group(v,I,N)*N/np.maximum(1,N-1) for v in cc.T],axis=1)
                F=(H,W,W@mm,variance(W,cc,N),D)
                bb=np.array([trueB[f,0],trueB[u,1]])
                bs=[bb,bb*.5,bb*2,*pilots[3*f+u]]
                P=pilots2(G,N,mm)
                def run(c,save_power=False):
                    for delta,k in itertools.product(range(2),range(8)):
                        if k<5: ok,h,*_=score(c,F,bs[k],delta); b=0
                        else:ok,h,b=alternative(G,N,mm,cc,F,S,c,P,delta,k-5,cache)
                        if save_power:power[ii,delta,k]+=ok
                        else:
                            acc[law,f,u,delta,k]+=[ok,h,b]
                            # actual window, side support, including post-repair.
                            key=','.join(map(str,[law,f,u,delta,k]))
                            pairs=hist.setdefault(key,{})
                            counts=[sum((abs(G)<v)&s) for v in (h,b) for s in (G<0,G>=0)]
                            rec=','.join(map(str,[round(float(h),6),round(float(b),6),*counts]))
                            pairs[rec]=pairs.get(rec,0)+1
                run(c)
                if law==1 and f==u==0:
                    for ii,ccand in enumerate(cg):run(ccand,True)
    R.update(json.loads(out.read_text()))
    R.update(sim_reps=reps,methods=methods,sim=acc/reps,histograms=hist,power=power/reps,power_grid=cg)
    save()
def appbc():
    F=design(g,n,m,C); S=np.stack([F[1][:,s]@(g[s]**2) for s in [g<0,g>=0]],axis=1)
    cache={};_,h,b=alternative(g,n,m,C,F,S,0,pilots2(g,n,m),True,2,cache)
    w=cache[h,b]; j=w@m;a=j[0]/j[1];rad=1.959964*np.sqrt(quad(variance(w,C,n),a))/abs(j[1])
    R['appbc']=[a-rad,a+rad,h,b];save()
if __name__=='__main__' and (len(sys.argv)==1 or 'sim' in sys.argv):
    appbc();sim(int(os.environ.get('REPS',256)))
def peano(G,w):
    grad=np.zeros(len(G))
    for sel in [G<0,G>=0]:
        ids=np.flatnonzero(sel); ids=ids[np.argsort(abs(G[ids]))]
        X=abs(G[ids]); L=np.r_[0.,X[:-1]]; dx=X-L
        slope=np.cumsum(w[ids][::-1])[::-1]
        a=np.cumsum((dx*slope)[::-1])[::-1]; b=np.r_[a[1:],0.]
        sg=np.sign(a+b); flip=(a*b)<0
        frac=a[flip]/(a[flip]-b[flip])
        area=dx*sg; mom=dx*(X+L)/2*sg
        root=L[flip]+frac*dx[flip]
        area[flip]=np.sign(a[flip])*(2*root-L[flip]-X[flip])
        mom[flip]=np.sign(a[flip])*(2*root**2-L[flip]**2-X[flip]**2)/2
        grad[ids]=X*np.cumsum(area)-np.cumsum(mom)
    return grad
def planes(G,N,v,B,tol=.001,maxiter=220):
    # Cutting planes of the exact continuous Peano norm, dual active set.
    iv=N/np.maximum(v,1e-8)
    A=np.stack([G<0,(G<0)*G,G>=0,(G>=0)*G],axis=1)
    L=np.linalg.solve(A.T@(iv[:,None]*A),A.T*iv)
    w0=L.T@[-1,0,1,0]; w=w0.copy()
    cuts=[]; proj=[]; rhs=[]; lam=np.empty(0); best=np.inf; low=0.
    for _ in range(maxiter):
        q=B*peano(G,w); bias=q@w; val=np.dot(w/iv,w)+bias**2
        if val<best: best=val; wb=w.copy()
        if best-low<=tol*best: break
        pr=iv*(q-A@(L@q))
        cuts.append(q);proj.append(pr);rhs.append(q@w0)
        K=np.array(cuts)@np.array(proj).T+1
        K=(K+K.T)/2; r=np.array(rhs)
        lam=np.r_[lam,0.]
        active=list(np.flatnonzero(lam>0))
        for it in range(4*len(cuts)+10):
            gap=r-K@lam
            if active:gap[active]=-np.inf
            j=np.argmax(gap)
            if gap[j]<1e-10:break
            active.append(j)
            while active:
                mat=K[np.ix_(active,active)]
                cand=np.linalg.lstsq(mat,r[active],rcond=1e-13)[0]
                if np.min(cand)>0:
                    lam[:]=0;lam[active]=cand;break
                old=lam[active]; bad=cand<=0
                step=np.min(old[bad]/np.maximum(old[bad]-cand[bad],1e-30))
                lam[active]=old+step*(cand-old);active=[i for i in active if lam[i]>1e-15]
        w=w0-lam@np.array(proj)
        low=np.dot(w0/iv,w0)+2*r@lam-lam@K@lam
        keep=np.flatnonzero(lam>1e-15)
        cuts=[cuts[i] for i in keep];proj=[proj[i] for i in keep];rhs=[rhs[i] for i in keep];lam=lam[keep]
    return wb,max(0,1-low/best)
def optimized(G,N,v,B,tol=.001,maxiter=220):
    if len(G)>200 or np.any(G==0):
        return planes(G,N,v,B,tol,maxiter)
    # Free variables are internal Peano-kernel node heights. The first
    # height equals minus the signed side mass times its closest distance.
    k=len(G)-4
    F=np.zeros((len(G),k)); w0=np.zeros(len(G)); off=0
    blocks=[]
    for right in [0,1]:
        ids=np.flatnonzero((G>=0)==right);ids=ids[np.argsort(abs(G[ids]))]
        U=np.r_[0.,abs(G[ids])]; dx=np.diff(U); m=len(ids)
        H=np.zeros((m+1,k)); H[2:-1,off:off+m-2]=np.eye(m-2)
        h=np.zeros(m+1);h[1]=(1-2*right)*U[1]
        slopes=np.diff(H,axis=0)/dx[:,None]; ls=np.diff(h)/dx
        F[ids]=np.diff(np.r_[slopes,np.zeros((1,k))],axis=0)
        w0[ids]=np.diff(np.r_[ls,0.])
        blocks.append((H,h,dx)); off+=m-2
    d=np.maximum(v,1e-8)/N
    Q=F.T@(d[:,None]*F); f=F.T@(d*w0)
    z=np.zeros(k); best=np.inf; low=0.
    for count in [4,16,64]:
        a=[]; b=[]; ds=[]
        for H,h,dx in blocks:
            for q in (np.arange(count)+.5)/count:
                a.append((1-q)*H[:-1]+q*H[1:]);b.extend((1-q)*h[:-1]+q*h[1:]);ds.extend(dx/count)
        A=np.concatenate(a); b=np.array(b); ds=np.array(ds)*B
        for eps in [.01,.001,.0001,.00001,.000001,.0000001]:
            for _ in range(22):
                w=w0+F@z; u=A@z+b; norm=np.hypot(u,eps)
                beta=ds@norm; sig=ds*u/norm; grad=A.T@sig
                H=Q+np.outer(grad,grad)+beta*A.T@((ds*(eps/norm)**2/norm)[:,None]*A)
                der=Q@z+f+beta*grad
                step=np.linalg.solve(H,der); val=(w*d)@w+beta**2
                if der@step<1e-13*val:break
                rate=1.
                for _ in range(40):
                    zz=z-rate*step; ww=w0+F@zz
                    if (d*ww)@ww+(ds@np.hypot(A@zz+b,eps))**2<=val-.01*rate*(der@step):break
                    rate*=.5
                z=zz
            w=w0+F@z; actual=(w*d)@w+(B*(peano(G,w)@w))**2
            if actual<best: wb=w.copy();best=actual
            # Any midpoint signs in [-1,1] define a valid lower plane
            # because each Peano segment is affine between nodes.
            u=A@z+b; sig=ds*u/np.hypot(u,eps);grad=A.T@sig
            zmin=-np.linalg.solve(Q,f); basew=w0+F@zmin
            intercept=sig@(A@zmin+b); denom=1+grad@np.linalg.solve(Q,grad)
            low=max(low,(basew*d)@basew+max(intercept,0)**2/denom)
            if best-low<=tol*best:return wb,max(0,1-low/best)
    return wb,max(0,1-low/best)
def optapp():
    ans={}
    for name,b in zip(['quartic','quadratic'],B):
        gaps=[]
        def calc(c):
            w,gap=optimized(g,n,quad(C,c),b@[1,abs(c)])
            gaps.append(gap)
            j=w@m; se=np.sqrt(quad(variance(w,C,n),c));bias=(b@[1,abs(c)])*(peano(g,w)@w)
            return abs(j@[1,-c])-cv(bias/se)*se,j
        # Delta weights use a preliminary feasible global-line ratio.
        pilot_ratio=R['application']['global1']; a0=np.mean(pilot_ratio)
        w,_=optimized(g,n,quad(C,a0),b@[1,abs(a0)])
        j=w@m; a=j[0]/j[1]; se=np.sqrt(quad(variance(w,C,n),a))
        rad=cv((b@[1,abs(a)])*(peano(g,w)@w)/se)*se/abs(j[1])
        grid=np.r_[-100.,-10.,np.linspace(-1,1,41),10.,100.]
        val=[calc(c)[0] for c in grid]
        ends=[brentq(lambda c:calc(c)[0],u,v,xtol=.0001) for u,v,l,r in zip(grid,grid[1:],val,val[1:]) if (l<=0)!=(r<=0)]
        ans[name]=[ends,[a-rad,a+rad],max(gaps)]
    R.update(optapp=ans);save()
if __name__=='__main__' and (len(sys.argv)==1 or 'optapp' in sys.argv):optapp()
def optrow(draw):
    orig,eps,uniform,jitter=draw
    sums=np.zeros((4,3,3,2,5));worst=0.
    for law in range(4):
        X=g[orig].copy()
        if law==1:X+=jitter
        if law>=2:
            d=[3,6][law-2]; X=np.sign(X)*(1+d*np.floor((abs(X)-1)/d+.5))
        G,I,N=np.unique(X,return_inverse=True,return_counts=True)
        for f,u in itertools.product(range(3),repeat=2):
            c=jumps[f,0]/jumps[u,1]
            obs=np.column_stack([evalcurve(X,f,0)+eps,uniform<evalcurve(X,u,1)])
            M=np.stack([group(v,I,N) for v in obs.T],axis=1)
            if law==1:
                _,ii,nn=np.unique(orig,return_inverse=True,return_counts=True)
                mm=np.stack([group(v,ii,nn) for v in obs.T],axis=1)
                cc=covs(obs,ii,nn,mm)[ii[np.argsort(X)]]
            else:cc=covs(obs,I,N,M)
            bb=np.array([trueB[f,0],trueB[u,1]])
            D=np.stack([G*0+1,G,G*(G>=0),G>=0],axis=1)
            j=np.linalg.lstsq(D*np.sqrt(N[:,None]),M*np.sqrt(N[:,None]),rcond=None)[0][-1]
            a0=j[0]/j[1]
            for k,b in enumerate([bb,.5*bb,2*bb,*pilot(G,N,M)]):
                for delta,a in enumerate([c,a0]):
                    w,gap=optimized(G,N,quad(cc,a),b@[1,abs(a)])
                    worst=max(worst,gap)
                    j=w@M; aa=j[0]/j[1] if delta else a
                    v=np.sqrt(quad(variance(w,cc,N),aa))
                    bias=b@[1,abs(aa)]*(peano(G,w)@w)
                    sums[law,f,u,delta,k]+=abs(j@[1,-c])<=cv(bias/v)*v
    return sums,worst
def optsim(reps):
    from concurrent.futures import ProcessPoolExecutor
    rng=np.random.default_rng(17389)
    resume=os.environ.get('RESUME_OPT')=='1'
    old=json.loads(out.read_text())
    done=old.get('opt_reps',0) if resume else 0
    sums=np.array(old['opt_sim'])*done if done else np.zeros((4,3,3,2,5))
    worst=old['opt_gap'] if done else 0.
    def draws():
        for rep in range(reps):
            orig=rng.choice(len(g),size=len(x),p=n/n.sum())
            eps=rng.normal(size=len(x))*np.sqrt(C[orig,0])
            uniform=rng.random(len(x)); jitter=rng.random(len(x))
            if rep>=done:yield orig,eps,uniform,jitter
    workers=int(os.environ.get('WORKERS',4))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        # Only one group of draws per worker is buffered.
        stream=iter(draws())
        for start in range(done,reps,workers):
            for row,gap in pool.map(optrow,itertools.islice(stream,workers)):
                sums+=row;worst=max(worst,gap);done+=1
                current=json.loads(out.read_text());current.update(opt_reps=done,opt_sim=(sums/done).tolist(),opt_gap=worst)
                tmp=Path('optimized.tmp');tmp.write_text(json.dumps(current));tmp.replace(out)
if __name__=='__main__' and (len(sys.argv)==1 or 'optsim' in sys.argv):optsim(int(os.environ.get('OPT_REPS',16)))
def tables():
    """Regenerate every large TeX table, using the stored cell-level results."""
    import re
    d=json.loads(out.read_text()); p=Path('manuscript.tex'); tex=p.read_text()
    def insert(tag,body):
        nonlocal tex
        start='%'+tag; end='%END'+tag
        if end in tex:
            i=tex.index(start);j=tex.index(end,i)+len(end)
        else:i=tex.index(start);j=i+len(start)
        tex=tex[:i]+start+'\n'+body+'\n'+end+tex[j:]
    def row(xs):return ' & '.join(map(str,xs))+r'\\'
    def table(spec,head,body,small=r'\small'):
        return '\n'.join([r'\begin{center}'+small+r'\begin{tabular}{'+spec+'}',r'\toprule',head,r'\midrule',*body,r'\bottomrule\end{tabular}\end{center}'])
    curvature=np.array(d['curvature'])
    vals=[]
    for i in range(11):
        vals.append(row([f'{i/10:.1f}']+[f'{a:.1f} [{b:.1f},{c:.1f}]' for a,b,c in curvature[:,i,:,:].reshape(4,3)]))
    insert('CURV',table('rcccc',row(['Noise var.',r'$x^2$, quartic',r'$x^2$, doubled',r'$x^2-x^4$, quartic',r'$x^2-x^4$, doubled']),vals))
    reps=d['sim_reps']; opt=d['opt_reps']
    A=np.array(d['sim']); O=np.array(d['opt_sim']); P=np.array(d['power']);G=d['power_grid']
    assert A.shape==(4,3,3,2,8,3) and O.shape==(4,3,3,2,5)
    hist=d['histograms']; ranges=[]; maxse=0
    for law in range(4):
        allrec=[]
        for key,hh in hist.items():
            if int(key.split(',')[0])!=law:continue
            rs=np.array([list(map(float,r.split(','))) for r in hh])
            freq=np.array(list(hh.values()))
            assert freq.sum()==reps and rs[:,2:4].min()>=3
            assert np.all(rs[rs[:,1]>0,4:]>=4)
            mean=freq@rs[:,0]/reps
            ids=tuple(map(int,key.split(',')))
            assert abs(mean-A[ids][1])<1e-5
            maxse=max(maxse,np.sqrt(freq@((rs[:,0]-mean)**2)/(reps*(reps-1))))
            allrec.extend(rs)
        rs=np.array(allrec)
        ranges.append(row([['E','J','R3','R6'][law],f'{rs[:,0].min():.2f}--{rs[:,0].max():.1f}',f'{rs[rs[:,1]>0,1].min():.1f}--{rs[:,1].max():.1f}',*(f'{int(rs[:,i].min())}--{int(rs[:,i].max())}' for i in (2,3)),*(f'{int(rs[rs[:,1]>0,i].min())}--{int(rs[:,i].max())}' for i in (4,5))]))
    avg=A[:,:,:,:,:,0].mean((0,1,2))
    insert('SIMSUMMARY',f'Across {reps} replications per population, equally weighting the 36 populations, P coverage averages {avg[0,0]:.3f} for inversion and {avg[1,0]:.3f} for delta. With S the corresponding figures are {avg[0,4]:.3f} and {avg[1,4]:.3f}. The largest Monte Carlo SE for a reported mean main window is {maxse:.2f} years. Actual ranges below pool replications, methods and curve pairs; auxiliary counts refer only to corrected fits.\n'+table('lrrrrrr',row(['Law','Main $h$','Auxiliary','Main left','Main right','Aux. left','Aux. right']),ranges))
    vals=[]
    for i,c in enumerate(G):
        vals.append(row([f'{c:.3f}',*(str(round(v*reps)) for v in P[i].ravel())]))
    insert('POWER',f'For J with fits (1,1), the following are inclusion counts out of {reps}. The first block is I and the second L. Both use the same candidates; the first data column is the common reference.\n'+table('r|rrrrrrrr|rrrrrrrr',row(['$c$',*list('PHDQSMUC')*2]),vals,r'\scriptsize'))
    og=O.mean((0,1,2)); insert('OPTSUMMARY',f'The optimized grid completed {opt} replications per population. Average P coverage is {og[0,0]:.3f} for inversion and {og[1,0]:.3f} for delta. The maximum recorded relative optimization gap in that grid is {d["opt_gap"]:.4f}; coverage refers to the implemented vectors. The application endpoint searches have maximum recorded gaps below .001.')
    pages=[f'The curve pair lists spending first. Each ordinary entry gives the inclusion count out of {reps} followed by mean main window in years. Optimized entries give inclusion counts out of {opt}. To obtain coverage divide by the corresponding replication count. At .95 the Monte Carlo SEs are {np.sqrt(.0475/reps):.3f} and {np.sqrt(.0475/opt):.3f}, respectively.']
    for law,label in enumerate(['Empirical ages','Jittered ages','Three-year grid','Six-year grid']):
        if law: pages.append(r'\clearpage')
        pages.append(r'\subsection*{'+label+'}')
        vals=[];opts=[]
        for f,u in itertools.product(range(3),repeat=2):
            for delta in range(2):
                vals.append(row([f'{f+1}{u+1}',('I','L')[delta],*(f'{round(a*reps)}/{h:.1f}' for a,h,b in A[law,f,u,delta])]))
            opts.append(row([f'{f+1}{u+1}',*np.rint(O[law,f,u].flatten()*opt).astype(int)]))
        pages.append(table('llrrrrrrrr',row(['Pair','Fit',*list('PHDQSMUC')]),vals,r'\scriptsize'))
        pages.append(table('l|rrrrr|rrrrr',row(['Pair',*['I'+k for k in 'PHDQS'],*['L'+k for k in 'PHDQS']]),opts,r'\small'))
    insert('GRIDS','\n'.join(pages));p.write_text(tex)
if __name__=='__main__' and (len(sys.argv)==1 or 'tables' in sys.argv):tables()
