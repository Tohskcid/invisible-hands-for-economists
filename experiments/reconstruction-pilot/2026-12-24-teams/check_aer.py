"""Independently check the two quantitative flags without changing any grades."""
import json
from pathlib import Path
from statistics import NormalDist
import sys

import numpy as np
import pandas as pd

from curate_benchmarks import read_record, require, sha, verify_freeze


def check(frozen, study):
    summary = read_record(Path(__file__).with_name('q0202-summary.json'))
    _, release, _ = verify_freeze(frozen, 'q0202')
    require(release == summary['release'] and sha(study/'grade-lock.json') == summary['grade_lock'],
            'wrong benchmark or submissions')
    locks = read_record(study/'grade-lock.json')
    outputs = {}
    for arm in ('teams', 'adapted'):
        folder = study/arm/locks[arm]['final']/'author'
        receipt = folder/'receipt.json'
        require(sha(receipt) == locks[arm]['receipt'] and
                sha(study/'scores'/arm/'fidelity.json') == summary['arms'][arm]['fidelity_sha256'],
                'changed receipt or judgment')
        for name, digest in read_record(receipt)['output_sha256'].items():
            require(sha(folder/name) == digest, 'changed submission')
        outputs[arm] = read_record(folder/'results.json')

    data = pd.read_csv(frozen/'public/inputs/input-1.csv')
    data = data[np.isfinite(data.abs_test) & (data.abs_test >= 0)]
    papers = np.unique(data.paper_id)
    rd = data[data.method == 4]
    offset = (rd.abs_test - NormalDist().inv_cdf(.995)) / .30
    mass = (4 - 6*offset.abs()) / rd.groupby('paper_id').abs_test.transform('size')
    # Preserve the submitted draws, but aggregate the two sides separately by article.
    draws = np.random.default_rng(20212).multinomial(len(papers), np.full(len(papers), 1/len(papers)), 999)
    counts = []
    for use in (offset.between(-1, 0, inclusive='left'), offset.between(0, 1)):
        sums = mass[use].groupby(rd.paper_id).sum().reindex(papers, fill_value=0)
        counts.append(int(np.count_nonzero(draws @ sums.to_numpy() <= 0)))
    signed = outputs['teams']['window']['(2.576, 0.3, 4)'][1]
    require([n/999 for n in counts] == signed, 'bootstrap mismatch')

    keys = ['journal_id', 'year', 'report']
    cells = data.groupby(keys).method.nunique()
    common = data.set_index(keys).loc[cells[cells == 4].index]
    rates = {}
    for code in (1, 2):
        z = common.loc[common.method == code, 'abs_test']
        rates[code] = int((z >= NormalDist().inv_cdf(.975)).sum()) / len(z)
        require([len(z), rates[code]] == outputs['adapted']['std'][str(code)][:2], 'overlap mismatch')
    return dict(nonpositive_counts=counts, raw_gap_pp=100*(rates[2]-rates[1]))


if __name__ == '__main__':
    print(json.dumps(check(*map(Path, sys.argv[1:]))))
