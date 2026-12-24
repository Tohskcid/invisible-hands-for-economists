"""Run one answer-only Codex turn for a reconstruction experiment."""
from datetime import datetime, timezone
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time

PLAN_LIMIT = 'existing account usage limit reached; preserve progress without purchasing credits'
RESERVE_LIMIT = 'account reserve reached; pause reconstruction before starting another turn'
UNKNOWN_LIMIT = 'account usage unavailable; pause reconstruction until it can be checked'
PAUSE_REASONS = (PLAN_LIMIT, RESERVE_LIMIT, UNKNOWN_LIMIT)
RESERVE_PERCENT = 40
IN_FLIGHT_BUFFER_PERCENT = 5
STOP_AT_USED_PERCENT = 100 - RESERVE_PERCENT - IN_FLIGHT_BUFFER_PERCENT
READER_DEADLINES = (600, 900)
JUDGE_DEADLINES = (720, 1080)


def _first_waiter(queue, ticket, *, review_only):
    """An interrupted worker releases its lock even if it leaves a ticket behind."""
    for path in sorted(queue.glob('*.wait')):
        if path >= ticket:
            break
        if review_only and not path.name.endswith('.text.wait'):
            continue
        try:
            with os.fdopen(os.open(path, os.O_RDWR | os.O_NOFOLLOW), 'r+') as previous:
                fcntl.flock(previous, fcntl.LOCK_EX | fcntl.LOCK_NB)
                path.unlink(missing_ok=True)
        except FileNotFoundError:
            continue
        except BlockingIOError:
            return False
    return True


@contextmanager
def _waiting_ticket(queue, review_lane):
    # Publish only after acquiring the lock so a second worker cannot mistake
    # a newly created ticket for a stale one.
    with tempfile.NamedTemporaryFile(dir=queue, delete=False) as handle:
        source = Path(handle.name)
        # Keep the original ticket suffix so running text judges see the same queue.
        kind = 'text' if review_lane else 'general'
        ticket = queue/f'{time.monotonic_ns():022d}.{source.name}.{kind}.wait'
        try:
            fcntl.flock(handle, fcntl.LOCK_EX)
            source.rename(ticket)
            yield ticket
        finally:
            ticket.unlink(missing_ok=True)
            source.unlink(missing_ok=True)


@contextmanager
def model_slot(*, text_review=False, image_review=False):
    """Offer two shared slots in arrival order, plus one opt-in slot for tool-free reviews."""
    review_lane = ((text_review and os.environ.get('ECON_TEXT_REVIEW_LANE') == '1')
                   or (image_review and os.environ.get('ECON_IMAGE_REVIEW_LANE') == '1'))
    root = Path(tempfile.gettempdir())
    prefix = f'econ-reconstruction-{os.getuid()}'
    queue = root/(prefix+'-queue')
    queue.mkdir(mode=0o700, exist_ok=True)
    if queue.is_symlink() or queue.stat().st_uid != os.getuid():
        raise ValueError('unexpected model queue owner or path')
    with _waiting_ticket(queue, review_lane) as ticket:
        while True:
            for number in ((2, 0, 1) if review_lane else (0, 1)):
                if not _first_waiter(queue, ticket, review_only=number==2):
                    continue
                path = root/f'{prefix}-{number}.lock'
                with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600), 'w') as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        continue
                    ticket.unlink(missing_ok=True)
                    yield
                    return
            time.sleep(1)


class TurnTimeout(RuntimeError):
    """A transport timeout with no prompt, command line, local paths or partial output."""


def timeout_reason(exc):
    raw = exc.stdout or ''
    if isinstance(raw, bytes):
        raw = raw.decode('utf-8', 'replace')
    for line in raw.split('\n'):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get('type') == 'turn.completed':
            raise RuntimeError('completed event before timeout; inspect interrupted session without retrying')
    return 'reconnect-timeout' if 'Reconnecting' in raw else 'deadline'


def evidence_turn(prompt, cwd, *, model, images=(), stage='reader'):
    """Retry only interrupted evidence processing. Never retry a judgment or author answer."""
    deadlines = {'reader': READER_DEADLINES, 'judge': JUDGE_DEADLINES,
                 'large_group': READER_DEADLINES[:1]}[stage]
    failed = []
    for seconds in deadlines:
        try:
            answer, receipt = run_turn(prompt, cwd, images=images, model=model, timeout=seconds,
                                       evidence=True)
        except subprocess.TimeoutExpired as exc:
            failed.append({'reason': timeout_reason(exc), 'seconds': seconds})
            if len(failed) < len(deadlines):
                time.sleep(5)
            continue
        if failed:
            receipt['interrupted_attempts'] = failed
        return answer, receipt
    raise TurnTimeout(f'{stage} timed out after {len(failed)} attempts; retained completed checkpoints')


