# Publication record for the original measurements

The original pilot, calibration and evaluation runs were recorded on 4 December 2026. The public copy removes local machine identifiers from a small set of files. The table gives the SHA-256 of each original file before these edits. Paths start at the repository root.

## Fields removed or replaced

- In the four Java command records, `<RUN_DIR>` replaces the original machine’s absolute run directory in `argv` and `cwd`. Relative paths below that directory, arguments and exit codes are preserved.
- In `linux/tested-environment.json`, two mount paths in `mount_filesystems` use the labels `<WORK_VOLUME>` and `<AUXILIARY_VOLUME>`. The filesystem types are preserved.
- The 25 query plan files contain 90 MongoDB explain results. The public copies omit `serverInfo.host` and `$clusterTime.signature` from each result. Query filters, plan stages, execution statistics, database versions and timestamps are preserved.
- The two subfolder checksum lists cover the public copies of their files. The original sample measurements, summary values and selection records were outside these metadata edits.

## Applying the same edits to another pilot

Keep the original pilot directory private. Make a publication copy and record each original plan file’s SHA-256. For each `plans_*.json` file in the copy, iterate over the top-level values. Each value is an explain result. Remove `host` from its `serverInfo` object and remove the entire `signature` object under `$clusterTime`. Keep the rest of each result. Check that comparisons with the original show only these two field removals before producing a new public checksum list.

## Original SHA-256 values

| Original file | SHA-256 |
| --- | --- |
| `baseline_probe/evidence/compile.command.json` | `e3e8bd4303e04a822964a4b9462791fb3aa8f03a6deb4d20e8e74618f36b25c5` |
| `baseline_probe/evidence/run.command.json` | `8d1e1bff2fae467c9565cebe4af09555804cd471c2a9c86014b5e8c55e212b89` |
| `chen_workload_comparison/basic_compilation/compile.command.json` | `4395184f4d4a5de4fac255b264da4fe1839ebea03602590d04023aefe5d55b5f` |
| `chen_workload_comparison/basic_compilation/run.command.json` | `0ea5585674916689730ff46c50b8ebe1adffb4c11d41f8138df6d1a23ad7f940` |
| `linux/tested-environment.json` | `6daffb5c70cedeaf9387ca1bb51ff04f1eb105c12dae96fba4f8150d8eeaef08` |
| `recorded_runs/20261204T152455_550531Z_pilot/plans_100_embedded.json` | `60e056b2e8f165ff1ccbf3c2c0b67b447abd36f9b498112d1024c39330413bd8` |
| `recorded_runs/20261204T152455_550531Z_pilot/plans_100_hybrid_100.json` | `495f0101d23a092edf33db1acfd38e4eef9a20f659e81740ced8d81b49831a7c` |
| `recorded_runs/20261204T152455_550531Z_pilot/plans_100_hybrid_20.json` | `135b542c4e2410658dacb94775aa0724bed115df66ff40c7ea07685ddc0067d9` |
| `recorded_runs/20261204T152455_550531Z_pilot/plans_100_hybrid_5.json` | `f43603985b2890eeee555d35010b27bbfa8dd324e150a8460cbb62587c40ec5e` |
| `recorded_runs/20261204T152455_550531Z_pilot/plans_100_referenced.json` | `c6ff98e5832a12088e302a7ffda1658884063e18e3874fb73961bd4f97373a90` |
| `recorded_runs/20261204T152528_492971Z_calibration/plans_10000_embedded.json` | `e15cd9fe646b9a892953ba85647743f0bba86b74a34e50c224a383d16480e78e` |
| `recorded_runs/20261204T152528_492971Z_calibration/plans_10000_hybrid_100.json` | `d0a27feefc6190e2c3548aae56657d22d6deead13f8e06d793fb8f6f7c1f9d62` |
| `recorded_runs/20261204T152528_492971Z_calibration/plans_10000_hybrid_20.json` | `1615177687a3c07871abc690d67594907c6aafc239d562df5de1fb81f85db53b` |
| `recorded_runs/20261204T152528_492971Z_calibration/plans_10000_hybrid_5.json` | `a7299d3856621f79a12fd06e8bebbd08a6497769e6c3fe0e91cfe7ea9d03c5dd` |
| `recorded_runs/20261204T152528_492971Z_calibration/plans_10000_referenced.json` | `b6576bc4cde29146a7299a5519abd6c9fbe2a86230ecb6bcfabf08521e91e22c` |
| `recorded_runs/20261204T152528_492971Z_calibration/plans_1000_embedded.json` | `714e27e6bee4965d004272d9c1f74e3a8a533b45ba60facfdf63b7c75feabbed` |
| `recorded_runs/20261204T152528_492971Z_calibration/plans_1000_hybrid_100.json` | `f060a06fc7a87d04c423c8e6e0bea68f9aa29f11eb53e9210c0bc911fc2c44d3` |
| `recorded_runs/20261204T152528_492971Z_calibration/plans_1000_hybrid_20.json` | `5eb58b0bce7b72e1c751e0bdb42922c49a7966bbd01c620ffb1a4a28850aa053` |
| `recorded_runs/20261204T152528_492971Z_calibration/plans_1000_hybrid_5.json` | `12858c45e2656e49cad0e7ab09b3326ab09be24401fd9b7e0adb060969c6b9a7` |
| `recorded_runs/20261204T152528_492971Z_calibration/plans_1000_referenced.json` | `f5e73d14e56672bcbde7bbb0c1f65775d91d5d72b1d067762cb9cc3d2e0a104f` |
| `recorded_runs/20261204T155748_635956Z_evaluation/plans_10000_embedded.json` | `3732cd72c9993d065a8ea24ecce3b8583b460a4b9484a9e1e701d1c3745f8807` |
| `recorded_runs/20261204T155748_635956Z_evaluation/plans_10000_hybrid_100.json` | `ff927dabf5dbdb181b9cd3d36254ce1526b29abb33ed0942d7da36c0714e8826` |
| `recorded_runs/20261204T155748_635956Z_evaluation/plans_10000_hybrid_20.json` | `e79e109bff48f1c5e52257d717616d940c07d24d1db5e412a742889cb47e3080` |
| `recorded_runs/20261204T155748_635956Z_evaluation/plans_10000_hybrid_5.json` | `4a056a357abb60d0d4030e2695b5d049e8b48d527f7f356e2456d5ad660c980a` |
| `recorded_runs/20261204T155748_635956Z_evaluation/plans_10000_referenced.json` | `4405ca230e16d7fdd07b370f3662da4bd795871ae3823398cd34b2eb1ea5cc34` |
| `recorded_runs/20261204T155748_635956Z_evaluation/plans_1000_embedded.json` | `2b7f0e15f06e21cfb9f2c2d4f0b38985806bb49c34066651d3fd03894274f1ea` |
| `recorded_runs/20261204T155748_635956Z_evaluation/plans_1000_hybrid_100.json` | `2233087d53c9d37389505dd36b38de0fecb24c32b786b87b6960f0034a2df9e6` |
| `recorded_runs/20261204T155748_635956Z_evaluation/plans_1000_hybrid_20.json` | `0028e562488333f18e9fe9ab1a6d1ee2e2a2bc87d3da97a253caeaabbc866f79` |
| `recorded_runs/20261204T155748_635956Z_evaluation/plans_1000_hybrid_5.json` | `ceb081bd88b3e7fcf09c8efba31fdddc7673e85324e3e356e1486a105be8586a` |
| `recorded_runs/20261204T155748_635956Z_evaluation/plans_1000_referenced.json` | `1e63c6c103aef0150429b8fb3fa51119904813664323efa3bb0c040800b240d4` |
