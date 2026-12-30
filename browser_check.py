import json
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
sheet.append([1,10,"secret_marker",datetime.date(2026,1,2)])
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
    assert "XLSX · лист Данные" in page.inner_text("#samples")
    for field,mode in (("fmt0_amount","dot"),("fmt1_amount","comma"),("fmt0_day","iso"),("fmt1_day","dmy")):
        page.locator(f'[name={field}]').select_option(mode)
    page.check('[name=control][value=amount]')
    assert page.is_disabled('[name=ignore][value=id]')
    assert not page.locator('[name=ignore]:checked').count()
    page.check('[name=ignore][value=amount]')
    assert page.is_disabled('[name=key][value=amount]')
    assert page.is_disabled('[name=control][value=amount]')
    assert not page.is_checked('[name=control][value=amount]')
    assert page.is_disabled('[name=tol_amount]') and page.is_disabled('[name=sum_amount]')
    page.uncheck('[name=ignore][value=amount]')
    page.check('[name=control][value=amount]')
    page.fill('[name=tol_amount]',"0.01")
    page.fill('[name=sum_amount]',"0,01")
    page.click("#run")
    page.locator("#results").wait_for()
    assert page.get_by_role("link",name="Показать ошибки формата").is_visible()
    assert page.is_checked('[name=key][value=id]')
    assert page.input_value('[name=tol_amount]')=="0.01"
    page.fill('[name=tol_amount]',"0,01")
    assert not page.locator("#results").count()
    page.click("#run")
    page.locator("#results .brief").wait_for()
    for fmt in ("html", "json"):
        with page.expect_download() as event:
            page.click(f'a[download="dataproof-summary.{fmt}"]')
        assert event.value.suggested_filename == f"dataproof-summary.{fmt}"
        content = event.value.path().read_text(encoding="utf-8")
        assert "Сверка неполная" in content
        assert all(v not in content for v in ("amount", "secret_marker", "=1+1", "10,01"))
        if fmt == "json":
            assert json.loads(content)["Сверка"]["Строк после"] == 3
        else:
            view = browser.new_page()
            view.set_content(content)
            assert view.locator(".brief").is_visible()
            assert view.locator("script,a,form").count() == 0
            view.close()
    page.locator(".private-export summary").click()
    with page.expect_download() as event:
        page.click('a[download="dataproof.zip"]')
    with zipfile.ZipFile(event.value.path()) as archive:
        profile=archive.read("profile.json").decode()
        rows=list(csv.reader(io.StringIO(archive.read("audit.csv").decode("utf-8-sig"))))
    assert any(r[0]=="Формат" and r[3:]==["dot","comma"] for r in rows)
    assert len(rows[1][-1])==64 and any(r[0]=="Итого" for r in rows)
    print([r[0] for r in rows])
    assert rows[2][-2:]==["2","1"]
    assert any(r[-2:]==["secret_marker","'=1+1"] for r in rows)
    assert {"Σ OK","Тип","Схема","Неоднозначно","Формат не распознан"} <= {r[0] for r in rows}
    assert not any(r[0]=="Изменено" and r[2] in ("day","amount") for r in rows)
    page.check('[name=ignore][value=note]')
    assert not page.locator("#results").count()
    page.click("#run")
    page.locator("#results").wait_for()
    assert "Исключённые поля" in page.inner_text("#results")
    assert "снимите «Исключить»" in page.inner_text("#next-steps")
    assert page.is_checked('[name=ignore][value=note]')
    page.locator(".private-export summary").click()
    with page.expect_download() as event:
        page.click('a[download="dataproof.zip"]')
    with zipfile.ZipFile(event.value.path()) as archive:
        ignored_profile=archive.read("profile.json").decode()
        assert json.loads(ignored_profile)["ignore"]==["note"]
        assert b"secret_marker" not in archive.read("audit.csv")
    with page.expect_download() as event:
        page.click('a[download="dataproof-profile.json"]')
    assert event.value.suggested_filename == "dataproof-profile.json"
    direct = event.value.path().read_bytes()
    assert direct == ignored_profile.encode() and b"secret_marker" not in direct
    page.locator("form summary").click()
    page.fill("[name=profile]",profile)
    page.click("#run")
    page.locator("#results").wait_for()
    assert "Σ OK" in page.inner_text("#results")
    assert page.is_visible("#profile-note") and page.is_disabled('[name=ignore][value=note]')
    assert "Исключённые поля" not in page.inner_text("#results")
    page.fill("[name=profile]","")
    assert page.is_checked('[name=ignore][value=note]') and page.is_enabled('[name=ignore][value=note]')
    page.uncheck('[name=ignore][value=note]')
    def pick_profile(content):
        page.set_input_files("#profile-file", dict(name="local.json", mimeType="application/json", buffer=content))
    for invalid, message in [(b"{","Не удалось прочитать"), (b"x"*65537,"Файл больше"),
                             (b"{}","не прошёл проверку")]:
        page.fill("[name=profile]",profile)
        pick_profile(invalid)
        page.locator("#profile-status").filter(has_text=message).wait_for()
        assert not page.input_value("[name=profile]") and not page.locator("#results").count()
        assert not page.is_visible("#profile-note")
    pick_profile(direct)
    page.get_by_text("Профиль проверен и применён.",exact=True).wait_for()
    assert json.loads(page.input_value("[name=profile]")) == json.loads(ignored_profile)
    print("Standalone profile matches ZIP, malformed/oversized input rejected, file reloaded")
    page.click("#run")
    page.locator("#results").wait_for()
    assert "Исключённые поля" in page.inner_text("#results")
    page.click("#clear")
    assert not page.locator("[name=ignore]").count() and not page.is_visible("#profile-note")
    print("Manual exclusions, controls, export, profile precedence and reset OK")
    from pilot import source
    page.set_default_timeout(30000)
    page.goto("http://127.0.0.1:18768/")
    for i,name in enumerate(("before","after")):
        page.locator(f'[name={name}]').set_input_files(dict(name=name+".csv",mimeType="text/csv",buffer=source(50000,i)))
    page.click("#preview")
    page.check('[name=key][value=id]')
    page.get_by_text("Совпало один к одному: 50000",exact=True).wait_for()
    assert page.locator('[data-metric="unique"] td').all_text_contents()==["50000","50000"]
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
    assert page.locator("#evidence-title:focus").count()==1
    page.keyboard.press("Tab")
    assert page.locator("#back-explanation:focus").count()==1
    page.keyboard.press("Space")
    assert page.locator("#jump-evidence:focus").count()==1
    page.keyboard.press("Enter")
    assert page.locator("#evidence-title:focus").count()==1
    assert "Страница 2 из 2000" in page.inner_text("#evidence-title")
    assert page.input_value("[name=kind]")=="Изменено"
    page.locator(".private-export summary").click()
    with page.expect_download() as event:
        page.click('a[download="dataproof.zip"]')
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
    note = page.get_by_role("note", name="Почему проверки сумм прошли, а строки различаются?")
    assert note.is_visible() and "компенсировать" in note.inner_text()
    jump = page.get_by_role("button", name="Перейти к таблице")
    jump.focus()
    page.keyboard.press("Enter")
    assert page.locator("#evidence-title:focus").count()==1
    assert page.get_by_role("table", name="Все проверки").is_visible()
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    assert page.locator("#jump-evidence:focus").count()==1
    assert page.url.endswith("18768/")
    for text,kind in [("Показать неоднозначные группы","Неоднозначно"),
                      ("Показать различия схемы","Схема")]:
        shortcut = page.get_by_role("link",name=text)
        shortcut.focus()
        page.keyboard.press("Enter")
        page.locator("#evidence-title:focus").filter(has_text=kind).wait_for()
        assert page.input_value("[name=kind]")==kind
        assert page.locator("#evidence-table td").first.inner_text()==kind
        assert page.url.endswith("18768/")
    print("Keyboard jump, return, incomplete-result shortcuts and filtered page preservation OK")
    with page.expect_download() as event:
        page.click('a[download="dataproof-summary.html"]')
    assert note.inner_text().splitlines()[0] in event.value.path().read_text(encoding="utf-8")
    page.click("#clear")
    page.get_by_text("Отчёт и выбранные файлы очищены").wait_for()
    print("Clear, reload, reopen and final clear OK")
    page.click("#sample summary")
    sample = {}
    for filename in ("before.csv", "after.csv", "demo.json"):
        with page.expect_download() as event:
            page.click(f'#sample a[href="/sample/{filename}"]')
        assert event.value.suggested_filename == filename
        sample[filename] = event.value.path().read_bytes()
    for side in ("before","after"):
        filename = side + ".csv"
        page.locator(f'[name={side}]').set_input_files(
            dict(name=filename, mimeType="text/csv", buffer=sample[filename]))
    page.click("#preview")
    page.locator("form summary").click()
    pick_profile(sample["demo.json"])
    page.get_by_text("Профиль проверен и применён.",exact=True).wait_for()
    page.click("#run")
    with page.expect_download() as event:
        page.click('a[download="dataproof-summary.json"]')
    result = json.loads(event.value.path().read_bytes())
    assert result["Сверка"]["Сопоставлено пар"] == 2
    assert result["Сверка"]["Изменено ячеек"] == 2
    assert result["Проверки сумм"]["Пройдены"] == 1
    page.click("#clear")
    page.get_by_text("Отчёт и выбранные файлы очищены").wait_for()
    print("Downloaded sample replayed in Chrome")
    # Hold one real response past a newer selection even if the browser aborts it.
    page.goto("http://127.0.0.1:18768/")
    fixture=b"id,part\n01,A\n01,B\n1,A\n"
    for name in ("before","after"):
        page.locator(f'[name={name}]').set_input_files(dict(name=name+".csv",mimeType="text/csv",buffer=fixture))
    page.click("#preview")
    page.locator('[name=key][value=id]').wait_for()
    page.evaluate("""() => {
      const real = window.fetch
      window.fetch = async (url, options) => {
        if (url !== '/key-quality') return real(url, options)
        window.fetch = real
        const res = await real(url, {...options,signal:undefined})
        await new Promise(resolve => {window.releaseQuality=resolve; document.body.dataset.held='yes'})
        return res
      }
    }""")
    page.check('[name=key][value=id]')
    page.locator('body[data-held=yes]').wait_for()
    page.check('[name=key][value=part]')
    page.get_by_text("Совпало один к одному: 3",exact=True).wait_for()
    page.evaluate("async () => { window.releaseQuality(); await new Promise(r=>setTimeout(r,150)) }")
    assert page.locator('[data-metric=matched]').inner_text().endswith(": 3")
    page.uncheck('[name=key][value=part]')
    page.get_by_text("Совпало один к одному: 1",exact=True).wait_for()
    assert page.locator('[data-metric=duplicate_rows] td').all_text_contents()==["2","2"]
    page.uncheck('[name=key][value=id]')
    assert not page.locator('#quality table').count()
    page.check('[name=key][value=id]')
    page.check('[name=ignore][value=part]')
    page.select_option('[name=enc0]',"cp1251")
    assert not page.locator('[name=ignore]').count()
    page.click("#preview")
    page.locator('[name=ignore][value=part]').wait_for()
    assert not page.is_checked('[name=ignore][value=part]')
    assert not page.locator('#quality table').count()
    print("Large coverage, stale response, composite keys and encoding reset OK")
    page.goto("http://127.0.0.1:18768/")
    for name in ("before", "after"):
        page.set_input_files(f"[name={name}]", dict(name="ru.csv", mimeType="text/csv",
                             buffer="id;город\n01;Орёл".encode("cp1251")))
    page.click("#preview")
    page.get_by_text("До: Ошибка").wait_for()
    for i in range(2):
        page.select_option(f"[name=enc{i}]", "cp1251")
    page.click("#preview")
    page.locator("#samples").get_by_text("точка с запятой (авто)").first.wait_for()
    page.select_option("[name=sep0]", "semicolon")
    assert not page.inner_text("#samples")
    page.click("#preview")
    page.check("[name=key][value=id]")
    assert "Windows-1251 · точка с запятой (вручную)" in page.inner_text("#samples")
    assert "Орёл" in page.inner_text("#samples")
    page.click("#run")
    page.locator("#results").wait_for()
    print("Russian CSV import and override OK")
    browser.close()
