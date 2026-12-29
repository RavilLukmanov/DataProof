import io
import secrets
from collections import Counter
from pathlib import Path
from flask import Flask, Request, request, render_template, send_file
from werkzeug.serving import WSGIRequestHandler
from compare import compare
from readers import LIMIT, parse, numeric
from report import audit_zip
from profiles import validate, load_profile, reconcile
from readers import InputError

class MemoryRequest(Request):
    def _get_file_stream(self, *args, **kwargs):
        return io.BytesIO()


app = Flask(__name__)
app.request_class=MemoryRequest

app.config.update(MAX_CONTENT_LENGTH=2*LIMIT+65536, TRUSTED_HOSTS=["127.0.0.1"])
DEMO = [b"id,region,amount,code\n1,A,100,1\n1,B,20,2\n2,A,5,3\n2,A,7,4\n3,B,8,5",
        b"id,region,amount,code,new\n1,A,100.01,1,x\n1,B,22,X,x\n2,A,12,3,x\n4,B,6,5,x"]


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
            h,rows = parse(*f,int(request.form[str(i)]),encoding=request.form.get(f"enc{i}","utf-8-sig"))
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
        encodings=[request.form.get(f"enc{i}","utf-8-sig") for i in range(2)]
        totals={c:request.form.get("sum_"+c,v) for c,v in controls.items()}
        portable = True
        if request.form.get("profile"):
            profile = load_profile(request.form["profile"].encode())
            rows = reconcile(files,profile)
        else:
            tables=[parse(*f,i,encoding=e) for f,i,e in zip(files,indices,encodings)]
            fields=sorted(set(tables[0][0]).intersection(tables[1][0])-set(keys))
            modes=[{c:request.form.get(f"fmt{i}_"+c,"dot" if c in controls else "text")
                    for c in fields} for i in range(2)]
            rows = compare(*tables,keys,"0",controls,modes,totals)
            profile = dict(version=1, keys=keys, cell=controls, sum=totals, encoding=encodings,
                           sheet=indices, formats={c:[m[c] for m in modes] for c in fields},
                           ignore=[],rename={})
            try:
                validate(profile)
            except InputError:
                portable = False
        summary=Counter(x[0] for x in rows)
        raw=audit_zip(files,profile,rows,portable)
        token=secrets.token_urlsafe(32)
        latest.clear()
        latest[token]=(rows,summary,raw)
        return display(token)
    except ValueError as exc:
        return render_template("index.html",error=str(exc)),400


class PrivateHandler(WSGIRequestHandler):
    def log_request(self,*args,**kwargs):
        pass  # Keep report access tokens out of the console.


def run():
    app.run(host="127.0.0.1",port=18768,threaded=False,request_handler=PrivateHandler)
