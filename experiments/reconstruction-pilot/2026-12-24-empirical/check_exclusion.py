"""Check the conflicting sample descriptions after the ballot packet was held."""
from collections import Counter
from pathlib import Path
from zipfile import ZipFile
import csv
import hashlib
import io
import json
import math
import re
import subprocess
import sys

ARCHIVE = 'e9913d6d2cc7c8a1e3bfb114c98a97cbcbb2a763ee7c6c62b6c15f4d439a7d2f'


def check(archive, article, supplement):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE:
        raise ValueError('expected Zenodo 12755014 replication archive')
    def text(file, page):
        return subprocess.check_output(['pdftotext','-layout','-f',page,'-l',page,file,'-']).decode()
    main, appendix = text(article,'21'), text(supplement,'11')
    assert 'excluding the center-left party' in main and 'Table AIX' in main
    assert 'TABLE AIX' in appendix and 'WITHOUT LEFT PARTY' in appendix
    assert re.search(r'Observations\s+6598\b',main) and re.search(r'Observations\s+4086\b',appendix)
    with ZipFile(archive) as z:
        def member(name):
            path, = [n for n in z.namelist() if n.endswith('/'+name) and not n.startswith('__MACOSX/')]
            return z.read(path).decode('latin1')
        script = member('09_table_A9.do').splitlines()
        source = 'database_fiscal_policy_merged_with_treatment'
        assert source+'.dta' in script[13]
        assert script[15].strip() == 'drop if sample_party=="center_left_party"'
        assert 'ivreg2 ln_fiscal_policy_main_var focal_position_in_ballot' in script[26]
        data = csv.DictReader(io.StringIO(member(source+'.csv')), strict=True)
        outcome, = [n for n in data.fieldnames if n.startswith('ln_fiscal_policy_main_var')]
        counts = Counter()
        total = 0
        for row in data:
            total += 1
            if row[outcome] not in ('','.'):
                assert math.isfinite(float(row[outcome]))
                counts[row['sample_party']] += 1
    available = sum(counts.values())
    by_code = available-counts['center_left_party']
    by_caption = available-counts['left_party']
    assert (total,available,by_code,by_caption) == (7067,6598,4086,4546)
    return dict(rows=total, outcome_observed=available, exclude_center_left=by_code,
                exclude_left=by_caption, printed_appendix=4086, archive_sha256=ARCHIVE)


if __name__ == '__main__':
    print(json.dumps(check(*map(Path,sys.argv[1:])),indent=2))
