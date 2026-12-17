"""Run from repository root. No raw packets, input data or trace files in the output study."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

STUDY = Path(__file__).resolve().parent
ROOT = STUDY.parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from blind_agent_turn import PAUSE_REASONS, timeout_reason
from curate_benchmarks import inventory, read_record, require, sha, verify_freeze
from verify_reconstruction_output import verify_inputs
from write_from_packet import AUDIT, COMMON, research_checks, write_checked_packet

DESIGN = read_record(STUDY / 'design.json')
FROZEN = ROOT / 'output/reconstruction-round2'
WORK = ROOT / 'output/reconstruction-retest-20261217'
LEGACY = ('theory', 'empirical')
RAW = ROOT / 'experiments/one-shot-reconstruction/2026-10-12/attempt/data/raw'
RAW_NAMES = {'input/observations.dat': 'public.dat', 'input/codebook': 'codebook',
             'input/wave1': 'survey1.nj', 'input/wave2': 'survey2.nj'}


def release(k):
    spec = DESIGN['cases'][k]
    prior = ROOT / spec['prior_case']
    require(sha(prior / 'public-task.json') == spec['task_sha256'], 'released question changed')
    if k in LEGACY:
        proof = prior / 'packet-commitment.json'
        require(sha(proof) == spec['commitment_sha256'], 'pilot commitment changed')
        stamp = read_record(proof)
        require(stamp['release_decision'].startswith('approved_'), 'pilot packet held')
        for name, digest in stamp['private_file_sha256'].items():
            require(sha(prior / 'sealed' / name) == digest, 'pilot evidence changed')
        inputs = {'public-task.json': prior / 'public-task.json'}
        expected = {'public-task.json': stamp['author_packet_sha256']}
        if k == 'empirical':
            review = read_record(prior / 'sealed/packet-review.json')
            expected.update(review['reviewed_author_inputs_sha256'])
            inputs.update({name: RAW / filename for name, filename in RAW_NAMES.items()})
    else:
        directory = FROZEN / 'frozen' / k
        stamp, commitment, names = verify_freeze(directory, k)
        require(commitment == spec['commitment_sha256'], 'frozen packet changed')
        inputs = {name: directory / 'public' / name for name in names}
        expected = {name: stamp['files']['public/' + name] for name in names}
    require(expected == {name: sha(path) for name, path in inputs.items()}, 'changed input bytes')
    require(expected['public-task.json'] == spec['task_sha256'], 'historical task mismatch')
    return inputs, expected


@contextmanager
def export(k):
    inputs, expected = release(k)
    with tempfile.TemporaryDirectory(prefix='packet-') as tmp:
        packet = Path(tmp)
        for name, source in inputs.items():
            target = packet / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        require(inventory(packet, expected) == expected, 'unreviewed input')
        yield packet, expected


def gate(k, packet):
    review = read_record(STUDY / 'guide-review.json')
    require(review['review']['decision'] == 'pass', 'guide on hold')
    require(sha(AUDIT) == DESIGN['guide_sha256'] == review['guide_sha256'], 'different instructions')
    require(hashlib.sha256(COMMON.encode()).hexdigest() == review['common_sha256'], 'base prompt changed')
    task = packet / 'public-task.json'
    require(research_checks(read_record(task)) == review['tasks'][sha(task)], 'unreviewed task map')


def author(k, folder, packet, expected):
    stamp = DESIGN['cases'][k]['commitment_sha256']
    dest = folder / 'author'
    if (dest / 'receipt.json').exists():
        receipt = read_record(dest / 'receipt.json')
        require(receipt['release_receipt_sha256'] == stamp and receipt['condition'] == 'audit'
                and receipt['author_input_sha256'] == expected, 'wrong previous submission')
        return
    for attempt, deadline in enumerate(DESIGN['deadlines_seconds'], 1):
        failed = folder / f'timeout-{attempt}.json'
        if failed.exists():
            continue
        if dest.exists():
            require(not any(dest.iterdir()), 'inspect interrupted run before continuing')
            dest.rmdir()
        try:
            write_checked_packet(packet, expected, stamp, dest, 'audit', DESIGN['model'], deadline)
        except subprocess.TimeoutExpired as exc:
            info = {'attempt': attempt, 'reason': timeout_reason(exc), 'deadline_seconds': deadline}
            failed.write_text(json.dumps(info) + '\n')
            if dest.exists():
                dest.rename(folder / f'interrupted-{attempt}')
            print(k, info, flush=True)
            continue
        return
    raise RuntimeError('author deadlines exhausted')


def run(k, phase):
    if phase == 'preflight':
        with export(k) as (packet, _):
            gate(k, packet)
        return 'verified'
    folder = WORK / k
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (folder / 'lock').open('a') as lock, export(k) as (packet, expected):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        gate(k, packet)
        if phase == 'author':
            author(k, folder, packet, expected)
        stamp = DESIGN['cases'][k]['commitment_sha256']
        submitted = folder / 'author'
        if phase in ('author', 'verify'):
            checks = verify_inputs(packet, sorted(expected), stamp, submitted, folder / 'verification')
            return {'pdf': bool(checks.get('pdf_sha256')), 'replay': checks['clean_data_replay']}
        from judge import assess
        return assess(k, folder, phase)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('preflight', 'author', 'verify', 'quality', 'both'))
    parser.add_argument('ids', nargs='*')
    args = parser.parse_args()
    failed = False
    for key in args.ids or DESIGN['cases']:
        require(key in DESIGN['cases'], 'unknown case')
        print(key, args.phase, flush=True)
        try:
            print(key, run(key, args.phase), flush=True)
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
            print(key, type(exc).__name__, str(exc)[:140], flush=True)
            failed = True
            if str(exc) in PAUSE_REASONS:
                break
    raise SystemExit(int(failed))
