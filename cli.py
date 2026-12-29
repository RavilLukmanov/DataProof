"""Exit 0 for clean, 1 for findings, 2 for invalid input or I/O."""
import argparse
import sys
from pathlib import Path

from profiles import load_profile, reconcile
from readers import LIMIT, check
from report import audit_zip


def read(path, limit):
    check(path.is_file(), "Требуется локальный файл")
    with path.open("rb") as f:
        data = f.read(limit+1)
    check(len(data) <= limit, "Превышен размер файла")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=("reference", "duckdb"), default="reference")
    for arg in ("before","after","profile","output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args(argv)
    try:
        p = load_profile(read(args.profile,65536))
        if args.engine == "duckdb":
            from large_csv import reconcile_csv
            rows, hashes = reconcile_csv((args.before, args.after), p)
            raw = audit_zip(None, p, rows, hashes=hashes)
        else:
            files = [(read(f,LIMIT),f.suffix.lower()) for f in (args.before,args.after)]
            rows = reconcile(files,p)
            raw = audit_zip(files,p,rows)
        with args.output.open("xb") as f:
            f.write(raw)
        return int(any(r[0] not in ("Строки","Σ OK") for r in rows))
    except (ValueError,OSError) as exc:
        print(f"DataProof: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
