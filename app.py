import secrets
import unicodedata
from flask import Request
from flask import send_file
from werkzeug.serving import WSGIRequestHandler
from formats import NULL, NUMBERS, DATES, convert
import base64
from datetime import date, datetime
from defusedxml.ElementTree import iterparse
import csv
import hashlib
import io
import json
import re
import zipfile
from collections import defaultdict, Counter
from decimal import Decimal, getcontext
from pathlib import Path

import openpyxl
from flask import Flask, request, render_template

class MemoryRequest(Request):
    def _get_file_stream(self, *args, **kwargs):
        return io.BytesIO()


app = Flask(__name__)
app.request_class=MemoryRequest
LIMIT = 6 * 1024**2
app.config.update(MAX_CONTENT_LENGTH=2*LIMIT+65536, TRUSTED_HOSTS=["127.0.0.1"])
DEMO = [b"id,region,amount,code\n1,A,100,1\n1,B,20,2\n2,A,5,3\n2,A,7,4\n3,B,8,5",
        b"id,region,amount,code,new\n1,A,100.01,1,x\n1,B,22,X,x\n2,A,12,3,x\n4,B,6,5,x"]


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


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
                        check(len(value)<=64 and numeric(value), "Проверьте точность или экспоненту XLSX")
                        result[node.get("r")] = value
                node.clear()
    return result


def parse(data, ext, index=0, names=False):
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
        s = data.decode("utf-8-sig")
        separators=[c for c in ",;\t" if c in io.StringIO(s).readline(8192)]
        check(len(separators)<=1,"Проверьте разделители заголовка CSV")
        delimiter=separators[0] if separators else ","
        return validate(csv.reader(io.StringIO(s, newline=""), delimiter=delimiter, strict=True))
    except Exception as exc:
        if type(exc) is ValueError and str(exc).startswith(("Формулы","Только","Слишком","Проверьте")):
            raise
        raise ValueError("Ошибка чтения CSV UTF-8 или XLSX") from None


def validate(rows, excel=False):
    h = [x.strip() for x in next(rows)]
    check(0 < len(h) <= 64 and all(h) and len(set(h)) == len(h)
          and all(len(x)<=100 and "," not in x and "\0" not in x for x in h),
          "Проверьте заголовки (уникальные, без запятых, до 64 полей)")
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
    return bool(re.fullmatch(r"[+-]?(?:0|[1-9][0-9]{0,23})(?:\.[0-9]{1,16})?", s))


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


def compare(a, b, keys, tol, controls=None, modes=None):
    getcontext().prec = 50
    check(numeric(tol) and Decimal(tol)>=0, "Укажите неотрицательный допуск через точку")
    ha, ra = a
    hb, rb = b
    check(keys and len(set(keys))==len(keys) and set(keys)<=set(ha)&set(hb),
          "Проверьте ключевые поля в обоих файлах")
    out = []
    size = 0
    def add(kind, key="", field="", old="", new=""):
        nonlocal size
        row=(kind,key,field,str(old),str(new))
        size+=sum(len(v.encode()) for v in row)+20
        check(len(out)<160000 and size<=12*1024**2,"Превышен лимит отчёта (160 000 записей или оценка 12 МиБ). Разделите выгрузки.")
        out.append(row)
    add("Строки", "", "", len(ra),len(rb))
    cols = sorted((set(ha)&set(hb))-set(keys))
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
            add("Σ Δ" if abs(u-v)>limit(c) else "Σ OK","",c,u,v)
    def group(rows):
        d = defaultdict(list)
        for i,r in enumerate(rows,2):
            d[tuple(r[k] for k in keys)].append((i,r))
        return d
    left,right = group(ra),group(rb)
    for k in sorted(left.keys()|right.keys()):
        l,r = left[k],right[k]
        label = json.dumps(k,ensure_ascii=False)
        if max(len(l),len(r))>1 or not all(s.strip() and s!=NULL for s in k):
            add("Неоднозначно",label,"№ записей",[i for i,_ in l],[i for i,_ in r])
        elif not l or not r:
            add("Удалено" if l else "Добавлено",label,"",
                json.dumps(l[0][1],ensure_ascii=False) if l else "",
                json.dumps(r[0][1],ensure_ascii=False) if r else "")
        else:
            for c in cols:
                x,y = l[0][1][c],r[0][1][c]
                try:
                    a1,b1=(x,y) if modes is None else (convert(x,mode(c,0)),convert(y,mode(c,1)))
                except ValueError:
                    add("Не сравнено",label,c,x,y)
                    continue
                if a1!=b1 and not (mode(c,0)!="text" and numeric(a1) and numeric(b1)
                                   and abs(Decimal(a1)-Decimal(b1))<=limit(c)):
                    add("Изменено",label,c,x or "⟨пусто⟩",y or "⟨пусто⟩")
    return out


def safe_field(v):
    first=next((c for c in v if not c.isspace() and unicodedata.category(c) not in {"Cc","Cf"}),"")
    if v.startswith(("\t","\r","\n")) or first in tuple("=+-@＝＋－＠"):
        return "'"+v
    return v


