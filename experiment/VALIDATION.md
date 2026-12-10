# Verified results for this release

The stock project test suite passed all eight tests. The transcript is in evidence/unittests.txt; the in-memory layout checks and their code are also in evidence/. Official MongoDB Community 7.0.16 ran on Linux with PyMongo 4.10.1. The 100-order pilot finished and the main calibration and held-out evaluation finished as recorded in the time-stamped directories in the package's recorded_runs folder. The 230 recorded database checks passed. Query plans, validation responses, complete raw timings and selection records are included. Use analysis/validation_counts.csv and analysis/holdout_choices.csv as entry points.

Version 8.0.8 stopped at CPU discovery on this cloud machine. Version 7.0.16 ran successfully with TCP loopback and its supported --nounixsocket option. The hardware details and reproduction instructions are in linux/. Windows package extraction and script syntax were checked. The reported timings come from Linux.

The author's Java example was also rerun. See chen_workload_comparison/README.md for the reproduced published schema finding, its logs, author credit and limits. Published cluster latency figures were outside that reproduction.
