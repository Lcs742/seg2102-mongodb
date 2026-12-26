"""Fetch the pinned MongoDB binary and run a project command against a local replica set."""
import argparse
import base64
import hashlib
from pathlib import Path
import platform
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import time
from urllib.request import urlopen

NAME = 'mongodb-linux-x86_64-ubuntu2204-7.0.16'
ARCHIVE = f'{NAME}.tgz'
URL = f'https://fastdl.mongodb.org/linux/{ARCHIVE}'
CHECKSUM = '376c258ae9b104b88814214bc3214a2e0d1300d8192d24d8c46259f364866422'


def fetch_server(state, supplied_archive=None):
    archive = Path(supplied_archive).resolve() if supplied_archive else state / ARCHIVE
    with urlopen(URL + '.sha256', timeout=30) as response:
        published = response.read().decode('ascii').split()[0].lower()
    if published != CHECKSUM:
        raise ValueError('The upstream checksum differs from the pinned release checksum. Check the release before continuing.')
    if not archive.exists():
        if supplied_archive:
            raise FileNotFoundError(archive)
        temporary = state / (ARCHIVE + '.part')
        with urlopen(URL, timeout=60) as response, temporary.open('wb') as target:
            shutil.copyfileobj(response, target)
        temporary.replace(archive)
    with archive.open('rb') as contents:
        actual = hashlib.file_digest(contents, 'sha256').hexdigest()
    if actual != published:
        raise ValueError(f'Archive checksum mismatch: {archive}')
    binary = state / 'mongod'
    with tarfile.open(archive, 'r:gz') as package, binary.open('wb') as target:
        member = package.getmember(f'{NAME}/bin/mongod')
        if not member.isfile():
            raise ValueError('Expected a regular mongod executable in the verified archive')
        with package.extractfile(member) as source:
            shutil.copyfileobj(source, target)
    binary.chmod(0o700)
    print(f'Verified and installed MongoDB Community 7.0.16. SHA-256 {actual}')


def wait_for_listener(process):
    for attempt in range(120):
        if process.poll() is not None:
            raise RuntimeError(f'MongoDB stopped with code {process.returncode}. See linux-mongo.log in the state directory.')
        try:
            with socket.create_connection(('127.0.0.1', 27018), timeout=.25):
                return
        except OSError:
            time.sleep(.25)
    raise RuntimeError('No TCP listener appeared on localhost:27018 within 30 seconds')


def run_client(experiment, state, program, arguments):
    binary = state / 'mongod'
    if not binary.is_file():
        raise FileNotFoundError('Run linux_lab.py prepare first')
    target = experiment / program
    if not target.is_file():
        raise FileNotFoundError(f'{target} does not exist. Use --experiment with the extracted experiment folder.')
    key = state / 'repl.key'
    if not key.exists():
        key.touch(mode=0o600, exist_ok=False)
        key.write_bytes(base64.b64encode(secrets.token_bytes(128)))
    key.chmod(0o600)
    database = state / 'db'
    database.mkdir(mode=0o700, exist_ok=True)
    # Refuse to connect a kit command to an unrelated server on the same port.
    with socket.socket() as port_check:
        if port_check.connect_ex(('127.0.0.1', 27018)) == 0:
            raise RuntimeError('Port 27018 is already in use. Stop the previous project command before starting another.')
    process = subprocess.Popen([str(binary), '--dbpath', str(database), '--port', '27018',
        '--bind_ip', 'localhost', '--replSet', 'seg2102', '--keyFile', str(key), '--auth',
        '--nounixsocket', '--oplogSize', '128', '--logpath', str(state / 'linux-mongo.log'), '--logappend'])
    try:
        wait_for_listener(process)
        return subprocess.run([sys.executable, str(target), *arguments], cwd=experiment).returncode
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--experiment', type=Path, default=Path(__file__).resolve().parents[1] / 'experiment')
    p.add_argument('--state-dir', type=Path, help='Private server data location; default: experiment/.local/linux-server')
    p.add_argument('--archive', type=Path, help='Existing official .tgz to verify during prepare')
    p.add_argument('program', choices=('prepare', 'bootstrap.py', 'study.py', 'concurrency.py'))
    p.add_argument('arguments', nargs=argparse.REMAINDER)
    args = p.parse_args()
    if platform.system() != 'Linux' or platform.machine().lower() not in ('x86_64', 'amd64'):
        raise ValueError('This helper uses the Linux x86-64 MongoDB binary')
    experiment = args.experiment.resolve()
    state = args.state_dir.resolve() if args.state_dir else experiment / '.local' / 'linux-server'
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args.program == 'prepare':
        fetch_server(state, args.archive)
        return 0
    return run_client(experiment, state, args.program, args.arguments)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError) as error:
        raise SystemExit(str(error))
