"""Compare signed empirical results locally. Emit aggregates only."""
import json
from experiment import WORK, require, sha, read_record, retest


def result(folder):
    target = folder/'author/results.json'
    require(sha(target) == read_record(target.with_name('receipt.json'))['output_sha256']['results.json'],
            'results no longer match the manuscript')
    return read_record(target)


def compare(key, arm):
    x, y = result(retest.WORK/key), result(WORK/key/arm)
    if key=='empirical':
        return {'unchanged_main_and_control': all(x['employment'][m]==y['employment'][m] for m in ('raw','wage_control')),
                'size_adjustments':{name:{'effect':cell['b'],'se':cell['se'],'ci':cell['ci'],'n':cell['raw']['n']}
                                    for name,cell in y.get('common_size_comparison',{}).items()
                                    if name in ('fte','registers')}}
    if key=='q012':
        require(x['names']==y['names'], 'rank indexing changed')
        labels = [x['rank'], x['primary']['lists']]
        revised = [y['rank'], y['primary']['lists']]
        matches = [g[t]['names']==h[t]['names'] for g,h in zip(labels,revised) for t in g]
        return {'identical_memberships':sum(matches), 'columns':len(matches),
                'max_probability_difference':max(abs(i-j) for i,j in zip(x['primary']['probabilities'],
                                                                         y['primary']['probabilities'], strict=True)),
                'leave_one_out_cases':len(y['omissions'])}
    require(x.keys()==y.keys(), 'growth samples changed')
    coefficients = [m['b']==y[k]['models'][name]['b'] for k, rows in x.items() for name,m in rows['models'].items()]
    return {'n_by_sample':{k:r['n'] for k,r in y.items()}, 'prior_fits':len(coefficients),
            'identical_coefficient_vectors':sum(coefficients)}


if __name__=='__main__':
    print(json.dumps({key:{arm:compare(key,arm) for arm in ('round1','round2')}
                      for key in ('empirical','q012','q0101')}, indent=2))
