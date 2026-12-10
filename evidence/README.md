# Execution evidence

[Back to the project](../README.md) · [Screenshots](screenshots/) · [Terminal logs](logs/) · [Report dataset](../recorded_runs/) · [New pilot](live-pilot/)

These are direct captures of a Linux terminal and desktop on **10 December 2026 UTC**. The commands ran in a managed environment with AI assistance. Bash command tracing shows the commands with a plus sign. The text files beside each image contain the command output. The screenshots have no reconstructed result text.

- **01–04** show unit tests, actual MongoDB 7.0.16 startup, a new pilot and the checks on that pilot. The captures are grouped by purpose. Each timestamp records when the command ran.
- **05–09 and 11** show code executing on the original **4 December 2026 UTC** data. The original main phases were measured on that date. The December 10 verification reads those recordings and reproduces the report calculations. The new pilot contributes zero requests to those tables.
- **10** shows a separate Java build and schema-generation run. The reported model costs have no time unit.

| Capture | Topic | Transcript |
|---|---|---|
| [01](screenshots/01-tests.png) | Unit tests | [View text](logs/01-tests.txt) |
| [02](screenshots/02-server.png) | MongoDB setup | [View text](logs/02-server.txt) |
| [03](screenshots/03-execution.png) | Pilot command and responses | [View text](logs/03-execution.txt) |
| [04](screenshots/04-pilot.png) | Pilot results | [View text](logs/04-pilot.txt) |
| [05](screenshots/05-operations.png) | Individual operations and order sizes | [View text](logs/05-operations.txt) |
| [06](screenshots/06-mixed.png) | Choices, means and p95 limits | [View text](logs/06-mixed.txt) |
| [07](screenshots/07-checks.png) | Request totals, storage and validation | [View text](logs/07-checks.txt) |
| [08](screenshots/08-choices.png) | Independent workload calculation | [View text](logs/08-choices.txt) |
| [09](screenshots/09-figures.png) | Regenerated figures | [View text](logs/09-figures.txt) |
| [10](screenshots/10-chen.png) | Java schema comparison | [View text](logs/10-chen.txt) |
| [11](screenshots/11-replay.png) | Replaying the saved decision | [View text](logs/11-replay.txt) |

## How to verify the captures

