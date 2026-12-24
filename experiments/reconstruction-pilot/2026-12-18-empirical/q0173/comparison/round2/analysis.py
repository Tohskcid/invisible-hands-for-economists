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
def fits(contrast_scale=1.):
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
                if j==2: equal.append(basis(np.array([0]),knots)[0]);anchor=target[t.argmin()]
                if j==2:
                    if k==1:
                        adjacent=mu[np.abs(x)==1,1]
                        anchor=adjacent.mean()+s*contrast_scale*np.diff(adjacent)[0]/2
                    rhs.append(anchor)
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
def compare(x,n,m,V,bounds,cs,signed=False):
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
    if signed:
        signed_bias=np.zeros_like(J)
        for side in (False, True):
            mask=(x>=0)==side
            q=np.polynomial.polynomial.polyfit(x[mask],m[mask],2,w=np.sqrt(n[mask]))[2]
            signed_bias+=(W[:,mask]@x[mask]**2)[:,None]*q
    def select(c):
        bias=signed_bias@[1,-c] if signed else L*(B[0]+abs(c)*B[1])
        return np.argmin(bias**2+S[:,0]-2*c*S[:,1]+c*c*S[:,2])
    def aux(c,mode):
        i=select(c)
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
            i=select(c)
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
    capped=False
    for _ in range(60):
        g=grad(w);bound=g@w; err=max(0,bound-bias)
        if err<2e-6:break
        G.append(g);P.append(proj(g));H=np.array(G)@np.array(P).T+1;l=np.array(G)@w0
        scale=max(np.max(abs(l)),1e-10)
        lam=dual(H,l);w=w0-lam@np.array(P);bias=sum(lam)
        # Drop inactive cuts
        active=lam>1e-13
        G=[v for v,b in zip(G,active) if b];P=[v for v,b in zip(P,active) if b];lam=lam[active]
    else:
        capped=True
    value=max(0,grad(w)@w)
    return w,value/max(B,1e-30),max(0,value-bias),capped

def optcompare(x,n,m,V,B,c,pilot):
    r=[];errs=[]
    for i,t in enumerate([c,pilot]):
        vv=V@[1,-2*t,t*t];w,l,e,cap=optimum(x,n,vv,B@[1,abs(t)])
        j=w@m;v=(w*w)@(V/n[:,None]);u=t if i==0 else j[0]/(j[1]+1e-15)
        sd=np.sqrt(max(0,v@[1,-2*u,u*u]));rad=critical(l*(B@[1,abs(u)]),sd)
        r.append(abs(j[0]-c*j[1])<=rad);errs.append((e,cap))
    return r,errs
def ranges(cs,mask):
    on=np.flatnonzero(mask)
    return [[cs[g[0]],cs[g[-1]]] for g in np.split(on,np.flatnonzero(np.diff(on)>1)+1) if len(g)]
def candidate_fit(args):
    c,B=args
    w,l,e,cap=optimum(x,n,V@[1,-2*c,c*c],B@[1,abs(c)])
    sd=np.sqrt((w*w)@((V@[1,-2*c,c*c])/n))
    return bool(abs(w@(mu@[1,-c]))<=critical(l*(B@[1,abs(c)]),sd)),e,cap

def node_check(model,B):
    rows=[]
    for t in [2,7]:
        # Affine extrapolation through outward distances 1 and t.
        y=evaluate(model,np.array([-1,-t,1,t]),0)
        center=(t*(y[2]-y[0])-(y[3]-y[1]))/(t-1)
        rows.append([t,center,center-B*t,center+B*t])
    return rows

