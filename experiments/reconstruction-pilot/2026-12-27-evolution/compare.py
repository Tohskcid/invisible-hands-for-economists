"""Recompute the pilot's equal-paper means with and without pooling repeat grades."""
import json
from pathlib import Path
from statistics import mean

here = Path(__file__).parent
design = json.loads((here/'design.json').read_text())
arms = design['arms']
files = sorted(here.glob('q*-summary.json'))
assert len(files) == len(design['development']) + 1
rows = []
for path in files:
    study = json.loads(path.read_text())
    data = study['arms']
    assert set(data) == set(arms)
    assert len({v['fidelity'][1] for v in data.values()}) == 1
    raw = [100 * data[a]['fidelity'][0] / data[a]['fidelity'][1] for a in arms]
    pooled = raw.copy()
    if study['evolution']['same_as_teams']:
        assert data['teams']['pdf_sha256'] == data['evolution']['pdf_sha256']
        assert data['teams']['claims'] == data['evolution']['claims']
        pooled[-2:] = [mean(raw[-2:])] * 2
    counts = [data[a]['research_sessions'] for a in arms]
    counts[-1] += counts[-2]
    assert counts[-1] == study['evolution']['sessions_including_teams']
    f1 = [100 * data[a]['claims']['f1'] for a in arms]
    rows.append((raw, pooled, f1, counts))
    print(path.stem, 'pooled %', [round(x, 2) for x in pooled])
print(*arms)
for metric, block in zip(('raw %', 'pooled %', 'claim F1 %', 'sessions'), zip(*rows)):
    print(metric, [round(mean(values), 2) for values in zip(*block)])
