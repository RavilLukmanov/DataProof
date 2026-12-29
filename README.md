# DataProof

[English](#english) · [MIT](LICENSE)

Сверка CSV и XLSX после изменения отчёта. DataProof сравнивает выгрузки по составному ключу, показывает конкретные изменения и проверяет суммы. SQL не выполняется. Интерфейс на русском.

## Быстрый старт

В корне проекта с Python 3.12+ на macOS или Linux выполните следующие команды. Для первой установки нужен доступ к пакетам.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Откройте [локальную страницу](http://127.0.0.1:18768/) и нажмите **Запустить демо**. Для ключа id + region сумма меняется всего на 0,01 и укладывается в допуск. Но для 1,B сумма выросла с 20 до 22. Выберите «Неоднозначно», чтобы увидеть номера записей с повторным ключом 2,A. Такие группы исключены из построчного сравнения, в общую сумму входят все строки.

Для своих файлов выберите «Предпросмотр», листы, общие поля ключа и форматы каждой стороны. Текст сравнивается буквально. Для чисел выберите образец разделителей, при необходимости включите контроль суммы и укажите абсолютный допуск через точку. Для дат доступны ГГГГ-ММ-ДД, ДД.ММ.ГГГГ и ММ/ДД/ГГГГ. Маркер \N означает NULL. Пустая ячейка и ноль отличаются от NULL. Ошибки формата отображаются отдельно.

**Приватность.** После установки приложение работает локально без телеметрии. Используйте доверенные файлы на личном компьютере. Нажмите «Очистить отчёт и файлы», затем Ctrl+C в терминале. Обновление страницы не удаляет последний отчёт из памяти сервера. ZIP не зашифрован и содержит значения из выгрузок. Импортируйте audit.csv как текст для сохранения ведущих нулей и длинных чисел. Полученные копии удаляйте отдельно.

## English

Compare two exported reports by composite key. See before/after values, schema drift, ambiguous keys and Decimal-based controls. The UI is in Russian. No database access or SQL execution.

Run the three commands above, open [localhost](http://127.0.0.1:18768/) and select **Запустить демо** (run demo). The synthetic fixture in app.py shows why totals alone can mislead. The total moves by 0.01 within tolerance while 1,B changes from 20 to 22. The duplicate group 2,A appears under **Неоднозначно** with record numbers. Ambiguous keys never produce a many-to-many join. Totals include duplicates.

For a larger synthetic pair, run `.venv/bin/python pilot.py` once. Select both files from pilot-data, click **Предпросмотр** (preview), select id as key and set amount to 1 234,56 on both sides. Enable its sum control with zero tolerance. Set day to ДД.ММ.ГГГГ and click **Сравнить** (compare). Expect 100,000 changed cells and a total difference of 500. The ZIP includes settings, source hashes and full evidence even when filtered.

### Windows PowerShell · CPython 3.12 x64

Windows has not been verified locally. The source snapshot includes no wheels. Run from the project root with Python Launcher and pip installed. The lock includes the Windows MarkupSafe hash.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r windows.lock
.\.venv\Scripts\python.exe -m unittest
.\.venv\Scripts\python.exe app.py
```

For an offline Windows install, prepare packages on a connected matching Windows machine with `py -3.12 -m pip download --only-binary=:all: --require-hashes -r windows.lock -d wheels`. Transfer that directory privately and add `--no-index --find-links=wheels` to the install command. Do not commit wheels or extracts.

### Limits / Ограничения

| Format | MiB | Rows / Строки | Cells / Ячейки |
|---|---:|---:|---:|
| CSV UTF-8 | 6 | 50,000 | 400,000 |
| XLSX | 2 | 15,000 | 250,000 |

64 columns, 1,024 characters per field. XLSX has additional compression checks and a 12 MiB unpacked limit. Formulas and errors on the selected sheet are rejected. Reports stop at 160,000 entries or an estimated 12 MiB. The UI shows 50 entries per page and shortens long values. Keys are literal text. Missing rows, blanks, zero and the reserved NULL marker \N are distinct.

Single-user loopback server only. No telemetry or runtime internet required. Uploaded files are processed in memory. The latest report remains until replaced, cleared (**Очистить отчёт и файлы**) or stopped with Ctrl+C. Clearing does not erase downloaded copies or guarantee physical memory erasure. Treat the unencrypted ZIP as sensitive and import CSV fields as text. Never post private extracts or reports in issues.

Run `python -m unittest discover -v` inside the environment. The optional browser_check.py requires Playwright, Chrome and a running disposable instance. It replaces and clears the current report.
