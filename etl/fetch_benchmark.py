#!/usr/bin/env python3
"""
Fetch the pinned index history that extends the benchmark back to 2010.

    python etl/fetch_benchmark.py            # download only if missing / wrong checksum
    python etl/fetch_benchmark.py --force    # re-download regardless

Why a second file at all: data/sp500_index.csv comes from version 999 of
andrewmvd/sp-500-stocks and only starts on 2014-11-28, while the backtest
trades from 2010. Comparing a strategy with the index over the same window
needs index levels from 2010-01-04, so this script pins one more source for
that gap.

Source: paveljurke/s-and-p-500-gspc-historical-data, version 830 - daily ^GSPC
bars from 1927-12-30 to the present. Only the rows BEFORE the first date in
data/sp500_index.csv are loaded (see append_benchmark in load_staging.py), so
the two sources never overlap and the original Kaggle file stays authoritative.
Nothing in the backtest changes: ^GSPC is still tagged AssetClass 'Index' and
is still excluded from the trading simulation.

The splice was checked before pinning: on the 2,517 dates both files cover,
the mean absolute difference is 0.0027 index points and the worst single day
differs by 0.12%. The 1,235 trading days from 2010-01-04 to 2014-11-27 line up
exactly with the trading calendar in data/sp500_stocks.csv - no missing days
and no extras.

Requires `kagglehub` (pip install kagglehub). No Kaggle account or API token is
needed: the dataset is public.
"""
import argparse
import hashlib
import shutil
import sys
from pathlib import Path

DATASET = "paveljurke/s-and-p-500-gspc-historical-data"
VERSION = "830"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# name inside the dataset -> (name to save as, sha256, size in bytes)
FILE = (
    "sap500.csv",
    "sp500_index_history.csv",
    "7b77dbff194f425a4aff676897a51f57c6873ca30ef52721a430b5911348fb2e",
    2268277,
)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check(path, want_hash, want_size):
    if not path.exists() or path.stat().st_size != want_size:
        return False
    return sha256(path) == want_hash


def download():
    try:
        import kagglehub
    except ImportError:
        sys.exit("kagglehub is not installed:  pip install kagglehub")
    # Explicit version: never follow "latest", same rule as fetch_dataset.py.
    return Path(kagglehub.dataset_download(f"{DATASET}/versions/{VERSION}"))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="re-download even if the file checks out")
    args = ap.parse_args()

    src_name, dst_name, want_hash, want_size = FILE
    dst = DATA_DIR / dst_name

    if not args.force and check(dst, want_hash, want_size):
        print(f"{dst_name} present in {DATA_DIR} and checksum matches (version {VERSION}).")
        return

    print(f"Fetching {DATASET} versions/{VERSION}")
    src = download() / src_name
    if not src.exists():
        sys.exit(f"{src_name} not found in the downloaded dataset at {src.parent}")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

    # A stale Kaggle cache or a re-published version must fail loudly.
    if not check(dst, want_hash, want_size):
        print(f"ERROR: {dst_name} does not match the pinned checksum.\n"
              f"  expected sha256 {want_hash}  ({want_size} bytes)\n"
              f"  got      sha256 {sha256(dst)}  ({dst.stat().st_size} bytes)\n"
              f"Kaggle may have re-published version {VERSION}; check docs/dataset.md.",
              file=sys.stderr)
        sys.exit(1)

    print(f"  {dst_name}  {want_size / 1e6:.1f} MB  sha256 OK")
    print("Done. The ETL picks it up automatically as --benchmark-history.")


if __name__ == "__main__":
    main()
