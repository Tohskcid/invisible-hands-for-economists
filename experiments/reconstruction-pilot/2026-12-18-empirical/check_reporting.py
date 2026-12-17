"""Independently check the reporting study using its frozen archive and printed Table 3."""
from collections import defaultdict
import csv
from hashlib import sha256
import json
from math import comb, isclose
from statistics import NormalDist
from check_observations import FROZEN, require

# Table 3, p. 3646. Each digest covers seven rows, each with four cells, as printed.
# Convert counts to ungrouped strings and format proportions and p-values to three places.
# Serialize the resulting lists of rows with json.dumps and its default separators.
PRINTED = {
    'n':'d66c4d21d6ef3a97507130af727969c9b14e3f382e27c1698d91ca58d6ba9449',
    'share':'f4f3faea26d09956536e5325e87043cb85cdeeb08ac86b5d1da5b3545f00bf6a',
    'p':'d7350d0359883239132e841e2d5b67d7e7bd309b599c98492740e9751771cca5',
}
WIDTHS = [.50,.40,.30,.20,.10,.075,.05]
DESIGNS = ['DID','IV','RCT','RDD']
RUN = FROZEN.parents[1]/'reconstruction-empirical-20261218/runs/q0202'


def observations():
    root = FROZEN/'q0202'
    name = 'public/inputs/input-1.csv'
    path = root/name
    digest = sha256(path.read_bytes()).hexdigest()
    require(digest == json.loads((root/'receipt.json').read_bytes())['files'][name], 'changed observations')
    obs, papers = defaultdict(list), defaultdict(set)
    with path.open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key = int(row['method'])
            obs[key].append(float(row['abs_test']))
            papers[key].add(row['paper_id'])
    require(sorted(obs)==[1,2,3,4], 'unexpected design')
    counts = [len(obs[i]) for i in sorted(obs)]
    per_method = [len(papers[i]) for i in sorted(papers)]
    n = len(set.union(*papers.values()))
    require(counts==[5853,5170,7569,3148] and per_method==[241,281,145,85] and n==684,'Table 1 mismatch')
    return [obs[i] for i in sorted(obs)], dict(input_sha256=digest, tests=sum(counts), articles=n,
            methods=DESIGNS, tests_by_method=counts, articles_by_method=per_method)


def compute(values, center, width, include_left=False):
    below = sum(center-width <= v < center if include_left else center-width < v < center for v in values)
    above = sum(center <= v < center+width for v in values)
    n = below+above
    # Independent binomial test as specified by the printed table. No weighting.
    p = sum(comb(n,j) for j in range(above,n+1))/(1<<n)
    return dict(n=n, above=above, share=above/n, p=p)


def main():
    obs, report = observations()
    original = [[compute(x,1.96,w) for x in obs] for w in WIDTHS]
    for key, expected in PRINTED.items():
        rendered = [[format(cell[key], 'd' if key=='n' else '.3f') for cell in row] for row in original]
        require(sha256(json.dumps(rendered).encode()).hexdigest()==expected, f'Table 3 mismatch in {key}')
    report.update(verified_windows=WIDTHS, printed_cells_matched={s:28 for s in PRINTED})
    root = RUN/'author'
    results = (root/'results.json').read_bytes()
    receipt = json.loads((root/'receipt.json').read_bytes())
    require(sha256(results).hexdigest()==receipt['output_sha256']['results.json'],'changed baseline estimates')
    estimates = json.loads(results)['local']
    center = NormalDist().inv_cdf(.975)
    report.update(baseline_cutoff=center, printed_cutoff=1.96, common_windows={},
                  baseline_extra_window=.25, submitted_results_sha256=sha256(results).hexdigest())
    for width in (.1,.25,.5):
        stats = estimates[f'1-{width}']
        require(len(stats)==4, 'missing method')
        cells = []
        for i,x in enumerate(obs):
            s = compute(x,center,width,True)
            left,right,rate,_ = stats[i]
            require([left+right,right]==[s['n'],s['above']] and isclose(rate,100*s['share'],abs_tol=1e-10),
                    'baseline count or proportion mismatch')
            if width in WIDTHS:
                ref = original[WIDTHS.index(width)][i]
                cells.append(dict(baseline_n=s['n'], published_n=ref['n'], baseline_share=s['share'],
                                  published_share=ref['share'], difference_pp=100*(s['share']-ref['share']),
                                  exact_left_boundary_ties=x.count(center-width)))
        if cells:
            report['common_windows'][str(width)] = dict(zip(DESIGNS,cells))
    return report


if __name__=='__main__':
    print(json.dumps(main(),indent=2))
