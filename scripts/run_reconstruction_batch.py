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


def process(root, candidate, folder, model, author_timeout, condition='audit', retry_timeout=None,
            rounds=2, compare_drafts=False, *, second_draft=False, inventory_first=False,
            compute_seconds=None, replication_check=False):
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
        require(compute_seconds is None or len(files)>1, 'staged analysis needs supplied data')
        require(not replication_check or (rounds==2 and len(files)>1),
                'replication checks need two revision rounds and supplied data')
        expected = {n: stamp['files']['public/' + n] for n in files}
        limits = [author_timeout] if retry_timeout is None else [author_timeout, retry_timeout]
        receipt = submit(Path(export) / key, expected, commitment, folder, condition, model, limits)
        original = verify(frozen, submitted, safe_path(folder, 'verification'), resume=True)
        require(original.get('pdf_sha256') and (len(files) == 1 or original['clean_data_replay']),
                'primary draft failed verification')
        target, control = folder, None
        packet = Path(export)/key
        options = dict(compute_seconds=compute_seconds, replication_check=replication_check)
        if second_draft:
            # A scored ordinary run cannot be extended into a prospective experiment.
            scored_arms = [folder, folder/'round2', folder/'comparison/round2']
            if any((arm/'review/quality.json').exists() for arm in scored_arms):
                required = scored_arms if compare_drafts else [scored_arms[-1]]
                require(all((arm/'author/receipt.json').exists() for arm in required)
                        and (folder/'independent/author/receipt.json').exists(),
                        'grading already started before all comparison drafts were fixed')
            independent = folder/'independent'
            independent.mkdir(exist_ok=True, mode=0o700)
            alternative = 'audit' if condition == 'coverage' else 'coverage'
            submit(packet, expected, commitment, independent, alternative, model, limits)
            other = verify(frozen, independent/'author', independent/'verification', resume=True)
            require(other.get('pdf_sha256') and (len(files) == 1 or other['clean_data_replay']),
                    'independent draft failed verification')
            # Keep the intervention separate from the ordinary two-round control.
            if compare_drafts:
                control = editorial_loop(packet, expected, commitment, submitted, folder, model, **options)
            target = editorial_loop(packet, expected, commitment, submitted, folder/'comparison', model,
                                    second=independent/'author', inventory_first=inventory_first, **options)
        elif rounds:
            target = editorial_loop(packet, expected, commitment, submitted, folder, model, **options)
        submitted = target/'author'
        checks = read_record(target/'verification/verification.json') if rounds else original
        paired = {}
        if compare_drafts:
            require(rounds == 2, 'paired scoring requires two revision rounds')
            # Fix every manuscript and lock all reference-free reviews before opening the key.
            arms = (folder, control, target) if control else (folder, target)
            for path in arms:
                score(frozen, path/'author', path/'review', model=model, phase='quality')
            score(frozen, folder/'author', folder/'review', model=model)
            if control:
                score(frozen, control/'author', control/'review', model=model)
        scores = score(frozen, submitted, safe_path(target, 'review'), model=model)
        if compare_drafts:
            paired['comparison'] = paired_change(folder/'review', target/'review')
            if control:
                paired['ordinary_revision'] = paired_change(folder/'review', control/'review')
                paired['comparison_vs_ordinary'] = paired_change(control/'review', target/'review')
        complete = (scores['met_frozen_rubric'] and bool(checks.get('pdf_sha256'))
                    and ('analysis.py' not in receipt['output_sha256'] or checks['clean_data_replay'] is True))
        return {**paired, 'status': 'scored', 'rounds': rounds, 'final_submission': str(submitted.relative_to(folder)),
                'scores': scores, 'verification': checks,
                'verified_full_rubric_and_artifacts': complete}


