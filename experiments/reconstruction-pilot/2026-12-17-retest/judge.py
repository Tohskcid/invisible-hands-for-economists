"""Score both generations of frozen packets. No past scores or prior manuscripts enter judging."""
from pathlib import Path
from curate_benchmarks import read_record, require, sha
from score_reconstruction import adjudicate, anonymize, score


def legacy_rows(rules, quality):
    if 'items' in rules:
        items = rules['quality' if quality else 'items']
        return {str(i): {'criterion': item, 'allowed_scores': [0, 1]} for i, item in enumerate(items, 1)}, (
            rules['quality_scoring' if quality else 'score'])
    if quality:
        spec = rules['standalone_research_quality']
        return {v['id']: {'criterion': v['criterion'], 'allowed_scores': [0, 5, 10, 15, 20]}
                for v in spec['dimensions']}, spec['unit_scoring']
    spec = rules['full_paper_fidelity']
    return {f"{row['id']}.{j}": {'criterion': part, 'allowed_scores': [0, 2.5, 5],
                                 'detail': row['locators']}
            for row in spec['obligations'] for j, part in enumerate(row['parts'], 1)}, spec['unit_scoring']


def assess(k, folder, phase):
    from retest import DESIGN, ROOT, FROZEN, LEGACY, release
    sources, expected = release(k)
    author = folder / 'author'
    dest = folder / 'review'
    meta = DESIGN['cases'][k]
    model = DESIGN['model']
    receipt = read_record(author / 'receipt.json')
    require(receipt['author_input_sha256'] == expected and
            receipt['release_receipt_sha256'] == meta['commitment_sha256'], 'different release')
    require(receipt['condition'] == 'audit' and receipt['model'] == model, 'different intervention')
    if k not in LEGACY:
        quality = FROZEN / 'cases' / k / 'quality-rubric.json' if 'quality_sha256' in meta else None
        if quality:
            require(sha(quality) == meta['quality_sha256'], 'quality rubric changed')
        return score(FROZEN / 'frozen' / k, author, dest, quality, model, phase)
    prior = ROOT / meta['prior_case']
    sealed = prior / 'sealed'
    dest.mkdir(exist_ok=True)
    rules = read_record(sealed / 'rubric.json')
    context = {'task': read_record(sources['public-task.json'])}
    names = {'manuscript.tex'}
    if k == 'empirical':
        names.update(['analysis.py', 'results.json'])
    require(receipt['output_sha256'] == {n: sha(author / n) for n in names}, 'changed manuscript or analysis')
    for n in sorted(names):
        context[n] = (author / n).read_text()
    context['manuscript.tex'] = anonymize(context['manuscript.tex'], receipt)
    rows, anchors = legacy_rows(rules, True)
    q = adjudicate('Assess only the public research problem. ' + anchors, rows, dest / 'quality.json', model, context)
    result = {'quality': [q['total'], q['denominator']]}
    if phase == 'quality':
        return result
    context['quality_lock_sha256'] = sha(dest / 'quality.json')
    if k == 'empirical':
        reference = ROOT / rules['reference']
        require(sha(reference) == rules['reference_sha256'], 'historical reference changed')
        context['reference'] = read_record(reference)
        context['reading'] = read_record(sealed / 'reading.json')
        context['clean_replay'] = read_record(folder / 'verification/verification.json')['clean_data_replay']
    else:
        context['curation'] = read_record(sealed / 'curation.json')
        context['notes'] = rules['adjudication_notes']
    rows, anchors = legacy_rows(rules, False)
    fidelity = adjudicate('Evaluate actual historical coverage using each frozen part. ' + anchors,
                          rows, dest / 'fidelity.json', model, context)
    require(fidelity['denominator'] == meta['best_fidelity'][1], 'changed denominator')
    return {**result, 'fidelity': [fidelity['total'], fidelity['denominator']]}
