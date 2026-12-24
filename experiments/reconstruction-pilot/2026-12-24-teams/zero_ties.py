"""Exploratory q0202 follow-up only. The strict replay remains failed and unchanged."""
import fcntl
from pathlib import Path
import shutil
import sys
import tempfile

from compare_reconstruction import ARMS, Trial, checked_draft, checkpoint, grade, read_record, recommend, require, sha
from run_replication import exact_json, run_command

FAILURE = 'e034a1d5c29fde38aff6beff4bcb77cb14ade696feb3a471b724992b8c63b1e8'


def compare(a, b):
    x, y = a.pop('ecdf3'), b.pop('ecdf3')
    require(a == b and x[24:] == y[24:], 'other value changed')
    for z in (x, y):
        require(z[:24].count(('number', '0.0')) == 19 and z[:24].count(('number', '-0.0')) == 5,
                'different tied values')
    return sum(u != v for u, v in zip(x[:24], y[:24]))


def replay(packet, inputs, paper):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in inputs:
            (root/name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(packet/name, root/name)
            require(sha(root/name) == inputs[name], 'input changed')
        shutil.copyfile(paper/'analysis.py', root/'analysis.py')
        cmd = ['codex', 'sandbox', '-P', ':workspace', '--', sys.executable, '-I', 'analysis.py']
        require(run_command(cmd, root, timeout=1200)['passed'], 'replay failed')
        result = root/'results.json'
        require(result.is_file() and not result.is_symlink(), 'missing results')
        n = compare(exact_json(paper/'results.json'), exact_json(result))
        return dict(moved=n, sha256=sha(result))


class Exploratory(Trial):
    def verified(self, folder):
        if folder != self.root/'teams/B':
            return super().verified(folder)
        paper, audit = folder/'author', folder/'verification'
        author = checked_draft(paper, self.inputs, self.release)
        first = audit/'verification.json'
        require(sha(first) == FAILURE, 'different failure')
        record = read_record(first)
        require(author['model'] == self.model and sha(paper/'receipt.json') == record['receipt_sha256']
                and sha(audit/'manuscript.pdf') == record['pdf_sha256'], 'changed submission')
        receipt = audit/'sensitivity.json'
        if not receipt.exists():
            checks = [replay(self.packet, self.inputs, paper) for _ in range(2)]
            checkpoint(receipt, dict(failure=FAILURE, checks=checks))
        result = read_record(receipt)
        require(result['failure'] == FAILURE and len(result['checks']) == 2 and
                all(row['moved'] in range(0, 11, 2) for row in result['checks']), 'invalid sensitivity audit')
        return author


if __name__ == '__main__':
    frozen, runs = map(Path, sys.argv[1:])
    require(frozen.name == 'q0202', 'only q0202 is eligible')
    root = runs/frozen.name
    with (root/'.study.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        trial = Exploratory(frozen, root, 'gpt-6.2-astra')
        trial.verified(root/'teams/B')
        if not (root/'grade-lock.json').exists():
            require(not (root/'scores').exists(), 'grading started')
            trial.policy = recommend([runs/'q0101'], root/'adaptation.json', trial.model, trial.release, trial.sources)
            for name in (*ARMS, 'adapted'):
                trial.arm(name)
        print(grade(trial))
