#!/usr/bin/env python3
"""Rebuild a submitted paper and replay its analysis against the frozen author inputs."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from check_latex import engine_commands
from curate_benchmarks import read_record, require, sha, verify_freeze
from run_replication import run_replication


def public_pdf_sha(path):
    """A private submission can attach its input data. Never ship such a PDF in a reading copy."""
    listing = subprocess.check_output(['pdfdetach', '-list', str(path.resolve())], timeout=30,
                                      env=dict(os.environ, LC_ALL='C'))
    require(listing.strip() == b'0 embedded files', 'public PDF contains attachments or cannot be checked')
    return sha(path)


def replay_deadline():
    """CPU-only replay of a simulation can take minutes even without a model turn."""
    seconds = int(os.environ.get('ECON_REPLAY_SECONDS', '1200'))
    require(seconds > 0, 'ECON_REPLAY_SECONDS must be a positive integer')
    return seconds


def verify(frozen, submission, output, *, resume=False):
    _, commitment, names = verify_freeze(frozen, frozen.name)
    return verify_inputs(frozen / 'public', names, commitment, submission, output, resume=resume)


def verify_inputs(public, names, commitment, submission, output, *, resume=False):
    """Build and replay only against the inputs checked by the caller's release adapter."""
    receipt_hash = sha(submission / 'receipt.json')
    receipt = read_record(submission / 'receipt.json')
    require(receipt['release_receipt_sha256'] == commitment, 'wrong frozen packet')
    if names:
        require(receipt['author_input_sha256'] == {n: sha(public / n) for n in names}, 'author inputs changed')
    require('manuscript.tex' in receipt['output_sha256'], 'missing manuscript commitment')
    for name, digest in receipt['output_sha256'].items():
        require(name in ('manuscript.tex', 'analysis.py', 'results.json') and sha(submission / name) == digest,
                'unverified submission file')
    checkpoint = output / 'verification.json'
    if resume and checkpoint.is_file():
        previous = read_record(checkpoint)
        if 'receipt_sha256' in previous and previous.get('pdf_sha256') and previous.get('tex_exit') == 0:
            require(previous['receipt_sha256'] == receipt_hash and sha(output/'manuscript.pdf') == previous['pdf_sha256'],
                    'verification checkpoint changed')
            if 'analysis.py' not in receipt['output_sha256'] or previous.get('clean_data_replay') is True:
                return previous
    output.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in receipt['output_sha256']:
            shutil.copyfile(submission / name, root / name)
        for name in names:
            dest = root / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(public / name, dest)
        if 'analysis.py' in receipt['output_sha256']:
            seconds = replay_deadline()
            replay = run_replication(root, [['codex', 'sandbox', '-P', ':workspace', '--',
                                            sys.executable, '-I', 'analysis.py']],
                                     names, ['results.json'], Path('results.json'), timeout=seconds,
                                     exact_json_results=True)
            match = ('json-content' if 'results.json' in replay.get('equivalent_json_different_bytes', [])
                     else 'byte-identical')
            checked = {'clean_data_replay': replay['clean_replay_verified'], 'replay_errors': replay['errors'],
                       'replay_match': match if replay['clean_replay_verified'] else 'failed',
                       'replay_deadline_seconds': seconds,
                       'replay_elapsed_seconds': replay.get('execution_duration_seconds'),
                       'replay_timed_out': any(cmd['exit_code'] == -1 for cmd in replay['commands']),
                       'regenerated_results_sha256': replay.get('generated_sha256', {}).get('results.json')}
        else:
            checked = {'clean_data_replay': None, 'replay_errors': []}
        env = {**os.environ, 'openin_any': 'p', 'openout_any': 'p'}
        for command in engine_commands('pdflatex', root / 'manuscript.tex', root):
            try:
                result = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=90)
                checked['tex_exit'] = result.returncode
            except (OSError, subprocess.TimeoutExpired) as exc:
                checked['tex_exit'] = None
                checked['tex_error'] = type(exc).__name__
                break
            if result.returncode:
                break
        if checked.get('tex_exit') == 0 and (root / 'manuscript.pdf').is_file():
            shutil.copyfile(root / 'manuscript.pdf', output / 'manuscript.pdf')
            checked['pdf_sha256'] = sha(output / 'manuscript.pdf')
        else:
            (output / 'manuscript.pdf').unlink(missing_ok=True)
    checked['receipt_sha256'] = receipt_hash
    checkpoint.write_text(json.dumps(checked, indent=2) + '\n')
    return checked


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('frozen', 'submission', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.frozen, args.submission, args.output)))
