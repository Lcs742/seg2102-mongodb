# Chen schema generator reproduction probe

This folder reproduces one small, author-provided schema-generation example from Chen, Davoudian and Liu (2022). It includes a tested retrieval-and-run script, exact source identifiers, the one-line input change, and genuine execution logs.

**Observed result:** the author algorithm generated six collection definitions and six query execution plans for its online-store example. Compilation and execution both completed successfully.

**Scope:** this is a partial reproduction of the schema generator. It does not run MongoDB, reproduce the paper's latency graphs, compare the paper's methods experimentally, or produce the timing data needed for the assessment's Results section. The assignment's separate five-layout Python benchmark is a bounded adaptation, not a reimplementation of QPG.

## Source and change

Paper:

L. Chen, A. Davoudian, and M. Liu, “A workload-driven method for designing aggregate-oriented NoSQL databases,” Data & Knowledge Engineering, vol. 142, Art. no. 102089, 2022, doi: 10.1016/j.datak.2022.102089.

- Publisher: https://doi.org/10.1016/j.datak.2022.102089
- Author repository: https://github.com/dollychan/QueryPathGraph-master
- Pinned commit: `314e1730175349176b40164086ecb3dc895e41b6`
- Module: `qpg-core`
- Main class: `com.qpg.QPGRunner`
- Input: `qpg-core/src/main/resources/casestudy/onlineStore.info`
- Input SHA-256: `c6ba7c331faef9c84d2d37d43fede9d119c623f9263b6d5ed23e946a589288ac`

The sole source edit selects the online-store input instead of the default RUBiS example. See `input-path.patch`. The algorithm and original input file are unchanged. The retrieval script keeps a clean source checkout and makes the change only in a separate run copy.

The upstream root license is Apache License 2.0. Its unmodified license text and attribution are included. The upstream source and third-party binaries are retrieved by the script; they are not bundled in this folder.

## Requirements

Use a computer with internet access and these commands available:

- Git
- Python 3.10 or later, with its standard library
- Java 21 on PATH

The recorded run used OpenJDK 21.0.13.1 on Linux. The compiler targets Java 8, matching the upstream project. Eclipse ECJ performs compilation, so Maven and a separate `javac` command are not required. MongoDB, MySQL and Node.js are not required for this limited example.

The Python script works with platform-specific classpath separators and quoted source paths. The delivered script was executed successfully on Linux. The PowerShell command form below is supplied for Windows; Windows execution has not been tested.

## Windows PowerShell

Open PowerShell in this folder. If necessary, use `Set-Location` with the folder's real path.

```powershell
git --version
py -3 --version
java -version
py -3 .\reproduce.py --output .\rerun-01
Get-Content .\rerun-01\execution_record.json
```

If Python is available as `python` instead of `py`, use:

```powershell
python .\reproduce.py --output .\rerun-01
```

## Linux

Open a terminal in this folder.

```bash
git --version
python3 --version
java -version
python3 reproduce.py --output rerun-01
cat rerun-01/execution_record.json
```

Choose a new output directory for each run, such as `rerun-02`. The script deliberately refuses to overwrite an existing directory.

## What the script does

1. Fetches the exact source commit.
2. Verifies the original online-store input checksum.
3. Copies only the core module into a run directory and changes the selected input path.
4. Downloads three fixed-version jars and checks their SHA-256 values.
5. Compiles the existing Java sources and generated parsers with a Java 8 target.
6. Runs the author generator, retains stdout/stderr, and checks for the expected six collection names and Q1–Q6 plans.
7. Writes an execution record containing the environment, hashes and outcome.

All subprocess argument lists and exit codes are recorded in the new run's logs. A failed step produces a failure record instead of a success claim.

## Expected output and its meaning

The recorded collection names were:

| Collection | Role in the generated design |
|---|---|
| Customer | Customer information with nested order-related information |
| Supplier | Supplier information with nested product-related information |
| Category | Category information |
| Order | Order information with nested items |
| Product | Product information with nested item/order-related information |
| Carrier | Carrier information |

The log also contains query plans Q1–Q6 and plans showing which collections need updates. These are algorithm outputs for the authors' modeled workload. They are not documents loaded into a running database.

The printed `total cost: 329.5` is a value calculated by the paper's cost model. **It is not milliseconds, operations per second, or a measured database benchmark.** Logging timestamps and relative log times are not assessment performance measurements either.

The order of some printed entries and timestamps may differ across runs. A new raw-log hash is expected. The script checks the relevant schema/query names rather than requiring identical log bytes.

## Compiler and runtime dependencies

The script retrieves the following exact artifacts from Maven Central.

| File | Version | SHA-256 |
|---|---|---|
| ecj-3.38.0.jar | Eclipse ECJ 3.38.0 | `97c566b120009c203a2fc8b291f4a9adbc171cf1ccb70f06f6b4e1828c00ce8e` |
| antlr4-runtime-4.9.jar | ANTLR runtime 4.9 | `c961cf29061bc383aafbbf0c78bdd3c2514a87d65e1c830b1c6d3634dab99043` |
| log4j-1.2.14.jar | Log4j 1.2.14 | `e3bff9ab64a09b1ac2800f3b5fb1e3d99728064acb6dd3924938507638a404fb` |

Exact download URLs are recorded in `provenance.json` and `reproduce.py`. ANTLR and Log4j versions match the inspected upstream core dependency configuration. ECJ is the compiler used for this probe; it is not part of the research contribution.

## Included evidence

- `evidence/compile.stdout.txt` and `evidence/compile.stderr.txt`: compiler output; both are empty for the successful recorded run.
- `evidence/run.stdout.txt`: genuine complete generator output.
- `evidence/run.stderr.txt`: genuine runtime stderr; empty for the recorded run.
- `evidence/execution_record.json`: genuine record from executing the delivered script.
- `evidence/compile.command.json` and `evidence/run.command.json`: exact commands used in the recorded environment.
- `provenance.json`: concise source and dependency identifiers.
- `checksums.sha256`: hashes of the files supplied here, excluding the checksum file itself.

## How to describe this in the assignment

The accurate claim is that a pinned author-provided schema-generation example was executed successfully after changing only its input selection. State the compiler/environment difference and the limited scope.

The full paper's database experiments still require database deployment, data generation, query execution and measured comparisons. Its repository contains additional MySQL/NoSQL transformation and benchmark modules, which this probe does not run.

If the group keeps the starter's simpler order benchmark, describe the original paper as the conceptual and baseline-feasibility anchor, explain the narrower workload and schemas, and label the benchmark as an adaptation. Do not report a direct performance improvement over QPG without implementing and measuring the corresponding baseline fairly.

