# Run the MongoDB study on Windows 11 x64

The [recorded measurements](../recorded_runs/) came from Linux. The PowerShell syntax and archive contents were checked on Linux. The Windows launcher still needs a native Windows run to confirm startup and timing on that platform. To repeat the measured setup, follow the [Linux instructions](../linux/README.md).

## Run the 100-order pilot

1. Clone the repository or choose **Code → Download ZIP** on GitHub and extract the whole ZIP. Use a short, writable path in your own user folder.
2. Open Windows PowerShell in the repository root. You should see `windows`, `experiment`, `linux` and `analysis` in the same directory.
3. Check that port 27018 is free and that the PC can reach the download sites listed below. The pilot recreates the collections in the [five dedicated study databases](../experiment/README.md#local-database-and-accounts).
4. Run the launcher.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\windows\Run-Pilot.ps1
```

[Run-Pilot.ps1](Run-Pilot.ps1) checks the operating system and CPU architecture. On the first run it downloads four archives from their original distributors. The MongoDB download alone is about 594 MiB. The launcher verifies every SHA-256 checksum before extracting the files, then checks the Python packages and MongoDB version. It keeps the download cache under `experiment\.local\portable-7.0.16\downloads` and the executables under the adjacent `runtime` folder. Subsequent runs reuse the verified downloads.

| Download | Version | Source |
| --- | --- | --- |
| MongoDB Community Server for Windows x64 | 7.0.16 | [MongoDB ZIP](https://fastdl.mongodb.org/windows/mongodb-windows-x86_64-7.0.16.zip) · [SHA-256](https://fastdl.mongodb.org/windows/mongodb-windows-x86_64-7.0.16.zip.sha256) |
| Embeddable CPython for Windows x64 | 3.12.10 | [Python Software Foundation](https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip) |
| PyMongo for CPython 3.12 on Windows x64 | 4.10.1 | [PyPI files](https://pypi.org/project/pymongo/4.10.1/#files) |
| dnspython | 2.7.0 | [PyPI files](https://pypi.org/project/dnspython/2.7.0/#files) |

The launcher opens a second PowerShell window for the local database. **Keep the server window open.** The original window initializes the database accounts and runs the pilot. A successful pilot prints **Pilot completed** and the full path to `pilot-evidence.zip` in a new `experiment\results\*_pilot` folder. The ZIP contains the metadata, timing summary, storage snapshots, placement counts and validation records. The full run directory also holds the raw timings.

Keep `experiment\.local` private. It contains the database, authentication key and account passwords. To finish after the pilot, press Ctrl+C in the server window and wait for it to shut down. To continue to the main study, keep that window open.

## Run the main study

Use the same original PowerShell window. Start at the repository root and run one block at a time. Wait for each stage to finish successfully. The two measurement phases repeatedly reload the five databases and can take several hours. The [experiment guide](../experiment/README.md) describes the workload and how to interpret the results.

### 1. Measure the calibration workloads

```powershell
Set-Location .\experiment
$labPython = ".\.local\portable-7.0.16\runtime\python\python.exe"
& $labPython .\study.py run --phase calibration --seed 7101 --sizes "1000,10000" --runs 5 --samples 2000 --warmup 100 --mixed
```

### 2. Save the choices before starting evaluation

At the prompt, paste the full directory path printed after `Finished. Evidence directory`, without quotation marks. The timestamp gives the two comparison files a shared name for this run.

```powershell
$calibrationDir = Read-Host "Paste the completed calibration directory"
$studyStamp = Get-Date -Format "yyyyMMdd-HHmmss"
$frozenFile = ".\results\frozen_selection_$studyStamp.json"
& $labPython .\freeze_selection.py $calibrationDir --out $frozenFile
```

### 3. Measure the same layouts on fresh orders

After the freeze succeeds, use the separate evaluation seed. Keep the same PowerShell window so that `$frozenFile` still refers to the saved choices.

```powershell
& $labPython .\study.py run --phase evaluation --seed 9203 --sizes "1000,10000" --runs 5 --samples 2000 --warmup 100 --mixed
```

### 4. Compare the frozen choices with the new measurements

Paste the full directory path printed by the evaluation run.

```powershell
$evaluationDir = Read-Host "Paste the completed evaluation directory"
$comparisonFile = ".\results\selection_evaluation_$studyStamp.json"
& $labPython .\evaluate_selection.py $frozenFile $evaluationDir --out $comparisonFile
```

Keep both phase directories and the two JSON files together. Record the PC specifications alongside the measurements. The [analysis guide](../analysis/README.md) describes the archived Linux results and how to check them. Stop the database with Ctrl+C in its server window.

## If the pilot stops

- **Port 27018 is in use.** If your previous SEG2102 server is still running, stop it with Ctrl+C in its window before restarting the launcher. Leave unrelated services alone.
- **An archive fails verification.** The error identifies the file. Replace that cached file with a fresh copy from its distributor and retry. The launcher checks the replacement against the same pinned hash.
- **A runtime DLL is missing.** For a missing `MSVCP140.dll` or `VCRUNTIME140.dll`, ask the lab administrator to check the Microsoft Visual C++ x64 runtime.
- **The server window closes immediately.** From the repository root, run the following in PowerShell to see the server error. The command passes the path to the portable 7.0.16 executable explicitly. If the server starts, stop it with Ctrl+C before retrying the launcher.

```powershell
Set-Location .\experiment
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-lab.ps1 -MongoBin "$PWD\.local\portable-7.0.16\runtime\mongo\mongod.exe"
```

- **Initialization was interrupted.** Preserve the matching database files and credentials under `experiment\.local`. Stop your server, return to the repository root in PowerShell and rerun the launcher. The initialization script can resume from its recovery file.
