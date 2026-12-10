"""Restore the two large timing CSVs and verify their original SHA-256 digests."""

import gzip
import hashlib
import os
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
import zlib


RUNS = Path(__file__).resolve().parents[1] / "recorded_runs"

# From CHECKSUMS.sha256 in the original SEG2102_Starter_Package.zip.
# These digests cover the exact uncompressed CSV bytes, including line endings.
EXPECTED = {
    "20261204T152528_492971Z_calibration":
        "2faaad9046d8c58bab3fa8bae4d4eccd568c5d1f43bfa0ce58d8491ac203eb7b",
    "20261204T155748_635956Z_evaluation":
        "211910df7cb424dd561ff1b0efe26c715f07d0875073cf0c5a6fab1e8a58d227",
}


def verify(path, expected):
    with path.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path}. Expected {expected}, found {actual}.")


def restore(csv_path, expected):
    if csv_path.exists():
        verify(csv_path, expected)
        return "Verified existing file"

    archive = csv_path.with_suffix(".csv.gz")
    with NamedTemporaryFile(dir=csv_path.parent, prefix=".samples-", delete=False) as temp:
        temporary = Path(temp.name)
    try:
        with gzip.open(archive, "rb") as source, temporary.open("wb") as output:
            shutil.copyfileobj(source, output, length=1024 * 1024)
        verify(temporary, expected)
        # Publish only the verified file. A concurrent writer can never be overwritten.
        try:
            os.link(temporary, csv_path)
        except FileExistsError:
            verify(csv_path, expected)
            return "Verified existing file"
        return "Restored and verified"
    finally:
        temporary.unlink(missing_ok=True)


def main():
    for folder, digest in EXPECTED.items():
        path = RUNS / folder / "samples.csv"
        try:
            status = restore(path, digest)
        except (OSError, EOFError, ValueError, zlib.error) as exc:
            raise SystemExit(f"Could not verify or restore {folder}/samples.csv. {exc}") from exc
        print(f"{status}  {folder}/samples.csv  SHA-256 {digest}")


if __name__ == "__main__":
    main()
