"""Independent post-hoc propensity-score check. Choose penalties without looking at sample targets."""
import json
import numpy as np
from check_observations import FROZEN, read_input, require

TRIMS = [.10,.05,.01]
# Fixed grid, mean negative log likelihood. The intercept is unpenalized for Lasso.
PENALTIES = np.geomspace(.1, 1e-5, 33)
SEEDS = [0,1,2,3,4]


def inputs():
    rows = [r for r in read_input(FROZEN,'q0382',1) if r['sample_source'] != '3']
    fields = ['age','education','black','hispanic','married','earnings_1974','earnings_1975']
    x = np.array([[float(r[k]) for k in fields] for r in rows])
    d = np.array([float(r['treated']) for r in rows])
    require(len(rows)==2675 and d.sum()==185 and np.isfinite(x).all(),'unexpected sample')
    return np.c_[x,x[:,-2:]==0], d


def design(x, train):
    return np.c_[np.ones(len(x)),(x-x[train].mean(0))/x[train].std(0)]


def logistic(z):
    return 1/(1+np.exp(-z))


def ridge(x,d,*,intercept=1.,slope=1.,coefficients=False):
    b=np.zeros(x.shape[1])
    penalty = np.eye(len(b))*slope
    penalty[0,0]=intercept
    for _ in range(80):
        p=logistic(x@b)
        grad=x.T@(p-d)+penalty@b
        if np.max(abs(grad))<1e-7:
            return b if coefficients else p
        h=x.T@((p*(1-p))[:,None]*x)+penalty
        b-=np.linalg.solve(h,grad)
    raise ValueError('ridge did not converge')


def lasso_path(x,d):
    # Proximal Newton steps would need a second optimizer. Use accelerated soft
    # thresholding with a global logistic curvature bound and a KKT residual.
    n=len(x)
    step=4*n/np.linalg.eigvalsh(x.T@x)[-1]
    mask=np.r_[0.,np.ones(x.shape[1]-1)]
    b=np.zeros(x.shape[1])
    b[0]=np.log(d.mean()/(1-d.mean()))
    path=[]
    for penalty in PENALTIES:
        y=b.copy()
        for k in range(1,6001):
            v = y-step*(x.T@(logistic(x@y)-d))/n
            new = np.sign(v)*np.maximum(abs(v)-step*penalty*mask,0)
            y = new+(k-1)/(k+2)*(new-b)
            b=new
            if k%20==0:
                grad=x.T@(logistic(x@b)-d)/n
                err=np.where(b==0,np.maximum(abs(grad)-penalty*mask,0),
                             abs(grad+penalty*mask*np.sign(b)))
                if max(err)<1e-7:
                    break
                if k%100==0:
                    y=b.copy()
        else:
            raise ValueError('Lasso did not converge')
        path.append(b.copy())
    return np.stack(path,axis=1)


def cross_validate(x,d,seed):
    rng=np.random.default_rng(seed)
    fold=np.empty(len(x),dtype=int)
    for a in (0,1):
        idx=rng.permutation(np.flatnonzero(d==a))
        fold[idx]=np.arange(len(idx))%10
    loss=[]
    for k in range(10):
        hold=fold==k
        u=design(x,~hold)
        z=u[hold]@lasso_path(u[~hold],d[~hold])
        loss.append((np.logaddexp(0,z)-d[hold,None]*z).sum(axis=0))
    return int(np.argmin(np.sum(loss,axis=0)))


def counts(scores,d,reference):
    cells=[]
    for cutoff in TRIMS:
        keep=(scores>=cutoff)&(scores<=1-cutoff)
        old=(reference>=cutoff)&(reference<=1-cutoff)
        cells.append(dict(n=int(keep.sum()),treated=int(d[keep].sum()),entered=int((keep&~old).sum()),
                          exited=int((old&~keep).sum())))
    return cells


def endpoints(u,d,original,alternate):
    from check_manuscript_results import RUNS, verified_results
    # Freeze assignment predictions and both membership lists before reading outcomes.
    selections = [[(p>=t)&(p<=1-t) for p in (original,alternate)] for t in TRIMS]
    rows = [r for r in read_input(FROZEN,'q0382',1) if r['sample_source']!='3']
    y = np.array([float(r['earnings_1978'])>0 for r in rows],dtype=float)
    submitted=verified_results(RUNS/'q0382')['workers']
    m0,m1=[logistic(u@ridge(u[d==v],y[d==v],coefficients=True)) for v in (0,1)]

    def decompose(keep):
        a,b = keep&(d==1),keep&(d==0)
        return dict(n=int(keep.sum()),treated=int(a.sum()),raw=float(y[a].mean()-y[b].mean()),
                    adjusted=float((m1-m0)[keep].mean()))

    table=[]
    for t,(a,b) in zip(TRIMS,selections):
        main=decompose(a)
        reported=submitted['full'+str(t)]['diagnostics'][:2]
        require(np.allclose([main['raw'],main['adjusted']],reported,atol=1e-8,rtol=0),
                'unreproduced baseline contrasts')
        table.append(dict(trim=t,baseline=main,unpenalized_intercept=decompose(b),intersection=decompose(a&b)))
    return table


def main():
    x,d=inputs()
    u=design(x,slice(None))
    reference=ridge(u,d)
    baseline=counts(reference,d,reference)
    require([r['n'] for r in baseline]==[268,461,888],'baseline sample mismatch')
    path=logistic(u@lasso_path(u,d))
    runs=[]
    for seed in SEEDS:
        k=cross_validate(x,d,seed)
        runs.append(dict(seed=seed,penalty=float(PENALTIES[k]),retained=counts(path[:,k],d,reference)))
    alt=ridge(u,d,intercept=0.)
    no_intercept_penalty=counts(alt,d,reference)
    mle=counts(ridge(u,d,intercept=0.,slope=0.),d,reference)
    return dict(population=len(d),trimming=TRIMS,baseline_ridge=baseline,
                unpenalized_intercept_ridge=no_intercept_penalty,unpenalized_logistic=mle,cv_lasso=runs,
                published_counts=[245,398,740], employment=endpoints(u,d,reference,alt))


if __name__=='__main__':
    print(json.dumps(main(),indent=2))
