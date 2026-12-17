"""Run from the packet directory with Python 3 and NumPy: python3 analysis.py"""
import os
os.environ["VECLIB_MAXIMUM_THREADS"]="1"
os.environ["OPENBLAS_NUM_THREADS"]="1"
import csv, json, sys
import multiprocessing as mp
import numpy as np
from pathlib import Path

B=5000
TRIMS=(.10,.05,.01)
SCALES=(.2,.5,1.,2.,5.)
ROOT=Path(__file__).resolve().parent
def read(file,synthetic):
    # Skip the evaluation column altogether in the fitting pass.
    cols=(0,1,2,3,4,5,7,8,9) if synthetic else (1,2,3,4,5,6,8,9,10,0)
    a=np.loadtxt(ROOT/'inputs'/file,delimiter=',',skiprows=1,usecols=cols)
    x=a[:,1:8].copy()
    x[:,5:]=np.arcsinh(x[:,5:]/1000)
    x=np.column_stack((x,x[:,5:]==0))
    return a[:,0].astype(int),x,(a[:,8]>0).astype(float),None if synthetic else a[:,9]
def expit(x):
    return 1/(1+np.exp(-np.clip(x,-40,40)))
def fit(x,y):
    z=np.column_stack((np.ones(len(x)),x))
    b=np.zeros(z.shape[1])
    for j in range(30):
        p=expit(z@b)
        h=z.T@((p*(1-p))[:,None]*z)+np.eye(len(b))
        step=np.linalg.solve(h,z.T@(y-p)-b)
        b+=step/max(1.,abs(step).max()/2)
        if abs(step).max()<1e-7: break
    return b
def means(x,b): return expit(b[0]+x@b[1:])
def nearest(x,c):
    return np.argmin(((x[:,None,:]-c[None,:,:])**2).sum(2),axis=1)
def pilots(x,d,y,train,rng):
    u=x[train]; av=u.mean(0); sd=np.maximum(u.std(0),.05)
    x=(x-av)/sd; u=x[train]; a=d[train]; v=y[train]
    c=u[rng.choice(len(u),16,replace=False)].copy()
    for _ in range(12):
        k=nearest(u,c)
        for j in np.unique(k): c[j]=u[k==j].mean(0)
    k=nearest(x,c)
    bp=fit(u,a); individual=np.clip(means(x,bp),.0005,.9995)
    prob=means(c,bp)
    for j in np.unique(k[train]): prob[j]=individual[train][k[train]==j].mean()
    mu=np.array([means(c,fit(u[a==i],v[a==i])) for i in (0,1)])
    bm=[fit(u[a==i],v[a==i]) for i in (0,1)]
    return x,k,np.clip(prob,.0005,.9995),mu,individual,np.array([means(x,b) for b in bm])

def interval(est,score):
    e=1.959963985*score.std(ddof=1)/np.sqrt(len(score))
    return [est,est-e,est+e]
def match(d,y,p,mu,adj):
    n=len(d); pred=np.zeros((2,n)); count=np.zeros(n)
    for a in (0,1):
        ids=np.where(d==a)[0]; target=np.where(d!=a)[0]
        order=ids[np.argsort(p[ids],kind='stable')]
        # Average all donors tied at the nearest score (matching with replacement).
        vals,start,num=np.unique(p[order],return_index=True,return_counts=True)
        g=abs(p[target,None]-vals).argmin(1)
        base=y[order]-(mu[a,order] if adj else 0)
        pred[a,ids]=y[ids]
        pred[a,target]=np.add.reduceat(base,start)[g]/num[g]+(mu[a,target] if adj else 0)
        count[order]=np.repeat(np.bincount(g,minlength=len(vals))/num,num)
    est=np.mean(pred[1]-pred[0])
    score=mu[1]-mu[0]+(2*d-1)*(1+count)*(y-mu[d,np.arange(n)])
    return interval(est,score)
