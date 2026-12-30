"""Count key quality without returning or retaining any key values."""
from collections import Counter

from compare import complete_key, validate_keys
from formats import NULL


def measure(before, after, keys):
    validate_keys(keys, before[0], after[0])
    sides = []
    frequencies = []
    for _, rows in (before, after):
        counts = Counter(tuple(row[k] for k in keys) for row in rows)
        frequencies.append(counts)
        missing = blank = null = duplicate_groups = duplicate_rows = 0
        for key, count in counts.items():
            if not complete_key(key):
                missing += count
                if NULL in key:
                    null += count
                if any(not value.strip() for value in key):
                    blank += count
            elif count > 1:
                duplicate_groups += 1
                duplicate_rows += count
        sides.append({
            "rows": len(rows), "missing": missing, "blank": blank, "null": null,
            "duplicate_groups": duplicate_groups, "duplicate_rows": duplicate_rows,
            "unique": len(rows) - missing - duplicate_rows,
        })

    left, right = frequencies
    matched = ambiguous = overlap = 0
    for key in left.keys() | right.keys():
        a, b = left[key], right[key]
        valid = complete_key(key)
        if valid and a and b:
            overlap += 1
        if not valid or max(a, b) > 1:
            ambiguous += 1
        elif a == b == 1:
            matched += 1
    return {"sides": sides, "matched": matched, "overlap": overlap, "ambiguous": ambiguous}
