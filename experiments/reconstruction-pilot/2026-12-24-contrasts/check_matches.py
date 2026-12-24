"""Verify two draft-version counts independently of the graded manuscripts."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def check(path):
    rec = json.loads((HERE/'q0202/r3/contrasts/receipt.json').read_text())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != rec['author_input_sha256']['inputs/input-3.csv']:
        raise ValueError('expected the original released version records')
    with path.open(encoding='utf-8', newline='') as stream:
        flags = Counter((r['draft_record'],r['table_match'],r['test_match'])
                        for r in csv.DictReader(stream, strict=True))
    published = flags.pop(('0.0','',''))
    assert published == 21740
    assert all(d=='1.0' and t in ('0.0','1.0') and x in ('0.0','1.0') for d,t,x in flags)
    both = flags['1.0','1.0','1.0']
    table = flags['1.0','1.0','0.0']
    test = flags['1.0','0.0','1.0']
    neither = flags['1.0','0.0','0.0']
    assert table+both == 7206 and test+both == 3420
    assert table+test+both+neither == sum(flags.values()) == 9287
    return dict(input_sha256=digest, published_flags_missing=published, draft_total=sum(flags.values()),
                table_matches=table+both, test_matches=test+both,
                both=both, table_only=table, test_only=test, neither=neither)


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1])), indent=2))
