# SEG2102 MongoDB experiment

The experiment asks whether timings from a trial workload can help choose how to store the items in an order. It compares five layouts, saves the choice for each workload, then tests those choices on a second set of orders.

## Where to start

- [Check the archived results](../analysis/README.md) using the recorded requests in [recorded_runs](../recorded_runs/). With Python 3.12, run `python analysis/restore_samples.py` and then `python analysis/verify_report.py --section all` from the repository root. This checks the archived measurements offline.
- [Run the measured Linux setup](../linux/README.md) with MongoDB Community 7.0.16, CPython 3.12.16 and PyMongo 4.10.1. The archived pilot, calibration and evaluation all ran on Linux.
- [Run the Windows 11 x64 pilot](../windows/README.md) with the PowerShell launcher. It downloads MongoDB 7.0.16, CPython 3.12.10 and the pinned Python packages. The archive layout and PowerShell syntax were checked on Linux. Native Windows execution is untested.

Clone the repository or extract the complete GitHub source ZIP before starting. The platform guides give the commands for the pilot and main study. New runs write to `experiment/results/`. The [validation record](VALIDATION.md) summarizes the existing runs.

## What the layouts store

| Layout | Rule |
| --- | --- |
| E · `embedded` | Store every item's data inside its order document. |
| R · `referenced` | Store all items in the separate `order_items` collection. |
| H5 · `hybrid_5` | Embed all items for orders with up to five items. Store all items separately for larger orders. |
| H20 · `hybrid_20` | Apply the same rule with a cutoff of 20 items. |
| H100 · `hybrid_100` | Apply the same rule with a cutoff of 100 items. |

Every order has one header in `orders`. Each hybrid header uses `storageMode` to record where its items live. The number of items stays fixed after creation, so an item status change never moves the order across a cutoff.

Embedding, referencing and handling unusually large documents are established design techniques. This study tests a calibration and evaluation procedure for a defined workload. The [separate Chen et al. comparison](../chen_workload_comparison/README.md) reruns the authors' schema-generation example. The MongoDB timings below come from this repository's order benchmark.

## Local database and accounts

The launchers use an authenticated, single-member replica set called `seg2102` on `localhost:27018`. The Linux helper starts and stops MongoDB for each database command. The Windows launcher keeps it in a second PowerShell window until you stop it with Ctrl+C.

**Each case clears and reloads the study collections.** Keep unrelated data outside these five databases.

- `seg2102_embedded`
- `seg2102_referenced`
- `seg2102_hybrid_5`
- `seg2102_hybrid_20`
- `seg2102_hybrid_100`

[bootstrap.py](bootstrap.py) creates administrator, benchmark, reader and writer accounts. The benchmark account has `readWrite` and `dbAdmin` roles on these databases. Keep the private key, credentials and database files together under the Git-ignored `experiment/.local/` directory. If account setup stops partway through, preserve that directory for the next bootstrap attempt. The script uses `bootstrap-recovery.json` to resume.

## Pilot and database checks

The pilot starts with 100 orders, comprising 95 small, four medium and one large order. It runs two repetitions of each layout and workload, with 10 warm-up requests followed by 30 timed requests per case. The four individual operations and three mixed workloads give a total of 2,100 timed requests. The pilot checks setup and data handling. It has too few read observations for layout selection.

Before timing each starting size, [study.py](study.py) compares every reconstructed order with the generated source, checks placement and tests sampled full-order reads and customer histories. It also checks that the following outcomes occur.

- MongoDB rejects duplicate order IDs and invalid quantities.
- A failed create leaves no partial header or items. For each hybrid layout, the test covers a small order and an order one item above its cutoff.
- A valid create and a single-item update produce the expected data.
- An explicit audit finds a deliberately inserted item whose parent order is missing. MongoDB accepted that item at insertion time.
- Readers can retrieve orders and receive error 13 when attempting an insert. Writers can create complete orders. An unauthenticated read is denied.

Embedded creation uses one atomic document write. Creation with external items uses a transaction with snapshot read concern, so the header and its items commit together. Both paths request majority acknowledgement and journaling with a 10-second write-concern timeout. Initial bulk loading takes place outside the timed creates. The experiment requires a replica set for transactions. A single member supplies no redundancy or failover evidence.

## Data and operations

[model.py](model.py) sets exact class counts for the starting orders, using largest-remainder rounding where needed. It shuffles the classes with a seed and draws an integer length uniformly within each range.

| Distribution | 1–8 items | 50–200 items | 500–1,000 items |
| --- | ---: | ---: | ---: |
| `standard`, used in the recorded runs | 95% | 4% | 1% |
| `drift`, optional sensitivity case | 90% | 5% | 5% |

The five layouts receive the same logical data and query inputs for each repetition. Prices use integer cents. Each line has a line number, product ID, quantity, fulfilment status and revision. The script checks the largest generated logical order against the 16 MiB BSON limit and records its size.

| Operation | Work and sampling |
| --- | --- |
| `get_order` | Choose uniformly among the original orders and return the complete order. |
| `history10` | Choose uniformly among the customers present at the start and return their latest ten orders, or as many as exist, with all items. |
| `create_order` | Insert a new complete order drawn from the configured size distribution. |
| `update_item` | Choose uniformly among original line items, mark one item as packed and increment its revision. |

Selecting an item uniformly gives larger orders more chances to receive an update. The study first selects an order in proportion to its item count, then selects one of its lines uniformly. The optional `--update-sampling orders` setting gives each original order an equal chance, then selects one line uniformly. The metadata identifies the sampling policy.