def bayes(d,y,k,prob,mu,scales,rng):
    cells,idx=np.unique(k,return_inverse=True); K=len(cells); n=len(d)
    sizes=np.bincount(idx); freq=sizes/n
    ai=d*K+idx
    N=np.bincount(ai,minlength=2*K); S=np.bincount(ai,weights=y,minlength=2*K)
    h=np.r_[-1/(1-prob[cells]),1/prob[cells]]
    signed=np.r_[-freq,freq]; drift=signed-h*N/n
    pilot=mu[:,cells].ravel()
    # Common random numbers across all fits on this retained set.
    burn=1000
    z=rng.standard_normal((B+burn,2*K))
    wide=rng.random(B+burn)<.15
    z[wide]*=2.
    norm2=np.sum(z*z,axis=1)
    logproposal=np.logaddexp(np.log(.85)-norm2/2,np.log(.15)-2*K*np.log(2)-norm2/8)
    logu=np.log(rng.random(B+burn))
    w=rng.gamma(sizes,1.,(B,K)); w/=w.sum(1)[:,None]
    baseline=1/np.sqrt(np.mean(h[ai]**2))
    ans={}
    for s in scales:
        vec=h*s*baseline
        precision=(np.eye(2*K)-np.outer(vec,vec)/(2.25+vec@vec))/2.25
        b=np.zeros(2*K)
        for _ in range(35):
            p=expit(b)
            H=precision+np.diag(N*p*(1-p))
            step=np.linalg.solve(H,S-N*p-precision@b)
            b+=step/max(1.,abs(step).max()/3)
            if max(abs(step))<1e-8: break
        p=expit(b); H=precision+np.diag(N*p*(1-p))
        # Triangular factor for the inverse Hessian.
        proposal=b+z@np.linalg.inv(np.linalg.cholesky(H))
        logtarget=proposal@S-np.logaddexp(0,proposal)@N-.5*np.einsum('ij,ij->i',proposal@precision,proposal)
        ratio=logtarget-logproposal
        current=-1
        weight=b@S-np.logaddexp(0,b)@N-.5*b@precision@b-np.log(.85+.15*2.**(-2*K))
        chain=np.empty(B,dtype=int)
        for j,value in enumerate(ratio):
            if logu[j]<value-weight:
                current=j
                weight=value
            if j>=burn: chain[j-burn]=current
        draws=expit(np.vstack((proposal,b))[chain])
        raw=np.einsum('ij,ij->i',w,draws[:,K:]-draws[:,:K])
        for name,vals in [('P' if s==0 else 'A',raw)]+([('C',raw-(draws@drift-pilot@drift))] if s else []):
            ans[name+('%g'%s)]=[float(vals.mean()),*np.quantile(vals,[.025,.975])]
    return ans
def compare(x,d,y,k,prob,mu,rng,mode,trim,fold,individual,im):
    ids=np.where((individual>=trim)&(individual<=1-trim))[0]
    u,a,v,g=x[ids],d[ids],y[ids],k[ids]
    p=individual[ids]; m=im[:,ids]; n=len(a)
    prob=prob.copy()
    for j in np.unique(g): prob[j]=p[g==j].mean()
    res=bayes(a,v,g,prob,mu,([0.,1.] if trim==0 else ([0.,*SCALES] if mode=='full' else SCALES)),rng)
    if mode=='full':
        h=np.where(a,1/p,-1/(1-p))
        for adj in [False,True]:
            res['M+' if adj else 'M']=match(a,v,p,m,adj)
        logits=np.log(m/(1-m)); allh=np.array([-1/(1-p),1/p])
        # Monotone scalar likelihood score; bracket and bisect.
        lo,hi=-40.,40.
        for _ in range(55):
            mid=(lo+hi)/2
            q=expit(logits[a,np.arange(n)]+mid*h)
            if h@(v-q)>0: lo=mid
            else: hi=mid
        q=expit(logits+mid*allh)
        tau=q[1]-q[0]; influence=tau+h*(v-q[a,np.arange(n)])
        res['T']=interval(tau.mean(),influence)
        score=np.empty(n)
        for f in (0,1):
            test=fold[ids]==f; train=~test
            pi=np.clip(means(u[test],fit(u[train],a[train])),.005,.995)
            m0,m1=[means(u[test],fit(u[train&(a==i)],v[train&(a==i)])) for i in (0,1)]
            score[test]=m1-m0+np.where(a[test],(v[test]-m1)/pi,-(v[test]-m0)/(1-pi))
        res['O']=interval(score.mean(),score)
    return ids,res