def export(rows, compact=False):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf,quoting=csv.QUOTE_ALL)
    for row in rows:
        writer.writerow([safe_field(v) for v in row])
    raw=buf.getvalue().encode("utf-8-sig")
    if compact:
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr(zipfile.ZipInfo("audit.csv"),raw,compress_type=zipfile.ZIP_DEFLATED)
        return archive.getvalue()
    return base64.b64encode(raw).decode()


def uploads():
    return [(f.stream.read(LIMIT+1),Path(f.filename).suffix.lower())
            for f in (request.files["before"],request.files["after"])]


HOST="127.0.0.1:18768"
latest={}
PAGE=50


@app.before_request
def origin():
    if request.host!=HOST or request.headers.get("Origin","http://"+HOST)!="http://"+HOST:
        return "Forbidden",403
    if request.method=="POST" and not request.headers.get("Origin"):
        return "Forbidden",403
    if request.headers.get("Sec-Fetch-Site") in ("cross-site","same-site"):
        return "Forbidden",403


@app.after_request
def private(response):
    response.headers.update({"Cache-Control":"no-store","Referrer-Policy":"same-origin",
        "X-Content-Type-Options":"nosniff",
        "Content-Security-Policy":"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
    return response


@app.errorhandler(413)
def oversized(_):
    return "Превышен лимит загрузки. CSV до 6 МиБ, XLSX до 2 МиБ.",413


def display(token,kind="",page=1):
    rows,summary,_=latest[token]
    matches=[r for r in rows if r[0]==kind] if kind else rows
    pages=max(1,(len(matches)+PAGE-1)//PAGE)
    page=max(1,min(page,pages))
    sample=matches[(page-1)*PAGE:page*PAGE]
    return render_template("index.html",report=token,summary=summary,count=len(rows),
        source=rows[0],kind=kind,page=page,pages=pages,matched=len(matches),
        rows=[[v if len(v)<=300 else v[:300]+"…" for v in r] for r in sample])


@app.post("/clear")
def clear():
    latest.clear()
    return "",204


@app.post("/audit")
def audit():
    token=request.headers.get("X-DataProof","")
    if token not in latest:
        return "Отчёт заменён или сервер перезапущен. Повторите сверку.",410
    if "zip" in request.args:
        return send_file(io.BytesIO(latest[token][2]),as_attachment=True,
                         download_name="dataproof.zip",mimetype="application/zip")
    return display(token,request.args.get("kind",""),request.args.get("page",1,type=int))


@app.post("/preview")
def preview():
    try:
        files = uploads()
        if "names" in request.form:
            return [parse(*f,names=True) for f in files]
        sides = []
        for i,f in enumerate(files):
            h,rows = parse(*f,int(request.form[str(i)]))
            sides.append(dict(headers=h, sample=rows[:4], count=len(rows),
                              numbers=[c for c in h if any(r[c] for r in rows)
                                       and all(not r[c] or numeric(r[c]) for r in rows)]))
        return sides
    except ValueError as exc:
        return str(exc),400


@app.route("/", methods=["GET","POST"])
def home():
    if request.method=="GET":
        return render_template("index.html")
    try:
        if "demo" in request.form:
            files = [(d,".csv") for d in DEMO]
            keys,controls,indices = ["id","region"],{"amount":"0.01"},[0,0]
        else:
            files = uploads()
            indices = [int(request.form[str(i)]) for i in range(2)]
            keys = request.form.getlist("key")
            controls = {c:request.form["tol_"+c] for c in request.form.getlist("control")}
        tables=[parse(*f,i) for f,i in zip(files,indices)]
        fields=sorted(set(tables[0][0]).intersection(tables[1][0])-set(keys))
        modes=[{c:request.form.get(f"fmt{i}_"+c,"dot" if c in controls else "text")
                for c in fields} for i in range(2)]
        rows = compare(*tables,keys,"0",controls,modes)
        tol = json.dumps(controls,ensure_ascii=False,sort_keys=True)
        meta = [("DataProof v5",", ".join(keys),tol,*[hashlib.sha256(d).hexdigest() for d,_ in files]),
                ("Лист №","","",*[str(i+1) for i in indices])]
        summary=Counter(x[0] for x in rows)
        meta += [("Формат","",c,modes[0][c],modes[1][c]) for c in fields]
        meta += [("NULL",NULL,"Пусто","⟨пусто⟩",""),*(("Итого",k,str(v),"","") for k,v in summary.items())]
        raw=export([("Версия","Ключ","Допуск","SHA256 до","SHA256 после"),*meta,
                    ("Проверка","Ключ","Поле","До","После"),*rows],compact=True)
        token=secrets.token_urlsafe(32)
        latest.clear()
        latest[token]=(rows,summary,raw)
        return display(token)
    except ValueError as exc:
        return render_template("index.html",error=str(exc)),400


class PrivateHandler(WSGIRequestHandler):
    def log_request(self,*args,**kwargs):
        pass  # Keep report access tokens out of the console.


if __name__=="__main__":
    app.run(host="127.0.0.1",port=18768,threaded=False,request_handler=PrivateHandler)
