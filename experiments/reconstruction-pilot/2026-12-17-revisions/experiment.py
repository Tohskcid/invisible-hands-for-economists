"""Prospective two-round paired study. Keep all author inputs separate from evaluation."""
import sys
import fcntl
import json
from pathlib import Path
from contextlib import contextmanager
import shutil
import tempfile

STUDY = Path(__file__).resolve().parent
ROOT = STUDY.parents[2]
sys.path.insert(0, str(STUDY.with_name('2026-12-17-retest')))
import retest
from curate_benchmarks import verify_freeze, require, read_record, sha, inventory
from revise_reconstruction import GUIDE, checked_draft, editorial_loop, record
from write_from_packet import submit
from verify_reconstruction_output import verify_inputs

DESIGN = read_record(STUDY/'design.json')
WORK = ROOT/'output/reconstruction-revisions-20261217'
MODEL = DESIGN['model']
NEW = DESIGN['eligible_new']


@contextmanager
def inputs(key):
    with tempfile.TemporaryDirectory() as tmp:
        packet = Path(tmp)
        if key in DESIGN['previous']:
            files, expected = retest.release(key)
            commitment = retest.DESIGN['cases'][key]['commitment_sha256']
        else:
            require(key in NEW, 'case outside design')
            frozen = retest.FROZEN/'frozen'/key
            stamp, commitment, names = verify_freeze(frozen, key)
            files = {n: frozen/'public'/n for n in names}
            expected = {n: stamp['files']['public/' + n] for n in names}
        for name, path in files.items():
            dest = packet / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, dest)
        require(inventory(packet, expected) == expected, 'release mismatch')
        yield packet, expected, commitment


def baseline(key, folder, packet, expected, commitment):
    if key in DESIGN['previous']:
        original = retest.WORK/key/'author'
        checked_draft(original, expected, commitment)
        require(sha(original/'receipt.json') == DESIGN['previous'][key]['receipt'], 'wrong baseline')
        return original
    directory = folder/'baseline'
    directory.mkdir(exist_ok=True)
    release = {'commitment': commitment, 'inputs': expected, 'design_sha256': sha(STUDY/'design.json')}
    if not (directory/'release.json').exists():
        require(not (retest.FROZEN/'automatic-runs'/key/'author').exists(), 'earlier author')
        record(directory/'release.json', release)
    require(release == read_record(directory/'release.json'), 'new task changed')
    submit(packet, expected, commitment, directory, 'audit', MODEL, DESIGN['new_draft_deadlines'])
    if not (directory/'verification/verification.json').exists():
        verify_inputs(packet, sorted(expected), commitment, directory/'author', directory/'verification')
    return directory/'author'


def execute(key, phase):
    require(key in NEW or key in DESIGN['previous'], 'unknown key')
    check = read_record(STUDY/'protocol-review.json')
    require(sha(GUIDE) == DESIGN['guide_sha256'] == check['guide_sha256']
            and check['review']['decision'] == 'pass', 'protocol not cleared')
    folder = WORK / key
    folder.mkdir(exist_ok=True, mode=0o700, parents=True)
    with (folder/'lock').open('a') as lock, inputs(key) as args:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        packet, expected, commitment = args
        source = baseline(key, folder, *args)
        if phase == 'baseline':
            return
        editorial_loop(packet, expected, commitment, source, folder, MODEL,
                       'revise2' if phase == 'score' else phase)
        print(key, phase, 'editorial stage verified', flush=True)
        if phase == 'score':
            from evaluate import evaluate
            evaluate(key, folder)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['baseline','review1','revise1','review2','revise2','score'])
    parser.add_argument('keys', nargs='+')
    args = parser.parse_args()
    for key in args.keys:
        execute(key, args.phase)
