import json
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal, getcontext
from formats import NULL, NUMBERS, DATES, convert
from readers import FRACTION_DIGITS, check, numeric


def tolerance(value):
    check(isinstance(value,str) and re.fullmatch(rf"(?:0|[1-9][0-9]{{0,23}})(?:[.,][0-9]{{1,{FRACTION_DIGITS}}})?",value),
          "Допуск: неотрицательное число без группировки")
    check(not re.fullmatch(r"[1-9][0-9]{0,2},[0-9]{3}",value),
          "Неоднозначная запятая. Используйте точку для дробной части")
    return value.replace(",",".")


def classify(s):
    if numeric(s):
        return "число"
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",s):
        try:
            date.fromisoformat(s)
            return "дата"
        except ValueError:
            return "дата?"
    if re.fullmatch(r"[+-]?[0-9]+[, /.-][0-9]+(?:[./-][0-9]+)?",s):
        return "формат?"
    return "текст"


class Evidence(list):
    """Five-column legacy rows plus optional signed numeric differences."""
    def __init__(self):
        super().__init__()
        self.deltas = []
        self.matched = 0
        self.changed_rows = 0
        self.comparable_fields = 0


def complete_key(values):
    return all(value.strip() and value != NULL for value in values)


def validate_keys(keys, ha, hb):
    check(keys and len(set(keys)) == len(keys) and set(keys) <= set(ha) & set(hb),
          "Проверьте ключевые поля в обоих файлах")


def reference_groups(ra, rb, keys):
    def group(rows):
        d = defaultdict(list)
        for i,r in enumerate(rows,2):
            d[tuple(r[k] for k in keys)].append((i,r))
        return d
    left,right = group(ra),group(rb)
    for k in sorted(left.keys()|right.keys()):
        yield k, left[k], right[k]


def compare(a, b, keys, tol, controls=None, modes=None, totals=None, *, groups=reference_groups):
    # 24 integer + up to 7 aggregate digits + 30 fractional digits.
    getcontext().prec = 64
    tol = tolerance(tol)
    if controls is not None:
        controls = {k:tolerance(v) for k,v in controls.items()}
    if totals is not None:
        check(controls is not None and set(totals)==set(controls),"Проверьте допуски сумм")
        totals = {k:tolerance(v) for k,v in totals.items()}
    check(numeric(tol) and Decimal(tol)>=0, "Укажите неотрицательный допуск через точку")
    ha, ra = a
    hb, rb = b
    validate_keys(keys, ha, hb)
    out = Evidence()
    size = 0
    def add(kind, key="", field="", old="", new=""):
        nonlocal size
        row=(kind,key,field,str(old),str(new))
        size+=sum(len(v.encode()) for v in row)+20
        check(len(out)<160000 and size<=12*1024**2,"Превышен лимит отчёта (160 000 записей или оценка 12 МиБ). Разделите выгрузки.")
        out.append(row)
    add("Строки", "", "", len(ra),len(rb))
    cols = sorted((set(ha)&set(hb))-set(keys))
    out.comparable_fields = len(cols)
    def mode(c,side):
        return modes[side].get(c,"text") if modes is not None else "legacy"
    if modes is not None:
        for c in cols:
            pair=[mode(c,i) for i in range(2)]
            check(all(m in NUMBERS for m in pair) or all(m in DATES for m in pair)
                  or pair==["text","text"], "Несовместимые форматы поля "+c)
            check(c not in controls or pair[0] in NUMBERS, "Выберите числовой формат для "+c)
    def profile(rows,col,side):
        m=mode(col,side)
        types=set()
        total=Decimal(0)
        for i,r in enumerate(rows,2):
            value=r[col]
            if value in ("",NULL):
                continue
            if m in ("legacy","text"):
                kind=classify(value)
            else:
                try:
                    value=convert(value,m)
                    kind="число" if m in NUMBERS else "дата"
                except ValueError:
                    kind="ошибка?"
                    add("Ошибка формата",f"№ {i}",col,value if not side else "",value if side else "")
            types.add(kind)
            if kind=="число":
                total+=Decimal(value)
        return "+".join(sorted(types)) or "пусто", total if types=={"число"} else None
    if controls is not None:
        check(set(controls)<=set(cols), "Контроль должен отличаться от ключа")
        check(all(numeric(v) and Decimal(v)>=0 for v in controls.values()), "Неверный допуск поля")
    def limit(c):
        return Decimal(tol if controls is None else controls.get(c,"0"))
    for c in sorted(set(ha)|set(hb)):
        if c not in ha or c not in hb:
            add("Схема","",c,"есть" if c in ha else "нет","есть" if c in hb else "нет")
            continue
        x,u = profile(ra,c,0)
        y,v = profile(rb,c,1)
        if "?" in x+y:
            add("Формат не распознан","",c,x,y)
        if x!=y:
            add("Тип","",c,x,y)
        if controls is not None and c in controls:
            if modes is not None and (u is None or v is None):
                add("Σ недоступна","",c,x,y)
                continue
            check(u is not None and v is not None, "Контроль требует чисел с обеих сторон")
        if c not in keys and (controls is None or c in controls) and u is not None and v is not None:
            add("Σ Δ" if abs(u-v)>(limit(c) if totals is None else Decimal(totals[c])) else "Σ OK","",c,u,v)
            out.deltas.append((c,"Σ",v-u))
    for k, left_rows, right_rows in groups(ra, rb, keys):
        label = json.dumps(k,ensure_ascii=False)
        if max(len(left_rows),len(right_rows))>1 or not complete_key(k):
            add("Неоднозначно",label,"№ записей",[i for i,_ in left_rows],[i for i,_ in right_rows])
        elif not left_rows or not right_rows:
            add("Удалено" if left_rows else "Добавлено",label,"",
                json.dumps(left_rows[0][1],ensure_ascii=False) if left_rows else "",
                json.dumps(right_rows[0][1],ensure_ascii=False) if right_rows else "")
        else:
            out.matched += 1
            changed = False
            for c in cols:
                x,y = left_rows[0][1][c],right_rows[0][1][c]
                try:
                    a1,b1=(x,y) if modes is None else (convert(x,mode(c,0)),convert(y,mode(c,1)))
                except ValueError:
                    add("Не сравнено",label,c,x,y)
                    continue
                if a1!=b1 and not (mode(c,0)!="text" and numeric(a1) and numeric(b1)
                                   and abs(Decimal(a1)-Decimal(b1))<=limit(c)):
                    changed = True
                    add("Изменено",label,c,x or "⟨пусто⟩",y or "⟨пусто⟩")
                    if mode(c,0) != "text" and numeric(a1) and numeric(b1):
                        out.deltas.append((c,label,Decimal(b1)-Decimal(a1)))
            out.changed_rows += int(changed)
    return out
