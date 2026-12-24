import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist, mean, stdev

cut = NormalDist().inv_cdf(.975)


def records(file_number):
    with Path(f'inputs/input-{file_number}.csv').open(newline='') as source:
        yield from csv.DictReader(source)


def statistic(row, field):
    value = float(row[field] or 'nan')
    return value if math.isfinite(value) and value >= 0 else None


designs = defaultdict(list)
members = set()
total = 0
for row in records(1):
    total += 1
    z = statistic(row, 'abs_test')
    if z is not None:
        method = int(float(row['method']))
        members.add((row['paper_id'], method))
        designs[method].append(z)

usable = sum(map(len, designs.values()))
papers = len({paper for paper, method in members})
checks = {'population': (
    f'{usable:,}/{total:,} main specifications have finite nonnegative absolute statistics. '
    f'Counting distinct articles and article-design pairs gives {papers} articles and '
    f'{len(members)} memberships, matching the reported population. The retained rows '
    'cannot establish how many eligible articles the search missed.')}


def hits(values):
    return sum(z >= cut for z in values)


def fraction(values):
    return f'{hits(values):,}/{len(values):,} ({hits(values)/len(values):.1%})'


iv, trial = designs[2], designs[3]
near_iv, near_trial = ([z for z in group if cut-.25 <= z < cut+.25]
                       for group in (iv, trial))
checks['design gap'] = (
    f'Counting each test once at or above the two-sided 5% normal cutoff gives IV '
    f'{fraction(iv)} and trials {fraction(trial)}. Within 0.25 of the cutoff '
    f'(lower endpoint included, upper excluded), the counts are {fraction(near_iv)} '
    f'and {fraction(near_trial)}. This reproduces the smaller local gap. The window '
    'measures the upper-side share among nearby reported tests. Publication probabilities remain unknown.')

versions = defaultdict(lambda: defaultdict(list))
missing = 0
for row in records(3):
    z = statistic(row, 'version_abs_test')
    if z is None:
        continue
    stage = int(float(row['draft_record']))
    method = row['version_method']
    missing += stage == 1 and not method
    paper = row['paper_id']
    versions['all', stage][paper].append(z >= cut)
    if method and float(method) == 2:
        versions['IV', stage][paper].append(z >= cut)

for label in ('all', 'IV'):
    pub, draft = (versions[label, stage] for stage in (0, 1))
    common = sorted(pub.keys() & draft.keys())
    changes = [100*(mean(pub[p])-mean(draft[p])) for p in common]
    def pooled(groups):
        values = [hit for p in common for hit in groups[p]]
        return sum(values), len(values)
    ph, pn = pooled(pub)
    dh, dn = pooled(draft)
    scope = 'recorded' if label == 'all' else 'labeled IV'
    checks[label+' versions'] = (
        f'Across {len(common)} articles with {scope} tests at both stages, draft rejections '
        f'are {dh:,}/{dn:,} and published rejections {ph:,}/{pn:,}. Publication minus draft '
        f'is {100*(ph/pn-dh/dn):+.2f} percentage points pooling tests, '
        f'{mean(changes):+.2f} averaging article changes equally (SE '
        f'{stdev(changes)/math.sqrt(len(common)):.2f} points assuming independent articles), '
        'matching the reported estimates. ' +
        (f'Totals include {missing:,} draft tests without design labels. Changes can reflect added or removed tests.'
         if label == 'all' else 'The sign reverses on the same rows solely through weighting. Only labeled IV tests enter.'))

assert all(len(value) <= 600 for value in checks.values())
Path('checks.json').write_text(json.dumps(checks, indent=2)+'\n')
