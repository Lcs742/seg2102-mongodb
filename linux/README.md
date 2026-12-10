# Repeat the measured Linux run

The assessment run used MongoDB Community Server 7.0.16, CPython 3.12.16, PyMongo 4.10.1 and dnspython 2.9.2. MongoDB and the Python client ran in the same managed Linux session, on the same host. Each phase used one sequential client. This folder contains a Linux launcher for that configuration. The package's Windows instructions describe a separate local setup.

## Files and installation

Keep `linux/` next to the existing `experiment/` folder. Run the commands below from the directory that contains both folders. Use a Linux x86-64 machine with CPython 3.12 and compatible system libraries for the MongoDB Ubuntu 22.04 x86-64 build. The measured machine ran Debian 13.7 with OpenSSL 3 libraries. MongoDB publishes installation instructions for Ubuntu 22.04. [MongoDB 7.0 Ubuntu installation](https://www.mongodb.com/docs/v7.0/tutorial/install-mongodb-on-ubuntu-tarball/)

```sh
python3.12 -m venv experiment/.venv
experiment/.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r linux/linux-requirements.txt
experiment/.venv/bin/python linux/linux_lab.py prepare
experiment/.venv/bin/python linux/linux_lab.py bootstrap.py
```

`prepare` downloads the official Community archive to `experiment/.local/linux-server/`. It checks both the published SHA-256 and the pinned value before extracting the `mongod` executable. If the file is already available locally, use `linux_lab.py --archive PATH_TO_ARCHIVE prepare`. The check still retrieves MongoDB's published checksum. [Official archive](https://fastdl.mongodb.org/linux/mongodb-linux-x86_64-ubuntu2204-7.0.16.tgz) · [Published SHA-256](https://fastdl.mongodb.org/linux/mongodb-linux-x86_64-ubuntu2204-7.0.16.tgz.sha256) · [MongoDB verification instructions](https://www.mongodb.com/docs/v7.0/tutorial/verify-mongodb-packages/)

The measured archive's SHA-256 was `376c258ae9b104b88814214bc3214a2e0d1300d8192d24d8c46259f364866422`. It matched the value in the published checksum file. The Python lock file records the SHA-256 of each wheel for this Linux/Python combination. [PyMongo release](https://pypi.org/project/pymongo/4.10.1/) · [dnspython release](https://pypi.org/project/dnspython/2.9.2/)

`bootstrap.py` initializes the dedicated replica set and four local accounts. The key and passwords are generated on your machine under `experiment/.local/`. Keep this directory private. The database contents persist there when a command ends. Use the same local directory for all phases.

The helper starts MongoDB and the kit command together so that both processes share localhost. The server binds to port 27018 with authentication and keyfile membership enabled. It uses replica set `seg2102`, a 128 MiB oplog and TCP over loopback. `--nounixsocket` disables the unused Unix-domain socket. When the client command returns, the helper signals MongoDB to shut down and waits for it to finish. Run one phase at a time. The kit rebuilds its five named experiment databases as described in `experiment/README.md`. [MongoDB server options](https://www.mongodb.com/docs/v7.0/reference/program/mongod/)

## Perform the study

First run the 100-order pilot.

```sh
experiment/.venv/bin/python linux/linux_lab.py study.py pilot --mixed
```

The measured pilot passed all 46 checks and recorded 2,100 timed requests. Its purpose was to check the setup and database behaviour. For the main experiment, use the two specified dataset sizes and the larger sample count.

```sh
experiment/.venv/bin/python linux/linux_lab.py study.py run --phase calibration --seed 7101 --sizes 1000,10000 --runs 5 --samples 2000 --warmup 100 --mixed
```

The command prints the path of a new calibration directory. Replace `CALIBRATION_DIRECTORY` below with that path, relative to your current directory or absolute. Save the choices before starting evaluation.

```sh
experiment/.venv/bin/python experiment/freeze_selection.py CALIBRATION_DIRECTORY --out experiment/results/frozen_selection.json
experiment/.venv/bin/python linux/linux_lab.py study.py run --phase evaluation --seed 9203 --sizes 1000,10000 --runs 5 --samples 2000 --warmup 100 --mixed
experiment/.venv/bin/python experiment/evaluate_selection.py experiment/results/frozen_selection.json EVALUATION_DIRECTORY --out experiment/results/selection_evaluation.json
```

Use the actual new evaluation directory in the last command. For repeat runs, give each new frozen selection and evaluation output its own filename. The freeze and evaluation scripts read saved evidence and can run without a database server. Each phase saves the actual MongoDB and driver versions and source-file hashes in its metadata. Independent measurements may vary with hardware, cache state and other activity.

## Measured environment

| Property | Recorded value |
| --- | --- |
| Operating system | Debian GNU/Linux 13.7, x86-64, kernel 6.18.64 |
| Processor | Intel Xeon Platinum 8573C as reported inside the workspace, with 9 logical CPUs in the process affinity mask |
| Memory | `/proc/meminfo` reported 10,206,444 kB, approximately 9.73 GiB. The environment did not expose a separate hard memory limit. |
| Storage | The workspace mount reported ext4. The underlying physical drive model was unavailable. |
| Database | One local MongoDB 7.0.16 Community replica-set member on localhost:27018 |
| Client | CPython 3.12.16, PyMongo 4.10.1, dnspython 2.9.2, one sequential client |
| Write settings | `w=majority`, journaling on, 10-second write-concern timeout. External-item order creation uses a transaction with snapshot read concern. |

`tested-environment.json` contains the machine-readable record. The CPU and memory figures describe what the virtual session exposed. CPU scheduling and storage were managed by the host. The earlier MongoDB 8.0.8 launch stopped when its allocator could not read the workspace's CPU topology, so the measured results apply to the 7.0.16 configuration above.
