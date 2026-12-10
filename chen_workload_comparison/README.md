# Repeating the published online-store schema result

Chen, Davoudian and Liu report in §5.2.2 that their generator selected the same MongoDB schema on three online-store workloads. On 4 December 2026 the authors’ generator was run with each of their three original inputs. It printed identical complete definitions of six collections, including their fields, nesting and keys. The six collections were Customer, Supplier, Category, Order, Product and Carrier. Each run also printed query plans Q1 through Q6.

| Original input | Weight of each of eight update patterns | Final calculated model cost | Complete printed schema matches Basic |
|---|---:|---:|---|
| `onlineStore.info` | 1 | 329.5 | Yes |
| `onlineStore_W10.info` | 10 | 545.5 | Yes |
| `onlineStore_W100.info` | 100 | 2705.5 | Yes |

All three runs use the same six query patterns and query weights. The table’s costs come from the generator’s model. The runs made no database calls and measured no database response times. The shared SHA-256 of the extracted schema text is `8b19d20e338782a9fe8c6ecc6183713c58137abb38e0e7ddcd09d725fc3f7b8c`. The comparison removes the log prefix and trims whitespace at the ends of the entire block. It preserves every field and the order in which schemas and fields were emitted. The SHA-256 in `comparison.json` hashes the schema block without a trailing newline. The `.txt` copies append a final newline for text editors.

## Repeat the comparison

Keep this folder beside the project’s `baseline_probe` folder. Start in this folder. Use a new output name for each run. The first step retrieves the pinned source and dependencies and compiles the authors’ generator. It requires Git, Java 21, Python 3.10 or later, and an internet connection. The second step runs the compiled generator separately for each original input. No database setup is required.

Linux commands verified in this environment, with equivalent paths to the existing baseline folder:

```sh
python3 ../baseline_probe/reproduce.py --output base-run-01
python3 compare_author_workloads.py base-run-01 fresh-comparison-01
```

PowerShell commands, supplied for use on Windows:

```powershell
py -3 ..\baseline_probe\reproduce.py --output base-run-01
py -3 .\compare_author_workloads.py base-run-01 fresh-comparison-01
Get-Content .\fresh-comparison-01\comparison.json
```

The authors’ runner uses a fixed input filename. The baseline script changes that filename to `onlineStore.info` in an isolated build copy. For each run, the comparison script places an unmodified original input at that filename in a separate working directory. The original checkout and algorithm are preserved. Input hashes appear in the JSON record.

## Inspect the evidence

- `observed/comparison.json` records the three source-input hashes, the exact schema-text hashes, query identifiers, calculated costs, diagnostic messages and UTC timestamps.
- `observed/basic`, `observed/update10x` and `observed/update100x` each contain the input copy, full stdout and stderr, the generator’s own logs, and the extracted collection definitions. The input copies use the filename expected by the compiled runner. Use `comparison.json` to identify their upstream filenames.
- `basic_compilation` contains the fresh build record and command/exit-code logs from the initial run. `execution_record.json` identifies the original and modified runner hashes, the verified compiler/runtime downloads and the Java version.
- `chen-original-source.zip` contains an unmodified Git archive of the pinned `qpg-core` module, the upstream Maven project descriptor, root README and Apache License 2.0. The original conceptual models and all three inputs are included. The original default example in this archive is RUBiS. The supplied replay scripts select the online-store example. Retain the source archive and the licence when redistributing these files.
- `compare_author_workloads.py` is the separate project script for running and comparing the outputs. The authors wrote the generator and its case-study input files. Their source files and outputs retain their attribution.

### Diagnostic in the author logs

Every execution logs `No node delivers in QPG!` and then returns exit code 0. In the input, `delivers` is a relationship with a `deliveryDate` field. Query 3 refers to that relationship field. In `QueryStmt.mapToQPG`, the code checks whether a selected property belongs to a node and falls back to searching the graph’s edges. The first lookup, `QPGGraph.getNode`, logs an error when the name is absent from the node map. The output then lists the `delivers` edge and its `deliveryDate` field, and its printed Q3 plan includes that field. This source-based explanation accounts for the diagnostic on these runs. The comparison verifies the equality of the printed schemas. It does not independently validate every query’s semantics.

## What a database benchmark would require

In §§5.2 and 5.2.2 the authors describe three Linux servers. Two servers hosted MongoDB 5.0.6 with hashed distribution and one copy of the data. A third ran the workload client. The paper reports 1,113,951 orders, 1,789,082 items and 32,418 customers. Its separate performance experiment compares QPG with the de Lima and Mello design.

The pinned repository supplies both sets of relational-to-document mappings, index scripts, execution plans, and three workload configurations. It also supplies a MySQL schema, a Node data generator with those row-count settings, a Java data transformer, and a Java benchmark runner. The generator uses `mysql-faker` 0.0.5 and its source does not specify a fixed random seed. Inspection of the tracked files found no populated online-store database dump or generated document exports. The raw data used in the paper could not be verified from these files. The author shell scripts assume a configured sharded deployment, source-specific connection settings and older MongoDB tools. Their commands require adaptation to a new installation.

A single-machine trial could implement the authors’ two layouts and six queries, record the new data generation method, and compare them locally. Such a trial would give measurements for the local deployment. Reproducing the reported response-time and storage figures faithfully would also require the multi-server setup, comparable software and data, matching query/update semantics and the stated indexing conditions. The assessment’s five-layout experiment uses different workloads, operations and indexes.

## Source and dependencies

L. Chen, A. Davoudian and M. Liu, “A workload-driven method for designing aggregate-oriented NoSQL databases,” *Data & Knowledge Engineering*, vol. 142, article 102089, 2022. [Publisher](https://doi.org/10.1016/j.datak.2022.102089) · [Full paper](https://personales.unican.es/crespoj/informacion/nosql/1-s2.0-S0169023X22000805-main.pdf)

Pinned author source commit `314e1730175349176b40164086ecb3dc895e41b6`. [Repository at this revision](https://github.com/dollychan/QueryPathGraph-master/tree/314e1730175349176b40164086ecb3dc895e41b6)

- [Original generator input files](https://github.com/dollychan/QueryPathGraph-master/tree/314e1730175349176b40164086ecb3dc895e41b6/qpg-core/src/main/resources/casestudy)
- [Original relational schema and data generator](https://github.com/dollychan/QueryPathGraph-master/tree/314e1730175349176b40164086ecb3dc895e41b6/prepare-data/src/nodeJs/onlinestore)
- [QPG document schema mapping and execution plan](https://github.com/dollychan/QueryPathGraph-master/tree/314e1730175349176b40164086ecb3dc895e41b6/exec_workspace/OnlineStore_DOC_QPG)
- [de Lima document schema mapping and execution plan](https://github.com/dollychan/QueryPathGraph-master/tree/314e1730175349176b40164086ecb3dc895e41b6/exec_workspace/OnlineStore_DOC_Lima)
- [Original comparison workload settings](https://github.com/dollychan/QueryPathGraph-master/tree/314e1730175349176b40164086ecb3dc895e41b6/exec_workspace/Test_OnlineStore_Doc)

The supplied baseline script fetches Eclipse compiler 3.38.0, ANTLR runtime 4.9 and Log4j 1.2.14 from Maven Central and checks their SHA-256 hashes. It compiles for Java 8 and was run on OpenJDK 21.0.13.1. See `basic_compilation/execution_record.json` for the three exact dependency URLs and checksums.
