"""Verify the blinded input keys and compare a supplied indicator with the raw ordinal ranks."""
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import sys

FILES = {'input-001.csv':'48722d9521d6731b61091edf283b3558f62b886658f3301d192ab598c28336c3',
         'input-003.csv':'31b7a8c1bf9d8d171d23fa86bb68474383b364dcaa36cb9d2053c0234c2597f6'}


def audit(folder):
    def rows(name):
        path = folder/name
        if hashlib.sha256(path.read_bytes()).hexdigest()!=FILES[name]:
            raise ValueError('wrong input version')
        with path.open(encoding='utf-8',newline='') as f:
            data = list(csv.DictReader(f,strict=True))
        indexed = {row['id_party']:row for row in data}
        assert len(indexed)==len(data)==13564
        return indexed
    position = rows('input-001.csv')
    returns = rows('input-003.csv')
    assert position.keys()==returns.keys()
    groups = defaultdict(list)
    differences = []
    for key,x in position.items():
        y = returns[key]
        assert all(x[n]==y[n] for n in ('city','year_of_election','candidate','party_label'))
        rank, size = int(x['order_party_on_ballot']),int(y['number_of_party_by_candidate'])
        groups[y['id_election'],x['candidate']].append((rank,size))
        middle = abs(2*rank-size-1)<=1
        if middle!=bool(int(x['focal_position_in_ballot'])):
            differences.append(size)
    irregular = [rows for rows in groups.values()
                 if sorted(i for i,_ in rows)!=list(range(1,len(rows)+1)) or any(n!=len(rows) for _,n in rows)]
    assert len(differences)==152 and set(differences)=={10}
    return dict(inputs=FILES,matched_lists=len(position),election_candidate_groups=len(groups),
                groups_with_rank_or_size_conflicts=len(irregular),rows_in_conflicting_groups=sum(map(len,irregular)),
                indicator_disagreements_with_arithmetic_middle=len(differences),sizes_affected=sorted(set(differences)))


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
