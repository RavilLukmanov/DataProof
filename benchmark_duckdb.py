"""Synthetic benchmark: python benchmark_duckdb.py (optional DuckDB required)."""
import tempfile
from pathlib import Path
from time import perf_counter

from large_csv import reconcile_csv
from profiles import load_profile, reconcile
from report import audit_zip
from share import summarize


def run():
    profile = load_profile(Path(__file__).with_name("example.json").read_bytes())
    with tempfile.TemporaryDirectory() as folder:
        paths = [Path(folder) / name for name in ("before.csv", "after.csv")]
        for side, path in enumerate(paths):
            with path.open("w", encoding="utf-8", newline="") as stream:
                stream.write("id;amount;day;note\n")
                for i in range(50000):
                    amount = i + (side if i % 997 == 0 else 0)
                    stream.write(f"{i};{amount},01;01.01.2026;тест\n")
        start = perf_counter()
        files = [(path.read_bytes(), ".csv") for path in paths]
        expected = reconcile(files, profile)
        print(f"Reference: {perf_counter()-start:.3f}s", flush=True)
        start = perf_counter()
        actual, hashes = reconcile_csv(paths, profile)
        print(f"DuckDB: {perf_counter()-start:.3f}s", flush=True)
        if (expected != actual or expected.deltas != actual.deltas
                or summarize(expected, 1) != summarize(actual, 1)
                or audit_zip(files, profile, expected) != audit_zip(None, profile, actual, hashes=hashes)):
            raise AssertionError("Engine mismatch")
        print("50,000 rows/side: evidence, deltas, summary and ZIP identical")


if __name__ == "__main__":
    run()
