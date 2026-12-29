# When Should MongoDB Keep an Order’s Items Together?

**SEG2102 · Database Management Systems**  
[Execution screenshots and logs](evidence/README.md) · [Report results](analysis/README.md) · [Linux setup](linux/README.md) · [Windows setup](windows/README.md) · [Experiment design](experiment/README.md)

A shop may need to open a whole order or update just one item. We compared keeping items inside an order document, storing them separately and switching between those layouts according to order size. We chose one layout per workload on a first dataset, saved the choices, then tested them on new orders.

## Run the Jupyter notebooks

Download or clone the full repository. Use a Python 3.12 environment with JupyterLab. From the repository root, run the following commands in that environment.

```sh
python -m pip install jupyterlab
python -m jupyterlab
```

Open either notebook at the repository root, select the Python 3.12 kernel and choose **Restart Kernel and Run All Cells**. Each notebook runs independently. Both include outputs from checking the archived data on Windows.

- [4 December study and 10 December verification pilot](01_December_04.ipynb) runs the eight unit tests, demonstrates the H20 boundary, verifies the 1,402,100 original requests and 230 checks, and compares the selection rule with all five fixed layouts. The later pilot is checked separately. Allow about 114 MB for restored CSVs and use a writable checkout for the derived replay files.
- [20 December laptop experiment](02_December_20.ipynb) reads the four compressed logs, checks 3,675,000 recorded requests and rebuilds the holdout and throughput tables in a temporary directory. It checks the five paired runs behind the write-heavy comparison.

The notebooks analyse existing measurements. They do not start MongoDB. For fresh database runs, follow the [Windows instructions](windows/README.md), [Linux instructions](linux/README.md) or [laptop study instructions](extension_20_december/README.md). Keep the two machines’ timings separate.

## What happened?

At 10,000 orders, reading a full order took **0.317 ms** on average with embedded items and **0.718 ms** with separate items. For a single item update, separate items were faster at **2.086 ms** compared with **2.813 ms** for embedding. These figures come from the isolated tasks in Fig. 3.

The choice made during calibration had the lowest measured mean in **two of six** later comparisons. Both were read-heavy. For 10,000 orders under heavy writes, H100 exceeded both read-time limits calculated from H20 on the new orders. [See the timing table](analysis/latency_by_operation.csv) and [all six comparisons](analysis/holdout_choices.csv).

| Starting orders | Workload | Chosen during calibration | Fastest on new orders | Chosen mean (ms) | H20 mean (ms) |
|---:|---|:---:|:---:|---:|---:|
| 1,000 | Read-heavy | E | E | 0.699 | 1.004 |
| 1,000 | Balanced | E | H20 | 1.505 | 1.387 |
| 1,000 | Write-heavy | E | H20 | 1.982 | 1.877 |
| 10,000 | Read-heavy | E | E | 0.876 | 1.062 |
| 10,000 | Balanced | H100 | E | 1.585 | 1.513 |
| 10,000 | Write-heavy | H100 | E | 2.075 | 1.874 |

**E** embeds all items and **R** stores every item separately. **H5, H20 and H100** embed all the items in an order if it is at or below the stated cutoff. Larger orders keep all their items in a separate collection. The timings are specific to one local MongoDB server and one sequential client.

## Execution evidence

**Report dataset, 4 December 2026 UTC.** The [recorded runs](recorded_runs/) contain the original 2,100 pilot requests, 700,000 calibration requests and 700,000 evaluation requests. The recorded checks passed 46, 92 and 92 times respectively. Calibration used seed 7101 and evaluation used seed 9203. The [saved choice](recorded_runs/frozen_selection.json) predates the evaluation.

**Verification session, 10 December 2026 UTC.** The screenshots show the verification commands running in a managed Linux environment. The benchmark ran again on a 100-order pilot, with its [own raw results](evidence/live-pilot/). The report figures below come from reprocessing the original measurements. The two full benchmark phases were recorded on 4 December. Their original terminal screens are unavailable.

### MongoDB running the pilot

The terminal filters the display to two layouts from the second repetition. The [full console output](evidence/logs/pilot-all-cases.txt) records all 70 cases. [Pilot summary and checks](evidence/screenshots/04-pilot.png)

![Terminal running study.py against the local replica set](evidence/screenshots/03-execution.png)

### Checking Tables II to IV against the recorded requests

Each row gives the mean of five run means. The lower half compares the selected layout’s read p95 with 110% of H20’s corresponding read p95 on the new orders. A p95 describes the time at or below which about 95% of requests finish. The OVER row is an observed limit breach. PASS means that the numbers agree with the report.

![Computed mixed workload means and read-limit comparisons](evidence/screenshots/06-mixed.png)

### Rebuilding the two report figures

![Analysis commands with the two resulting figures open on the same desktop](evidence/screenshots/09-figures.png)

Open the native plots for [Fig. 2, balanced workloads](analysis/balanced_workload.png) and [Fig. 3, individual tasks](analysis/operation.png). The whiskers span the minimum and maximum run means. [All 11 screenshots, raw files and logs](evidence/README.md) include the database setup, test suite, timing checks, storage, Java example and decision replay.

## 1. Check the report offline

From the repository root, use Python 3.12. On Windows with the Python launcher, use `py -3.12` in place of `python`. This step needs only the Python standard library and about 114 MB of free space for decompression.

```sh
python analysis/restore_samples.py
python analysis/verify_report.py --section all
python analysis/verify_choices.py
python analysis/replay.py
python analysis/show_pilot.py
```

