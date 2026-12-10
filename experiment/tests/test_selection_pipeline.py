"""Synthetic file fixtures validate gates only; they are not database results."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODELS = ("embedded", "referenced", "hybrid_5", "hybrid_20", "hybrid_100")
PROFILES = ("read_heavy", "balanced", "write_heavy")


def fixture(path, phase, seed, created):
    path.mkdir()
    meta = {"status":"complete", "phase":phase, "seed":seed, "runs":3,
        "dataset_sizes":[1000], "created_utc":created,
        "mongodb":"SYNTHETIC_TEST_ONLY", "pymongo":"TEST", "update_sampling":"items",
        "write_concern":{}, "profiles":{}, "samples_per_case":2000,"warmup_operations":100,
        "item_distribution":"standard", "source_sha256":{"study.py":"test","model.py":"test"}}
    rows = []
    for profile in PROFILES:
        for model in MODELS:
            for run in range(3):
                rows.append({"dataset_orders":1000,"profile":profile,"workload":profile,
                    "model":model,"run":run,"mean_ms":10,"p95_ms":10,"serial_client_ops_s":100,
                    "per_operation":{op:{"n":200,"p95_ms":10} for op in ("get_order","history10")}})
    (path/'metadata.json').write_text(json.dumps(meta))
    (path/'summary.json').write_text(json.dumps(rows))


def call(script, *args):
    return subprocess.run([sys.executable,str(ROOT/script),*map(str,args)],capture_output=True,text=True,cwd=ROOT)


class SelectionPipelineTests(unittest.TestCase):
    def test_freeze_then_evaluate_and_reject_sparse_holdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            fixture(base/'calibration','calibration',7101,datetime.now(timezone.utc).isoformat())
            frozen=base/'frozen.json'
            result=call('freeze_selection.py',base/'calibration','--out',frozen)
            self.assertEqual(result.returncode,0,result.stderr)
            heldout_time=(datetime.fromisoformat(json.loads(frozen.read_text())['frozen_utc'])+timedelta(seconds=1)).isoformat()
            fixture(base/'evaluation','evaluation',9203,heldout_time)
            result=call('evaluate_selection.py',frozen,base/'evaluation','--out',base/'out.json')
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(len(json.loads((base/'out.json').read_text())['results']),3)
            rows=json.loads((base/'evaluation'/'summary.json').read_text())
            rows[0]['per_operation']['get_order']['n']=20
            (base/'evaluation'/'summary.json').write_text(json.dumps(rows))
            result=call('evaluate_selection.py',frozen,base/'evaluation','--out',base/'bad.json')
            self.assertNotEqual(result.returncode,0)
            self.assertFalse((base/'bad.json').exists())

    def test_reject_short_calibration_and_reused_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            fixture(base/'calibration','calibration',7101,datetime.now(timezone.utc).isoformat())
            frozen=base/'frozen.json'
            result=call('freeze_selection.py',base/'calibration','--out',frozen,'--min-read-samples',20)
            self.assertNotEqual(result.returncode,0)
            result=call('freeze_selection.py',base/'calibration','--out',frozen)
            self.assertEqual(result.returncode,0,result.stderr)
            fixture(base/'evaluation','evaluation',7101,(datetime.now(timezone.utc)+timedelta(seconds=1)).isoformat())
            result=call('evaluate_selection.py',frozen,base/'evaluation','--out',base/'bad.json')
            self.assertNotEqual(result.returncode,0)
            self.assertFalse((base/'bad.json').exists())


if __name__=='__main__':
    unittest.main()
