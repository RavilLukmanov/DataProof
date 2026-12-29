import zipfile
"""Run against the local server with Playwright and installed Chrome."""
import csv
import io
import datetime
import openpyxl
from playwright.sync_api import sync_playwright

book=openpyxl.Workbook()
book.active.append(["skip"])
sheet=book.create_sheet("Данные")
sheet.append(["id","amount","note","day"])
sheet.append([1,10,"safe",datetime.date(2026,1,2)])
sheet.append([2,0,"",datetime.date(2026,1,2)])
buf=io.BytesIO()
book.save(buf)
data=b"id,amount,note,day,new\n1,\"10,01\",=1+1,02.01.2026,x\n2,,a,01/02/2026,x\n2,0,b,2026-01-02,x"
with sync_playwright() as p:
    browser=p.chromium.launch(channel="chrome",headless=True)
    page=browser.new_page()
    page.set_default_timeout(5000)
    page.on("pageerror",lambda e:print(e))
    page.goto("http://127.0.0.1:18768/")
    for name,filename,content in [("before","a.xlsx",buf.getvalue()),("after","b.csv",data)]:
        page.locator(f'[name={name}]').set_input_files(dict(name=filename,mimeType="application/octet-stream",buffer=content))
    page.click("#preview")
    page.locator("#sheets select").first.select_option(label="Данные")
    page.check('[name=key][value=id]')
    for field,mode in (("fmt0_amount","dot"),("fmt1_amount","comma"),("fmt0_day","iso"),("fmt1_day","dmy")):
        page.locator(f'[name={field}]').select_option(mode)
    page.check('[name=control][value=amount]')
    page.fill('[name=tol_amount]',"0.01")
    page.fill('[name=sum_amount]',"0,01")
    page.click("#run")
    page.locator("#results").wait_for()
    assert page.is_checked('[name=key][value=id]')
    assert page.input_value('[name=tol_amount]')=="0.01"
    page.fill('[name=tol_amount]',"0,01")
    assert not page.locator("#results").count()
    page.click("#run")
    with page.expect_download() as event:
        page.click("a[download]")
    with zipfile.ZipFile(event.value.path()) as archive:
        profile=archive.read("profile.json").decode()
        rows=list(csv.reader(io.StringIO(archive.read("audit.csv").decode("utf-8-sig"))))
    assert any(r[0]=="Формат" and r[3:]==["dot","comma"] for r in rows)
    assert len(rows[1][-1])==64 and any(r[0]=="Итого" for r in rows)
    print([r[0] for r in rows])
    assert rows[2][-2:]==["2","1"]
    assert any(r[-2:]==["safe","'=1+1"] for r in rows)
    assert {"Σ OK","Тип","Схема","Неоднозначно","Формат не распознан"} <= {r[0] for r in rows}
    assert not any(r[0]=="Изменено" and r[2] in ("day","amount") for r in rows)
    page.locator("summary").click()
    page.fill("[name=profile]",profile)
    page.click("#run")
    page.locator("#results").wait_for()
    assert "Σ OK" in page.inner_text("#results")
    from pilot import source
    page.set_default_timeout(30000)
    page.goto("http://127.0.0.1:18768/")
    for i,name in enumerate(("before","after")):
        page.locator(f'[name={name}]').set_input_files(dict(name=name+".csv",mimeType="text/csv",buffer=source(50000,i)))
    page.click("#preview")
    page.check('[name=key][value=id]')
    for i in range(2):
        page.locator(f'[name=fmt{i}_amount]').select_option("ru")
        page.locator(f'[name=fmt{i}_day]').select_option("dmy")
    page.check('[name=control][value=amount]')
    page.click("#run")
    page.locator('[name=kind]').select_option("Изменено")
    page.get_by_text("Показать",exact=True).click()
    page.get_by_text("Далее",exact=True).click()
    page.get_by_text("Страница 2 из 2000",exact=False).wait_for()
    assert page.locator("#results table tr").count()==51
    with page.expect_download() as event:
        page.click("a[download]")
    with zipfile.ZipFile(event.value.path()) as archive:
        assert archive.namelist()==["audit.csv","profile.json"]
        with archive.open("audit.csv") as f:
            counts=__import__("collections").Counter(r[0] for r in csv.reader(io.TextIOWrapper(f,encoding="utf-8-sig")))
        assert counts["Изменено"]==100000 and counts["Σ Δ"]==1
        print("Chrome: 50000 rows per side, filtered page 2, full ZIP confirmed")
    assert page.url.endswith("18768/")
    page.click("#clear")
    page.get_by_text("Отчёт и выбранные файлы очищены").wait_for()
    assert not page.locator("#results").count()
    page.reload()
    assert not page.locator("#results").count()
    page.click("[name=demo]")
    page.locator("#results").wait_for()
    page.click("#clear")
    page.get_by_text("Отчёт и выбранные файлы очищены").wait_for()
    print("Clear, reload, reopen and final clear OK")
    browser.close()
