#!/usr/bin/env python3
"""Read, review, freeze, write and score each verified candidate independently."""
import argparse
import fcntl
import json
from pathlib import Path
import subprocess
import tempfile

from blind_agent_turn import PAUSE_REASONS, timeout_reason
from collect_papers import save
from curate_benchmarks import CASE_ID, batch, read_record, require, safe_path, verify_freeze
from read_benchmarks import run as read_candidates
from score_reconstruction import score
from revise_reconstruction import editorial_loop
from verify_reconstruction_output import verify
from write_from_packet import CONDITIONS, submit


def paired_change(first, last):
    before, after = [read_record(p/'fidelity.json') for p in (first, last)]
    maximum = before['denominator']
    require(maximum == after['denominator'] and maximum > 0 and before['items'].keys() == after['items'].keys(),
            'cannot compare different rubrics')
    return {'initial': before['total'], 'final': after['total'], 'maximum': maximum,
            'change_pp': 100*(after['total'] - before['total'])/maximum,
            'item_changes': {key: [row['score'], after['items'][key]['score']]
                             for key, row in before['items'].items() if row['score'] != after['items'][key]['score']}}


def process(root, candidate, folder, model, author_timeout, condition='audit', retry_timeout=None, rounds=2, compare_drafts=False):
    key = candidate['id']
    with tempfile.TemporaryDirectory() as export, tempfile.NamedTemporaryFile(
        mode='w+', dir=root, suffix='.json'
    ) as selected:
        single = Path(selected.name)
        json.dump({'cases': [candidate]}, selected)
        selected.flush()
        entry = read_candidates(single, model)[key]
        if entry['status'] != 'review-pass':
            return entry

        selected.seek(0)
        selected.truncate()
        json.dump({'cases': ['cases/' + key]}, selected)
        selected.flush()
        for action in ('freeze', 'export'):
            result = batch(action, single, Path(export) if action == 'export' else None)[key]
            require(result['status'] != 'blocked', result.get('reason', 'release failed'))

        frozen = root / 'frozen' / key
        submitted = safe_path(folder, 'author')
        stamp, commitment, files = verify_freeze(frozen, key)
        expected = {n: stamp['files']['public/' + n] for n in files}
        limits = [author_timeout] if retry_timeout is None else [author_timeout, retry_timeout]
        receipt = submit(Path(export) / key, expected, commitment, folder, condition, model, limits)
        original = verify(frozen, submitted, safe_path(folder, 'verification'))
        target = folder
        if rounds:
            target = editorial_loop(Path(export)/key, expected, commitment, submitted, folder, model)
            submitted = target/'author'
        checks = read_record(target/'verification/verification.json') if rounds else original
        paired = {}
        if compare_drafts:
            require(rounds == 2, 'paired scoring requires two revision rounds')
            # Both manuscripts are fixed. Lock both reference-free reviews before opening either key.
            for path in (folder, target):
                score(frozen, path/'author', path/'review', model=model, phase='quality')
            score(frozen, folder/'author', folder/'review', model=model)
        scores = score(frozen, submitted, safe_path(target, 'review'), model=model)
        if compare_drafts:
            paired['comparison'] = paired_change(folder/'review', target/'review')
        complete = (scores['met_frozen_rubric'] and bool(checks.get('pdf_sha256'))
                    and ('analysis.py' not in receipt['output_sha256'] or checks['clean_data_replay'] is True))
        return {**paired, 'status': 'scored', 'rounds': rounds, 'final_submission': str(submitted.relative_to(folder)),
                'scores': scores, 'verification': checks,
                'verified_full_rubric_and_artifacts': complete}


def run(manifest, results, model, author_timeout=480, condition='audit', retry_timeout=None, rounds=2, compare_drafts=False):
    require(not compare_drafts or rounds == 2, 'paired scoring requires two revision rounds')
    require(rounds in (0, 2), 'use two rounds or the zero-round control')
    root = manifest.resolve().parent
    candidates = read_record(manifest)['cases']
    require(author_timeout > 0 and (retry_timeout is None or retry_timeout > 0), 'author time limit must be positive')
    ids = [candidate['id'] for candidate in candidates]
    require(ids and len(ids) == len(set(ids)) and all(CASE_ID.fullmatch(k) for k in ids), 'invalid case IDs')
    results.mkdir(mode=0o700, parents=True, exist_ok=True)
    statuses = {}
    for candidate in candidates:
        key = candidate['id']
        folder = safe_path(results, key)
        folder.mkdir(mode=0o700, exist_ok=True)
        with safe_path(folder, '.dispatch.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                statuses[key] = {'status': 'already_running'}
                continue
            try:
                status = process(root, candidate, folder, model, author_timeout, condition, retry_timeout, rounds, compare_drafts)
            except subprocess.TimeoutExpired as exc:
                status = {'status': 'blocked', 'reason': timeout_reason(exc), 'timeout_seconds': exc.timeout}
            except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
                status = {'status': 'blocked', 'reason': str(exc)}
            save(safe_path(folder, 'status.json'), status)
            statuses[key] = status
            print(json.dumps({key: status}), flush=True)
            if status.get('reason') in PAUSE_REASONS:
                break
    return statuses


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path, help='private verified candidate manifest')
    parser.add_argument('results', type=Path, help='private working directory')
    parser.add_argument('--model', default='gpt-6.2-astra')
    parser.add_argument('--condition', choices=CONDITIONS, default='audit')
    parser.add_argument('--rounds', type=int, choices=(0, 2), default=2, help='Two blind rounds, or 0 for control')
    parser.add_argument('--author-timeout', type=int, default=480, help='Prespecified seconds per author session')
    parser.add_argument('--retry-author-timeout', type=int, help='Allow one fresh attempt only after a timeout')
    parser.add_argument('--compare-drafts', action='store_true', help='Also score the starting draft after both revisions')
    args = parser.parse_args(argv)
    if args.compare_drafts and not args.rounds:
        parser.error('--compare-drafts requires two rounds')
    result = run(args.manifest, args.results, args.model, args.author_timeout, args.condition, args.retry_author_timeout,
                 args.rounds, args.compare_drafts)
    return int(any(item['status'] != 'scored' for item in result.values()))


if __name__ == '__main__':
    raise SystemExit(main())
