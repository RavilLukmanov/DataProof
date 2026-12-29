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
| CSV UTF-8, CP1251 | 6 | 50,000 | 400,000 |
| XLSX | 2 | 15,000 | 250,000 |

64 columns, 1,024 characters per field. XLSX has additional compression checks and a 12 MiB unpacked limit. Formulas and errors on the selected sheet are rejected. Reports stop at 160,000 entries or an estimated 12 MiB. The UI shows 50 entries per page and shortens long values. Keys are literal text. Missing rows, blanks, zero and the reserved NULL marker \N are distinct.

Single-user loopback server only. No telemetry or runtime internet required. Uploaded files are processed in memory. The latest report remains until replaced, cleared (**Очистить отчёт и файлы**) or stopped with Ctrl+C. Clearing does not erase downloaded copies or guarantee physical memory erasure. Treat the unencrypted ZIP as sensitive and import CSV fields as text. Never post private extracts or reports in issues.

Run `python -m unittest discover -v` inside the environment. The optional browser_check.py requires Playwright, Chrome and a running disposable instance. It replaces and clears the current report.

## Профиль и автоматизация

Выберите кодировку каждого CSV (UTF-8 с BOM или без него, либо Windows-1251) перед предпросмотром. Пустые физические строки в конце допустимы. Строка из разделителей остаётся записью. После сравнения можно менять параметры без повторной загрузки. Изменение настройки скрывает старый результат. «Очистить отчёт и файлы» сбрасывает форму и отчёт.

Допуск ячейки применяется к однозначно сопоставленной паре. Допуск суммы применяется отдельно ко всем числовым значениям, включая дубли и несопоставленные строки. Равенство на границе допуска допустимо. Например, два изменения по 0,01 проходят допуск ячейки 0,01, но дают разницу суммы 0,02. Допуски задаются без разделителей тысяч. Вместо неоднозначного 1,234 используйте 1.234. Числовые дроби XLSX в числовом режиме округляются до 15 значащих цифр. Ключи и текст сохраняют исходное представление. Точные десятичные значения передавайте в CSV, Excel может потерять точность ещё при сохранении.

Для повторного запуска вставьте содержимое profile.json из ZIP в раздел «Профиль JSON» после предпросмотра. Профиль имеет приоритет перед всей формой. Очищайте это поле для ручной настройки. В example.json приведён пример для pilot.py. Переименование задаётся от имени колонки «после» к имени «до», исключения применяются затем. Номера листов начинаются с нуля. Профиль содержит имена полей, не публикуйте его без проверки. Для нестандартных имён, например с косой чертой, ZIP сохраняет только audit.csv.

## CLI and profile v1

From a fresh project directory in the activated environment:

    python pilot.py
    python cli.py pilot-data/before.csv pilot-data/after.csv example.json audit.zip

Expected exit **1**. The note is ignored and individual amount changes meet the inclusive 0.01 cell threshold, but the aggregate increases by 500 against a zero sum threshold. Exit **0** means no findings, **1** means differences or diagnostics (including ambiguous keys and format warnings), **2** means usage, validation or I/O failure. Use a new output path per run. For Airflow call the CLI as an argument list with subprocess.run(check=False), branch on returncode and fail the task on 2. Keep all inputs and outputs on trusted local storage. The same size limits apply to CLI and web.

The JSON schema is closed. See example.json for all required fields. Use zero-based sheet indices, encoding utf-8-sig or cp1251, and format pairs in before/after order. Modes are text, dot, comma, ru, eu, us, iso, dmy and mdy. Rename maps after headers to canonical names before ignore is applied. Cell and sum maps must name the same numeric controls. Thresholds are nonnegative decimal strings with no grouping or exponents. Use a dot for ambiguous comma input. Exported profiles contain column names and settings only. Never put secrets in header names. Import through the JSON section after preview. A pasted profile overrides the form until removed.

Numeric XLSX fractions are rounded to 15 significant digits only in numeric comparison modes. Integer values and raw keys are preserved. Scientific notation is accepted for numeric XLSX cells within the supported range (nonzero magnitude at least 1e-16 and below 1e24). Values that cannot fit the decimal mode are flagged. CSV decimals are exact within 24 integer and 16 fractional digits. The report shows signed after-minus-before totals and the five largest absolute numeric discrepancies per column among changed matched cells. Blank and NULL do not contribute to sums. Numeric negative decimals remain numeric in CSV. Formula-like strings are prefixed with an apostrophe. Import evidence as text to prevent spreadsheet type inference.

## Большие CSV · DuckDB (только CLI)

Дополнительный движок включается явно. Веб-интерфейс и CLI без флага используют прежний алгоритм. Пример ниже запускается в активированном окружении с установленными базовыми зависимостями. Используйте свежую папку или уже созданную пару из pilot.py.

    python -m pip install -r requirements-duckdb.txt
    python pilot.py
    python cli.py --engine duckdb pilot-data/before.csv pilot-data/after.csv example.json large.zip

Ожидаемый код выхода 1. Движок принимает только локальные CSV, до 128 МиБ и миллиона записей на сторону. Разделители строк LF или CRLF. Переводы строк внутри полей, XLSX и другие неподдерживаемые входы вызывают ошибку с кодом 2. Автоматического переключения движков нет. До 128 КиБ на физическую строку, до 8192 символов в заголовке. Для одного ключа допускается до 10 000 записей на сторону и 4 МиБ суммарного JSON строк после проекции. Лимиты итогового отчёта прежние. При нехватке памяти или места на диске обработка может остановиться раньше.

## Optional DuckDB engine and lint

DuckDB orders keys and records in a private in-memory database with one thread and a 128 MB buffer manager limit. Python feeds parameterized batches and streams sorted records back. No input path, identifier or user SQL is interpolated into queries. External access and automatic extension loading are disabled. The working directory for spills is a new temporary directory (up to 2 GB). Use trusted local storage for inputs, profiles, output and system temporary files. Spill data can be sensitive. Normal exit cleans up the directory. Crashes may leave files. The buffer limit is not a process RSS cap. Python, sorting, duplicate groups and bounded report construction also use memory.

The same comparison functions handle exact decimals, dates, blank and NULL values, controls and diagnostic ordering. CSV only, LF or CRLF, no multiline fields, maximum 128 MiB and 1 million rows per side. Physical lines up to 128 KiB, header up to 8192 characters. Duplicate groups are capped at 10,000 records per side and 4 MiB projected JSON combined. Report limits still apply. Unsupported inputs fail with exit 2. There is no implicit fallback or web upload limit change.

For offline setup, use a trusted connected machine with matching OS, architecture and Python version to prepare wheels. Copy the directory privately and run the install on the target. Use windows.lock in place of requirements.txt for the pinned Windows CPython 3.12 x64 baseline. The optional wheels are version-pinned separately, not hash-locked. Verify their hashes against your approved package source.

    python -m pip download --only-binary=:all: -r requirements.txt -r requirements-duckdb.txt -r requirements-lint.txt -d wheels
    python -m pip install --no-index --find-links=wheels -r requirements.txt -r requirements-duckdb.txt -r requirements-lint.txt
    python -m ruff check .
    python -m unittest discover -v

Ruff checks Pyflakes and syntax errors. Tests with DuckDB installed compare full evidence and ZIP bytes at 50,000 rows, exercise 60,000 rows through the CLI and cover composite keys, encoding, malicious values, duplicates and renaming. Only the optional engine tests are skipped in a base install.