Use the [root commands](../README.md#1-check-the-report-offline). To display just one report section, pass `--section operations`, `--section mixed` or `--section checks` to `analysis/verify_report.py`. Each option performs the same checks and changes which lines are printed. The values in the regression targets are used to check the measurements. The displayed means and percentiles are computed from individual request rows.

For the new pilot, the wrapper sent the full output to a temporary file called `../work/pilot-raw.txt` and displayed a subset. The delivered copy is [pilot-all-cases.txt](logs/pilot-all-cases.txt). In the last line, `<PROJECT>` replaces the original machine path. The run was copied from `experiment/results/` to [live-pilot](live-pilot/) so future runs stay separate. The five query-plan files omit only the server host identifier and the cluster signature. [Original hashes](live-pilot/original-private-hashes.txt) identify the files before these changes. All timing CSVs, command captures, reported scientific values and validation results retain their original content.

## Unit tests

The eight model and selection tests passed. These are correctness checks. Their fixture data do not enter the timing tables.

[Capture 01](screenshots/01-tests.png) · [Terminal output](logs/01-tests.txt)

![Unit tests](screenshots/01-tests.png)

## MongoDB setup

The launcher verified the official archive, printed the version and initialized the authenticated local replica set. The setup command points to a dedicated, private data directory.

[Capture 02](screenshots/02-server.png) · [Terminal output](logs/02-server.txt)

![MongoDB setup](screenshots/02-server.png)

## Pilot command and responses

The command ran against MongoDB with 100 initial orders. The visible filter selected two layouts from run 2 to fit one terminal. The [full transcript](logs/pilot-all-cases.txt) contains all 70 case means.

[Capture 03](screenshots/03-execution.png) · [Terminal output](logs/03-execution.txt)

![Pilot command and responses](screenshots/03-execution.png)

## Pilot results

The pilot completed 46 database checks and recorded 2,100 requests. The two repetitions, five layouts and seven workloads each contributed 30 requests per case. [View the separate run](live-pilot/20261210T155459_056480Z_pilot/) or run `python analysis/show_pilot.py`.

[Capture 04](screenshots/04-pilot.png) · [Terminal output](logs/04-pilot.txt)

![Pilot results](screenshots/04-pilot.png)

## Individual operations and order sizes

The isolated tasks support Fig. 3 and Table V. The code also checks the three consecutive slow H5 updates against their original request rows.

[Capture 05](screenshots/05-operations.png) · [Terminal output](logs/05-operations.txt)

![Individual operations and order sizes](screenshots/05-operations.png)

## Choices, means and p95 limits

Tables II through IV compare six workloads across five layouts. Both read limits relative to H20 on the new orders were exceeded for 10,000 orders under heavy writes.

[Capture 06](screenshots/06-mixed.png) · [Terminal output](logs/06-mixed.txt)

![Choices, means and p95 limits](screenshots/06-mixed.png)

## Request totals, storage and validation

The archive contains 1,402,100 measurements and 230 passed checks. Storage was measured immediately after loading. The logical size and allocated space columns use different units.

[Capture 07](screenshots/07-checks.png) · [Terminal output](logs/07-checks.txt)

![Request totals, storage and validation](screenshots/07-checks.png)

## Independent workload calculation

This checks 300 mixed runs using 600,000 timings. The frozen limit comes from calibration. The other limit uses the H20 measured during evaluation. The balanced 10,000-order case exceeded the former, while the write-heavy 10,000-order case exceeded the latter. [Open the unwrapped text](logs/08-choices.txt).

[Capture 08](screenshots/08-choices.png) · [Terminal output](logs/08-choices.txt)

![Independent workload calculation](screenshots/08-choices.png)

## Regenerated figures

The terminal shows both plotting commands and the SHA-256 digests. The desktop displays the two generated PNGs. The saved [balanced-workload graph](../analysis/balanced_workload.png) and [isolated-operation graph](../analysis/operation.png) both matched the originals byte for byte.

[Capture 09](screenshots/09-figures.png) · [Terminal output](logs/09-figures.txt)

![Regenerated figures](screenshots/09-figures.png)

## Java schema comparison

The upstream code compiled and ran on Java 21. The same six collection definitions appeared across all three workload inputs within each run. The costs were 329.5, 545.5 and 2705.5 in the authors’ model units.

[Capture 10](screenshots/10-chen.png) · [Terminal output](logs/10-chen.txt)

![Java schema comparison](screenshots/10-chen.png)

The three inputs printed exactly the same schema text **within** the captured run. Compared with the older December 4 archive, the order of collections and some fields changed. This explains the `False` line. The cross-run check preserves the original text and compares each key, field type, nesting path and occurrence count independently of print order. All those checks matched. The diagnostic `No node delivers in QPG!` appeared once per input. The program returned code 0 and printed the delivery-date field in Q3. The [source notes](../chen_workload_comparison/README.md#diagnostic-in-the-author-logs) explain the diagnostic and the limits of this comparison.

An initial strict comparison detected the difference in order. Both the [first comparison](chen/first-comparison/comparison.json) and the [captured comparison](chen/comparison/comparison.json) are included with their raw logs. To check them from the repository root, run the following.

```sh
python analysis/check_chen.py evidence/chen/first-comparison
python analysis/check_chen.py evidence/chen/comparison
```

## Replaying the saved decision

The five source files match all three archived runs. Recomputing the calibration decision matches the original decision apart from the new creation time. The actual evaluation uses the original time-stamped decision and produces the same JSON bytes.

[Capture 11](screenshots/11-replay.png) · [Terminal output](logs/11-replay.txt)

![Replaying the saved decision](screenshots/11-replay.png)
