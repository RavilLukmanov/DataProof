"""Exit 0 for clean, 1 for findings, 2 for invalid input or I/O."""
import argparse
import sys
from pathlib import Path

from profiles import load_profile, reconcile
from readers import LIMIT, check
from report import audit_zip
from share import summary_json, summary_result


def read(path, limit):
    check(path.is_file(), "Требуется локальный файл")
    with path.open("rb") as f:
        data = f.read(limit+1)
    check(len(data) <= limit, "Превышен размер файла")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=("reference", "duckdb"), default="reference")
    parser.add_argument(
        "--format", choices=("audit-zip", "summary-json"), action="append",
        help="audit-zip (default, private evidence) or summary-json (counts only, incomplete exits 1)",
    )
    for arg in ("before","after","profile","output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args(argv)
    if args.format and len(args.format) != 1:
        parser.error("Specify --format only once")
    summary_only = args.format == ["summary-json"]
    try:
        files = hashes = None
        p = load_profile(read(args.profile,65536))
        if args.engine == "duckdb":
            from large_csv import reconcile_csv
            rows, hashes = reconcile_csv((args.before, args.after), p)
        else:
            files = [(read(f,LIMIT),f.suffix.lower()) for f in (args.before,args.after)]
            rows = reconcile(files,p)
        if summary_only:
            brief, findings = summary_result(rows, len(p["ignore"]))
            raw = summary_json(brief).encode("utf-8")
        else:
            raw = audit_zip(files, p, rows, hashes=hashes)
            findings = any(r[0] not in ("Строки","Σ OK") for r in rows)
        with args.output.open("xb") as f:
            f.write(raw)
        return int(findings)
    except (ValueError,OSError) as exc:
        message = "Проверьте входные файлы, профиль, движок и новый путь вывода." if summary_only else str(exc)
        print(f"DataProof: {message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
