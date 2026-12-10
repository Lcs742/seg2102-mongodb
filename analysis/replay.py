"""Re-run the two original decision scripts offline on the archived MongoDB summaries."""
import hashlib
import json
from datetime import datetime
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "recorded_runs"
OUT = ROOT / "reruns"
def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def require(condition, label):
    if not condition:
        raise ValueError(label)

def run(*args):
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)

def main():
    calibration, = ARCHIVE.glob("*_calibration")
    evaluation, = ARCHIVE.glob("*_evaluation")
    freeze_file = ARCHIVE / "frozen_selection.json"
    frozen = read(freeze_file)
    print("REPORT REPLAY    December 2026 measurements    No database writes",flush=True)
    code = sorted(frozen["calibration_metadata"]["source_sha256"])
    require(len(code)==5, "Unexpected source file count")
    for name in code:
        digest = hashlib.sha256((ROOT / "experiment" / name).read_bytes()).hexdigest()
        for folder in [*ARCHIVE.glob("*_pilot"),calibration,evaluation]:
            require(read(folder / "metadata.json")["source_sha256"][name] == digest, name)
        print(f"  SHA-256  {name:<24} {digest[:16]}...  matches all three runs",flush=True)
    end = datetime.fromisoformat(read(calibration / "metadata.json")["completed_utc"])
    freeze = datetime.fromisoformat(frozen["frozen_utc"])
    begin = datetime.fromisoformat(read(evaluation / "metadata.json")["created_utc"])
    require(end < freeze < begin,"Archived chronology is inconsistent")
    print("Calibration completed",end.isoformat(),flush=True)
    print("Original freeze      ",freeze.isoformat(),flush=True)
    print("Evaluation started   ",begin.isoformat(),flush=True)
    OUT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=OUT) as tmp:
        candidate = Path(tmp) / "recalculated.json"
        run("experiment/freeze_selection.py",calibration.relative_to(ROOT),"--out",candidate.relative_to(ROOT))
        recalculated = read(candidate)
        # The time of a replay differs from the actual pre-evaluation freeze.
        recalculated.pop("frozen_utc")
        frozen.pop("frozen_utc")
        require(frozen == recalculated, "Recomputed selection differs from the archived choice")
        print("PASS  Recalculation matches all frozen choices and thresholds.",flush=True)
        # The original pre-evaluation artifact is the only valid input for this holdout.
        comparison = Path(tmp) / "selection_evaluation.json"
        run("experiment/evaluate_selection.py",freeze_file.relative_to(ROOT),
            evaluation.relative_to(ROOT),"--out",comparison.relative_to(ROOT))
        # The archived scripts use the host's newline convention when writing JSON.
        archived_bytes = (ARCHIVE / comparison.name).read_bytes()
        replayed_bytes = comparison.read_bytes().replace(b"\r\n", b"\n")
        require(replayed_bytes == archived_bytes,
                "Recalculated evaluation differs from the recorded output")
        (OUT / comparison.name).write_bytes(replayed_bytes)
    print("PASS  Held-out evaluation matches the archived JSON after newline normalisation.")

if __name__ == "__main__":
    main()