def progress(folder):
    """Read existing checkpoints without opening manuscripts, scores, or the reference."""
    def snapshot(path):
        if not path.is_file():
            return {}
        try:
            return read_record(path)
        except (OSError, ValueError):
            return {}  # A concurrent writer may not have finished its JSON.

    if not folder.exists():
        return {'status':'not_started'}
    lock = folder/'.dispatch.lock'
    running = False
    if lock.exists():
        with lock.open('r') as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                running = True
    previous = {} if running else snapshot(folder/'status.json')
    state = 'running' if running else previous.get('status','interrupted')
    if previous.get('reason') in PAUSE_REASONS:
        state = 'paused'
    arms = {}
    for name in ('baseline','independent','round1','round2','comparison/round1','comparison/round2'):
        arm = folder if name=='baseline' else folder/name
        if not arm.is_dir():
            continue
        stage = 'pending'
        if (arm/'inventory.json').is_file():
            stage = 'inventory_recorded'
        if (arm/'replication/receipt.json').is_file():
            stage = 'replication_recorded'
        if (arm/'referee.json').is_file():
            stage = 'referee_recorded'
        analysis = arm/'analysis-stage'
        if (analysis/'code.json').is_file():
            stage = 'code_recorded'
            if (analysis/'production.json').is_file():
                stage = 'production_recorded'
            elif (analysis/'extension-failed.private.json').is_file() or (
                    (analysis/'failed.private.json').is_file() and not (analysis/'extension.json').is_file()):
                stage = 'production_failed'
        if (arm/'author/receipt.json').is_file():
            stage = 'submitted'
            check = snapshot(arm/'verification/verification.json')
            if check:
                passed = (check.get('tex_exit')==0 and bool(check.get('pdf_sha256'))
                          and (not (arm/'author/analysis.py').exists() or check.get('clean_data_replay') is True))
                stage = 'verification_passed' if passed else 'verification_failed'
        arms[name] = {'last_checkpoint':stage, 'timeouts':len(list(arm.glob('timeout-*.json'))),
                      'review_files':[k for k in ('quality','fidelity') if (arm/'review'/f'{k}.json').is_file()]}
    return {'status':state,'arms':arms}


def run(manifest, results, model, author_timeout=480, condition='audit', retry_timeout=None,
        rounds=2, compare_drafts=False, *, second_draft=False, inventory_first=False,
        compute_seconds=None, replication_check=False):
    require(not compare_drafts or rounds == 2, 'paired scoring requires two revision rounds')
    require(not second_draft or rounds == 2, 'second draft requires two revision rounds')
    require(not inventory_first or second_draft, 'inventory requires a second draft')
    require(not replication_check or rounds==2, 'replication checks require two revision rounds')
    require(compute_seconds is None or (rounds==2 and type(compute_seconds) is int and compute_seconds>0),
            'staged analysis requires two rounds and a positive deadline')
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
                status = process(root, candidate, folder, model, author_timeout, condition, retry_timeout,
                                 rounds, compare_drafts, second_draft=second_draft,
                                 inventory_first=inventory_first, compute_seconds=compute_seconds,
                                 replication_check=replication_check)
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
    parser.add_argument('--status', action='store_true',
                        help='Read current worker locks and checkpoints only. No model calls or file changes.')
    parser.add_argument('--model', default='gpt-6.2-astra')
    parser.add_argument('--condition', choices=CONDITIONS, default='audit')
    parser.add_argument('--rounds', type=int, choices=(0, 2), default=2, help='Two blind rounds, or 0 for control')
    parser.add_argument('--author-timeout', type=int, default=480, help='Prespecified seconds per author session')
    parser.add_argument('--retry-author-timeout', type=int, help='Allow one fresh attempt only after a timeout')
    parser.add_argument('--compare-drafts', action='store_true', help='Also score the starting draft after both revisions')
    parser.add_argument('--second-draft', action='store_true',
                        help='Let referee 1 compare independent drafts. With --compare-drafts also run the ordinary control.')
    parser.add_argument('--inventory-first', action='store_true',
                        help='With --second-draft, give the first comparison referee a blind evidence inventory.')
    parser.add_argument('--replication-check', action='store_true',
                        help='Independently recompute claims before referee 2 in each data-backed revision arm.')
    parser.add_argument('--compute-seconds', type=int,
                        help='Stage data-backed revisions with separate code and writing turns in all arms.')
    args = parser.parse_args(argv)
    if args.status:
        keys = [entry['id'] for entry in read_record(args.manifest)['cases']]
        require(keys and len(keys)==len(set(keys)) and all(CASE_ID.fullmatch(k) for k in keys),'invalid case IDs')
        print(json.dumps({k:progress(safe_path(args.results,k)) for k in keys},indent=2))
        return 0
    if (args.compare_drafts or args.second_draft) and not args.rounds:
        parser.error('draft comparison requires two rounds')
    if args.inventory_first and not args.second_draft:
        parser.error('--inventory-first requires --second-draft')
    if args.replication_check and not args.rounds:
        parser.error('--replication-check requires two revision rounds')
    if args.compute_seconds is not None and (not args.rounds or args.compute_seconds<=0):
        parser.error('--compute-seconds requires two rounds and a positive deadline')
    result = run(args.manifest, args.results, args.model, args.author_timeout, args.condition, args.retry_author_timeout,
                 args.rounds, args.compare_drafts, second_draft=args.second_draft,
                 inventory_first=args.inventory_first, compute_seconds=args.compute_seconds,
                 replication_check=args.replication_check)
    return int(any(item['status'] != 'scored' for item in result.values()))


if __name__ == '__main__':
    raise SystemExit(main())
