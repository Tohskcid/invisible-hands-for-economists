"""Post-evaluation diagnostic. Keep the sample fixed and separate the estimand from its SE."""
import json
import math
import numpy as np
from check_observations import FROZEN, read_input, require


def sample():
    rows = sorted((r for r in read_input(FROZEN,'q0365',1) if r['study']=='1'),
                  key=lambda r:(int(r['subject']),int(r['order_of_round'])))
    require(len(rows)==107*21 and all(int(r['order_of_round'])==1+i%21
            for i,r in enumerate(rows)),'incomplete baseline')
    require(len({r['subject'] for r in rows})==107 and all(a['subject']==b['subject']
            for a,b in zip(rows[::21],rows[20::21])),'wrong participant grouping')
    def field(name):
        return np.array([float(r[name]) for r in rows]).reshape(107,21)
    y = field('add4')
    p = field('p_H')
    interior = (p>0)&(p<1)
    pair = field('group_no')
    time1,time2 = (field(f'decision_time_task{i}_in_round') for i in [1,2])
    current = [p==1,p==0,pair==2,pair==3,field('order_of_round')]
    prior = [y[:,:-1]]+[v[:,1:] for v in current]
    person = [field(k)[:,1:] for k in ('ut','female','age','econ','belief_in_just_world')]
    full = prior + [interior[:,:-1],np.log1p(time2[:,1:]),np.log1p(field('durationinseconds')[:,1:]),*person]
    return y[:,1:], {'author_controls':full,'no_timing':prior,
                      'first_task_seconds':prior+[time1[:,1:]],'second_task_seconds':prior+[time2[:,1:]],
                      'sum_task_seconds':prior+[(time1+time2)[:,1:]]}


def estimate(outcome, columns, within):
    y = outcome.astype(float)
    x = np.stack(columns,axis=2).astype(float)
    groups, periods = y.shape
    if within:
        x -= x.mean(axis=1,keepdims=True)
        y -= y.mean(axis=1,keepdims=True)
        x = x[:,:,np.max(abs(x),axis=(0,1))>1e-10]
    else:
        x = np.concatenate([x,np.ones((groups,periods,1))],axis=2)
    flat = x.reshape(groups*periods,-1)
    b,_,rank,_ = np.linalg.lstsq(flat,y.ravel(),rcond=None)
    require(rank==len(b),'rank deficiency')
    residual = y - x@b
    score = np.einsum('nt,ntp->np',residual,x)
    influence = score @ np.linalg.inv(flat.T@flat)
    # Count the estimated person intercepts in the finite-sample correction when absorbed.
    k = rank + (groups if within else 0)
    correction = groups/(groups-1)*(y.size-1)/(y.size-k)
    se = np.sqrt((influence**2).sum(axis=0)*correction)
    return {name:[float(b[i]),float(se[i])] for i,name in enumerate(('lag','high','low'))}


if __name__=='__main__':
    y,specs=sample()
    fits={k:{label:estimate(y,cols,within) for label,within in [('pooled',False),('within',True)]}
          for k,cols in specs.items()}
    require(math.isclose(fits['author_controls']['pooled']['lag'][0],0.25968437168963054,abs_tol=1e-10),
            'failed to reproduce the submitted regression')
    print(json.dumps({'subjects':len(y),'decisions':y.size,'published_A5_col1':{'lag':[-0.102,0.025]},
                      'coefficients_and_clustered_se':fits},indent=2))
