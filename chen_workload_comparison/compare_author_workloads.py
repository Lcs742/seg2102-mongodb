"""Repeat Chen et al. §5.2.2's schema-generation comparison after reproduce.py."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from datetime import datetime, timezone


PAPER = 'https://doi.org/10.1016/j.datak.2022.102089'
COMMIT = '314e1730175349176b40164086ecb3dc895e41b6'
CASE_DIR = Path('qpg-core/src/main/resources/casestudy')
CASES = [('basic', 'onlineStore.info', 1), ('update10x', 'onlineStore_W10.info', 10),
         ('update100x', 'onlineStore_W100.info', 100)]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline_run', type=Path, help='Completed output of baseline_probe/reproduce.py')
    parser.add_argument('output', type=Path, help='New output folder')
    args = parser.parse_args()
    base, out = args.baseline_run.resolve(), args.output.resolve()
    baseline = json.loads((base / 'execution_record.json').read_text(encoding='utf8'))
    if baseline['status'] != 'succeeded' or baseline['commit'] != COMMIT:
        raise ValueError('A successful pinned baseline run is required')
    out.mkdir(parents=True, exist_ok=False)
    source = base / 'source-original'
    jars = [base / 'dependencies' / j for j in ('antlr4-runtime-4.9.jar', 'log4j-1.2.14.jar')]
    cp = os.pathsep.join(map(str, [base / 'classes', *jars, base / 'source-run/qpg-core/src/main/resources']))
    record = {'paper': PAPER, 'section': '5.2.2', 'commit': COMMIT,
              'started_utc': datetime.now(timezone.utc).isoformat(), 'workloads': {},
              'comparison': 'Exact trimmed text of the complete Collection: ... keys:{...} blocks; no reordering or field deletion.',
              'database_benchmark_executed': False}
    reference_input = reference_block = None
    expected_names = {'Customer','Supplier','Category','Order','Product','Carrier'}
    for case, filename, weight in CASES:
        cwd = out / case
        input_source = source / CASE_DIR / filename
        input_path = cwd / CASE_DIR / 'onlineStore.info'
        input_path.parent.mkdir(parents=True)
        shutil.copyfile(input_source, input_path)
        input_text = input_path.read_text(encoding='utf8')
        weights = re.findall(r'^\}(\d+)\s*$', input_text, re.M)
        if weights != [str(weight)] * 8:
            raise ValueError(f'Unexpected class-update weights for {case}')
        normal_input = '\n'.join(line.rstrip() for line in re.sub(r'^\}\d+\s*$', '}', input_text, flags=re.M).splitlines())
        if reference_input is None:
            reference_input = normal_input
        elif reference_input != normal_input:
            raise ValueError(f'Unexpected additional input differences for {case}')
        run = subprocess.run(['java', '-cp', cp, 'com.qpg.QPGRunner'], cwd=cwd, capture_output=True,
                             text=True, timeout=60)
        (cwd / 'stdout.txt').write_text(run.stdout, encoding='utf8')
        (cwd / 'stderr.txt').write_text(run.stderr, encoding='utf8')
        if run.returncode or 'Exception' in run.stdout + run.stderr:
            raise RuntimeError(f'Generator failed for {case}; inspect saved output')
        block = run.stdout.split('com.qpg.core.DatabaseGenerator  - ', 1)[1].split('\nINFO ', 1)[0].strip()
        names = re.findall(r'Collection:(\w+)\{', block)
        if set(names) != expected_names or len(names) != len(expected_names) or block.count('keys:{') != 6:
            raise ValueError(f'Incomplete schema output for {case}')
        (cwd / 'collection-definitions.txt').write_text(block+'\n', encoding='utf8')
        costs = re.findall(r'^total cost: (\d+(?:\.\d+)?)$',run.stdout,re.M)
        if reference_block is None:
            reference_block = block
        record['workloads'][case] = {'upstream_input': (CASE_DIR/filename).as_posix(),
            'input_sha256': digest(input_path.read_bytes()), 'class_update_weight': weight,
            'class_update_count': len(weights), 'exit_code': run.returncode, 'collections': names,
            'schema_text_sha256': digest(block.encode('utf8')),
            'matches_basic_schema_text': block == reference_block,
            'query_plan_names': sorted(set(re.findall(r'EXEC QUERY (Q\d+) \{', run.stdout))),
            'upstream_error_messages': re.findall(r'^ERROR .*? - (.+)$', run.stdout, re.M),
            'q3_includes_delivery_date': bool(re.search(r'EXEC QUERY Q3 \{.*?delivers_deliverydate.*?\}', run.stdout, re.S | re.I)),
            'final_reported_model_cost': float(costs[-1]) if costs else None}
    record['all_three_schema_texts_identical'] = all(r['matches_basic_schema_text'] for r in record['workloads'].values())
    record['completed_utc'] = datetime.now(timezone.utc).isoformat()
    (out / 'comparison.json').write_text(json.dumps(record, indent=2)+'\n', encoding='utf8')
    print('Compared all three original inputs. Identical printed schema definitions:', record['all_three_schema_texts_identical'])


if __name__ == '__main__':
    main()
