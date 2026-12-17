"""Check submitted numbers against the prior reference records. No model calls."""
import json
import shutil
import subprocess
import sys
from retest import DESIGN, ROOT, WORK, export, read_record, require, sha


def results(k):
    directory = WORK / k / 'author'
    f = directory / 'results.json'
    require(sha(f) == read_record(directory/'receipt.json')['output_sha256'][f.name], 'changed output')
    return read_record(f)


def previous(k):
    return read_record(ROOT / DESIGN['cases'][k]['prior_case'] / 'submissions/standard/table-comparison.json')


def differences(left, right):
    if isinstance(left, dict):
        require(left.keys() == right.keys(), 'different fields')
        for k in left:
            yield from differences(left[k], right[k])
    elif isinstance(left, list):
        require(len(left) == len(right), 'different lengths')
        for x, y in zip(left, right):
            yield from differences(x, y)
    elif type(left) in (float, int):
        yield abs(left - right)
    else:
        require(left == right, 'different labels')


def environment_check(python):
    with export('q012') as (packet, _):
        src = WORK / 'q012/author'
        code = src / 'analysis.py'
        require(sha(code) == read_record(src/'receipt.json')['output_sha256'][code.name], 'changed program')
        shutil.copyfile(code, packet / 'analysis.py')
        version = subprocess.check_output([python, '-I', '-c',
            'import platform,numpy;print(platform.python_version(),numpy.__version__)'], text=True).split()
        subprocess.run(['codex','sandbox','-P',':workspace','--',python,'-I','analysis.py'],
                       cwd=packet, check=True, capture_output=True, timeout=180)
        old, new = results('q012'), read_record(packet / 'results.json')
        offsets = list(differences(old, new))
        return {'python':version[0], 'numpy':version[1], 'identical_bytes':sha(packet / 'results.json') == sha(src/'results.json'),
                'numeric_values':len(offsets), 'changed_values':sum(v != 0 for v in offsets),
                'max_absolute_change':max(offsets), 'same_memberships':memberships(new) == memberships(old)}


def memberships(data):
    names = data['names']
    require(len(names) == 100 and data['estimates'] == sorted(data['estimates'],reverse=True),
            'unexpected area rank order')
    rows = []
    for record in previous('q012')['comparisons']:
        level = record['gamma']
        procedure = data['rank'] if record['approach'] == 'fixed' else data['primary']['lists']
        # Display names can repeat. Recover the ranks from the actual decisions.
        if record['approach'] == 'fixed':
            selected = [i for i, lo in enumerate(procedure[level]['lower'], 1) if lo > 90]
        else:
            probs = data['primary']['probabilities']
            order = sorted(range(len(probs)), key=lambda i: -probs[i])
            error = 0
            selected = []
            for j, i in enumerate(order, 1):
                error += 1 - probs[i]
                if error / j > float(level):
                    break
                selected.append(i+1)
            selected.sort()
        require([names[i-1] for i in selected] == procedure[level]['names'], 'decision mismatch')
        rows.append({'level':level, 'method':record['approach'], 'published':record['published_ranks'],
                     'prior':record['submitted_ranks'], 'new':selected, 'exact':record['published_ranks']==selected})
    return rows


def growth():
    current = results('q0101')
    earlier = previous('q0101')['rows']
    rows = {}
    for k, label in [('Broad','sample_nonoil'), ('Intermediate','sample_intermediate'), ('OECD','sample_oecd')]:
        item = earlier[label]
        b = current[k]['models']['L1']['b']
        require(len(b)==3 and current[k]['n'] == item['sample_size'], 'wrong model dimensions')
        rows[k] = {'n':current[k]['n'], 'new':b, 'printed':item['printed'],
                   'independent_fit':item['independent_rounded_data'],
                   'max_abs_diff_from_fit':max(differences(b,item['independent_rounded_data'])),
                   'max_abs_diff_from_print':max(differences(b,item['printed']))}
    return rows


if __name__ == '__main__':
    employment = results('empirical')['employment']
    print(json.dumps({'minimum_wage':{k:employment[k] for k in ['raw','wage_control']},
                      'growth_table_I':growth(), 'mobility_table_I':memberships(results('q012')),
                      'mobility_replays':[environment_check(p) for p in sys.argv[1:]]},indent=2))
