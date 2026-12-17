#!/usr/bin/env python3
"""Write one manuscript from an independently frozen, exported task."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import shutil
import subprocess
import tempfile

from blind_agent_turn import TurnTimeout, account_environment, check_completion, json_events, model_slot, run_turn, timeout_reason
from curate_benchmarks import inventory, read_record, require, sha, verify_freeze


GUIDANCE = Path(__file__).resolve().parents[1] / 'references/reconstruction_coverage.md'
AUDIT = GUIDANCE.with_name('reconstruction_audit.md')
CONTRASTS = GUIDANCE.with_name('reconstruction_contrasts.md')
AUDITED = ('audit', 'contrasts')
CONDITIONS = ('standard', 'coverage', *AUDITED)
COMMON = """Write a complete, self-contained economics working paper in English addressing the released task. Include substantive arguments and derivations, assumptions and boundaries, and an honest statement of missing components. Put a brief disclosure of recognition or recollection at the top as a LaTeX comment, and do not use recollection of the target as evidence. Use only the supplied task and permitted inputs. No external literature, network, additional agents or search for a target. Do not mention a treatment assignment. Return one compilable LaTeX article delimited by \\documentclass and \\end{document}, without Markdown. Place the recognition comment immediately after the documentclass line."""


def research_checks(task):
    """Only refer to locations already visible to the author. Never consult the answer key."""
    checks = ['question']
    for key in ('conditions', 'scope', 'required_outputs'):
        fields = task.get(key)
        if isinstance(fields, (dict, list)):
            checks.extend(f'{key} entry {i+1}' for i in range(len(fields)))
        elif fields:
            checks.append(key)
    return {f'C{i:02}': name for i, name in enumerate(checks, 1)}


def check_ledger(manuscript, checks, *, design=False):
    marker = r'DESIGN[ \t]+([a-z]+)' if design else r'CHECK[ \t]+(C\d+)'
    markers = re.findall(r'^[ \t]*%[ \t]*'+marker+r'[ \t]*\|[ \t]*(supported|partial|open)[ \t]*\|[ \t]*(.+)$',
                         manuscript, re.MULTILINE)
    records = {key: {'status': status, 'locator': locator.strip()} for key, status, locator in markers
               if key in checks and locator.strip()}
    # The judge should know a disclosure was submitted without reading names or recalled results.
    disclosure = bool(re.search(r'^[ \t]*%[ \t]*(?:recognition|recollection)\b[^\n]*:\s*[^\s%]',
                                manuscript, flags=re.IGNORECASE | re.MULTILINE))
    return {'checks': checks, 'reported': records, 'missing': sorted(set(checks) - records.keys()),
            'recognition_comment_present': disclosure,
            'unexpected_or_duplicate': len(markers) - len(records)}


@model_slot()
def data_turn(prompt, work, model, timeout):
    """Data authors use a fresh writable directory and the existing research CLI sandbox."""
    args = ['codex', 'exec', '--ephemeral', '--ignore-user-config', '--skip-git-repo-check', '--json',
            '-s', 'workspace-write', '--disable', 'multi_agent', '-m', model, '-C', str(work),
            '-c', 'web_search="disabled"', '-c', 'model_reasoning_effort="medium"', '-']
    env = account_environment()
    start = datetime.now(timezone.utc)
    with subprocess.Popen(args, cwd=work, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env=env, start_new_session=True) as proc:
        try:
            stdout, stderr = proc.communicate(prompt, timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            raise
        result = subprocess.CompletedProcess(args, proc.returncode, stdout, stderr)
    check_completion(result)
    try:
        events = json_events(result.stdout)
    except json.JSONDecodeError:
        # Preserve the exact stream for inspection in the caller's private workspace.
        (work/'malformed.private.jsonl').write_text(result.stdout)
        raise
    require(not any(e['type']=='turn.failed' or
                    (e['type']=='error' and not str(e.get('message','')).startswith('Reconnecting'))
                    for e in events), 'data author did not complete cleanly')
    done = [e for e in events if e['type'] == 'turn.completed']
    sessions = [e['thread_id'] for e in events if e['type'] == 'thread.started']
    require(len(done) == len(sessions) == 1, 'missing completed data author session')
    calls = [e['item']['type'] for e in events if e['type'] == 'item.completed']
    require(set(calls) <= {'command_execution', 'file_change', 'agent_message', 'reasoning'},
            'unexpected author tool; review data exposure before using manuscript')
    finish = datetime.now(timezone.utc)
    return {'model': model, 'reasoning': 'medium', 'start_utc': start.isoformat(), 'end_utc': finish.isoformat(),
            'elapsed_seconds': (finish-start).total_seconds(), 'deadline_seconds': timeout, 'usage': done[0]['usage'],
            'tool_calls': sum(c not in ('agent_message','reasoning') for c in calls),
            'events_sha256': hashlib.sha256(result.stdout.encode()).hexdigest(),
            'session_sha256': hashlib.sha256(sessions[0].encode()).hexdigest(),
            'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest()}, result.stdout


def write(frozen, packet, output, condition, model, timeout):
    receipt, commitment, files = verify_freeze(frozen, packet.name)
    expected = {n:receipt['files']['public/' + n] for n in files}
    return write_checked_packet(packet, expected, commitment, output, condition, model, timeout)


def submit(packet, expected, commitment, folder, condition, model, deadlines):
    """One committed submission. At most one prespecified fresh attempt after a timeout."""
    require(1 <= len(deadlines) <= 2 and all(type(t) is int and t > 0 for t in deadlines),
            'expected one or two positive author deadlines')
    dest = folder / 'author'
    require(not dest.is_symlink(), 'invalid author directory')
    blocked = folder / 'completed-before-timeout'
    if blocked.exists():
        raise RuntimeError('completed event before timeout; inspect interrupted session without retrying')
    if (dest / 'receipt.json').exists():
        receipt = read_record(dest / 'receipt.json')
        require(receipt['release_receipt_sha256'] == commitment and receipt['condition'] == condition
                and receipt['author_input_sha256'] == expected and receipt['model'] == model,
                'submission from different model, condition or release; use a fresh results directory')
        return receipt
    for number, seconds in enumerate(deadlines, 1):
        failed = folder / f'timeout-{number}.json'
        if failed.exists():
            require(read_record(failed)['deadline_seconds'] == seconds, 'author deadline changed')
            continue
        if dest.exists():
            require(not any(dest.iterdir()), 'inspect interrupted author files before continuing')
            dest.rmdir()
        try:
            return write_checked_packet(packet, expected, commitment, dest, condition, model, seconds)
        except subprocess.TimeoutExpired as exc:
            try:
                reason = timeout_reason(exc)
            except RuntimeError:
                # The CLI may hang after completion. Block a fresh author even after a restart.
                blocked.touch(exist_ok=False)
                raise
            info = {'attempt': number, 'reason': reason, 'deadline_seconds': seconds}
            with failed.open('x') as stream:
                stream.write(json.dumps(info) + '\n')
            if dest.exists():
                dest.rename(folder / f'interrupted-{number}')
    raise TurnTimeout('author deadlines exhausted; retained interrupted attempts')


def write_checked_packet(packet, expected, commitment, output, condition, model, timeout):
    files = sorted(expected)
    require(condition in CONDITIONS and timeout > 0, 'invalid condition or deadline')
    require(not packet.is_symlink() and inventory(packet, files) == expected, 'export differs from freeze')
    require(not output.exists() and not output.is_symlink(), 'use a fresh output directory')
    task = (packet/'public-task.json').read_text()
    guide = GUIDANCE.read_text() if condition == 'coverage' else ''
    if condition in AUDITED:
        checks = research_checks(json.loads(task))
        guide = AUDIT.read_text() + '\nPublic fields in display order (one-based):\n' + json.dumps(checks)
        if condition == 'contrasts':
            require(len(files)>1 and json.loads(task).get('mode')=='empirical',
                    'contrasts requires an empirical task with observation files')
            guide += '\n\n' + CONTRASTS.read_text()
    prompt = COMMON + '\n\n' + guide + '\n\nReleased task:\n' + task
    output.parent.mkdir(exist_ok=True, parents=True)
    output.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix='research-author-') as tmp:
        work = Path(tmp)
        if len(files) == 1:
            text, run = run_turn(prompt + '\nNo tools. Return your manuscript as your final response.',
                                 work, model=model, timeout=timeout)
            if text.startswith('```') and text.endswith('```'):
                text = '\n'.join(text.splitlines()[1:-1])
            require(text.lstrip().startswith(r'\documentclass') and text.rstrip().endswith(r'\end{document}'),
                    'author did not return a complete LaTeX file')
            (output/'manuscript.tex').write_text(text.strip()+'\n')
        else:
            for name in files:
                dest = work/name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(packet/name, dest)
            prompt += ('\nRead and write only inside this directory. Reconstruct the analysis from inputs, run it, '
                       'save self-contained Python analysis.py and numeric results.json, and write the final paper '
                       'to manuscript.tex. Use the provided filenames and assemble all publishable tables in the TeX.')
            try:
                run, trace = data_turn(prompt, work, model, timeout)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                partial = output / 'incomplete'
                for name in ('manuscript.tex', 'analysis.py', 'results.json'):
                    path = work / name
                    if path.is_file() and not path.is_symlink():
                        partial.mkdir(mode=0o700, exist_ok=True)
                        shutil.copyfile(path, partial / name)
                raise
            (output/'events.private.jsonl').write_text(trace)
            require(all(not (work/n).is_symlink() and sha(work/n)==v for n,v in expected.items()), 'input changed')
            for name in ['manuscript.tex','analysis.py','results.json']:
                path = work/name
                require(path.is_file() and not path.is_symlink() and path.stat().st_size, f'missing {name}')
                shutil.copyfile(path, output/name)
            json.loads((output/'results.json').read_text())
    if condition in AUDITED:
        manuscript = (output/'manuscript.tex').read_text()
        run['scope_audit'] = check_ledger(manuscript, checks)
        if condition == 'contrasts':
            run['design_audit'] = check_ledger(manuscript, ['units','composition','specification'], design=True)
    run.update({'condition':condition, 'release_receipt_sha256':commitment, 'author_input_sha256':expected,
                'guidance_sha256':hashlib.sha256(guide.encode()).hexdigest() if guide else None,
                'output_sha256':{p.name:sha(p) for p in sorted(output.iterdir()) if p.name!='events.private.jsonl'}})
    (output/'receipt.json').write_text(json.dumps(run,indent=2)+'\n')
    return run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('frozen','packet','output'):
        p.add_argument(n,type=Path)
    p.add_argument('--condition',choices=CONDITIONS,default='standard')
    p.add_argument('--model',default='gpt-6.2-astra')
    p.add_argument('--timeout',type=int,default=480)
    a=p.parse_args()
    try:
        r=write(a.frozen,a.packet,a.output,a.condition,a.model,a.timeout)
    except (ValueError, OSError, KeyError, subprocess.TimeoutExpired) as exc:
        p.exit(1,f'Author incomplete: {exc}\n')
    print(json.dumps({'status':'submitted','outputs':r['output_sha256']}))


if __name__=='__main__':
    main()