def run(x,d,y,rng,emp=False):
    out=[]
    for mode in (['full'] if emp else ['full','split']):
        ix=np.arange(len(y))
        if mode=='split':
            train=np.concatenate([rng.choice(ix[d==a],size=b,replace=False) for a,b in [(0,1245),(1,92)]])
            post=np.setdiff1d(ix,train)
        else: train=post=ix
        u,k,p,m,individual,im=pilots(x,d,y,train,rng)
        fold=rng.permutation(len(post))%2
        for t in ((*TRIMS,0.) if mode=="full" else TRIMS):
            ids,res=compare(u[post],d[post],y[post],k[post],p,m,rng,mode,t,fold,individual[post],im[:,post])
            out.append((mode,t,post[ids],res))
    return out
def rep(i):
    rng=np.random.default_rng(141100+i)
    ids=np.concatenate([rng.choice(group,size=q,replace=False) for group,q in zip(groups,(2490,185))])
    out=run(X[ids],D[ids],Y[ids],rng)
    # The evaluator alone indexes the opposite-state array after all fits.
    rows=[]
    for mode,t,keep,res in out:
        j=ids[keep]; truth=np.mean((2*D[j]-1)*(Y[j]-OTHER[j]))
        for name,(e,l,h) in res.items():
            rows.append([mode,t,name,len(j),e-truth,int(l<=truth<=h),h-l])
    return rows
def save(obj):
    f=ROOT/'results.tmp'
    f.write_text(json.dumps(obj,indent=1,allow_nan=False)); f.replace(ROOT/'results.json')
def main():
    global X,D,Y,OTHER,groups
    d,x,y,src=read('input-001.csv',False)
    r={}
    for a in [1,3]:
        v=y[src==a];r[str(a)]=[len(v),int(v.sum())]
    e=y[src==1].mean()-y[src==3].mean()
    se=np.sqrt(sum(y[src==a].var(ddof=1)/sum(src==a) for a in (1,3)))
    r['contrast']=[e,e-1.959963985*se,e+1.959963985*se]
    ix=src!=3
    obs={}
    for _,t,ids,res in run(x[ix],d[ix],y[ix],np.random.default_rng(571),True):
        obs[str(t)]={'n':len(ids),'treated':int(d[ix][ids].sum()),'fits':res}
    doc={'randomized':r,'workers':obs,'draws':B,'simulation':{}}
    doc['worker_chain_sd']=chain_check(d[ix],x[ix],y[ix])
    doc['simulation_columns']=['retained','bias','coverage','length']
    save(doc)
    D,X,Y,_=read('input-002.csv',True)
    groups=[np.where(D==a)[0] for a in (0,1)]
    # Evaluation-only storage; no calls from pilots/compare/run.
    OTHER=np.loadtxt(ROOT/'inputs/input-002.csv',delimiter=',',skiprows=1,usecols=-1)>0
    stats={}
    with mp.get_context('fork').Pool(4) as pool:
        for i,rows in enumerate(pool.imap(rep,range(1000),chunksize=2),1):
            for mode,t,name,*vals in rows:
                key=f'{mode}/{t}/{name}'
                stats.setdefault(key,[]).append(vals)
            if i%25==0 or i==1:
                doc['replications']=i
                for key,lst in stats.items():
                    z=np.array(lst)
                    doc['simulation'][key]={'mean':z.mean(0).tolist(),'mcse':(z.std(0,ddof=1)/np.sqrt(i)).tolist() if i>1 else None}
                save(doc)
                print(i,flush=True)

def chain_check(d,x,y):
    _,k,p,m,individual,_=pilots(x,d,y,np.arange(len(y)),np.random.default_rng(571))
    out={}
    for t in (*TRIMS,0.):
        keep=(individual>=t)&(individual<=1-t)
        g=k[keep]; prob=p.copy()
        for j in np.unique(g): prob[j]=individual[keep][g==j].mean()
        chains=[bayes(d[keep],y[keep],g,prob,m,[0.,1.],np.random.default_rng(88220+i)) for i in range(12)]
        out[str(t)]={n:np.std([v[n] for v in chains],axis=0,ddof=1).tolist() for n in chains[0]}
    return out

