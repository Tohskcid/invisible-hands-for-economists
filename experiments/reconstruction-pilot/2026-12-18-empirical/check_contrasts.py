"""Post-submission checks on the separately committed empirical design experiment."""
import json
import numpy as np
from check_observations import FROZEN, read_input, require, experiments
from check_manuscript_results import RUNS, verified_results, sha


def history(within):
    rows = sorted((r for r in read_input(FROZEN,'q0365',1) if r['study']=='1'),
                  key=lambda r:(int(r['subject']),int(r['order_of_round'])))
    require(len(rows)==107*21 and len({r['subject'] for r in rows})==107,'unexpected sample')
    def field(key):
        return np.array([float(r[key]) for r in rows]).reshape(107,21)
    require(np.all(np.ptp(field('subject'),axis=1)==0)
            and np.all(field('order_of_round')==np.arange(1,22)),'broken history')
    y,p,pair=field('add4'),field('p_H'),field('group_no')
    interior=(p>0)&(p<1)
    current = [v[:,1:] for v in (interior,p==1,pair==2,pair==3,field('order_of_round'))]
    previous = [v[:,:-1] for v in (y,interior,p==1)]
    # Explicit participant dummy columns, independently of the author's demeaning approach.
    effects = np.repeat(np.eye(107),20,axis=0) if within else np.ones((2140,1))
    x=np.column_stack([v.ravel() for v in previous+current]+[effects])
    projection=np.linalg.pinv(x)
    outcome=y[:,1:].ravel()
    b=projection@outcome
    scores=(projection[0]*(outcome-x@b)).reshape(107,20).sum(axis=1)
    return float(b[0]), float(np.linalg.norm(scores)*np.sqrt(107/106))


def main():
    folder=RUNS.parent/'contrast/q0365'
    data=verified_results(folder)
    observed=experiments(FROZEN)
    checks={}
    for key in ('pooled_history','history'):
        fit=data['fits'][key]
        b,se=history(key=='history')
        require(fit['rounds']==2140 and fit['people']==107 and
                np.allclose([b,se],[fit['coef']['lag'],fit['se']['lag']],rtol=0,atol=1e-10),
                'history mismatch')
        checks[key]=dict(n=2140,subjects=107,estimate=b,clustered_se=se)
    rates={}
    sizes=[data[str(i)]['pool']['all']['n'] for i in range(1,7)]
    sizes.append(data['info']['11']['hidden']['n'])
    require(sizes==observed['decision_makers_by_study'],'group sizes do not match')
    for k,v in observed['rates'].items():
        study,*label=k.split('_')
        if study=='7':
            stake,kind=label
            state=dict(aligned='high',unaligned='low',hidden='hidden')[kind]
            # The printed benchmark weights rounds. Per-person means are separate.
            cell=data['info'][stake][state]
            require(cell['rounds']==v['n'],'different round sample')
            estimate=cell['raw']
        else:
            cell=dict(interior='I',high='6',low='0')[label[0]]
            estimate=data[study]['pool'][cell]['mean']
        rates[k]=abs(estimate-v['events']/v['n'])
    return dict(receipt_sha256=sha(folder/'author/receipt.json'),history=checks,
                decision_makers_by_study=sizes,rates_checked=len(rates),
                matching_data=sum(d<=1e-12 for d in rates.values()),
                matching_data_and_reference=sum(d<=1e-12 and observed['rates'][k]['within_tolerance']
                                                for k,d in rates.items()),
                max_abs_difference=max(rates.values()))


if __name__=='__main__':
    print(json.dumps(main(),indent=2))