def main():
    models=fits();out['coefficients']=models
    jumps=np.array([s[1][0]-s[0][0] for _,s in models]);out['jumps']=jumps
    CB=np.array([np.max([np.abs(2*np.cumsum(b[2:],axis=0)/900) for b in sides],axis=(0,1)) for _,sides in models]);out['B']=CB
    pol=polybounds(x,n,mu);out['application_bounds']=pol;out['global']=globals_()
    cs=np.arange(-1000,1001)/1000
    acc,st=compare(x,n,mu,V,pol,cs);out['application']=[[ranges(cs,r[0]),s[2:4]] for r,s in zip(acc,st)]
    point,ps=compare(x,n,mu,V,pol,cs,signed=True)
    out['point_app']=[[ranges(cs,r[0]),s[2:4]] for r,s in zip(point[-3:],ps[-3:])]
    out['application_aux']=st[-3:]
    hs,W,L=geo(x,n);pilot=(W[len(hs)//2]@mu);pilot=pilot[0]/pilot[1]
    opt=[]
    for B in pol:
        w,l,e,cap=optimum(x,n,V@[1,-2*pilot,pilot**2],B@[1,abs(pilot)])
        j=w@mu;v=(w*w)@(V/n[:,None]);r=j[0]/j[1]
        rad=critical(l*(B@[1,abs(r)]),np.sqrt(v@[1,-2*r,r*r]))/abs(j[1])
        test=abs(j[0]-cs*j[1])<=critical(l*(B[0]+abs(cs)*B[1]),np.sqrt(v[0]-2*cs*v[1]+cs**2*v[2]))
        opt.append([ranges(cs,test),r-rad,r+rad,e,cap])
    out['opt_app']=opt
    out['node_check']=node_check(models[2],CB[2,0])
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(6) as pool:
        rows=[]
        for B in pol:
            a1=list(pool.map(candidate_fit,[(c,B) for c in cs],chunksize=16))
            rows.append(dict(runs=ranges(cs,[r[0] for r in a1]),max_gap=max(r[1] for r in a1),capped=[float(c) for c,r in zip(cs,a1) if r[2]]))
        out['candidate_application']=rows
    out['curvature']=curvature()
    from concurrent.futures import ProcessPoolExecutor
    reps=int(os.getenv('LOCAL_REPS','192'));oreps=int(os.getenv('OPT_REPS','32'))
    tasks=[(i,j,law,models,jumps,CB,reps,oreps) for i in range(3) for j in range(3) for law in range(4)]
    with ProcessPoolExecutor(6) as pool:
        out['simulation']=list(pool.map(population,tasks))
    out["diagnostics"]=diagnostics()
    out['survey_selectors']=survey_selectors()
    out['zero_aux']=compare(x,n,mu,V,pol,np.array([0.]))[1][-3:]
    extra=[(i,j,l,models[i],models[j],1.) for i in range(3) for j in range(3) for l in range(4)]
    for scale in [.25,.5]:
        extra.append((2,2,0,models[2],fits(scale)[2],scale))
    with ProcessPoolExecutor(6) as pool:
        out['sensitivity']=list(pool.map(sensitivity,extra))
    dump()
def population(args):
    i,j,law,models,jumps,CB,reps,oreps=args
    RNG=np.random.default_rng(173+100*i+10*j+law)
    N=1000
    truth=jumps[i,0]/jumps[j,1];C=np.array([CB[i,0],CB[j,1]])
    candidates=truth+np.array([0,-1,-.5,-.25,.25,.5,1]) if (i,j,law)==(0,0,1) else np.array([truth])
    counts=np.zeros((8,2,len(candidates)));win=np.zeros((8,2));oc=np.zeros((5,2));err=0.;caps=[];support=[];main_info=[]
    pc=np.zeros_like(counts[-3:]);pw=np.zeros((3,2));psupport=[]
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
            ap,sp=compare(xs,ns,m,var,Bs,candidates,signed=True)
            pc+=ap[-3:];pw+=np.array([row[:2] for row in sp[-3:]])
            psupport.append([row[4:] for row in sp[-3:]])
        if rep<oreps:
            hs,W,_=geo(xs,ns);jj=W[len(W)//2]@m;pilot=jj[0]/(jj[1]+1e-15)
            for b,B in enumerate(Bs):
                v,ee=optcompare(xs,ns,m,var,B,truth,pilot);oc[b]+=v;err=max(err,*[e for e,_ in ee]);caps.extend([rep,b,k] for k,(_,cap) in enumerate(ee) if cap)
    return dict(point_local=pc/reps,point_windows=pw/reps,point_support=psupport,pair=[i+1,j+1],law=law,candidates=candidates,local=counts/reps,h=win/reps,optimized=oc/oreps,local_R=reps,opt_R=oreps,capped_fits=caps,max_cut_gap=err,aux_windows_counts=support,main_windows_counts=main_info)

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

def survey_selectors():
    hs,W,L=geo(x,n)
    J=W@mu
    pilot=J[len(J)//2,0]/J[len(J)//2,1]
    Q=[]
    for side in [False,True]:
        ok=(x>=0)==side
        Q.append(np.polynomial.polynomial.polyfit(x[ok],mu[ok],2,w=np.sqrt(n[ok]))[2])
    sides=np.array([(W[:,(x>=0)==side]@(x[(x>=0)==side]**2))[:,None]*q
                    for side,q in zip([False,True],Q)])
    S=W**2@(V/n[:,None])
    B=polybounds(x,n,mu)[1]
    rows=[]
    for label,c in [('zero',0.),('pilot',pilot)]:
        for signed in [False,True]:
            v=S@[1,-2*c,c*c]
            bias=sides.sum(0)@[1,-c] if signed else L*(B@[1,abs(c)])
            i=np.argmin(v+bias**2)
            h=hs[i];g=window(x,n,1.5*h,4)
            w=W[i].copy()
            counts=[]
            for side in [False,True]:
                mask=(x>=0)==side
                ok=mask&(abs(x)<g)
                counts.append([int(sum(mask&(abs(x)<h))),int(sum(ok))])
                t=x[ok]/g
                D=np.vander(t,3,increasing=True);v=n[ok]*(1-abs(t))
                w[ok]-=(w[mask]@(x[mask]/g)**2)*(np.linalg.solve((D.T*v)@D,[0,0,1])@D.T*v)
            assert np.all(np.array(counts)>=[3,4])
            stages=[]
            for weight in (W[i],w):
                j=weight@mu;cov=weight**2@(V/n[:,None]);r=j[0]/j[1]
                radius=1.959964*np.sqrt(cov@[1,-2*r,r*r])/abs(j[1])
                stages.append(dict(jumps=j,cov=cov,interval=[r-radius,r+radius]))
            rows.append(dict(label=label,c=c,signed=signed,h=h,g=g,counts=counts,
                             signed_side_contributions=sides[:,i]@[1,-c],stages=stages))
    return rows

def sensitivity(args):
    i,j,law,model_y,model_t,scale=args
    rng=np.random.default_rng(81173+100*i+10*j+law)
    def params(model,k):
        b=np.array(model[1])[:,:,k]
        return b[1,0]-b[0,0],np.max(abs(2*np.cumsum(b[:,2:],axis=1)/900))
    jy,by=params(model_y,0);jt,bt=params(model_t,1);c=jy/jt
    crossed=[]
    draws=[]
    for rep in range(16):
        orig=rng.choice(len(x),len(a),p=n/n.sum())
        score=x[orig].copy()
        if law==1:score+=rng.random(len(a))
        if law>=2:
            d=(3,6)[law-2];score=np.sign(score)*(1+d*np.floor((abs(score)-1)/d+.5))
        pt=np.clip(evaluate(model_t,score,1),0,1)
        y=evaluate(model_y,score,0)+np.sqrt(V[orig,0])*rng.normal(size=len(a))
        t=rng.random(len(a))<pt
        row=[]
        for N in [1000,len(a)]:
            xs,inv,ns=np.unique(score[:N],return_inverse=True,return_counts=True)
            def avg(v):return np.bincount(inv,weights=v[:N])/ns
            m=np.c_[avg(y),avg(t)]
            v=np.c_[avg(V[orig,0]),np.zeros(len(xs)),avg(pt*(1-pt))]
            hs,W,L=geo(xs,ns);J=W@m;S=W**2@(v/ns[:,None])
            pilot=J[len(W)//2,0]/(J[len(W)//2,1]+1e-15)
            pair=[]
            for k,u in enumerate([c,pilot]):
                idx=np.argmin((L*(by+abs(u)*bt))**2+S@[1,-2*u,u*u])
                r=J[idx,0]/(J[idx,1]+1e-15) if k else c
                rad=critical(L[idx]*(by+abs(r)*bt),np.sqrt(S[idx]@[1,-2*r,r*r]))
                if scale==.25 and N==len(a):
                    rec=[J[idx,1],hs[idx]]
                    for u1 in [c,J[idx,0]/J[idx,1]]:
                        radius=critical(L[idx]*(by+abs(u1)*bt),np.sqrt(S[idx]@[1,-2*u1,u1*u1]))
                        rec.append(int(abs(J[idx]@[1,-c])<=radius))
                    crossed.append(rec)
                pair.append([int(abs(J[idx]@[1,-c])<=rad),hs[idx],J[idx,1]/jt-1])
            row.append(pair)
        draws.append(row)
    D=np.array(draws);I=D[:,:,:,0];diff=I[:,:,0]-I[:,:,1];size=I[:,1]-I[:,0]
    def summary(v):return [v.mean(0),v.std(0,ddof=1)/np.sqrt(len(v))]
    return dict(crossed=crossed,pair=[i+1,j+1],law=law,scale=scale,truth=c,jt=jt,bt=bt,draws=D,
                coverage=I.mean(0),only_inversion=(diff==1).sum(0),only_ratio=(diff==-1).sum(0),
                method_difference=summary(diff),size_difference=summary(size),
                mean_window=D[:,:,:,1].mean(0),relative_rmse=np.sqrt((D[:,:,:,2]**2).mean(0)))

if __name__=='__main__':
    main()
