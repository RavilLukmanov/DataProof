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


