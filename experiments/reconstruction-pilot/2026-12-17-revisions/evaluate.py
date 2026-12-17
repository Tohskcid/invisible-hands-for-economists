"""Read the source only after the editorial loop has committed its final draft."""
from experiment import DESIGN, STUDY, MODEL, retest, sha, read_record, require
from score_reconstruction import score
from judge import assess


def evaluate(key, folder):
    final = folder/'round2'
    require((final/'author/receipt.json').is_file(), 'final draft missing')
    control = key not in DESIGN['previous']
    if control:
        arms = (folder/'baseline', final)
    else:
        previous = retest.STUDY/key
        for field in ('quality', 'fidelity'):
            require(sha(previous/(field+'.json')) == DESIGN['previous'][key][field], 'control grade changed')
        arms = (final,)
    for phase in ('quality', 'both'):
        for arm in arms:
            if control:
                result = score(retest.FROZEN/'frozen'/key, arm/'author', arm/'review', model=MODEL, phase=phase)
            else:
                result = assess(key, arm, phase)
            print(key, arm.name, phase, result, flush=True)
