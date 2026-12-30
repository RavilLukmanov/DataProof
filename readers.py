import csv
import io
import re
import zipfile
from datetime import datetime
from decimal import Decimal, localcontext
from defusedxml.ElementTree import iterparse
import openpyxl

LIMIT = 6 * 1024**2
# 15 significant digits at exponent -16 can require 30 fractional digits.
FRACTION_DIGITS = 30


class InputError(ValueError):
    """An actionable input validation failure."""


class ExcelNumber(str):
    """Preserve the literal for identifiers. Round only explicit measures."""
    def __new__(cls, raw):
        check(re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]{1,3})?", raw),
              "Некорректное число XLSX")
        number = Decimal(raw)
        check(number.is_zero() or -16 <= number.adjusted() <= 23, "Число XLSX вне диапазона 1e-16…<1e24")
        return super().__new__(cls, raw)

    def measure(self):
        if Decimal(self).is_zero():
            return "0"
        with localcontext() as ctx:
            ctx.prec = 15
            number = Decimal(self)
            rounded = number if number == number.to_integral_value() else +number
            value = format(rounded, "f")
            if "." in value:
                value = value.rstrip("0").rstrip(".")
        if not numeric(value):
            raise InputError("Число XLSX превышает точность")
        return value


def check(ok, msg):
    if not ok:
        raise InputError(msg)


def exact_numbers(book, sheet):
    # Read stored numeric literals before openpyxl rounds them to binary floats.
    result = {}
    with book._archive.open(sheet._worksheet_path) as stream:
        for _, node in iterparse(stream):
            if node.tag.endswith("}row"):
                check(int(node.get("r","0"))<=15001,"Проверьте размер листа")
                node.clear()
            if node.tag.endswith("}c"):
                check(re.fullmatch(r"(?:[A-Z]|A[A-Z]|B[A-L])[1-9][0-9]{0,4}",node.get("r","")),
                      "Проверьте адрес ячейки")
                if node.get("t","n") == "n":
                    value = node.findtext("{*}v")
                    if value:
                        check(len(value)<=64, "Слишком длинное число XLSX")
                        result[node.get("r")] = ExcelNumber(value)
                node.clear()
    return result


SEPARATORS = {"comma": ",", "semicolon": ";", "tab": "\t"}


def separator(first, choice):
    if choice != "auto":
        check(choice in SEPARATORS, "Неверный разделитель CSV")
        return SEPARATORS[choice]
    found = [c for c in SEPARATORS.values() if c in first]
    check(len(found) <= 1, "Укажите разделитель CSV вручную")
    return found[0] if found else ","


def parse(data, ext, index=0, names=False, encoding="utf-8-sig", sep="auto", info=None):
    check(0 < len(data) <= LIMIT, "Нужен непустой файл до 6 МиБ")
    try:
        if ext == ".xlsx":
            check(len(data)<=2*1024**2, "Слишком большой XLSX (2 МиБ)")
            check(index>=0,"Проверьте номер листа")
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                check(len(archive.infolist()) <= 200 and
                      sum(i.file_size for i in archive.infolist()) <= 12*1024**2,
                      "Слишком большой архив")
                check(all(i.compress_type in (0,8) and i.file_size<=max(1024,i.compress_size*200)
                          and not i.filename.startswith("xl/externalLinks/") for i in archive.infolist()),
                      "Проверьте сжатие и внешние ссылки XLSX")
            book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, keep_links=False)
            try:
                if names:
                    return [w.title for w in book.worksheets]
                sheet = book.worksheets[index]
                if info is not None:
                    info["source"] = "XLSX · лист " + sheet.title
                raw = exact_numbers(book,sheet)
                def cell(c):
                    if c.value is None:
                        return ""
                    if c.data_type=="n":
                        return raw[c.coordinate]
                    if isinstance(c.value,datetime) and c.value.time()==datetime.min.time():
                        return c.value.date().isoformat()
                    return str(c.value)
                sheet.reset_dimensions()
                def values():
                    for row in sheet.rows:
                        check(all(c.data_type not in ("f", "e") for c in row),
                              "Формулы и ошибки Excel недопустимы")
                        yield [cell(c) for c in row]
                return validate(values(), True)
            finally:
                book.close()
        check(ext == ".csv", "Только CSV или XLSX")
        if names:
            return ["CSV"]
        check(encoding in ("utf-8-sig","cp1251"),"Выберите UTF-8 или Windows-1251")
        s = data.decode(encoding).rstrip("\r\n")
        delimiter = separator(io.StringIO(s).readline(8192), sep)
        if info is not None:
            label = {",": "запятая", ";": "точка с запятой", "\t": "табуляция"}[delimiter]
            codec = "Windows-1251" if encoding == "cp1251" else "UTF-8"
            mode = "авто" if sep == "auto" else "вручную"
            info["source"] = f"CSV · {codec} · {label} ({mode})"
        return validate(csv.reader(io.StringIO(s, newline=""), delimiter=delimiter, strict=True))
    except InputError:
        raise
    except UnicodeDecodeError as exc:
        raise InputError(f"Ошибка {encoding}, байт {exc.start}. Выберите UTF-8 или Windows-1251.") from None
    except Exception as exc:
        raise InputError("Ошибка структуры CSV или XLSX") from exc


def headers(row):
    h = [x.strip() for x in row]
    check(0 < len(h) <= 64 and all(h) and len(set(h)) == len(h)
          and all(len(x)<=100 and "," not in x and "\0" not in x for x in h),
          "Проверьте заголовки (уникальные, без запятых, до 64 полей)")
    return h


def validate(rows, excel=False):
    h = headers(next(rows))
    result = []
    for row in rows:
        if excel:
            row += [""] * (len(h)-len(row))
        check(len(row)==len(h) and len(result)<(15000 if excel else 50000) and (len(result)+1)*len(h)<=(250000 if excel else 400000) and
              all(len(v)<=1024 and "\0" not in v for v in row),
              "Проверьте ширину строк, CSV 50 000 строк / 400 000 ячеек, XLSX 15 000 / 250 000 и 1024 символа на поле")
        result.append(dict(zip(h,row)))
    return h, result


def numeric(s):
    return bool(re.fullmatch(rf"[+-]?(?:0|[1-9][0-9]{{0,23}})(?:\.[0-9]{{1,{FRACTION_DIGITS}}})?", s))
