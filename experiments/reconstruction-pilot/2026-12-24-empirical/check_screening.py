"""Reconcile registered packets with completed private reviews, without exporting their content."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
from curate_benchmarks import inspect_case, read_record as read, require, review_case, safe_path, sha
from read_benchmarks import encode


def check(root, runs):
    registered, rows, sessions = {}, {}, set()
    for plan in HERE.glob('*design.json'):
        if plan.name in ('condition-design.json','clause-design.json'):
            continue  # Post-review diagnostics reuse held packets.
        for key, digest in read(plan)['candidates'].items():
            require(registered.setdefault(key,digest) == digest, 'changed registration')

    def receipt(folder, saved):
        turn = saved['turn']
        require(read(safe_path(folder,saved['evidence_receipt']))['turn'] == turn
                and turn['tool_calls'] == 0 and turn['session_sha256'] not in sessions,
                'missing or reused review')
        sessions.add(turn['session_sha256'])

    for key,digest in sorted(registered.items()):
        manifest = root/(key+'-candidate.json')
        require(sha(manifest)==digest, 'wrong candidate file')
        candidate, = read(manifest)['cases']
        require(candidate['id']==key, 'wrong case')
        work, case = root/'reader-work'/key, root/'cases'/key
        checks = []
        row = rows[key] = dict(doi=candidate['target']['doi'], status='pending', reviews=checks)
        for path in sorted(work.glob('support-*/receipt.json')):
            turn = read(path)
            stage = path.parent
            require(sha(stage/'check.py')==turn['code'] and sha(stage/'checks.json')==turn['results']
                    and sha(stage/'events.private.jsonl')==turn['turn']['events_sha256'],
                    'changed support diagnostic')
            if stage.name.endswith('-retry'):
                previous = work/stage.name.removesuffix('-retry')/'receipt.json'
                require(sha(previous)==turn['parent'] and read(previous)['turn']['end_utc']
                        <= turn['turn']['start_utc'], 'unlinked support retry')
            require(turn['turn']['session_sha256'] not in sessions, 'reused diagnostic session')
            sessions.add(turn['turn']['session_sha256'])
            row.setdefault('calculations',{})[stage.name] = sha(path)
        held = runs/(key+'-hold.json')
        if held.exists():
            require(read(held)['status']=='held' and not case.exists(), 'inconsistent source hold')
            receipt(runs,read(held)['receipt'])
            row.update(status='source_hold',decision_sha256=sha(held))
        history = list(work.glob('held-*.json'))
        require(len(history)<=1, 'multiple revisions')
        if case.exists():
            current, _, checked, names = inspect_case(root,case,key)
            review_case(case,current,checked,names,allow_hold=True)
            history.append(case/'review.json')
        for path in history:
            saved = read(path)
            if path.parent == work:
                require(path.stem=='held-'+hashlib.sha256(encode(saved).encode()).hexdigest()
                        and saved['review']['decision']=='hold', 'changed interim review')
                c, saved = saved['curation'], saved['review']
            else:
                c = current
                row['status'] = 'review_'+saved['decision']
            require(c['candidate_sha256']==hashlib.sha256(encode(candidate).encode()).hexdigest(),
                    'wrong reviewed candidate')
            if candidate.get('verify_support'):
                require(c['support_check']['receipt_sha256'] in row['calculations'].values(),
                        'missing reviewed diagnostic')
            for turn in saved['review_turns']:
                receipt(work,turn)
            groups = saved['page_group_reviews']
            vetoes = sum(item['decision']=='hold' for item in groups)
            initial = saved.get('feasibility',{}).get('findings',{}).get('decision')
            require(saved['decision']=='hold' or (initial!='hold' and groups and not vetoes),
                    'binding hold ignored')
            checks.append(dict(feasibility=initial, page_groups=len(groups), group_holds=vetoes,
                               decision=saved['decision'], review_sha256=sha(path)))
        require(row['status']=='review_pass' or not (root/'frozen'/key).exists(), 'premature freeze')
    require(rows, 'missing plans')
    return dict(studies=len({v['doi'] for v in rows.values()}), packets=len(rows), cases=rows)


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
