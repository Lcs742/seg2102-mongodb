# Extension experiment, 20 December 2026

This is a second experiment, separate from the one recorded on 4 December. It adds two tests:

- **Drift:** a layout is chosen on the usual order sizes, then tested on orders with more large purchases.
- **Concurrent clients:** the same layouts are timed with 1, 4 and 16 clients sending requests at once.

Ching Kai Yuan ran the experiment on his laptop and collected the measurements. AI assistance was used to prepare the scripts and this README. The run lasted from 15:01 to 18:00 Malaysia time (07:01 to 10:00 UTC).

**Do not compare these times with the 4 December times.** The two experiments used different machines. This one has its own calibration, so its results are only compared with each other.

## Machine and software

| Item | Value |
|---|---|
| Processor | AMD Ryzen 7 4800H, 16 threads |
| Memory available to WSL2 | 11 GiB |
| System | Ubuntu 22.04.5 on WSL2 |
| Database and driver | MongoDB 7.0.16, PyMongo 4.10.1 |

## What was run

| Stage | Seed | Order sizes | Timed requests |
|---|---|---|---|
| Calibration | 7301 | Standard | 700,000 |
| Standard holdout | 9303 | Standard | 700,000 |
| Drift holdout | 9313 | Drift | 700,000 |
| Concurrent clients | 9411 | Standard | 1,575,000 |

Standard means 95% small, 4% medium and 1% large orders. Drift means 90% small, 5% medium and 5% large orders. Small is 1-8 items, medium is 50-200 and large is 500-1,000.

The layout choices were saved after calibration and before either holdout started.

All 276 correctness checks passed (92 in each of the first three stages). The order count was also correct after all 225 concurrency cases.

## Results

E keeps all items in the order. R stores all items separately. H5, H20 and H100 keep items together up to 5, 20 or 100 items. "Change" compares the mean of the chosen layout with H20, so a negative number is faster.

| Orders and mix | Pick | Fastest (standard) | Change (standard) | Fastest (drift) | Change (drift) |
|---|---|---|---|---|---|
| 1,000 read-heavy | E | E | -34.4% | E | -36.3% |
| 1,000 balanced | E | E | -11.4% | E | -22.3% |
| 1,000 write-heavy | H20 | E | 0.0% | E | 0.0% |
| 10,000 read-heavy | E | E | -25.4% | E | -52.7% |
| 10,000 balanced | E | E | -17.3% | E | -17.4% |
| 10,000 write-heavy | H100 | E | -20.5% | E | -3.9% |

Mean requests per second at 10,000 orders, over five runs:

| Mix | Clients | E | R | H5 | H20 | H100 |
|---|---|---|---|---|---|---|
| Read-heavy | 1 | 900 | 455 | 564 | 709 | 737 |
| Read-heavy | 4 | 2,868 | 1,477 | 1,720 | 2,048 | 2,238 |
| Read-heavy | 16 | 7,002 | 3,315 | 4,041 | 5,111 | 5,173 |
| Balanced | 1 | 437 | 353 | 370 | 433 | 420 |
| Balanced | 4 | 1,472 | 1,101 | 1,116 | 1,138 | 1,313 |
| Balanced | 16 | 3,268 | 2,382 | 2,511 | 3,052 | 2,748 |
| Write-heavy | 1 | 321 | 276 | 293 | 281 | 330 |
| Write-heavy | 4 | 961 | 889 | 868 | 990 | 826 |
| Write-heavy | 16 | 2,516 | 1,969 | 2,107 | 2,270 | 1,738 |

## Limits

- E had the lowest mean in all 12 holdout cases, so always embedding would have beaten the selection rule in the four cases where it picked H20 or H100.
- The -20.5% result comes mostly from one slow H20 run. The pick was faster in only two of the five runs.
- The p95 read limit did not change any choice.
- There are five runs per case. A few requests took more than one second, and these can move a mean.
- The clients and the database shared one laptop, so this does not show how a separate server would behave.

## Folders

| Folder | Contents |
|---|---|
| `runs/` | Raw timings (`samples.csv.gz`), settings, checks, query plans and summaries for each stage |
| `results/` | The saved choices, result tables and machine details |
| `logs/` | Terminal output from setup and the full run |
| `code/` | The new or changed scripts. `study.py`, `model.py` and the other scripts are the unchanged ones in this repository |

## Check the tables again

This needs only Python. From the main repository folder:

```bash
cd extension_20_december
python code/analysis/analyse_extension.py --frozen results/frozen_selection_wsl.json \
  --holdout runs/20261220T074430_740620Z_evaluation \
  --drift runs/20261220T082555_225809Z_evaluation \
  --concurrency runs/20261220T093324_175722Z_concurrency --out recheck
```

The three CSV files in `recheck/` should match the ones in `results/`.

To run the whole experiment again, copy the contents of `code/` over a fresh copy of this repository in Linux or WSL, then run `mkdir -p analysis/extension`, `bash setup.sh` and `bash run_all.sh`. It took about three hours.

## Edits made before publishing

- The laptop name was replaced with `laptop` in the query plans and `machine.txt`. The Linux username was replaced with `user` in the logs.
- The timing files were compressed. Their contents were not changed.
- Small setup tests from 19 and 20 December are left out because they are not results.
- `run-log.txt` shows a missing-folder message at the first summary step. All timing stages had already finished. The script was started again and wrote only the summary.

`SHA256SUMS.txt` lists a checksum for every other file in this folder.
