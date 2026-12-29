"""Synthetic extracts only. Never overwrite an existing file."""
import io

from pathlib import Path
import openpyxl


def source(n, after, excel=False):
    def rows():
        yield ["id","region","amount","day","note","currency","team","batch"]
        for i in range(n):
            yield [str(i),"North",f"1 234,{10+after}","29.02.2024",
                   "review" if after else "open","RUB",str(i%10),"2024Q1"]
    if not excel:
        return "".join(";".join(r)+"\n" for r in rows()).encode()
    book=openpyxl.Workbook(write_only=True)
    sheet=book.create_sheet()
    for row in rows():
        sheet.append(row)
    buf=io.BytesIO()
    book.save(buf)
    return buf.getvalue()


if __name__=="__main__":
    root=Path("pilot-data")
    root.mkdir(exist_ok=True)
    for after,name in enumerate(("before","after")):
        with (root/(name+".csv")).open("xb") as f:
            f.write(source(50000,after))
