"""Check the held q10802 packet for date coverage. No model calls or estimates."""
import csv
import hashlib
import json
import sys
from pathlib import Path


def check(inputs):
    hashes = {}
    def table(n):
        path = inputs/f'input-{n:03d}.csv'
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding='utf-8', newline='') as f:
            return list(csv.DictReader(f, strict=True))

    periods = [(r['state'], int(r['start_year']), int(r['end_year'])) for r in table(1)
               if r['coding_ruler'] and r['coding_state']]
    assert len(periods) == len(set(periods)) == 336
    assert all(a <= b for _,a,b in periods)
    spans = [set() for _ in periods]
    observed = {}
    for n, fields in [(5, ['series_a','series_b']), (7, ['strength']), (9, ['strength'])]:
        data = table(n)
        for field in fields:
            rows = [(r['state'], int(r['year']), int(r[field])) for r in data
                    if r[field] and 1 <= int(r[field]) <= 7]
            overlap, levels, changing = 0, set(), 0
            for i,(s,lo,hi) in enumerate(periods):
                hits = [(year,x) for state,year,x in rows if state==s and lo<=year<=hi]
                scores = {x for _,x in hits}
                overlap += bool(hits)
                changing += len(scores)>1
                levels.update(scores)
                spans[i].update(year for year,_ in hits)
            observed[f'{n:03d}/{field}'] = dict(periods=overlap, distinct_levels=len(levels),
                                                multiple_levels_within_period=changing)
    by_date = [len(years) for years in spans]
    assert all(0<=v<=hi-lo+1 for v,(_,lo,hi) in zip(by_date,periods))
    return dict(files=hashes, jointly_rated_periods=len(periods), by_series=observed,
                no_date=by_date.count(0), one_date=by_date.count(1),
                multiple_dates=sum(n>=2 for n in by_date),
                every_year=sum(v==hi-lo+1 for v,(_,lo,hi) in zip(by_date,periods)))


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1])), indent=2))
