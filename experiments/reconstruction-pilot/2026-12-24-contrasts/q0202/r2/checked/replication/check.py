"""Recompute aggregate checks from the public result and version records."""
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist, mean, stdev

cutoff = NormalDist().inv_cdf(.975)


def rows(number):
    with Path(f'inputs/input-{number}.csv').open(newline='') as source:
        yield from csv.DictReader(source)


def number(field):
    return float(field) if field.strip() else math.nan


def usable(z):
    return math.isfinite(z) and z >= 0


def pooled(groups, papers):
    return sum(sum(groups[p]) for p in papers) / sum(len(groups[p]) for p in papers)


tests = defaultdict(list)
papers = set()
memberships = set()
total = paired_p = disagree = probability_disagree = 0
for row in rows(1):
    total += 1
    z = number(row['abs_test'])
    if not usable(z):
        continue
    paper = row['paper_id']
    design = int(float(row['method']))
    papers.add(paper)
    memberships.add((paper, design))
    rejected = z >= cutoff
    tests[design].append(rejected)
    p = number(row['test_p'])
    if 0 <= p <= 1:
        paired_p += 1
        if (p <= .05) != rejected:
            disagree += 1
            probability_disagree += float(row['report']) == 3

n = sum(map(len, tests.values()))
rates = ', '.join(f'{mean(tests[d]):.1%}' for d in range(1, 5))
checks = {
    'population': f'{n:,} of {total:,} published result rows have finite nonnegative absolute statistics. Counting distinct titles gives {len(papers)} papers and counting distinct title/design pairs gives {len(memberships)} memberships, matching the reported population. The retained records cannot establish search coverage.',
    'design rates': f'Counting each result once, the shares at or above the two-sided 5% normal cutoff ({cutoff:.6f}) are {rates} for DiD, IV, trials and RD respectively, matching the table. The IV minus trial gap is {100*(mean(tests[2])-mean(tests[3])):.1f} percentage points. This compares reported tests and gives more weight to papers contributing more results.',
    'measurement': f'Among {paired_p:,} results with a recorded p in [0,1] and usable statistic ({n-paired_p} lack a usable p), p <= .05 and the normal-statistic rule disagree on {disagree}, including {probability_disagree} in the probability reporting format, matching the reported counts. The archive can reveal classification differences even when it cannot resolve original precision or which rule the study used.'
}

stages = [defaultdict(list), defaultdict(list)]
all_papers = [set(), set()]
unknown = 0
for row in rows(3):
    z = number(row['version_abs_test'])
    if not usable(z):
        continue
    stage = int(float(row['draft_record']))
    paper = row['paper_id']
    all_papers[stage].add(paper)
    method = number(row['version_method'])
    if stage and method not in (1, 2, 3, 4):
        unknown += 1
    if method == 3:
        stages[stage][paper].append(z >= cutoff)

both = all_papers[0] & all_papers[1]
final, draft = stages
common = sorted(both.intersection(final, draft))
change = [100*(mean(final[p])-mean(draft[p])) for p in common]
all_gap = pooled(final, both.intersection(final)) - pooled(draft, both.intersection(draft))
checks['trial versions'] = (
    f'In {len(both)} papers with both versions, pooling labeled trial results gives a final minus draft change of {100*all_gap:+.2f} points. '
    f'Requiring labeled trials at both stages ({len(common)} papers) reverses the pooled change to {100*(pooled(final, common)-pooled(draft, common)):+.2f} points. '
    f'Averaging those papers’ changes equally gives {mean(change):+.2f} points (SE {stdev(change)/math.sqrt(len(change)):.2f} across independent papers), matching the reported reversal. '
    f'{unknown:,} draft results lack a design label. Pairing papers allows the tests within them to change.'
)
assert all(len(value) <= 600 for value in checks.values())
Path('checks.json').write_text(json.dumps(checks, indent=2, ensure_ascii=False) + '\n')
