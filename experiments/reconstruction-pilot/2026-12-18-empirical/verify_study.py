"""Check released evidence and regenerate score changes offline. Never query a model."""
import argparse
import hashlib
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
from run_reconstruction_batch import paired_change
from verify_reconstruction_output import public_pdf_sha
from write_from_packet import research_checks
from curate_benchmarks import read_record as read, require, sha


def verify(case, *, include_pending=False):
    screening = read(case/'screening.json')
    require(screening['decision']=='pass' and screening['review_ended'] <= screening['frozen_at'],
            'invalid source review')
    design = read(HERE/('design.json' if case.name=='q0365' else 'second-draft-design.json'))
    guides = read(HERE/'guide-review.json')
    require(guides['review']['decision']=='pass', 'comparison guide not reviewed')
    commitments = {'revision':design['guide_sha256']} if case.name=='q0365' else design['guide_sha256']
    for name,digest in commitments.items():
        require(guides['guides'][f'reconstruction_{name}.md']==digest, 'changed protocol')
    session_ids = set(screening['review_sessions']) | {guides['receipt']['session_sha256']}
    start = max(design['locked_utc'],screening['frozen_at'],guides['receipt']['end_utc'])
    expected = read(case/'baseline/receipt.json')['author_input_sha256']
    require(sha(case/'public-task.json') == expected['public-task.json'], 'public task mismatch')

    def session(receipt, earliest, blind=False):
        require(receipt['start_utc'] >= earliest and receipt['end_utc'] >= receipt['start_utc'],
                'incorrect session order')
        require(receipt['model']==design['model'] and receipt['reasoning']==design['reasoning'],
                'unexpected model')
        require(receipt['session_sha256'] not in session_ids, 'reused session')
        session_ids.add(receipt['session_sha256'])
        if blind:
            require(receipt['tool_calls']==0,'reviewer used tools')

    def draft(path, earliest, contrast=None):
        receipt = read(path/'receipt.json')
        session(receipt,earliest)
        require(receipt['release_receipt_sha256']==screening['receipt_sha256']
                and receipt['author_input_sha256']==expected, 'changed release')
        if 'revision' not in receipt:
            name = receipt['condition']
            if contrast:
                require(name=='contrasts','wrong development guide')
                name='audit'
            require(name in ('coverage','audit'), 'unknown author condition')
            filename = f'reconstruction_{name}.md'
            guide = HERE.parents[2]/'references'/filename
            require(sha(guide)==guides['guides'][filename],'guide changed since study')
            instructions = guide.read_text()
            if name=='audit':
                fields = research_checks(read(case/'public-task.json'))
                instructions += '\nPublic fields in display order (one-based):\n'+json.dumps(fields)
            if contrast:
                extra = guide.with_name('reconstruction_contrasts.md')
                require(sha(extra)==contrast['guides']['contrasts'] and sha(guide)==contrast['guides']['audit'],
                        'development guidelines changed')
                instructions += '\n\n'+extra.read_text()
            require(hashlib.sha256(instructions.encode()).hexdigest()==receipt['guidance_sha256'],
                    'initial author instructions do not match')
        for name in ['analysis.py','manuscript.tex']:
            require(sha(path/name)==receipt['output_sha256'][name], 'changed submission')
        check = read(path/'verification.json')
        require(check['clean_data_replay'] is True and check['replay_errors']==[] and check['tex_exit']==0
                and public_pdf_sha(path/'manuscript.pdf')==check['pdf_sha256'], 'unsuccessful verification')
        if 'regenerated_results_sha256' in check:
            same = check['regenerated_results_sha256']==receipt['output_sha256']['results.json']
            require(check.get('replay_match', 'byte-identical')==('byte-identical' if same else 'json-content')
                    and len(check['regenerated_results_sha256']) == 64, 'undocumented result change')
        return receipt

    base = case/'baseline'
    first = draft(base,start)
    require(first['condition']=='audit','wrong primary condition')
    ends = [first['end_utc']]
    arms = [base,case/'round2']
    branches = [case]
    stages = ['baseline','round1','round2']
    staged = case.name=='q0382' and (HERE/'staged-review.json').is_file()
    comparison = 'staged' if staged else 'comparison'
    if case.name != 'q0365':
        stages.insert(1,'independent')
        stages.extend([comparison+'/round1',comparison+'/round2'])
    if staged:
        plan = read(HERE/'staged-design.json')
        extension = read(HERE/'compute-extension.json')
        require(extension['case']==case.name and extension['parent_sha256']==sha(HERE/'staged-design.json')
                and extension['elapsed_seconds']>=extension['original_limit_seconds']==3600
                and extension['compute_seconds']==extension['replay_seconds']==10800,
                'incorrect production extension')
        clearance = read(HERE/'staged-review.json')
        guide = HERE.parents[2]/'references/reconstruction_simulation.md'
        failed = case/'comparison/round1'
        failure = read(HERE/'q0382-rejection.json')
        require(plan['case']==case.name and plan['model']==design['model']
                and plan['simulation_guide']==clearance['guide']==sha(guide)
                and clearance['task_sha256']==expected['public-task.json']
                and json.loads(clearance['answer'])['decision']=='pass'
                and plan['initial_referee']==sha(failed/'referee.json')
                and all(sha(failed/n)==v for n,v in failure['locked'].items())
                and plan['timeouts']==[read(failed/f'timeout-{i}.json') for i in (1,2)],
                'wrong staged experiment or missing earlier failure')
        session(clearance['receipt'],plan['locked_utc'],True)
    cross = case/'reconciled'
    if cross.exists():
        require(case.name=='q0202','unexpected development case')
        stages.append('reconciled')
        if (case/'inventory').exists():
            stages.append('inventory')
    released = {str(p.parent.relative_to(case)) for p in case.rglob('receipt.json')}
    require(released==set(stages[:len(released)]),'release out of order or unexpected submission')
    if len(released)<len(stages):
        require(include_pending and not any(case.rglob('fidelity.json')) and not any(case.rglob('quality.json')),
                'incomplete release, or grades before all submissions')
    def pending():
        return {'completed_submissions':len(released),'not_released':stages[len(released):],
                'status':'awaiting submissions','grades':{}}

    if case.name != 'q0365':
        if 'independent' not in released:
            return pending()
        independent = draft(case/'independent',start)
        require(independent['condition']=='coverage','wrong additional author condition')
        branches.append(case/comparison)
        arms.append(case/comparison/'round2')
    for branch in branches:
        parent, prior = base,first
        for number in (1,2):
            path = branch/f'round{number}'
            if str(path.relative_to(case)) not in released:
                return pending()
            ref = read(path/'referee.json')
            earliest = prior['end_utc']
            if number==1 and branch!=case:
                require(ref['second_parent']==sha(case/'independent/receipt.json')
                        and ref['comparison_guide']==guides['guides']['reconstruction_second_draft.md'],
                        'incorrect second draft')
                earliest = max(earliest,independent['end_utc'])
            else:
                require('second_parent' not in ref,'second draft leaked into another session')
            session(ref['receipt'],earliest,True)
            submission = draft(path,ref['receipt']['end_utc'])
            chain = submission['revision']
            if staged and branch!=case:
                stage = path/'analysis-stage'
                code = read(stage/'code.json')
                production = read(stage/'production.json')
                request = read(stage/'request.json')
                prompt = guide.read_text() + '\nBlind report:\n' + ref['report']
                session(code['turn'],max(ref['receipt']['end_utc'],clearance['receipt']['end_utc']))
                require((number!=1 or sha(path/'referee.json')==plan['initial_referee'])
                        and request['inputs']==expected and request['parent']==ref['parent']
                        and request['report']==sha(path/'referee.json') and request['model']==design['model']
                        and request['prompt_sha256']==code['turn']['prompt_sha256']==hashlib.sha256(prompt.encode()).hexdigest()
                        and request['compute_seconds']==(3600 if number==1 else 10800)
                        and read(path/'verification.json')['replay_deadline_seconds']==extension['replay_seconds']
                        and code['turn']['deadline_seconds']==900
                        and code['request']==sha(stage/'request.json') and code['code']==sha(path/'analysis.py')
                        and production['code_receipt']==sha(stage/'code.json')
                        and production['results']==submission['output_sha256']['results.json']
                        and chain['production_sha256']==sha(stage/'production.json')
                        and submission['tool_calls']==0 and submission['start_utc']>=code['turn']['end_utc'],
                        'unlinked production run or manuscript author')
                if number==1:
                    require(code['turn']['end_utc']<=extension['locked_utc']<=submission['start_utc']
                            and code['code']==extension['code_sha256']
                            and production['code_receipt']==extension['code_receipt']
                            and production['extension_sha256']==sha(stage/'extension.json')
                            and read(stage/'extension.json')=={k:extension[k] for k in
                                ('compute_seconds','timeout_sha256','code_receipt')}, 'unlinked timeout')
                else:
                    require('extension_sha256' not in production, 'extra compute extension')
            else:
                require('production_sha256' not in chain, 'unexpected staged workflow')
            require(chain['parent_sha256']==ref['parent']==sha(parent/'receipt.json') and chain['round']==number
                    and chain['report_sha256']==sha(path/'referee.json')
                    and chain['protocol_sha256']==guides['guides']['reconstruction_revision.md']
                    and sha(path/'manuscript.tex')!=sha(parent/'manuscript.tex'), 'revision mismatch')
            require(read(path/'request.json')==dict(chain,prompt_sha256=submission['prompt_sha256'],
                                                     model=design['model']), 'wrong revision request')
            ends.append(submission['end_utc'])
            parent,prior = path,submission
    result = {'completed_submissions':len(released),'grades':{}}
    if not any((p/'fidelity.json').exists() for p in arms):
        require(include_pending and not any(case.rglob('quality.json')), 'release all grades as a set')
        result['status'] = 'awaiting grades'
        return result
    result['status'] = 'scored'
    def grade_sequence(labeled, earliest, scores):
        for grade in ('quality','fidelity'):
            locks = []
            for label,path in labeled:
                verdict = read(path/(grade+'.json'))
                session(verdict['judge'],earliest,True)
                locks.append(verdict['locked_utc'])
                require(verdict['locked_utc'] >= verdict['judge']['end_utc'], 'invalid score lock')
                limits = screening['rubric_maxima'] if grade=='fidelity' else {str(i):2 for i in range(1,5)}
                require(set(verdict['items'])==set(limits) and verdict['denominator']==sum(limits.values())
                        and all(0<=row['score']<=limits[k] for k,row in verdict['items'].items())
                        and sum(row['score'] for row in verdict['items'].values())==verdict['total'],
                        'grade does not match frozen criteria')
                score = scores.setdefault(label,{})
                score[grade]=[verdict['total'],verdict['denominator']]
                score[grade+'_flags']=len(verdict['critical_errors'])
                if grade=='fidelity':
                    linked = set(screening['missing_rows'])
                    require(linked <= limits.keys(),'gap refers to a missing rubric row')
                    for group,keys in [('gap_linked',linked),('other_rows',limits.keys()-linked)]:
                        score[group] = [sum(verdict['items'][k]['score'] for k in sorted(keys)),
                                        sum(limits[k] for k in sorted(keys))]
                    require([x+y for x,y in zip(score['gap_linked'],score['other_rows'])]==score[grade],
                            'rubric partition changed the full score')
            earliest = max(locks)
        return earliest

    last_lock = grade_sequence([(str(p.relative_to(case)),p) for p in arms],max(ends),result['grades'])
    rejection = HERE/(case.name+'-rejection.json')
    if rejection.exists():
        failure = read(rejection)
        branch = case/failure['branch']
        recovery = case/'staged/round1/analysis-stage/code.json' if staged else branch/'receipt.json'
        first_turn = read(recovery)['turn'] if staged else read(recovery)
        require(failure['case']==case.name and set(failure['locked'])=={'referee.json','request.json'}
                and all(sha(branch/name)==digest for name,digest in failure['locked'].items())
                and failure['recorded_utc'] < first_turn['start_utc'],
                'unlinked recovery')
        result['status'] = 'exploratory after rejected revision'
        result['rejection'] = rejection.name
    for name,label in [('reconcile','reconciled'),('inventory','inventory')]:
        cross = case/label
        if not cross.exists():
            continue
        plan = read(HERE/(name+'-design.json'))
        check = read(HERE/(name+'-review.json'))
        ref = read(cross/'referee.json')
        require(plan['case']==case.name and plan['locked_utc'] >= last_lock
                and check['guides']==plan['guides'] and json.loads(check['answer'])['decision']=='pass'
                and check['example_sha256']==expected['public-task.json']
                and plan['parents']=={k:sha(case/k/'receipt.json') for k in ('round2','comparison/round2')}
                and ref['parent']==plan['parents']['round2']
                and ref['second_parent']==plan['parents']['comparison/round2']
                and ref['comparison_guide']==plan['guides']['reconcile']
                and plan['guides']['revision']==commitments['revision'],'wrong cross-check design or parents')
        session(check['receipt'],plan['locked_utc'],True)
        after = check['receipt']['end_utc']
        if name=='inventory':
            inventory = read(cross/'inventory.json')
            require(plan['control_receipt_sha256']==sha(case/'reconciled/receipt.json')
                    and ref['inventory_sha256']==sha(cross/'inventory.json')
                    and inventory['guide']==plan['guides']['inventory']
                    and all(inventory[k]==ref[k] for k in ('parent','second_parent','comparison_guide'))
                    and all(h in inventory['report'] for h in ('MAIN ONLY','PARALLEL ONLY')),
                    'unverified inventory')
            session(inventory['receipt'],after,True)
            after = inventory['receipt']['end_utc']
        session(ref['receipt'],after,True)
        rec = draft(cross,ref['receipt']['end_utc'])
        chain = dict(round=1,parent_sha256=ref['parent'],report_sha256=sha(cross/'referee.json'),
                     protocol_sha256=plan['guides']['revision'])
        require(rec['revision']==chain and rec['deadline_seconds'] in plan['deadlines']
                and read(cross/'request.json')==dict(chain,model=plan['model'],prompt_sha256=rec['prompt_sha256'])
                and read(cross/'verification.json')['receipt_sha256']==sha(cross/'receipt.json'),
                'cross-check revision mismatch')
        extra = result['reconciliation' if name=='reconcile' else name] = {'status':'development','grades':{}}
        last_lock = grade_sequence([(label,cross)],rec['end_utc'],extra['grades'])
        extra.update(vs_ordinary=paired_change(arms[1],cross),vs_comparison=paired_change(arms[2],cross))
        if name=='inventory':
            extra['vs_direct'] = paired_change(case/'reconciled',cross)
    trial = HERE/'contrasts'/case.name
    if trial.exists():
        extra = read(HERE/'contrast-design.json')
        screening2 = read(HERE/'contrast-review.json')
        require(extra['case']==case.name and extra['release_receipt_sha256']==screening['receipt_sha256']
                and screening2['review']['decision']=='pass'
                and screening2['example_sha256']==expected['public-task.json']
                and all(screening2['guides'][f'reconstruction_{k}.md']==v for k,v in extra['guides'].items()),
                'development release mismatch')
        session(screening2['receipt'],extra['locked_utc'],True)
        rec = draft(trial,max(last_lock,screening2['receipt']['end_utc']),extra)
        require('revision' not in rec and rec['deadline_seconds'] in extra['deadlines'],'wrong development run')
        result['development']={'status':'awaiting grades','grades':{}}
        if (trial/'fidelity.json').exists():
            grade_sequence([('contrasts',trial)],rec['end_utc'],result['development']['grades'])
            result['development'].update(status='scored',vs_baseline=paired_change(base,trial))
        else:
            require(include_pending and not (trial/'quality.json').exists(),'missing development scores')
    result['ordinary_vs_baseline'] = paired_change(arms[0],arms[1])
    if len(arms)>2:
        result[comparison+'_vs_baseline'] = paired_change(arms[0],arms[2])
        result[comparison+'_vs_ordinary'] = paired_change(arms[1],arms[2])
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--include-pending',action='store_true',help='Check a partial release without computing incomplete scores')
    args = parser.parse_args()
    cases = sorted(p.parent for p in HERE.glob('q*/screening.json'))
    require([p.name for p in cases]==['q0173','q0202','q0365','q0382'],'missing or unexpected study')
    print(json.dumps({p.name:verify(p,include_pending=args.include_pending) for p in cases}, indent=2))
