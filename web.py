import json
from share import summarize, summary_json
import io
import secrets
from collections import Counter
from pathlib import Path
from flask import Flask, Request, request, render_template, send_file
from werkzeug.serving import WSGIRequestHandler
from compare import compare
from readers import LIMIT, parse, numeric
from report import audit_zip
from profiles import validate, load_profile, reconcile, prepare_tables, project_table
from key_quality import measure
from readers import InputError, check

class MemoryRequest(Request):
    def _get_file_stream(self, *args, **kwargs):
        return io.BytesIO()


app = Flask(__name__)
app.request_class=MemoryRequest

app.config.update(MAX_CONTENT_LENGTH=2*LIMIT+65536, TRUSTED_HOSTS=["127.0.0.1"])
DEMO = {
    "before.csv": b"id,region,amount,code\n1,A,100.00,1\n1,B,20.00,\\N\n2,A,5.25,3\n2,A,6.75,4\n3,B,8.00,5\n",
    "after.csv": b"id,region,amount,code,new\n1,A,100.01,1,x\n1,B,22.00,X,x\n2,A,12.00,3,x\n4,B,6.00,5,x\n",
    "demo.json": json.dumps({
        "version": 1, "keys": ["id", "region"], "formats": {"amount": ["dot", "dot"], "code": ["text", "text"]},
        "cell": {"amount": "0.01"}, "sum": {"amount": "0.01"}, "ignore": [], "rename": {},
        "encoding": ["utf-8-sig", "utf-8-sig"], "sheet": [0, 0],
    }, sort_keys=True, indent=2).encode(),
}


