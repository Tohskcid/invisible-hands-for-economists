"""Recalculate paired scores from the public study only, with provenance checks and no model calls."""
import json
import hashlib
from difflib import SequenceMatcher
from pathlib import Path
from statistics import mean

STUDY = Path(__file__).resolve().parent
OLD = STUDY.with_name('2026-12-17-retest')
DESIGN = json.loads((STUDY/'design.json').read_bytes())


def require(test, why):
    if not test:
        raise ValueError(why)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def summarize(rows):
    if not rows:
        return {'n': 0}
    before, after = (mean(100 * row[field]/row['maximum'] for row in rows) for field in ['initial','final'])
    return {'n':len(rows), 'before_pct':before, 'after_pct':after, 'change_pp':after-before,
            'up':sum(row['final'] > row['initial'] for row in rows),
            'tie':sum(row['final'] == row['initial'] for row in rows),
            'down':sum(row['final'] < row['initial'] for row in rows)}


def check_scores(path, session, lock):
    quality, score = [load(path/(name+'.json')) for name in ('quality','fidelity')]
    for grade in (quality, score):
        receipt = grade['judge']
        session(receipt, lock)
        require(receipt['tool_calls']==0 and grade['locked_utc'] >= receipt['end_utc'], 'invalid grade lock')
        require(sum(item['score'] for item in grade['items'].values()) == grade['total']
                <= grade['denominator'], 'score mismatch')
        lock = grade['locked_utc']
    return quality, score


def pair(key, session, screened):
    root = STUDY/key
    is_new = key not in DESIGN['previous']
    baseline = root/'baseline' if is_new else OLD/key
    if is_new:
        release = load(baseline/'release.json')
        require(release['design_sha256'] == sha(STUDY/'design.json'), 'unregistered release')
        require(sha(root/'public-task.json') == release['inputs']['public-task.json'], 'task changed')
    else:
        for field, digest in DESIGN['previous'][key].items():
            require(sha(baseline/(field+'.json')) == digest, 'historical control changed')
    prior = load(baseline/'receipt.json')
    session(prior, screened if is_new else '')
    if is_new:
        require(prior['release_receipt_sha256']==release['commitment']
                and prior['author_input_sha256']==release['inputs'], 'unmatched new control')
    total_seconds = 0
    previous = baseline
    initial = prior
    for index in (1,2):
        current = root/f'round{index}'
        ref = load(current/'referee.json')
        author = load(current/'receipt.json')
        session(ref['receipt'], max(prior['end_utc'], screened))
        session(author, ref['receipt']['end_utc'])
        require(ref['receipt']['tool_calls']==0, 'referee tool use')
        chain = author['revision']
        require(chain['round']==index and chain['parent_sha256']==sha(previous/'receipt.json')==ref['parent']
                and chain['report_sha256']==sha(current/'referee.json')
                and chain['protocol_sha256']==DESIGN['guide_sha256'], 'editorial evidence changed')
        require(author['author_input_sha256']==initial['author_input_sha256']
                and author['release_receipt_sha256']==initial['release_receipt_sha256']
                and prior['output_sha256']['manuscript.tex']!=author['output_sha256']['manuscript.tex'],
                'different question or unchanged paper')
        total_seconds += author['elapsed_seconds'] + ref['receipt']['elapsed_seconds']
        previous, prior = current, author
    for folder in (baseline, root/'round1', root/'round2'):
        outputs = load(folder/'receipt.json')['output_sha256']
        for name in ('manuscript.tex','analysis.py'):
            if name in outputs:
                require(sha(folder/name)==outputs[name], 'paper or code changed')
        verification = load(folder/'verification.json')
        require(sha(folder/'manuscript.pdf')==verification['pdf_sha256'], 'PDF changed')
        if 'analysis.py' in outputs:
            require(verification['clean_data_replay'] is True, 'failed replication')
    q0, old = check_scores(baseline, session, prior['end_utc'] if is_new else initial['end_utc'])
    q1, new = check_scores(root/'round2', session, prior['end_utc'])
    require(old['denominator']==new['denominator'] and old['items'].keys()==new['items'].keys()
            and q0['denominator']==q1['denominator'], 'rubric changed')
    items = {k:[item['score'],new['items'][k]['score']] for k,item in old['items'].items()
             if item['score']!=new['items'][k]['score']}
    return {'group':'new' if is_new else 'development','initial':old['total'],'final':new['total'],
            'maximum':new['denominator'],'change_pp':100*(new['total']-old['total'])/new['denominator'],
            'quality':[q0['total'],q1['total'],q1['denominator']], 'item_changes':items,
            'rounds_elapsed_seconds_excluding_timeouts':total_seconds,
            'final_critical_flags':len(q1['critical_errors'])+len(new['critical_errors'])}


def sensitivity(rows):
    """Post-hoc text check for two disputed decisions. All original grades stay locked."""
    checks = {}
    adjusted = []
    for k, row in rows.items():
        if row['group'] != 'development':
            continue
        value = row['final']
        if k in ('theory','q0101'):
            item, section = ('F10.1', 2) if k == 'theory' else ('r1', 1)
            before, after = [(p/'manuscript.tex').read_text().split(r'\section{')[section]
                             for p in (OLD/k, STUDY/k/'round2')]
            ops = SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False).get_opcodes()
            require(all(tag in ('equal','insert') for tag,*_ in ops), 'evidence in disputed section changed')
            old, new = row['item_changes'][item]
            checks[k] = {'item':item, 'section':section, 'identical':before==after,
                         'original_lines_retained_in_order':True,'score':[old,new]}
            value += old-new
        adjusted.append(dict(row, final=value))
    return {'disputed_items':checks, 'hold_two_items_at_baseline':summarize(adjusted)}


def compare():
    sessions = set()
    def session(r, earliest):
        require(r['start_utc'] >= earliest and r['end_utc']>=r['start_utc'], 'wrong session order')
        require(r['model']==DESIGN['model'] and r['reasoning']==DESIGN['reasoning'], 'changed model')
        require(r['session_sha256'] not in sessions, 'reused session')
        sessions.add(r['session_sha256'])
    protocol = load(STUDY/'protocol-review.json')
    require(protocol['review']['decision']=='pass' and protocol['guide_sha256']==DESIGN['guide_sha256']
            ==sha(STUDY.parents[2]/'references/reconstruction_revision.md'), 'unreviewed protocol')
    session(protocol['receipt'],'')
    screened = max(DESIGN['locked_utc'], protocol['receipt']['end_utc'])
    selected = load(STUDY/'enrollment.json')
    require(len(set(selected))==len(selected) and set(selected)<=set(DESIGN['eligible_new']), 'invalid selection')
    rows = {k:pair(k,session,screened) for k in [*DESIGN['previous'], *selected]}
    return {'design_sha256':sha(STUDY/'design.json'), 'cases':rows,
            'post_hoc_sensitivity':sensitivity(rows),
            **{group:summarize([v for v in rows.values() if v['group']==group]) for group in ('development','new')}}


if __name__=='__main__':
    print(json.dumps(compare(),ensure_ascii=False,indent=2))