The first command unpacks and checks the two large CSVs using their original SHA-256 values. The report verifier recalculates timings and compares them to the saved summaries and the rounded values used in the report. The second verifier checks 300 mixed runs containing 600,000 requests. The replay checks the five benchmark source hashes and uses the original pre-evaluation selection to regenerate the held-out comparison. The last command checks the separate December 10 pilot.

To regenerate the plots in a Python environment with Matplotlib, run the following after restoring the CSVs. These commands rewrite the derived files in `analysis/`.

```sh
python -m pip install matplotlib==3.10.8
python analysis/analyse.py
python analysis/plot_order_operations.py
```

## 2. Run MongoDB and the tests

**Linux x86-64** was the measured platform. Use Python 3.12, OpenSSL 3 and a machine compatible with the MongoDB Community 7.0.16 Ubuntu 22.04 binary. The initial setup needs internet access. Use the dedicated lab on localhost port 27018. It recreates collections in the [five study databases](experiment/README.md#local-database-and-accounts). Keep the generated credentials, keys and database files under `experiment/.local/` private.

```sh
python3.12 -m venv experiment/.venv
. experiment/.venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r linux/linux-requirements.txt
(cd experiment && python -m unittest discover -s tests -v)
python linux/linux_lab.py prepare
python linux/linux_lab.py bootstrap.py
python linux/linux_lab.py study.py pilot --mixed
```

Expect eight unit tests, 46 pilot checks and 2,100 timed requests. The last command prints a directory under `experiment/results/`. Pass that path to `python analysis/show_pilot.py PATH_TO_PILOT`. Times vary by machine. The launcher starts and stops the local server for each command.

**Windows 11 x64** has a separate [PowerShell guide](windows/README.md). Run this command from the root for a pilot. It downloads and verifies the required software on the first run. The Windows launcher has not been run on a native Windows machine in this verification session.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\windows\Run-Pilot.ps1
```

## 3. Repeat the full experiment

For the following Linux example, keep the virtual environment active. Run the commands in order. Replace `CALIBRATION_DIRECTORY` and `EVALUATION_DIRECTORY` with the directories printed by the two measurement commands. Use a new filename for each new frozen selection so a previous decision stays intact.

```sh
python linux/linux_lab.py study.py run --phase calibration --seed 7101 --sizes 1000,10000 --runs 5 --samples 2000 --warmup 100 --mixed
python experiment/freeze_selection.py CALIBRATION_DIRECTORY --out experiment/results/frozen_selection.json
python linux/linux_lab.py study.py run --phase evaluation --seed 9203 --sizes 1000,10000 --runs 5 --samples 2000 --warmup 100 --mixed
python experiment/evaluate_selection.py experiment/results/frozen_selection.json EVALUATION_DIRECTORY --out experiment/results/selection_evaluation.json
python analysis/verify_choices.py --results experiment/results
```

The last command expects one completed calibration and one completed evaluation in that folder. Each full phase records 2 sizes × 5 layouts × 7 workloads × 5 runs × 2,000 timed requests. Warm-ups are separate. [Linux details](linux/README.md) · [Windows main study](windows/README.md#run-the-main-study) · [Method, workload definitions and limitations](experiment/README.md).

## 4. Repeat the published Java example

This separate check covers the online-store schema result in Chen, Davoudian and Liu, section 5.2.2 ([paper](https://doi.org/10.1016/j.datak.2022.102089)). The authors’ generator reports model costs. The MongoDB timings in this report come from the Python experiment above. Use Git, Java 21, Python 3.12, internet access and fresh output directories.

```sh
python baseline_probe/reproduce.py --output reruns/java
python chen_workload_comparison/compare_author_workloads.py reruns/java reruns/compare
python analysis/check_chen.py reruns/compare
```

The three inputs gave identical schema text within the captured run. The print order changed across sessions. [Java evidence](evidence/README.md#java-schema-comparison) explains this and the authors’ `No node delivers in QPG!` log message. The [source archive and licence](chen_workload_comparison/README.md) identify the upstream code and the single change to select the input file.

## Files and integrity

- [Benchmark source](experiment/) includes data generation, MongoDB setup, workload execution, selection, evaluation and unit tests. The unit tests use small controlled fixtures. Their values are excluded from the measured results.
- [Analysis](analysis/) includes the chart programs, verification code, output CSVs and original figures. [Source register](source_register.csv) and [research notes](sources/) support the report.
- [Publication record](recorded_runs/PROVENANCE.md) lists removed local identifiers. The [release checksums](CHECKSUMS.sha256) cover the distributed files except the checksum list itself. Run `sha256sum -c CHECKSUMS.sha256` from a clean Linux checkout before regenerating outputs.

## Presentation and verification on Windows

[Narrated PowerShell walkthrough (MP4)](evidence/walkthrough/SEG2102-Walkthrough.mp4) · [Presenter notes](evidence/walkthrough/Presenter-notes.md) · [Windows unit tests](evidence/walkthrough/windows-unit-tests.png) · [Windows verification of the archived Linux pilot](evidence/walkthrough/windows-pilot-verification.png) · [Research paper DOI audit](sources/doi-audit.csv)

The Windows images capture a local results viewer immediately after Python completed each command. The adjacent text files contain its output. Lee Chee Sean narrates the PowerShell verification of the archived 10 December pilot and shows the 16-client read-heavy result from Ching Kai Yuan's separate 20 December experiment.
