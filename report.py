import json
import hashlib
from collections import Counter
import base64
import csv
import io
import unicodedata
import zipfile
from readers import numeric


def safe_field(v):
    if numeric(v) and v.startswith("-"):
        return v
    first=next((c for c in v if not c.isspace() and unicodedata.category(c) not in {"Cc","Cf"}),"")
    if v.startswith(("\t","\r","\n")) or first in tuple("=+-@＝＋－＠"):
        return "'"+v
    return v


def export(rows, compact=False, profile=None):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf,quoting=csv.QUOTE_ALL)
    for row in rows:
        writer.writerow([safe_field(v) for v in row])
    raw=buf.getvalue().encode("utf-8-sig")
    if compact:
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr(zipfile.ZipInfo("audit.csv"),raw,compress_type=zipfile.ZIP_DEFLATED)
            if profile is not None:
                z.writestr(zipfile.ZipInfo("profile.json"), json.dumps(profile,ensure_ascii=False,sort_keys=True,indent=2).encode())
        return archive.getvalue()
    return base64.b64encode(raw).decode()



def audit_zip(files, profile, rows, portable=True, *, hashes=None):
    if hashes is None:
        hashes = [hashlib.sha256(d).hexdigest() for d, _ in files]
    p = profile
    settings = json.dumps({"cell":p["cell"], "sum":p["sum"], "encoding":p["encoding"]},
                          ensure_ascii=False, sort_keys=True)
    meta = [("Версия","Ключ","Допуск","SHA256 до","SHA256 после"),
            ("DataProof",", ".join(p["keys"]),settings,*hashes),
            ("Лист №","","",*[str(i+1) for i in p["sheet"]])]
    meta.extend(("Формат","",c,*pair) for c,pair in sorted(p["formats"].items()))
    meta.append(("NULL",r"\N","Пусто","⟨пусто⟩",""))
    meta.extend(("Итого",k,str(v),"","") for k,v in Counter(r[0] for r in rows).items())
    counts = Counter()
    for col,key,delta in sorted(rows.deltas,key=lambda r:(r[0],-abs(r[2]),r[1])):
        if key != "Σ":
            counts[col] += 1
            if counts[col] > 5:
                continue
        meta.append(("Δ суммы" if key=="Σ" else "Топ Δ",key,col,"после − до",format(delta,"f")))
    return export([*meta, ("Проверка","Ключ","Поле","До","После"), *rows],
                  compact=True, profile=p if portable else None)