def read_limits(env):
    """Read plan usage via the installed CLI without starting a model turn or logging account data."""
    messages = [
        {'id': 1, 'method': 'initialize', 'params': {'clientInfo': {'name': 'reconstruction', 'version': '1'}}},
        {'method': 'initialized', 'params': {}},
        {'id': 2, 'method': 'account/rateLimits/read', 'params': {}},
    ]
    with subprocess.Popen(['codex', 'app-server'], env=env, text=True, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as server:
        timer = threading.Timer(15, server.kill)
        timer.start()
        try:
            server.stdin.write(''.join(json.dumps(m) + '\n' for m in messages))
            server.stdin.flush()
            for line in server.stdout:
                reply = json.loads(line)
                if reply.get('id') == 2:
                    return reply.get('result')
        finally:
            timer.cancel()
            if server.poll() is None:
                server.kill()


def check_reserve(report):
    if isinstance(report, dict) and report.get('ordinaryUsageAllowed') is False:
        raise RuntimeError(PLAN_LIMIT)
    if not isinstance(report, dict) or report.get('ordinaryUsageAllowed') is not True:
        raise RuntimeError(UNKNOWN_LIMIT)
    limits = report.get('rateLimits')
    if not isinstance(limits, dict) or not limits.get('primary'):
        raise RuntimeError(UNKNOWN_LIMIT)
    for window in (limits['primary'], limits.get('secondary')):
        if window is None:
            continue
        used = window.get('usedPercent') if isinstance(window, dict) else None
        if type(used) not in (int, float) or not 0 <= used <= 100:
            raise RuntimeError(UNKNOWN_LIMIT)
        if used >= 100:
            raise RuntimeError(PLAN_LIMIT)
        if used >= STOP_AT_USED_PERCENT and os.environ.get('ECON_USE_FULL_PLAN') != '1':
            raise RuntimeError(RESERVE_LIMIT)


def account_environment():
    """Use the existing plan for this workflow; do not fall back to a metered API key."""
    env = os.environ.copy()
    for name in ('OPENAI_API_KEY', 'CODEX_API_KEY'):
        env.pop(name, None)
    try:
        status = subprocess.run(['codex', 'login', 'status'], env=env, capture_output=True, text=True, timeout=20)
        if status.returncode or 'chatgpt' not in (status.stdout + status.stderr).lower():
            raise RuntimeError(UNKNOWN_LIMIT)
        check_reserve(read_limits(env))
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        raise RuntimeError(UNKNOWN_LIMIT) from None
    return env


def json_events(stdout):
    # JSONL records end at LF. U+2028, U+2029 and U+0085 are legal within a JSON string.
    return [json.loads(line) for line in stdout.split('\n') if line.strip()]


def check_completion(result):
    if result.returncode:
        failure = (result.stdout + result.stderr).lower()
        if any(token in failure for token in ('usage limit', 'insufficient_quota', 'usage_limit_reached')):
            raise RuntimeError(PLAN_LIMIT)
        if any(token in failure for token in ('context_length_exceeded', 'maximum context length', 'context window exceeded')):
            raise RuntimeError('source evidence exceeded the installed model context; split the review and retain page receipts')
        raise RuntimeError(f'Codex exited {result.returncode}; no usable submission')


def run_turn(prompt, cwd, *, images=(), model='gpt-6.2-astra', timeout=480, evidence=False):
    """Return the final text and a receipt. Reject tool activity or incomplete turns."""
    cwd = Path(cwd).resolve()
    if any(cwd.iterdir()):
        raise ValueError('expected an empty, dedicated working directory')
    args = ['codex', 'exec', '--ephemeral', '--ignore-user-config', '--skip-git-repo-check',
            '--json', '-s', 'read-only', '--disable', 'shell_tool', '--disable', 'unified_exec',
            '--disable', 'multi_agent', '-c', 'web_search="disabled"', '-c', 'model_reasoning_effort="medium"',
            '-m', model, '-C', str(cwd)]
    for source in images:
        args.extend(['-i', str(Path(source).resolve())])
    with model_slot(text_review=evidence and not images, image_review=evidence and bool(images)):
        env = account_environment()
        started = datetime.now(timezone.utc).isoformat()
        initial = time.monotonic()
        # stdin is implicit. A trailing '-' after variadic --image becomes another image path.
        result = subprocess.run(args, input=prompt, cwd=cwd, capture_output=True,
                                text=True, timeout=timeout, env=env)
    check_completion(result)
    events = json_events(result.stdout)
    messages = []
    usage = session = None
    reconnects = 0
    for event in events:
        typ = event['type']
        # The CLI emits a retry notice as an error event even when the same turn
        # subsequently finishes. Require the completed turn and all usual checks.
        if (typ == 'error' and usage is None and isinstance(event.get('message'), str)
                and event['message'].startswith('Reconnecting') and 'item' not in event):
            reconnects += 1
            continue
        if typ in ('turn.failed', 'error'):
            raise ValueError('agent turn failed')
        if typ == 'thread.started':
            if session is not None:
                raise ValueError('multiple agent sessions')
            session = event['thread_id']
        if typ == 'turn.completed':
            if usage is not None or not session or not messages:
                raise ValueError('unexpected completion event')
            usage = event['usage']
        item = event.get('item')
        if item and item['type'] not in ('reasoning', 'agent_message'):
            raise ValueError('unexpected tool activity in blind turn')
        if typ == 'item.completed' and item['type'] == 'agent_message':
            messages.append(item['text'])
    if not session or usage is None or not messages or not messages[-1].strip():
        raise ValueError('missing completed turn or final text')
    receipt = {'start_utc': started, 'end_utc': datetime.now(timezone.utc).isoformat(),
               'elapsed_seconds': round(time.monotonic() - initial, 2), 'deadline_seconds': timeout,
               'model': model, 'reasoning': 'medium', 'tool_calls': 0, 'usage': usage,
               'session_sha256': hashlib.sha256(session.encode()).hexdigest(),
               'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(),
               'events_sha256': hashlib.sha256(result.stdout.encode()).hexdigest()}
    if reconnects:
        receipt['reconnects'] = reconnects
    return messages[-1].strip(), receipt
