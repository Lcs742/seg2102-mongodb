# Read the MongoDB results

Start with `holdout_choices.csv`. For each dataset size and mix of requests there are two rows. One gives the layout picked from average response time alone. The other adds the two read p95 limits. Both choices were fixed before the fresh orders were tested. A negative value in `change_vs_H20_percent` means the choice had a lower mean time than H20. A zero in `gap_percent` means it had the lowest observed mean among all five layouts.

`latency_by_operation.csv` gives the mean, range and standard deviation of the run means, as well as the median of the run-level medians and the median of the run-level p95 values. Use rows with `phase=evaluation` when discussing the final comparison. Within each named mixed workload, `operation=all` covers the entire mix. A named operation covers only requests of that type within that mix. Each timing is in milliseconds.

`matched_repetitions.csv` compares a chosen layout with H20 on each of the five matching request schedules. `storage_bytes.csv` gives median, minimum and maximum storage sizes from the saved snapshots. `validation_counts.csv` lists the number of passed checks at each stage. `balanced_workload.png` is the figure used in the report.

## Restore the recorded timings and check the report

Run these commands in order from the project root using Python 3.12. All three use the standard library and work offline with the recorded evidence. On Windows, you can replace `python` with `py -3.12`.

```sh
python analysis/restore_samples.py
python analysis/verify_report.py --section all
python analysis/verify_choices.py
```

`restore_samples.py` expands each `samples.csv.gz` beside its archive under `recorded_runs`. Each of the two files contains 700,000 timed requests. Allow about 114 MB of space for the two restored CSVs. The smaller pilot CSV is already unpacked.

The script checks each uncompressed file against the SHA-256 value in the original package’s `CHECKSUMS.sha256`. It verifies a temporary file before publishing it and leaves any existing CSV in place. A repeat run checks the files again. If a CSV has a different hash, move it aside for inspection before running the command again. If the archive is damaged, recover it from a clean copy of the project. Restoration uses a hard link within the run folder, which requires a local filesystem that supports hard links, such as NTFS or ext4.

`verify_report.py --section all` recalculates the report figures from the saved timings and checks the recorded database tests and storage snapshots. `verify_choices.py` independently reconstructs the mixed-run means and p95 values. It checks each choice against both the original calibration limits and the H20 comparison on fresh data. See `verification.txt` for the saved output of that second check.

## Rebuild the tables and plots

After restoring the CSVs, run these commands from the same project root. The chart scripts use Matplotlib. The original analysis used Python 3.12.16 and Matplotlib 3.10.8.

```sh
python -m pip install matplotlib==3.10.8
python analysis/analyse.py
python analysis/plot_order_operations.py
```

`analyse.py` recreates the summary tables and `balanced_workload.png` (Fig. 2). `plot_order_operations.py` reads `latency_by_operation.csv` and draws `operation.png` (Fig. 3). This second plot compares embedding and referencing for each task at 10,000 starting orders in evaluation. The bars show the minimum and maximum of the five run means.

The benchmark code is in `experiment`. The Linux and Windows guides explain how to run new database measurements.
