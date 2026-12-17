"""Rebuild the six paired comparisons from public, signed results. No model calls."""
from statistics import mean
from retest import DESIGN, LEGACY, ROOT, STUDY, read_record, require, sha


def historical(k, spec):
    folder = ROOT / spec['prior_case']
    arm = spec['baseline_arm']
    if k in LEGACY:
        path = folder / 'fidelity.json'
        baseline = read_record(path)['arms'][arm]
        quality = read_record(folder / 'quality.json')['arms'][arm]['total']
        if k == 'theory':
            items = {f"{row['id']}.{i}": part['score'] for row in baseline['items']
                     for i, part in enumerate(row['parts'], 1)}
        else:
            items = {str(i): v['score'] for i, v in enumerate(baseline['items'], 1)}
    else:
        folder = folder / 'submissions' / arm
        path = folder / 'fidelity.json'
        baseline = read_record(path)
        quality = read_record(folder / 'quality.json')['total']
        items = {i: v['score'] for i, v in baseline['items'].items()}
    require(sha(path) == spec['prior_score_sha256'], 'historical scores changed')
    require(sum(items.values()) == baseline['total'] == spec['best_fidelity'][0], 'baseline mismatch')
    return items, quality


def paired(old, new, denominator):
    require(denominator == new['denominator'] and old.keys() == new['items'].keys(), 'rubric mismatch')
    current = {i: v['score'] for i, v in new['items'].items()}
    require(sum(current.values()) == new['total'] <= denominator, 'inconsistent score')
    return {i: [v, current[i]] for i, v in old.items() if v != current[i]}


def compare():
    rows = {}
    sessions = set()
    for k, spec in DESIGN['cases'].items():
        folder = STUDY / k
        receipt, quality, score, verify = [read_record(folder / (n + '.json'))
                                          for n in ('receipt', 'quality', 'fidelity', 'verification')]
        require(receipt['release_receipt_sha256'] == spec['commitment_sha256'], 'wrong packet')
        require(receipt['author_input_sha256']['public-task.json'] == spec['task_sha256'], 'changed public task')
        require(receipt['model'] == DESIGN['model'] and receipt['condition'] == DESIGN['condition'],
                'different author treatment')
        for name, digest in receipt['output_sha256'].items():
            if name != 'results.json':
                require(sha(folder / name) == digest, 'submitted file changed')
        if verify.get('pdf_sha256'):
            require(sha(folder / 'manuscript.pdf') == verify['pdf_sha256'], 'PDF changed')
        for session in (receipt, quality['judge'], score['judge']):
            require(session['session_sha256'] not in sessions, 'session reused')
            sessions.add(session['session_sha256'])
        require(receipt['end_utc'] <= quality['locked_utc'] <= score['judge']['start_utc'],
                'review lock out of order')
        old, q = historical(k, spec)
        prior, maximum = spec['best_fidelity']
        changes = paired(old, score, maximum)
        rows[k] = {'baseline':prior, 'new':score['total'], 'max':maximum,
                   'change_pp':100 * (score['total'] - prior) / maximum, 'item_changes':changes,
                   'quality':[q, quality['total'], quality['denominator']],
                   'on_time':receipt['deadline_seconds'] == DESIGN['deadlines_seconds'][0],
                   'pdf':bool(verify.get('pdf_sha256')), 'data_replay':verify['clean_data_replay'],
                   'critical_flags':len(quality['critical_errors']) + len(score['critical_errors'])}
    def summarize(keys):
        if not keys:
            return {'n':0}
        before = mean(100 * rows[k]['baseline'] / rows[k]['max'] for k in keys)
        after = mean(100 * rows[k]['new'] / rows[k]['max'] for k in keys)
        standard = mean(100 * DESIGN['cases'][k]['standard_points'] / rows[k]['max'] for k in keys)
        return {'n':len(keys), 'best_prior_pct':before, 'standard_prior_pct':standard, 'audit_pct':after,
                'change_vs_best_pp':after - before, 'change_vs_standard_pp':after - standard,
                'up':sum(rows[k]['change_pp'] > 0 for k in keys),
                'unchanged':sum(rows[k]['change_pp'] == 0 for k in keys),
                'down':sum(rows[k]['change_pp'] < 0 for k in keys)}
    return {'design_sha256':sha(STUDY / 'design.json'), 'cases':rows, 'all':summarize(list(rows)),
            'within_original_deadline':summarize([k for k, v in rows.items() if v['on_time']])}


if __name__ == '__main__':
    import json
    print(json.dumps(compare(), ensure_ascii=False, indent=2))
