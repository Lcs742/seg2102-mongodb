#!/usr/bin/env bash
# SEG2102 setup: installs Python 3.12, the pinned packages and MongoDB 7.0.16,
# then runs the quick checks. Run inside Ubuntu (WSL) from this folder: bash setup.sh
set -euo pipefail
cd "$(dirname "$0")"
LOG="setup-log.txt"
exec > >(tee -a "$LOG") 2>&1
echo "=== SEG2102 setup started $(date -Is)"

case "$(pwd)" in /mnt/*) echo "STOP: this folder is on the Windows drive ($(pwd)). Follow step 3 of FRIEND_GUIDE.md to unzip it into the Linux home folder."; exit 1;; esac

if ! command -v python3.12 >/dev/null; then
  echo "--- Installing Python 3.12 (asks for your Ubuntu password)"
  sudo apt-get update
  sudo apt-get install -y software-properties-common unzip zip
  sudo add-apt-repository -y ppa:deadsnakes/ppa
  sudo apt-get install -y python3.12 python3.12-venv
fi
command -v zip >/dev/null || sudo apt-get install -y zip unzip
python3.12 --version

if [ ! -x experiment/.venv/bin/python ]; then
  python3.12 -m venv experiment/.venv
fi
. experiment/.venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r linux/linux-requirements.txt

echo "--- Unit tests (expect: Ran 8 tests ... OK)"
(cd experiment && python -m unittest discover -s tests -v)

echo "--- Download and check MongoDB 7.0.16"
python linux/linux_lab.py prepare
echo "--- Create the private local database and accounts"
python linux/linux_lab.py bootstrap.py
echo "--- Pilot check (expect 46 database checks to pass)"
python linux/linux_lab.py study.py pilot --mixed
echo "--- Test of the new concurrency code (tiny; NOT a result)"
python linux/linux_lab.py concurrency.py --seed 9999 --size 200 --clients 1,2 --runs 1 --ops-per-client 30 --warmup 5 --workloads balanced

echo "=== SETUP FINISHED OK $(date -Is). Next: bash run_all.sh"
