"""Link the submitted numeric artifacts to committed published-paper checks."""
import hashlib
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
    return {'author_sha256':sha(arm/'author/receipt.json'),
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
