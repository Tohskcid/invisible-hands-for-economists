"""Extend a sealed task with page-mapped open questions and independently check the changes."""
import argparse
import fcntl
from pathlib import Path
import tempfile

from curate_benchmarks import (CASE_ID, freeze_case, inspect_case, read_record, require, review_case,
                               safe_path, strings, verify_freeze, words)
from read_benchmarks import encode, input_evidence, page_batches, review_packet, write
from revise_reconstruction import digest, verified_checks


def extend(public, record, new_id, additions):
    require(CASE_ID.fullmatch(new_id) and new_id != public['id'], 'need a new release id')
    require(isinstance(additions,dict) and additions, 'missing additions')
    public['id'] = new_id
    for name, item in additions.items():
        require(name.isidentifier() and name not in public['conditions'], 'duplicate or invalid condition')
        require(set(item)=={'text','source','pages','reason'} and words(item['text']), 'invalid addition')
        public['conditions'][name] = item['text']
        record['field_sources']['conditions.'+name] = {k:v for k,v in item.items() if k!='text'}


def review_extension(base, spec, model):
    old, new = spec['parent'], spec['id']
    require(CASE_ID.fullmatch(old) and CASE_ID.fullmatch(new) and old != new, 'invalid study')
    parent = safe_path(base,'frozen/'+old)
    stamp, release, names = verify_freeze(parent, old)
    require(release == spec['parent_sha256'], 'wrong parent')
    public = read_record(parent/'public/public-task.json')
    c = read_record(parent/'sealed/curation.json')
    extend(public, c, new, spec['additions'])
    if 'disputes' in spec:
        require(strings(spec['disputes']) and c.get('track')=='calibration' and c['gaps'],
                'disputes require a limited calibration')
        c['source_disputes'] = c.get('source_disputes',[]) + spec['disputes']
        # Both historical graders read scoring. Neither the author nor the quality judge sees it.
        c['scoring'] = c.get('scoring','') + (
            '\nSource qualifications take precedence over conflicting summaries. Keep every original '
            'rubric item and maximum. Do not assume undocumented implementation choices.\n'
            + '\n'.join(spec['disputes']))
    work = safe_path(base,'reader-work/'+new)
    work.mkdir(mode=0o700, exist_ok=True)
    dest = safe_path(base,'cases/'+new)
    spec_hash = digest(encode(spec))
    with (work/'.lock').open('a') as lock, tempfile.TemporaryDirectory(dir=work) as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        if dest.exists():
            require(read_record(dest/'curation.json')['extension']['spec_sha256']==spec_hash, 'different version')
        else:
            stage = Path(tmp)/'case'
            stage.mkdir()
            manifest = safe_path(base,old+'-candidate.json')
            assets = read_record(manifest)['cases'][0]['inputs'] if manifest.exists() else {
                n:dict(file=str((parent/'public'/n).relative_to(base)),sha256=stamp['files']['public/'+n],
                       provenance=c['input_checks'][n]) for n in public['available_inputs']}
            require(set(assets)==set(public['available_inputs']) and
                    all(v['sha256']==stamp['files']['public/'+n] for n,v in assets.items()), 'changed data')
            _, inputs = input_evidence(base,dict(inputs=assets),stage)
            c['extension'] = dict(parent_sha256=release, spec_sha256=spec_hash, fields=list(spec['additions']))
            c['curator'] += ' with a separately reviewed question extension'
            write(stage/'public-task.json',public)
            write(stage/'curation.json',c)
            _,_,checked,files = inspect_case(base,stage,new)
            require(set(names)==set(files), 'different author files')
            expected = {n:checked[n] for n in files}
            guide = Path(__file__).resolve().parents[1]/'references/reconstruction_support.md'
            instruction = 'The FILE checks.json itself must have 2 to 4 short keys each with a string of at most 600 characters. Verify with Python. No nested records.'
            checks, turn, receipt = verified_checks(stage, expected, work/'support', model, guide,
                                                    digest(encode(expected)), instruction, support=True)
            c['support_check'] = dict(findings=checks,turn=turn,receipt_sha256=receipt)
            write(stage/'curation.json',c)
            _,_,checked,files = inspect_case(base,stage,new)
            # Changes can reveal a solution in combination with material on other pages.
            groups = page_batches(base,c['sources'],Path(tmp))
            review = review_packet(work,public,c,inputs,groups,files,checked,model,revised=True)
            write(stage/'review.json',review)
            review_case(stage,c,checked,files,allow_hold=True)
            stage.rename(dest)
        if read_record(dest/'review.json')['decision']=='hold':
            return 'review-hold'
        return freeze_case(base,dest,new,base/'frozen'/new)['status']


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base',type=Path)
    parser.add_argument('spec',type=Path)
    parser.add_argument('--model',default='gpt-6.2-astra')
    args=parser.parse_args()
    print(review_extension(args.base, read_record(args.spec), args.model))