def tables(doc):
    """Publication tables, converting probabilities to percentage points."""
    trims=(.1,.05,.01,0.)
    methods=('P0','A1','C1','M','M+','T','O')
    names=('P','A','C','M','M+','T','O')
    print(r'\begin{center}\small Table 1. Worker effects, 95 percent intervals and lengths (points).\par\smallskip')
    print(r'\begin{tabular}{lcccc}\toprule')
    print(r'$t$ & .10 & .05 & .01 & 0\\')
    cells=[doc['workers'][str(t)] for t in trims]
    print('Retained (trained) & '+' & '.join(f"{v['n']} ({v['treated']})" for v in cells)+r'\\\midrule')
    for name,label in zip(methods,names):
        row=[label]
        for v in cells:
            e,l,h=100*np.array(v['fits'][name])
            row.append(f'{e:.1f} [{l:.1f},{h:.1f}] {h-l:.1f}')
        print(' & '.join(row)+r'\\')
    print(r'\bottomrule\end{tabular}\end{center}')
    def stat(mode,t,name,j):
        v=doc['simulation'][f'{mode}/{t}/{name}']; factor=100 if j else 1
        return f"{factor*v['mean'][j]:.1f} ({factor*v['mcse'][j]:.2f})"
    print(r'\begin{center}\small Table 2. Mean retained count (Monte Carlo SE).\par\smallskip')
    print(r'\begin{tabular}{lrrrr}\toprule & .10 & .05 & .01 & 0\\\midrule')
    for mode in ['full','split']:
        print(mode+' & '+' & '.join(stat(mode,t,'A1',0) if mode=='full' or t else '--' for t in trims)+r'\\')
    print(r'\bottomrule\end{tabular}\end{center}')
    print(r'\begin{center}\small Table 3. Bias, coverage and length with full reuse. Parentheses give Monte Carlo SEs.\par\smallskip')
    print(r'\begin{tabular}{llrrr@{\qquad}rrr}\toprule &&\multicolumn{3}{c}{Higher cutoff}&\multicolumn{3}{c}{Lower cutoff}\\')
    print(r'Cutoffs & Method & Bias & Coverage & Length & Bias & Coverage & Length\\\midrule')
    for t,u in ((.1,.05),(.01,0.)):
        for i,(name,label) in enumerate(zip(methods,names)):
            row=[(f'{t:g}, {u:g}' if i==0 else ''),label]
            row.extend(stat('full',tr,name,j) for tr in (t,u) for j in (1,2,3))
            print(' & '.join(row)+r'\\')
        print(r'\midrule' if t==.1 else r'\bottomrule')
    print(r'\end{tabular}\end{center}')
    print(r'\begin{center}\small Table 4. Scalar sensitivity. Bias and length in points, coverage in percent (Monte Carlo SE).\par\smallskip')
    print(r'\begin{tabular}{llrrrrrrr}\toprule &&&\multicolumn{3}{c}{Prior direction ($A$)}&\multicolumn{3}{c}{Draw correction ($C$)}\\')
    print(r'Fit & $t$ & $c$ & Bias & Coverage & Length & Bias & Coverage & Length\\\midrule')
    for mode in ('full','split'):
        for t in TRIMS:
            for i,c in enumerate(SCALES):
                row=[mode if t==.1 and i==0 else '',f'{t:g}' if i==0 else '',f'{c:g}']
                row.extend(stat(mode,t,f'{n}{c:g}',j) for n in 'AC' for j in (1,2,3))
                print(' & '.join(row)+r'\\')
            print(r'\midrule' if (mode,t)!=('split',.01) else r'\bottomrule')
    print(r'\end{tabular}\end{center}')

if __name__=='__main__':
    if '--tables' in sys.argv:
        tables(json.loads((ROOT/'results.json').read_text()))
    else:
        main()
