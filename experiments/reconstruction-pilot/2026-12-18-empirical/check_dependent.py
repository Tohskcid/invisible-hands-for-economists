"""Post-grading sensitivity check on the signed retirement program."""
import hashlib
import json
from pathlib import Path

STUDY = Path(__file__).resolve().parent/'q0173/round2'
SIGNED = '142528035cf6b7123d1e09b1e55116ff9c206fe52290480ffa7dd57a7566b4d9'


def check():
    receipt = json.loads((STUDY/'receipt.json').read_bytes())
    raw = (STUDY/'analysis.py').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SIGNED or receipt['output_sha256']['analysis.py']!=SIGNED:
        raise ValueError('unexpected source program')
    name = 'inputs/input-001.csv'
    if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=receipt['author_input_sha256'][name]:
        raise ValueError('expected original observations')
    program = raw.decode()
    means = '        m=np.stack([np.bincount(inv,weights=v)/ns for v in (y,t)],axis=1)\n'
    start = program.index(means+'        if dependent:\n')
    end = program.index('        dy=y-m[inv,0];dt=t-m[inv,1]\n',start)
    corrected = program[:start]+program[start+len(means):end]+means+program[end:]

    def run(source):
        env = {'__name__':'diagnostic'}
        exec(compile(source,'analysis.py','exec'),env)
        model = env['fits']()[1]
        np = env['np']
        sides = model[1]
        jump = sides[1][0]-sides[0][0]
        bounds = np.max([np.abs(2*np.cumsum(a[2:],axis=0)/900) for a in sides],axis=(0,1))
        result = env['paired'](model,2*bounds,jump[0]/jump[1],True)
        assert result['R']==1024
        return result['accepted'].tolist()
    before,after=run(program),run(corrected)
    assert before==[[990,986,986],[1023,1022,1021]]
    return dict(program_sha256=SIGNED,seed=624,replications=1024,submitted=before,recentered=after,
                change_in_acceptances=[[b-a for a,b in zip(x,y)] for x,y in zip(before,after)])


if __name__=='__main__':
    print(json.dumps(check(),indent=2))
