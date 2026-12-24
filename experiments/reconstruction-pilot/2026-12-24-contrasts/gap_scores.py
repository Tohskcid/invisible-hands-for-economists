"""Split published scores using the private gap map frozen before writing."""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
from curate_benchmarks import read_record, require, sha, verify_freeze
from score_reconstruction import gap_breakdown


def summarize(frozen):
    packets, results = {}, {}
    for folder in (HERE.parent/'2026-12-18-empirical', HERE):
        for path in sorted(folder.rglob('fidelity.json')):
            receipt = read_record(path.parent/'receipt.json')
            key, = [n for n in path.relative_to(folder).parts if n.startswith('q') and n[1:].isdigit()]
            if key not in packets:
                _, digest, _ = verify_freeze(frozen/key, key)
                packets[key] = digest, read_record(frozen/key/'sealed/curation.json')
            digest, curation = packets[key]
            require(receipt['release_receipt_sha256'] == digest, 'different frozen packet')
            grade = read_record(path)
            groups = gap_breakdown(curation, grade)
            require(groups and grade['locked_utc'] >= receipt['end_utc'], 'missing gap map or invalid lock')
            results[str(path.parent.relative_to(HERE.parent))] = dict(
                **groups, full=[grade['total'],grade['denominator']], fidelity_sha256=sha(path))
    require(results, 'no published grades')
    return results


if __name__ == '__main__':
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
