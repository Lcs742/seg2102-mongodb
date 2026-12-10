#!/usr/bin/env python3
"""Run the pinned Chen et al. schema-generation example; no database benchmark."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request

REPOSITORY = 'https://github.com/dollychan/QueryPathGraph-master.git'
COMMIT = '314e1730175349176b40164086ecb3dc895e41b6'
OLD_INPUT = 'qpg-core/src/main/resources/casestudy/Rubis_bidding.info'
NEW_INPUT = 'qpg-core/src/main/resources/casestudy/onlineStore.info'
INPUT_SHA256 = 'c6ba7c331faef9c84d2d37d43fede9d119c623f9263b6d5ed23e946a589288ac'
DEPENDENCIES = {
    'ecj-3.38.0.jar': {
        'url': 'https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.38.0/ecj-3.38.0.jar',
        'sha256': '97c566b120009c203a2fc8b291f4a9adbc171cf1ccb70f06f6b4e1828c00ce8e',
    },
    'antlr4-runtime-4.9.jar': {
        'url': 'https://repo.maven.apache.org/maven2/org/antlr/antlr4-runtime/4.9/antlr4-runtime-4.9.jar',
        'sha256': 'c961cf29061bc383aafbbf0c78bdd3c2514a87d65e1c830b1c6d3634dab99043',
    },
    'log4j-1.2.14.jar': {
        'url': 'https://repo.maven.apache.org/maven2/log4j/log4j/1.2.14/log4j-1.2.14.jar',
        'sha256': 'e3bff9ab64a09b1ac2800f3b5fb1e3d99728064acb6dd3924938507638a404fb',
    },
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(args: list[str], cwd: Path, logs: Path, name: str,
            timeout: int = 60) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env['GIT_TERMINAL_PROMPT'] = '0'
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                            timeout=timeout, env=env)
    (logs / (name + '.stdout.txt')).write_text(result.stdout, encoding='utf-8')
    (logs / (name + '.stderr.txt')).write_text(result.stderr, encoding='utf-8')
    (logs / (name + '.command.json')).write_text(
        json.dumps({'argv': args, 'cwd': str(cwd), 'exit_code': result.returncode},
                   indent=2) + '\n', encoding='utf-8')
    if result.returncode != 0:
        raise RuntimeError(f'{name} failed with exit code {result.returncode}. See {logs}.')
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='rerun-01',
                        help='New directory for fetched source, jars, logs and results.')
    args = parser.parse_args()
    for required in ['git', 'java']:
        if shutil.which(required) is None:
            raise RuntimeError(f'{required} was not found on PATH. See README.md.')
    output = Path(args.output).expanduser().resolve()
    if output.exists():
        raise RuntimeError(f'{output} already exists. Choose a new --output directory.')
    output.mkdir(parents=True)
    logs = output / 'logs'
    logs.mkdir()
    record = {
        'started_utc': datetime.now(timezone.utc).isoformat(),
        'repository': REPOSITORY,
        'commit': COMMIT,
        'scope': 'Author schema-generation example only; no database experiment.',
        'database_benchmark_executed': False,
        'status': 'in_progress',
    }
    try:
        print('Retrieving the pinned author source...')
        original = output / 'source-original'
        original.mkdir()
        command(['git', 'init', '--quiet'], original, logs, 'git-init')
        command(['git', 'remote', 'add', 'origin', REPOSITORY], original, logs, 'git-remote')
        command(['git', 'fetch', '--depth', '1', 'origin', COMMIT], original, logs, 'git-fetch')
        command(['git', 'checkout', '--detach', '--quiet', 'FETCH_HEAD'], original, logs, 'git-checkout')
        commit = command(['git', 'rev-parse', 'HEAD'], original, logs, 'git-commit').stdout.strip()
        if commit != COMMIT:
            raise RuntimeError('The fetched commit does not match the pinned commit.')
        if sha256(original / NEW_INPUT) != INPUT_SHA256:
            raise RuntimeError('The example input checksum does not match.')
        shutil.copyfile(original / 'LICENSE', output / 'UPSTREAM-LICENSE.txt')
        source = output / 'source-run'
        source.mkdir()
        shutil.copytree(original / 'qpg-core', source / 'qpg-core')
        runner = source / 'qpg-core/src/main/java/com/qpg/QPGRunner.java'
        before = runner.read_text(encoding='utf-8')
        if before.count(OLD_INPUT) != 1:
            raise RuntimeError('Unexpected input-path declaration in QPGRunner.java.')
        runner.write_text(before.replace(OLD_INPUT, NEW_INPUT), encoding='utf-8')
        record['source_change'] = {'file': 'qpg-core/src/main/java/com/qpg/QPGRunner.java',
                                   'old_input': OLD_INPUT, 'new_input': NEW_INPUT}
        record['input_sha256'] = INPUT_SHA256
        record['original_runner_sha256'] = sha256(original / 'qpg-core/src/main/java/com/qpg/QPGRunner.java')
        record['modified_runner_sha256'] = sha256(runner)

        deps = output / 'dependencies'
        deps.mkdir()
        def download(item: tuple[str, dict[str, str]]) -> tuple[str, str]:
            name, metadata = item
            with urllib.request.urlopen(metadata['url'], timeout=30) as response:
                data = response.read()
            actual = hashlib.sha256(data).hexdigest()
            if actual != metadata['sha256']:
                raise RuntimeError(f'Checksum mismatch for {name}.')
            (deps / name).write_bytes(data)
            return name, actual
        print('Retrieving and verifying the three compiler/runtime jars...')
        with ThreadPoolExecutor(max_workers=3) as pool:
            record['dependency_sha256'] = dict(pool.map(download, DEPENDENCIES.items()))
        record['dependency_sources'] = DEPENDENCIES
        java_version = command(['java', '-version'], output, logs, 'java-version')
        record['java_version'] = (java_version.stdout + java_version.stderr).strip()
        classpath = os.pathsep.join(str(deps / name) for name in
                                   ['antlr4-runtime-4.9.jar', 'log4j-1.2.14.jar'])
        classes = output / 'classes'
        classes.mkdir()
        java_files = sorted((source / 'qpg-core/src/main/java').rglob('*.java'))
        argfile = output / 'sources.txt'
        argfile.write_text('\n'.join('"' + p.as_posix() + '"' for p in java_files) + '\n',
                           encoding='utf-8')
        print('Compiling the unchanged algorithm with Java 8 target...')
        compile_cmd = ['java', '-jar', str(deps / 'ecj-3.38.0.jar'), '-1.8', '-warn:none',
                       '-classpath', classpath, '-d', str(classes), '@' + str(argfile)]
        compiled = command(compile_cmd, source, logs, 'compile')
        record['compile_exit_code'] = compiled.returncode
        run_classpath = os.pathsep.join([str(classes), classpath,
                                        str(source / 'qpg-core/src/main/resources')])
        print('Running the author online-store schema generator...')
        run = command(['java', '-cp', run_classpath, 'com.qpg.QPGRunner'], source, logs, 'run')
        record['run_exit_code'] = run.returncode
        record['generated_collections'] = re.findall(r'Collection:(\w+)\{', run.stdout)
        record['generated_queries'] = sorted(set(re.findall(r'EXEC QUERY (Q\d+) \{', run.stdout)))
        if 'Exception' in run.stdout + run.stderr:
            raise RuntimeError('The author program printed an exception despite exit code 0.')
        expected_collections = ['Carrier', 'Category', 'Customer', 'Order', 'Product', 'Supplier']
        if sorted(record['generated_collections']) != expected_collections:
            raise RuntimeError('Unexpected collection output; inspect the run log.')
        if record['generated_queries'] != ['Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'Q6']:
            raise RuntimeError('Unexpected query-plan output; inspect the run log.')
        record['run_stdout_sha256'] = sha256(logs / 'run.stdout.txt')
        record['model_cost_is_latency'] = False
        record['status'] = 'succeeded'
        print('Succeeded: six collection schemas and six query plans.')
        print('This is algorithm output. No MongoDB timing results were produced.')
    except Exception as error:
        record['status'] = 'failed'
        record['error'] = str(error)
        raise
    finally:
        record['finished_utc'] = datetime.now(timezone.utc).isoformat()
        (output / 'execution_record.json').write_text(json.dumps(record, indent=2) + '\n',
                                                     encoding='utf-8')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        raise SystemExit(1)
