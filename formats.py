from readers import ExcelNumber, FRACTION_DIGITS
import re
from datetime import date

NULL = r"\N"
DATES = {"iso": ("-", "ymd"), "dmy": (".", "dmy"), "mdy": ("/", "mdy")}
NUMBERS = {"dot": (".", ""), "comma": (",", ""), "ru": (",", " "),
           "eu": (",", "."), "us": (".", ",")}


def convert(value, mode):
    if value in ("", NULL) or mode=="text":
        return value
    if mode in DATES:
        separator, order = DATES[mode]
        parts = value.split(separator)
        if len(parts)!=3 or any(not s.isascii() or not s.isdigit() or
                                len(s)!=(4 if k=="y" else 2) for k,s in zip(order,parts)):
            raise ValueError
        fields=dict(zip(order,map(int,parts)))
        return date(*(fields[k] for k in "ymd")).isoformat()
    if isinstance(value, ExcelNumber):
        return value.measure()
    decimal, group = NUMBERS[mode]
    if group==" ":
        value=value.replace("\u00a0"," ").replace("\u202f"," ")
    whole=r"[0-9]{1,24}"
    if group:
        whole+=r"|[0-9]{1,3}(?:"+re.escape(group)+r"[0-9]{3}){1,7}"
    if not re.fullmatch(r"[+-]?(?:"+whole+")(?:"+re.escape(decimal)+rf"[0-9]{{1,{FRACTION_DIGITS}}})?",value):
        raise ValueError
    plain=value.replace(group,"") if group else value
    sign="-" if plain.startswith("-") else ""
    integer,sep,tail=plain.lstrip("+-").partition(decimal)
    return sign+str(int(integer))+("." +tail if sep else "")
