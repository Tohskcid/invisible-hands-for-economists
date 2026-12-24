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
        key = path.parent.parent.name
        require(rec['condition']==path.name and 'revision' not in rec
                and rec['release_receipt_sha256']==design['commitments'][key]
                and rec['author_input_sha256']['public-task.json']==sha(HERE/key/'public-task.json')
                and rec['deadline_seconds'] in design['author_deadlines'], 'wrong author treatment')
        return files(path,rec,start)
    def files(path,rec,start):
        v = read(path/'verification.json')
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
    def grades(pair,arms,end,entry):
        for grade in ['quality','fidelity']:
            for arm in arms:
                g = read(pair/arm/(grade+'.json'))
                end = session(g['judge'],end,True)
                require(end<=g['locked_utc'] and sum(i['score'] for i in g['items'].values())
                        ==g['total']<=g['denominator'], 'score or lock mismatch')
                end = g['locked_utc']
                entry.setdefault(arm,{})[grade]=[g['total'],g['denominator'],len(g['critical_errors'])]
        return end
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
            end = grades(pair,(first,last),end,entry)
            entry['contrasts_minus_audit'] = paired_change(a,b)
            check_audit(pair,a,b,session,end)
        block = result[name] = {'pairs':pairs}
        if all(v['status']=='scored' for v in pairs.values()):
            for k in design['commitments']:
                changes = [v['contrasts_minus_audit']['change_pp'] for p,v in pairs.items() if p.startswith(k+'/')]
                require(len(changes)==2,'unbalanced paper')
                block[k] = sum(changes)/2
            block['mean_pp'] = sum(block[k] for k in design['commitments'])/len(design['commitments'])
    early = read(HERE/'early-inventory.json')
    require(early['parent_sha256']==sha(HERE/'replication.json') and early['commitments']==design['commitments']
            and early['model']==design['model'] and early['reasoning']==design['reasoning']
            and all(sha(HERE.parents[2]/'references'/f'reconstruction_{n}.md')==v for n,v in early['guides'].items()),
            'early review plan mismatch')
    reviews = {}
    editorial = {}
    for k,rep,first,last in early['order']:
        pair = HERE/k/rep
        folder = pair/'editorial'
        if not folder.exists():
            continue
        if k not in reviews:
            check = read(HERE/k/'editorial-guide.json')
            require(json.loads(check['answer'])['decision']=='pass' and check['guides']==early['guides']
                    and check['task_sha256']==sha(HERE/k/'public-task.json'), 'wrong editorial clearance')
            reviews[k] = session(check['receipt'],early['locked_utc'],True)
        primary, other = pair/'audit', pair/'contrasts'
        initial = read(primary/'receipt.json')
        if rep!='r2':
            require(min(initial['start_utc'],read(other/'receipt.json')['start_utc']) >= early['locked_utc'],
                    'replication started before plan')
        end = max(reviews[k], *(read(a/'fidelity.json')['locked_utc'] for a in (primary,other)))
        for arm in (first,last):
            parent = primary
            for number in (1,2):
                path = folder/arm/f'round{number}'
                links = dict(parent=sha(parent/'receipt.json'))
                if number==1:
                    links.update(second_parent=sha(other/'receipt.json'),comparison_guide=early['guides']['second_draft'])
                if number==1 and arm=='inventory':
                    inv = read(path/'inventory.json')
                    require(set(inv)==set(links)|{'guide','report','receipt'} and inv['guide']==early['guides']['inventory']
                            and all(inv[n]==v for n,v in links.items()), 'wrong inventory')
                    end = session(inv['receipt'],end,True)
                    links['inventory_sha256'] = sha(path/'inventory.json')
                else:
                    require(not (path/'inventory.json').exists(), 'unexpected extra reader')
                ref = read(path/'referee.json')
                require(set(ref)==set(links)|{'report','receipt'} and all(ref[n]==v for n,v in links.items()),
                        'wrong editorial referee')
                end = session(ref['receipt'],end,True)
                receipt = read(path/'receipt.json')
                chain = dict(round=number,parent_sha256=links['parent'],report_sha256=sha(path/'referee.json'),
                             protocol_sha256=early['guides']['revision'])
                require(receipt['revision']==chain and receipt['condition']=='audit'
                        and receipt['author_input_sha256']==initial['author_input_sha256']
                        and receipt['release_receipt_sha256']==early['commitments'][k]
                        and receipt['deadline_seconds'] in early['revision_deadlines']
                        and read(path/'request.json')==dict(chain,model=early['model'],prompt_sha256=receipt['prompt_sha256']),
                        'invalid revision')
                end = files(path,receipt,end)
                parent = path
        record = editorial[k+'/'+rep] = {}
        end = grades(folder,(first+'/round2',last+'/round2'),end,record)
        x,y = folder/'direct/round2',folder/'inventory/round2'
        check_audit(folder,x,y,session,end)
        record.update(inventory_minus_direct=paired_change(x,y), direct_minus_initial=paired_change(primary,x),
                      inventory_minus_initial=paired_change(primary,y))
    if editorial:
        result['editorial'] = editorial
    trial = read(HERE/'replication-check.json')
    require(trial['parent_sha256']==sha(HERE/'early-inventory.json')
            and all(trial[k]==early[k] for k in ('commitments','model','reasoning','revision_deadlines'))
            and all(sha(HERE.parents[2]/'references'/f'reconstruction_{n}.md')==v for n,v in trial['guides'].items())
            and sorted(trial['order'])==sorted(row[:2] for row in early['order']), 'changed numerical check plan')
    clearances, checked = {}, {}
    for k,rep in trial['order']:
        pair = HERE/k/rep
        path = pair/'checked'
        if not path.exists():
            continue
        if k not in clearances:
            guide = read(HERE/k/'check-guide.json')
            require(guide['task_sha256']==sha(HERE/k/'public-task.json') and guide['guides']==trial['guides']
                    and json.loads(guide['answer'])['decision']=='pass','missing numerical check clearance')
            clearances[k] = session(guide['receipt'],trial['locked_utc'],True)
        parent = pair/'editorial/direct/round1'
        control = pair/'editorial/direct/round2'
        require(k+'/'+rep in editorial and (rep=='r2' or
                read(control/'referee.json')['receipt']['start_utc']>=trial['locked_utc']), 'late check design')
        analysis = path/'replication'
        audit = read(analysis/'receipt.json')
        ref = read(path/'referee.json')
        end = session(audit['turn'],max(clearances[k],read(control/'fidelity.json')['locked_utc']))
        require(audit['parent']==ref['parent']==sha(parent/'receipt.json')
                and audit['guide']==trial['guides']['replication_check']
                and audit['turn']['deadline_seconds']==trial['checker_deadline']
                and audit['code']==sha(analysis/'check.py') and audit['results']==sha(analysis/'checks.json')
                and set(ref)=={'parent','replication_sha256','report','receipt'}
                and ref['replication_sha256']==sha(analysis/'receipt.json'), 'unlinked numerical checks')
        end = session(ref['receipt'],end,True)
        receipt = read(path/'receipt.json')
        chain = dict(round=2,parent_sha256=ref['parent'],report_sha256=sha(path/'referee.json'),
                     protocol_sha256=trial['guides']['revision'])
        require(receipt['revision']==chain and receipt['condition']=='audit'
                and receipt['author_input_sha256']==read(parent/'receipt.json')['author_input_sha256']
                and receipt['release_receipt_sha256']==trial['commitments'][k]
                and receipt['deadline_seconds'] in trial['revision_deadlines']
                and read(path/'request.json')==dict(chain,model=trial['model'],prompt_sha256=receipt['prompt_sha256']),
                'invalid checked revision')
        record = checked[k+'/'+rep] = {}
        end = grades(pair,('checked',),files(path,receipt,end),record)
        check_audit(path,control,path,session,end)
        record['checked_minus_direct'] = paired_change(control,path)
    if checked:
        result['checks'] = checked
    block = {k+'/'+rep for k,rep,*_ in replication['order']}
    require(block=={k+'/'+rep for k in design['commitments'] for rep in ('r3','r4')}, 'unbalanced replication')
    for pairs,metric in [(editorial,'inventory_minus_direct'),(checked,'checked_minus_direct')]:
        if block<=pairs.keys():
            result[metric+'_mean_pp'] = sum(pairs[key][metric]['change_pp'] for key in sorted(block))/len(block)
    return result


if __name__=='__main__':
    print(json.dumps(verify(),indent=2))