The referenced history path reads headers and fetches all corresponding items in one batch. Hybrid updates read the storage flag before routing the change. Timings include the driver, local communication, routing and reconstruction of complete results. Data generation, loading, warm-up and writing the CSV occur outside the operation timer.

## Main study

Follow the platform-specific commands in the [Linux guide](../linux/README.md#perform-the-study) or [Windows guide](../windows/README.md#run-the-main-study). Use the same machine and settings throughout the comparison. The recorded protocol uses 1,000 and 10,000 starting orders, five repetitions per case, 100 warm-up operations and 2,000 timed operations.

### 1. Calibrate on the first dataset

The calibration seed is `7101`. Each candidate runs four single-operation workloads and three mixed profiles. The script randomizes the order of workloads and layouts each repetition. Each mixed sequence contains these exact counts, shuffled with a seed.

| Profile | Full order | Latest ten | Create | Update |
| --- | ---: | ---: | ---: | ---: |
| `read_heavy` | 900 | 900 | 100 | 100 |
| `balanced` | 600 | 400 | 500 | 500 |
| `write_heavy` | 200 | 200 | 800 | 800 |

Every layout uses the same request sequence for a given case. Creates during warm-up and measurement grow the dataset. The next case starts from a fresh load. The output records both the starting order count and the numbers of added orders. Each main phase produces 700,000 timings across the two sizes, five layouts, seven workloads and five repetitions.

### 2. Freeze the choices

[freeze_selection.py](freeze_selection.py) takes a completed calibration directory. For each size and mixed profile, it computes the average of the run means. It saves two choices from E, R, H5, H20 and H100.

- **Mean-only selection** takes the layout with the lowest average response time.
- **Selection with read limits** takes the lowest average among layouts whose two read p95 values each stay at or below 1.10 times H20's corresponding calibration value.

A p95 is the time by which about 95% of the requests in that group finished. The code calculates it separately for `get_order` and `history10` within each mixed run, then takes the median of the run-level p95 values for each read. The 10% allowance is a study setting. H20 qualifies by construction. A missing or invalid baseline stops selection.

The default minimum is three repetitions and at least 200 requests of each read type per repetition. The saved JSON records the choices, eligible layouts, time, calibration summary hash, code hashes and settings. Use a fresh filename for each freeze. The script refuses to replace an existing choice file.

### 3. Evaluate on fresh orders

Only after saving the choices, run the evaluation with seed `9203`. [evaluate_selection.py](evaluate_selection.py) checks the phase, completion, chronology, distinct seed, code and configuration. Every layout runs on the new data. The script compares each fixed choice with H20 and with the fastest observed layout in the same size and mix.

The gap to the fastest layout is `100 × (chosen mean / fastest mean − 1)`. Zero means the selected layout had the lowest observed mean among these five. The evaluation checks slower reads against both the frozen calibration limits and the limits recalculated from H20 on the fresh data. Mixed p95 and throughput come from actual mixed sequences. Weighting separate operation percentiles would give a different statistic.

### Optional sensitivity runs

For an order-size shift, retain the original choices and use a fresh evaluation seed with `--distribution drift`. Pass `--allow-drift` and a distinct `--out` filename to the evaluator. This tests new input data with fixed choices. Each order retains its original placement after creation.

For order-uniform updates, run a separate calibration, freeze and evaluation using `--update-sampling orders` in both phases. To test 100,000 orders, include that size in both phases and allow extra memory and reload time. These extensions fall outside the archived main experiment.

## Files and interpretation

Each new measurement directory has a timestamp and phase name. Use runs with `status` set to `complete` in `metadata.json`. Keep failed-run records for diagnosis.

| File | Contents |
| --- | --- |
| `metadata.json` | Completion, software versions, OS, topology, seeds, code hashes and settings. Record the actual machine's memory and storage details separately. |
| `samples.csv` | Every timed request, operation, layout, run and applicable order-size group. |
| `summary.json` and `summary.csv` | Per-run statistics. The JSON also contains per-operation and size-group details. |
| `run_variability.json` | Between-run variation and each run's p95. |
| `storage.json` | Logical document bytes and allocated collection and index bytes immediately after loading. These snapshots depend on when MongoDB writes data to disk. |
| `allocation_SIZE.json` | Class counts, item total, maximum logical order size and placements by layout. |
| `validation_SIZE.json` | Correctness, rollback, invalid-data and permission outcomes. |
| `plans_SIZE_MODEL.json` | Query plans for header and item retrieval. |
| `frozen_selection*.json` | Choices and limits calculated on calibration data. |
| `selection_evaluation*.json` | Comparisons and read-limit violations on fresh data. |

One sequential client issued every request. The measured `serial_client_ops_s` describes its throughput on one machine. The warm-up left operating-system caches in place. The measurements cover neither cold-cache behaviour nor multi-client capacity. Groups with fewer than 100 samples carry a warning because their tail estimates can vary substantially. Compare the spread of run means as well as the averages.

## Technical references

[Atomicity and transactions](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/) · [Replica sets and keyfiles](https://www.mongodb.com/docs/v7.0/tutorial/deploy-replica-set-with-keyfile-access-control/) · [Schema validation](https://www.mongodb.com/docs/manual/core/schema-validation/) · [Outlier pattern](https://www.mongodb.com/docs/manual/data-modeling/design-patterns/group-data/outlier-pattern/) · [Explain results](https://www.mongodb.com/docs/manual/reference/explain-results/)
