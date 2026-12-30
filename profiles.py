"""Versioned settings. No input locations, expressions or arbitrary metadata."""
import json
import re

from compare import compare, tolerance
from formats import DATES, NUMBERS
from readers import InputError, SEPARATORS, check, parse


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "Повтор поля JSON")
    return result


def load_profile(data):
    check(len(data) <= 65536, "Профиль больше 64 КиБ")
    try:
        profile = json.loads(data, object_pairs_hook=unique)
    except (RecursionError, UnicodeError, json.JSONDecodeError) as exc:
        raise InputError("Некорректный JSON") from exc
    validate(profile)
    return profile


def validate(p):
    schema = {"version", "keys", "formats", "cell", "sum", "ignore", "rename", "encoding", "sheet"}
    check(type(p) is dict and set(p) in (schema, schema | {'delimiter'}) and type(p["version"]) is int and p["version"] == 1,
          "Нужен профиль версии 1 без дополнительных полей")
    for k in ("keys", "ignore", "formats", "cell", "sum", "rename"):
        expected = list if k in ("keys", "ignore") else dict
        check(type(p[k]) is expected and len(p[k]) <= 64, "Неверное поле профиля")
    for name in [*p["keys"], *p["ignore"], *p["formats"], *p["rename"], *p["rename"].values()]:
        check(isinstance(name, str) and re.fullmatch(r"[\w ()%№.$&:+-]{1,100}", name)
              and not re.match(r"[A-Za-z]:", name)
              and name.strip() == name and name not in (".", ".."), "Недопустимое имя колонки")
    for k in ("keys", "ignore"):
        check(len(set(p[k])) == len(p[k]), "Повтор колонки")
    check(p["keys"] and not set(p["keys"]).intersection(p["ignore"] + list(p["formats"]))
          and not set(p["ignore"]).intersection(p["formats"]), "Конфликт ключа или исключений")
    check(len(set(p["rename"].values())) == len(p["rename"]), "Повтор имени после переименования")
    for pair in p["formats"].values():
        check(type(pair) is list and len(pair) == 2 and all(type(m) is str for m in pair)
              and (pair == ["text","text"] or all(m in DATES for m in pair)
                   or all(m in NUMBERS for m in pair)), "Неверная пара форматов")
    check(set(p["cell"]) == set(p["sum"]) <= set(p["formats"]), "Проверьте допуски")
    for name in p["cell"]:
        check(p["formats"][name][0] in NUMBERS, "Допуск только для чисел")
        for k in ("cell", "sum"):
            tolerance(p[k][name])
    check(type(p["encoding"]) is list and len(p["encoding"]) == 2 and
          all(e in ("utf-8-sig","cp1251") for e in p["encoding"]), "Неверная кодировка")
    choices = p.get("delimiter", ["auto", "auto"])
    check(type(choices) is list and len(choices) == 2 and
          all(isinstance(s, str) and (s == "auto" or s in SEPARATORS) for s in choices),
          "Неверный разделитель CSV")
    check(type(p["sheet"]) is list and len(p["sheet"]) == 2 and
          all(type(i) is int and 0 <= i < 200 for i in p["sheet"]), "Неверный номер листа")


def prepare_tables(files, p):
    validate(p)
    tables = []
    seen = set()
    for i,(data,ext) in enumerate(files):
        check(ext == ".xlsx" or p["sheet"][i] == 0, "У CSV нет листов")
        headers, rows = parse(data, ext, p["sheet"][i], encoding=p["encoding"][i],
                              sep=p.get("delimiter", ["auto", "auto"])[i])
        rename = p["rename"] if i else {}
        tables.append(project_table(headers, rows, rename, p, seen))
    validate_projection(tables, p, seen)
    return tables


def project_table(headers, rows, rename, p, seen):
    keep = projection(headers, rename, p, seen)
    if rename or p["ignore"]:
        rows = [{d:r[c] for c,d in keep} for r in rows]
    return [d for _,d in keep], rows


def reconcile(files, p):
    return compare_projected(prepare_tables(files, p), p)


def projection(headers, rename, p, seen):
    check(set(rename) <= set(headers), "Нет переименуемой колонки")
    mapped = [rename.get(c,c) for c in headers]
    check(len(set(mapped)) == len(mapped), "Конфликт имён после переименования")
    seen.update(mapped)
    keep = [(c,d) for c,d in zip(headers,mapped) if d not in p["ignore"]]
    return keep


def validate_projection(tables, p, seen):
    check(set(p["ignore"]) <= seen, "Неизвестное исключение")
    check(set(p["formats"]) <= set(tables[0][0]) & set(tables[1][0]), "Поле профиля отсутствует")


def reconcile_tables(tables, p, seen, **options):
    validate_projection(tables, p, seen)
    return compare_projected(tables, p, **options)


def compare_projected(tables, p, **options):
    modes = [{k:v[i] for k,v in p["formats"].items()} for i in range(2)]
    return compare(*tables,p["keys"],"0",p["cell"],modes,p["sum"], **options)