@app.get("/sample/<name>")
def sample(name):
    """Serve only fixed synthetic inputs, independently of any active report."""
    if name not in DEMO:
        return "Неизвестный пример", 404
    return send_file(io.BytesIO(DEMO[name]), as_attachment=True, download_name=name,
                     mimetype="text/csv" if name.endswith(".csv") else "application/json")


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
    rows,summary,_,brief,settings=latest[token]
    matches=[r for r in rows if r[0]==kind] if kind else rows
    pages=max(1,(len(matches)+PAGE-1)//PAGE)
    page=max(1,min(page,pages))
    sample=matches[(page-1)*PAGE:page*PAGE]
    return render_template("index.html",report=token,summary=summary,count=len(rows),
        brief=brief,can_export=settings is not None,kind=kind,page=page,pages=pages,matched=len(matches),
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
    if "profile" in request.args:
        if set(request.args) != {"profile"} or request.args.getlist("profile") != ["1"]:
            return "Некорректный запрос", 400
        settings = latest[token][4]
        if settings is None:
            return "Профиль недоступен для этих полей.", 422
        return send_file(io.BytesIO(settings), as_attachment=True,
                         download_name="dataproof-profile.json", mimetype="application/json")
    if "share" in request.args:
        if set(request.args) != {"share"} or len(request.args.getlist("share")) != 1:
            return "Некорректный запрос", 400
        fmt = request.args["share"]
        brief = latest[token][3]
        if fmt == "json":
            body = summary_json(brief)
            mime = "application/json"
        elif fmt == "html":
            body = render_template("share.html", brief=brief)
            mime = "text/html"
        else:
            return "Неизвестный формат", 400
        return send_file(io.BytesIO(body.encode("utf-8")), as_attachment=True,
                         download_name=f"dataproof-summary.{fmt}", mimetype=mime)
    if "zip" in request.args:
        return send_file(io.BytesIO(latest[token][2]),as_attachment=True,
                         download_name="dataproof.zip",mimetype="application/zip")
    return display(token,request.args.get("kind",""),request.args.get("page",1,type=int))


@app.post("/key-quality")
def key_quality():
    try:
        files = uploads()
        if request.form.get("profile"):
            profile = load_profile(request.form["profile"].encode())
            tables = prepare_tables(files, profile)
            keys = profile["keys"]
        else:
            keys = request.form.getlist("key")
            tables = [
                parse(*file, int(request.form[str(i)]),
                      encoding=request.form.get(f"enc{i}", "utf-8-sig"),
                      sep=request.form.get(f"sep{i}", "auto"))
                for i, file in enumerate(files)
            ]
        return measure(*tables, keys)
    except (ValueError, KeyError):
        return "Проверьте ключ, листы, кодировки и настройки профиля.", 400


@app.post("/preview")
def preview():
    try:
        files = uploads()
        if "names" in request.form:
            return [parse(*f,names=True) for f in files]
        sides = []
        for i,f in enumerate(files):
            info = {}
            try:
                h, rows = parse(*f, int(request.form[str(i)]), encoding=request.form.get(f"enc{i}", "utf-8-sig"),
                                sep=request.form.get(f"sep{i}", "auto"), info=info)
            except InputError as exc:
                return ("После: " if i else "До: ") + str(exc), 400
            sides.append(dict(**info, headers=h, sample=rows[:4], count=len(rows),
                              numbers=[c for c in h if any(r[c] for r in rows)
                                       and all(not r[c] or numeric(r[c]) for r in rows)]))
        return sides
    except ValueError as exc:
        return str(exc),400


@app.route("/", methods=["GET","POST"])
def home():
    if request.method=="GET":
        return render_template("index.html")
    latest.clear()
    try:
        demo = "demo" in request.form
        files = [(DEMO[n], ".csv") for n in ("before.csv", "after.csv")] if demo else uploads()
        portable = True
        if demo or request.form.get("profile"):
            data = request.form.get("profile", "").encode() or DEMO["demo.json"]
            profile = load_profile(data)
            rows = reconcile(files, profile)
        else:
            indices = [int(request.form[str(i)]) for i in range(2)]
            keys = request.form.getlist("key")
            ignored = request.form.getlist("ignore")
            controls = {c: request.form["tol_"+c] for c in request.form.getlist("control")}
            encodings = [request.form.get(f"enc{i}", "utf-8-sig") for i in range(2)]
            totals = {c: request.form.get("sum_"+c, v) for c, v in controls.items()}
            seps = [request.form.get(f"sep{i}", "auto") if f[1] == ".csv" else "auto"
                    for i, f in enumerate(files)]
            tables = [parse(*f, i, encoding=e, sep=s) for f, i, e, s in zip(files, indices, encodings, seps)]
            common = set(tables[0][0]).intersection(tables[1][0])
            check(set(ignored) <= common, "Исключать можно только общие поля")
            fields = sorted(common - set(keys) - set(ignored))
            modes = [{c: request.form.get(f"fmt{i}_"+c, "dot" if c in controls else "text")
                      for c in fields} for i in range(2)]
            profile = dict(version=1, keys=keys, cell=controls, sum=totals, encoding=encodings,
                           sheet=indices, formats={c:[m[c] for m in modes] for c in fields},
                           ignore=ignored, rename={})
            if seps != ["auto", "auto"]:
                profile["delimiter"] = seps
            try:
                validate(profile)
            except InputError:
                if ignored:
                    raise
                portable = False
            if ignored:
                tables = [project_table(*table, {}, profile, set()) for table in tables]
            rows = compare(*tables, keys, "0", controls, modes, totals)
        summary=Counter(x[0] for x in rows)
        raw=audit_zip(files,profile,rows,portable)
        token=secrets.token_urlsafe(32)
        settings = None
        if portable:
            settings = json.dumps(profile, ensure_ascii=False, sort_keys=True, indent=2).encode()
            if len(settings) > 65536:
                settings = json.dumps(profile, ensure_ascii=False, separators=(",", ":")).encode()
                if len(settings) > 65536:
                    settings = None
        latest[token]=(rows,summary,raw,summarize(rows,len(profile["ignore"])),settings)
        return display(token)
    except ValueError as exc:
        return render_template("index.html",error=str(exc)),400


class PrivateHandler(WSGIRequestHandler):
    def log_request(self,*args,**kwargs):
        pass  # Keep report access tokens out of the console.


def run():
    app.run(host="127.0.0.1",port=18768,threaded=False,request_handler=PrivateHandler)
