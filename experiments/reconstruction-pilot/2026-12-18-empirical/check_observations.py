"""Post-freeze diagnostic only. Never send these aggregates or source values to a writer."""
from collections import Counter, defaultdict
import csv
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import sys

FROZEN = Path(__file__).resolve().parents[3] / 'output/reconstruction-round2/frozen'


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def read_input(root, key, number):
    name = f'public/inputs/input-{number:03d}.csv'
    path = root/key/name
    stamp = json.loads((root/key/'receipt.json').read_bytes())
    require(hashlib.sha256(path.read_bytes()).hexdigest() == stamp['files'][name], 'changed data')
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream, strict=True))


def compare(count, n, printed, from_graph=False):
    require(0 <= count <= n and n > 0, 'invalid proportion')
    actual = Decimal(count)*100/n
    target = Decimal(printed)
    if from_graph:
        match = abs(target - actual) <= 1
    else:
        match = actual.quantize(target, rounding=ROUND_HALF_UP) == target
    return {'events':count, 'n':n, 'pct':float(actual), 'reference_pct':printed,
            'approximate_graph':from_graph, 'within_tolerance':match}


def experiments(root):
    # Main text, physical pages 11 and 13–17. Appendix B, Figure B.1.
    rows = read_input(root,'q0365',1)
    table = read_input(root,'q0365',2)
    assignments = {(row['batch'],row['round']):row for row in table}
    require(len(assignments) == len(table) == 81, 'assignment keys')
    outcomes = ['add4','deduct4','add4','add2','share','add4','add4']
    people, seen = defaultdict(set), set()
    cells = defaultdict(Counter)
    for row in rows:
        study = int(row['study'])
        key = study,row['subject'],row['round']
        require(key not in seen and 1 <= study <= 7, 'panel key')
        seen.add(key)
        people[study].add(row['subject'])
        event = row[outcomes[study-1]]
        require(event in ('0','1'), 'undocumented outcome')
        if study < 7:
            p = Decimal(row['p_H'])
            require(0 <= p <= 1, 'invalid probability')
            name = 'low' if p == 0 else 'high' if p == 1 else 'interior'
        else:
            design = assignments[row['batch'],row['round']]
            for field in ('round_design_id','payoff_high','payoff_low','info_condition'):
                require(row[field] == design[field], 'contradictory assignment')
            high = {design[k] for k in ('box1_h','box2_h','box3_h')}
            require(high in ({'1','3','5'},{'2','4','6'}), 'invalid high set')
            aligned = design['box_add_4'] in high
            require(int(row['conflict']) == int(not aligned), 'incorrect classification')
            group = {'1':'aligned' if aligned else 'unaligned','2':'hidden','3':'elective'}
            name = design['payoff_high'] + '_' + group[design['info_condition']]
        cells[study,name][event] += 1
    sizes = [len(people[s]) for s in range(1,8)]
    require(len(seen) == 25323 and sizes == [107,305,102,191,148,107,108], 'panel counts')
    published = [('59.1','74.8','78.2'), ('8.50','5.68','6.23'), ('92.0','99.3','99.1'),
                 ('31.4','44.3','43.1'), ('22.2','13.7','17.6'), ('54.6','60.4','58.1')]
    bars = {'20':('63','43','69'), '15':('63','48','68'), '11':('73','61','68')}
    values = {}
    for study, targets in enumerate(published,1):
        for level, target in zip(('interior','high','low'),targets):
            counts = cells[study,level]
            values[f'{study}_{level}'] = compare(counts['1'],sum(counts.values()),target)
    for amount, targets in bars.items():
        for info, target in zip(('aligned','unaligned','hidden'),targets):
            name = amount + '_' + info
            counts = cells[7,name]
            values['7_'+name] = compare(counts['1'],sum(counts.values()),target,True)
    return {'decision_rows':len(seen), 'decision_makers_by_study':sizes,
            'matched':sum(v['within_tolerance'] for v in values.values()), 'rates':values}


def workers(root):
    # Only the observed worker file can enter this statistic.
    group = defaultdict(Counter)
    for row in read_input(root,'q0382',1):
        arm = row['sample_source']
        require(arm in ('1','2','3') and int(row['treated']) == int(arm == '1'), 'worker assignment')
        group[arm][float(row['earnings_1978']) > 0] += 1
    counts = {k:{'n':sum(g.values()),'employed':g[True]} for k,g in sorted(group.items())}
    contrast = counts['1']['employed']/counts['1']['n'] - counts['3']['employed']/counts['3']['n']
    return {'arms':counts, 'randomized_difference':contrast, 'published':0.111,
            'agrees_to_three_decimals':round(contrast,3) == 0.111}


if __name__ == '__main__':
    root = Path(sys.argv[1]) if len(sys.argv)>1 else FROZEN
    print(json.dumps({'q0365':experiments(root), 'q0382':workers(root)}, indent=2))
