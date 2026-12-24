"""Check historical method labels after scoring. Release aggregate comparisons only."""
from collections import Counter
import csv
from hashlib import sha256
import json
from statistics import NormalDist

from check_observations import FROZEN, require


def main():
    case = FROZEN/'q0202'
    name = 'public/inputs/input-5.csv'
    source = case/name
    digest = sha256(source.read_bytes()).hexdigest()
    require(digest==json.loads((case/'receipt.json').read_text())['files'][name], 'wrong historical archive')
    with source.open(newline='') as stream:
        rows = list(csv.DictReader(stream,strict=True))
    flags = {}
    members = Counter()
    by_label = {'manual':Counter(), 'indicator':Counter()}
    different = Counter()
    valid = Counter()
    rejected = Counter()
    cutoff = NormalDist().inv_cdf(.975)
    for row in rows:
        paper = row['historical_paper']
        active = []
        for i,k in enumerate(('did','iv','rct','rdd'),1):
            x = float(row['historical_flag_'+k])
            require(x in (0,1),'nonbinary design indicator')
            if x:
                active.append(i)
        require(len(active)==float(row['historical_flag_multi']), 'multiplicity disagrees with flags')
        require(flags.setdefault(paper,active)==active, 'indicators vary within paper')
        members[len(active)] += 1
        if len(active)!=1:
            continue
        manual = int(row['method'])
        if manual!=active[0]:
            different[paper] += 1
        for key, method in [('manual',manual),('indicator',active[0])]:
            by_label[key][method] += 1
            if row['abs_test']:
                valid[key,method] += 1
                rejected[key,method] += float(row['abs_test'])>=cutoff
    require(len(rows)==17883 and len(flags)==266 and members[1]==14771,'sample mismatch')
    require([by_label['manual'][i] for i in range(1,5)]==[3462,7226,2973,1110],'manuscript mismatch')
    counts = {key:[dict(method=i, rows=by_label[key][i], valid=valid[key,i],
                        rejection_pct=100*rejected[key,i]/valid[key,i]) for i in range(1,5)]
              for key in by_label}
    require(sum(rejected['manual',i]-rejected['indicator',i] for i in range(1,5))==0,'rejections changed')
    return dict(archive_sha256=digest, rows=len(rows), papers=len(flags), multiplicity_equals_flag_sum=True,
                rows_by_multiplicity=members, papers_by_multiplicity=Counter(map(len,flags.values())),
                single_design_label_disagreement=dict(rows=sum(different.values()),papers=len(different)),
                single_design=counts)


if __name__=='__main__':
    print(json.dumps(main(),indent=2,sort_keys=True))
