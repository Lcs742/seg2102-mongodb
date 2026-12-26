#!/usr/bin/env bash
# SEG2102 full run: calibration -> freeze -> standard holdout -> drift holdout -> concurrency
# -> summary -> one results zip. Takes several hours. Safe to run again after a stop:
# finished stages are skipped, and an interrupted stage starts again from the beginning.
# Run inside Ubuntu (WSL) from this folder, after setup.sh: bash run_all.sh
set -euo pipefail
cd "$(dirname "$0")"
. experiment/.venv/bin/activate
R=experiment/results
STAGES=$R/.stages
mkdir -p "$STAGES"
LOG="run-log.txt"
exec > >(tee -a "$LOG") 2>&1
COMMON="--sizes 1000,10000 --runs 5 --samples 2000 --warmup 100 --mixed"

done_stage() { [ -f "$STAGES/$1" ]; }
newest() { ls -td "$R"/*_"$1" 2>/dev/null | head -1; }
complete() { python - "$1" <<'P'
import json,sys; sys.exit(0 if json.load(open(sys.argv[1]+"/metadata.json"))["status"]=="complete" else 1)
P
}

stage() { # name, folder-suffix, command...
  local name=$1 suffix=$2; shift 2
  if done_stage "$name"; then echo "--- $name already done: $(cat "$STAGES/$name")"; return; fi
  echo "=== $name started $(date -Is)"
  "$@"
  local dir; dir=$(newest "$suffix")
  complete "$dir" || { echo "STOP: $name did not complete. Run bash run_all.sh again to retry it."; exit 1; }
  echo "$dir" > "$STAGES/$name"
  echo "=== $name finished $(date -Is): $dir"
}

echo "=== SEG2102 full run started $(date -Is) on $(nproc) CPUs, $(free -h | awk '/Mem/{print $2}') RAM"

stage calibration calibration python linux/linux_lab.py study.py run --phase calibration --seed 7301 $COMMON

FROZEN=$R/frozen_selection_wsl.json
if [ ! -f "$FROZEN" ]; then
  python experiment/freeze_selection.py "$(cat $STAGES/calibration)" --out "$FROZEN"
fi

stage standard_holdout evaluation python linux/linux_lab.py study.py run --phase evaluation --seed 9303 $COMMON
[ -f $R/selection_evaluation_wsl.json ] || python experiment/evaluate_selection.py "$FROZEN" "$(cat $STAGES/standard_holdout)" --out $R/selection_evaluation_wsl.json

stage drift_holdout evaluation python linux/linux_lab.py study.py run --phase evaluation --seed 9313 --distribution drift $COMMON
[ -f $R/selection_evaluation_wsl_drift.json ] || python experiment/evaluate_selection.py "$FROZEN" "$(cat $STAGES/drift_holdout)" --allow-drift --out $R/selection_evaluation_wsl_drift.json

stage concurrency concurrency python linux/linux_lab.py concurrency.py --seed 9411 --size 10000 --clients 1,4,16 --runs 5 --ops-per-client 1000

echo "=== Summary"
python analysis/analyse_extension.py --frozen "$FROZEN" --holdout "$(cat $STAGES/standard_holdout)" \
  --drift "$(cat $STAGES/drift_holdout)" --concurrency "$(cat $STAGES/concurrency)" --out analysis/extension | tee analysis/extension/summary.txt

{ echo "Machine: $(lscpu | grep 'Model name' | sed 's/ \+/ /g')"; echo "CPUs: $(nproc)"; free -h | head -2; uname -a; cat /etc/os-release | head -2; } > analysis/extension/machine.txt

OUT=$HOME/SEG2102_results.zip
rm -f "$OUT"
zip -qr "$OUT" "$R" analysis/extension setup-log.txt run-log.txt -x '*/.local/*'
WIN=$(wslpath "$(cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')" 2>/dev/null || true)
if [ -n "$WIN" ] && [ -d "$WIN/Desktop" ]; then cp "$OUT" "$WIN/Desktop/"; echo "=== ALL DONE. Send Desktop\\SEG2102_results.zip back."
else echo "=== ALL DONE. Results zip: $OUT  (copy it to Windows with: explorer.exe ~ )"; fi
