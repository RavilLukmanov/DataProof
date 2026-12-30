"""One-way projection from private evidence to fixed labels and aggregate counts."""
import json
from collections import Counter

KNOWN = {
    "Строки", "Изменено", "Добавлено", "Удалено", "Неоднозначно", "Схема", "Тип",
    "Формат не распознан", "Ошибка формата", "Не сравнено", "Σ OK", "Σ Δ", "Σ недоступна",
}


def summary_json(brief):
    return json.dumps(brief, ensure_ascii=False, indent=2)


def summarize(rows, ignored=0):
    return summary_result(rows, ignored)[0]


def summary_result(rows, ignored=0):
    """Never interpolate evidence labels, input values or settings into output."""
    counts = Counter(r[0] for r in rows)
    before, after = map(int, rows[0][3:5])
    other = sum(n for k, n in counts.items() if k not in KNOWN)
    issues = {
        "Неоднозначные группы": counts["Неоднозначно"],
        "Различия схемы": counts["Схема"],
        "Различия типов": counts["Тип"],
        "Поля с неясным форматом": counts["Формат не распознан"],
        "Ошибки формата": counts["Ошибка формата"],
        "Непроверенные ячейки": counts["Не сравнено"],
        "Исключённые поля": ignored,
        "Прочие замечания": other,
    }
    checks = {
        "Пройдены": counts["Σ OK"],
        "Не пройдены": counts["Σ Δ"],
        "Не проверены": counts["Σ недоступна"],
    }
    volumes = {
        "Строк до": before, "Строк после": after,
        "Сопоставлено пар": rows.matched, "Изменено строк": rows.changed_rows,
        "Изменено ячеек": counts["Изменено"], "Удалено строк": counts["Удалено"],
        "Добавлено строк": counts["Добавлено"],
        "Общих полей кроме ключа": rows.comparable_fields,
    }
    problems = []
    if not before or not after:
        problems.append("Одна или обе выгрузки пусты.")
    if not rows.matched:
        problems.append("Нет однозначно сопоставленных строк.")
    if not rows.comparable_fields:
        problems.append("Нет общих полей для сравнения значений.")
    if counts["Неоднозначно"]:
        problems.append("Группы с повторами или пустыми ключами не сравнивались построчно.")
    if counts["Σ недоступна"]:
        problems.append("Часть контрольных сумм невозможно проверить.")
    incomplete = bool(problems or any(issues.values()))
    different = bool(before != after or any(counts[k] for k in (
        "Изменено", "Удалено", "Добавлено", "Σ Δ", "Схема", "Тип"
    )))
    if incomplete:
        outcome = "Есть расхождения. Сверка неполная" if different else "Сверка неполная"
    elif different:
        outcome = "Есть расхождения"
    else:
        outcome = "Совпадает в пределах настроек"
    brief = {
        "Итог": outcome,
        "Сверка": volumes,
        "Проверки сумм": checks,
        "Замечания": {k: v for k, v in issues.items() if v},
        "Предупреждения": problems,
    }
    return brief, incomplete or different
