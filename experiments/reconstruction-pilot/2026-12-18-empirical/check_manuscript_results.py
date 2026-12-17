"""Link the submitted numeric artifacts to committed published-paper checks."""
from collections import Counter, defaultdict
import hashlib
import math
from statistics import stdev

from check_observations import FROZEN, read_input, require
import json
from pathlib import Path
import sys

STUDY = Path(__file__).resolve().parent
RUNS = STUDY.parents[2]/'output/reconstruction-empirical-20261218/runs'


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified_results(arm):
    receipt = read(arm/'author/receipt.json')
    verification = read(arm/'verification/verification.json')
    for name, commitment in receipt['output_sha256'].items():
        if sha(arm/'author'/name) != commitment:
            raise ValueError(f'changed submission: {name}')
    if not verification['clean_data_replay'] or sha(arm/'verification/manuscript.pdf') != verification['pdf_sha256']:
        raise ValueError('failed replay or changed PDF')
    return read(arm/'author/results.json')


def verify_extensions(results):
    """Recompute the first referee's two tests from decisions and random assignments."""
    decisions = read_input(FROZEN,'q0365',1)
    design = {(r['batch'],r['round']):r for r in read_input(FROZEN,'q0365',2)}
    by_mean, disclosures = defaultdict(dict), defaultdict(Counter)
    for r in decisions:
        if r['study'] == '5':
            hi, lo = int(r['payoff_high']), int(r['payoff_low'])
            numerator = 6*lo + round(6*float(r['p_H']))*(hi-lo)
            by_mean[numerator].setdefault(hi,{})[r['subject']] = int(r['share'])
        if r['study'] == '7':
            draw = design[r['batch'],r['round']]
            if draw['info_condition'] not in ('1','2'):
                continue
            # The odd/even assignment is independent of the participant's observed click.
            aligned = int(draw['box_add_4'])%2 == int(draw['box1_h'])%2
            disclosures[draw['payoff_high'],draw['info_condition'],aligned][int(r['add4'])] += 1
    require([k for k,v in by_mean.items() if len(v)>1] == [60], 'unexpected common means')
    matches = results['5']['matched_sharing']['matches']
    paired = {}
    for a,b in [(19,15),(19,11),(15,11)]:
        x,y = by_mean[60][a],by_mean[60][b]
        require(x.keys()==y.keys() and len(x)==148, 'mismatched choosers')
        differences = [x[i]-y[i] for i in x]
        value = sum(differences)/len(x)
        item = matches[f'({a}, 3)-({b}, 3)']
        require([item['first_only'],item['second_only']] == [differences.count(1),differences.count(-1)]
                and math.isclose(value,item['difference'][1],abs_tol=1e-12)
                and math.isclose(stdev(differences)/math.sqrt(len(x)),item['difference'][2],abs_tol=1e-12),
                'different paired estimates')
        paired[f'{a}-{b}'] = 100*value
    contrasts = {}
    for h in ('20','15','11'):
        item = results['7']['info'][h]['disclosure']['pooled']
        counts = [disclosures[h,regime,aligned] for regime in ('1','2') for aligned in (True,False)]
        require([[c[1],sum(c.values())] for c in counts]==item['counts'],'different exposure counts')
        rates = [c[1]/sum(c.values()) for c in counts]
        contrast = rates[0]-rates[1]-rates[2]+rates[3]
        require(math.isclose(contrast,item['interaction'][0],abs_tol=1e-12),'different interaction')
        contrasts[h] = 100*contrast
    return {'matched_sharing_pp':paired,'disclosed_minus_hidden_gap_pp':contrasts}


def report(arm, reference):
    results = verified_results(arm)
    sizes = [results[str(i)]['people'] for i in range(1,8)]
    errors = {}
    for key, entry in reference['rates'].items():
        study, label = key.split('_',1)
        if study == '7':
            high, condition = label.split('_')
            name = {'aligned':'high','unaligned':'low','hidden':'hidden'}[condition]
            count, successes, *_ = results[study]['info'][high][name]
            if count != entry['n']:
                raise ValueError('different denominators')
            rate = successes/count
        else:
            pooled = results[study]['pooled']
            rate = {'interior':pooled['interior'][1], 'high':pooled['grid'][6],
                    'low':pooled['grid'][0]}[label]
        errors[key] = abs(rate-entry['events']/entry['n'])
    matching = [k for k,d in errors.items() if d <= 1e-12]
    extra = {'independent_extensions':verify_extensions(results)} if arm.name in ('round1','round2') else {}
    return {**extra, 'author_sha256':sha(arm/'author/receipt.json'),
            'samples_matching':sum(x==y for x,y in zip(sizes,reference['decision_makers_by_study'])),
            'reported_rates':len(errors),'matching_independent_counts':len(matching),
            'max_abs_proportion_difference':max(errors.values()),
            'matches_independent_and_publication':sum(reference['rates'][k]['within_tolerance'] for k in matching),
            'differences_from_data':{k:d for k,d in errors.items() if k not in matching}}


if __name__ == '__main__':
    study = (Path(sys.argv[1]) if len(sys.argv)>1 else RUNS)/'q0365'
    ref = read(STUDY/'observations.json')['q0365']
    checks = {label:report(path,ref) for label,path in [('baseline',study),('round1',study/'round1'),
                                                      ('round2',study/'round2')]
              if (path/'verification/verification.json').is_file()}
    if not checks:
        raise SystemExit('No verified submissions available')
    print(json.dumps(checks,indent=2))
