"""Optional CSV engine. No paths, column names or expressions enter SQL."""
import csv
import hashlib
import json
from itertools import groupby
from tempfile import TemporaryDirectory

from profiles import projection, reconcile_tables, validate
from readers import InputError, check, headers, separator

MAX_BYTES = 128 * 1024**2
MAX_LINE = 128 * 1024
MAX_ROWS = 1_000_000


def physical_lines(stream, digest, encoding):
    total = 0
    while line := stream.readline(MAX_LINE + 1):
        total += len(line)
        check(total <= MAX_BYTES, "CSV больше 128 МиБ")
        check(len(line) <= MAX_LINE, "Строка CSV больше 128 КиБ")
        digest.update(line)
        try:
            text = line.decode(encoding)
        except UnicodeDecodeError as exc:
            raise InputError("Проверьте кодировку CSV") from exc
        if encoding == "utf-8-sig":
            encoding = "utf-8"
        check("\r" not in text.removesuffix("\r\n"), "Нужны переводы строк LF или CRLF")
        yield text


def records(stream, digest, encoding, sep="auto"):
    # Each physical line is parsed alone. Quoted multiline fields fail closed.
    lines = physical_lines(stream, digest, encoding)
    first = next(lines, "")
    check(bool(first.strip()) and len(first) <= 8192, "Проверьте заголовок CSV")
    delimiter = separator(first, sep)

    def parse_line(text):
        try:
            return next(csv.reader([text], delimiter=delimiter, strict=True))
        except csv.Error as exc:
            raise InputError("Некорректный CSV или многострочное поле") from exc

    names = headers(parse_line(first))
    yield names
    blank = False
    for line in lines:
        if line in ("\n", "\r\n"):
            blank = True
            continue
        row = parse_line(line)
        check(not blank and len(row) == len(names), "Проверьте ширину записей CSV")
        check(all(len(v) <= 1024 and "\0" not in v for v in row), "Недопустимое поле CSV")
        yield dict(zip(names, row))


def ordered_key(row, keys):
    # UTF-8 byte order matches code point order. ! sorts before all hex digits,
    # so a component prefix sorts before its extensions, even with empty keys.
    return "!".join(row[k].encode().hex() for k in keys)


def fetch(cursor):
    while chunk := cursor.fetchmany(64):
        yield from chunk


class StagedRows:
    def __init__(self, db, side):
        self.db = db
        self.side = side
        self.count = 0

    def __len__(self):
        return self.count

    def __iter__(self):
        cursor = self.db.execute(
            "SELECT payload FROM entries WHERE src = ? ORDER BY rec", [self.side]
        )
        for (payload,) in fetch(cursor):
            yield json.loads(payload)

    def stage(self, path, profile, seen):
        digest = hashlib.sha256()
        pending = []
        size = 0

        def flush():
            if pending:
                # Binding Python lists probes optional pandas for every element.
                # Hex keys and JSON payloads never contain literal newlines.
                start = pending[0][0]
                self.db.execute(
                    "INSERT INTO entries SELECT ?, unnest(range(?, ?)), "
                    "unnest(string_split(?, chr(10))), unnest(string_split(?, chr(10)))",
                    [self.side, start, start + len(pending),
                     "\n".join(key for _, key, _ in pending),
                     "\n".join(payload for _, _, payload in pending)],
                )
                pending.clear()

        with path.open("rb") as stream:
            data = records(stream, digest, profile["encoding"][self.side],
                           profile.get("delimiter", ["auto", "auto"])[self.side])
            rename = profile["rename"] if self.side else {}
            keep = projection(next(data), rename, profile, seen)
            names = [target for _, target in keep]
            check(set(profile["keys"]) <= set(names), "Ключ отсутствует в CSV")
            for rec, source in enumerate(data, 2):
                check(rec <= MAX_ROWS + 1, "Больше миллиона строк CSV")
                row = {target: source[name] for name, target in keep}
                key = ordered_key(row, profile["keys"])
                payload = json.dumps(row, ensure_ascii=False)
                pending.append((rec, key, payload))
                self.count += 1
                size += len(key) + len(payload.encode())
                if len(pending) >= 2048 or size >= 1024**2:
                    flush()
                    size = 0
            flush()
        return (names, self), digest.hexdigest()


def sorted_groups(left, right, keys):
    cursor = left.db.execute(
        "SELECT sortkey, src, rec, payload FROM entries ORDER BY sortkey, src, rec"
    )
    for _, records_for_key in groupby(fetch(cursor), lambda r: r[0]):
        sides = ([], [])
        size = 0
        for _, side, rec, payload in records_for_key:
            size += len(payload.encode())
            check(size <= 4 * 1024**2 and len(sides[side]) < 10000,
                  "Слишком большая группа дублей")
            row = json.loads(payload)
            sides[side].append((rec, row))
        yield tuple(row[k] for k in keys), *sides


def reconcile_csv(paths, profile):
    validate(profile)
    check(all(not str(p).startswith(("//", "\\\\")) for p in paths),
          "Сетевые пути не поддерживаются")
    check(len(paths) == 2 and all(p.suffix.lower() == ".csv" and p.is_file() for p in paths),
          "DuckDB принимает только два локальных CSV")
    check(profile["sheet"] == [0, 0], "У CSV нет листов")
    try:
        import duckdb
    except ImportError as exc:
        raise InputError("Установите requirements-duckdb.txt для --engine duckdb") from exc

    with TemporaryDirectory(prefix="dataproof-") as scratch:
        config = {
            "enable_external_access": "false",
            "autoinstall_known_extensions": "false",
            "autoload_known_extensions": "false",
            "threads": "1",
            "memory_limit": "128MB",
            "temp_directory": scratch,
            "max_temp_directory_size": "2GB",
        }
        try:
            with duckdb.connect(":memory:", config=config) as db:
                db.execute("CREATE TABLE entries(src INTEGER, rec INTEGER, sortkey VARCHAR, payload VARCHAR)")
                seen = set()
                staged = [StagedRows(db, i).stage(path, profile, seen)
                          for i, path in enumerate(paths)]
                tables, hashes = zip(*staged)
                return reconcile_tables(tables, profile, seen, groups=sorted_groups), hashes
        except duckdb.Error as exc:
            raise InputError("Ошибка DuckDB. Проверьте версию, память и временный диск.") from exc
