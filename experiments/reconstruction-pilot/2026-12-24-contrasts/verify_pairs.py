"""Recompute paired differences using released receipts and locked grades, without model calls."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
from curate_benchmarks import read_record as read, require, sha
from run_reconstruction_batch import paired_change
from verify_reconstruction_output import public_pdf_sha


def check_audit(pair, a, b, session, end):
    record = read(pair/'changes.json')
    request = record['request']
    for side, path in [('before',a),('after',b)]:
        require(request[side]=={key:sha(path/(name+'.json')) for key,name in
                [('author','receipt'),('quality','quality'),('fidelity','fidelity')]}, 'audit input changed')
    left, right = [read(path/'fidelity.json')['items'] for path in (a,b)]
    delta = {k:[v['score'],right[k]['score']] for k,v in left.items() if v['score'] != right[k]['score']}
    first = 'A' if request['before']['author'] < request['after']['author'] else 'B'
    require(request['side_before']==first and left.keys()==right.keys()
            and delta==request['score_changes'] and record['items'].keys()==delta.keys(), 'wrong audit labels')
    if delta:
        session(record['receipt'],end,True)
        require(record['receipt']['prompt_sha256']==request['prompt_sha256'], 'wrong audit prompt')
    else:
        require(record['receipt'] is None, 'unexpected judge for a tie on every item')


def verify():
    design = read(HERE/'design.json')
    replication = read(HERE/'replication.json')
    require(replication['parent_sha256']==sha(HERE/'design.json'), 'changed initial plan')
    used = set()
    def session(r, earliest, blind=False):
        require(r['model']==design['model'] and r['reasoning']==design['reasoning']
                and r['session_sha256'] not in used and earliest<=r['start_utc']<=r['end_utc']
                and (not blind or r['tool_calls']==0), 'wrong model, order or reused session')
        used.add(r['session_sha256'])
        return r['end_utc']
    reviews = {}
    for k in design['commitments']:
        review = read(HERE/(k+'-guide.json'))
        require(json.loads(review['answer'])['decision']=='pass' and review['guides']==design['guides']
                and review['task_sha256']==sha(HERE/k/'public-task.json'), 'guide review mismatch')
        reviews[k] = session(review['receipt'],design['locked_utc'],True)
    def check(path, start):
        rec = read(path/'receipt.json')
        v = read(path/'verification.json')
        key = path.parent.parent.name
        require(rec['condition']==path.name and 'revision' not in rec
                and rec['release_receipt_sha256']==design['commitments'][key]
                and rec['author_input_sha256']['public-task.json']==sha(HERE/key/'public-task.json')
                and rec['deadline_seconds'] in design['author_deadlines'], 'wrong author treatment')
        require(sha(path/'analysis.py')==rec['output_sha256']['analysis.py']
                and v['receipt_sha256']==sha(path/'receipt.json') and v['clean_data_replay']
                and v['tex_exit']==0 and not v['replay_errors'], 'failed replay or changed submission')
        if (path/'edition.json').exists():
            edition = read(path/'edition.json')
            require(edition['submitted_tex_sha256']==rec['output_sha256']['manuscript.tex']
                    and edition['submitted_pdf_sha256']==v['pdf_sha256']
                    and edition['reading_sha256']=={'reading-copy.tex':sha(path/'reading-copy.tex'),
                                                    'reading-copy.pdf':public_pdf_sha(path/'reading-copy.pdf')},
                    'changed reading copy')
        else:
            require(v['pdf_sha256']==public_pdf_sha(path/'manuscript.pdf')
                    and rec['output_sha256']['manuscript.tex']==sha(path/'manuscript.tex'), 'changed manuscript')
        return session(rec,start)
    result = {}
    for name, plan in [('initial',design),('replication',replication)]:
        pairs = {}
        for k,rep,first,last in plan['order']:
            label = k+'/'+rep
            pair = HERE/label
            if label in replication['first_block_failures']:
                require(not pair.exists(),'a failed pair was replaced')
                pairs[label] = {'status':'incomplete'}
                continue
            if not pair.exists():
                pairs[label] = {'status':'not released'}
                continue
            end = max(plan['locked_utc'],reviews[k])
            for arm in (first,last):
                end = check(pair/arm,end)
            a,b = pair/'audit',pair/'contrasts'
            require(read(a/'receipt.json')['author_input_sha256']==read(b/'receipt.json')['author_input_sha256'],
                    'different inputs')
            entry = pairs[label] = {'status':'scored'}
            for grade in ['quality','fidelity']:
                for arm in (first,last):
                    g = read(pair/arm/(grade+'.json'))
                    end = session(g['judge'],end,True)
                    require(end<=g['locked_utc'] and sum(i['score'] for i in g['items'].values())
                            ==g['total']<=g['denominator'], 'score or lock mismatch')
                    end = g['locked_utc']
                    entry.setdefault(arm,{})[grade]=[g['total'],g['denominator'],len(g['critical_errors'])]
            entry['contrasts_minus_audit'] = paired_change(a,b)
            check_audit(pair,a,b,session,end)
        block = result[name] = {'pairs':pairs}
        if all(v['status']=='scored' for v in pairs.values()):
            for k in design['commitments']:
                changes = [v['contrasts_minus_audit']['change_pp'] for p,v in pairs.items() if p.startswith(k+'/')]
                require(len(changes)==2,'unbalanced paper')
                block[k] = sum(changes)/2
            block['mean_pp'] = sum(block[k] for k in design['commitments'])/len(design['commitments'])
    return result


if __name__=='__main__':
    print(json.dumps(verify(),indent=2))
