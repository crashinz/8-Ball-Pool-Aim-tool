"""Diverse bounded continuation seeds; repeated pocket rays come last."""


def routes(values, width):
    # A contour seed's placeholder zero banks and small cut do not establish
    # an easier route. Retain ordinary routes before speculative jaw seeds.
    ordered = sorted(values, key=lambda row: (getattr(row[2], 'physical_seed', False), row[0]))
    groups = {}
    for row in ordered:
        groups.setdefault(row[1], []).append(row)
    # Keep a representative of each bank family before second pockets. A
    # short direct ray and a two-rail ray to the same pocket are different
    # opportunities; grouping only by pocket silently erased bank coverage.
    for key, rows in groups.items():
        families, unique, repeated, seen, banks_seen = [], [], [], set(), set()
        for row in rows:
            pocket = row[2].pocket
            banks = getattr(getattr(row[2], 'path', None), 'banks', 0)
            if banks not in banks_seen:
                families.append(row);banks_seen.add(banks)
            else:
                (repeated if pocket in seen else unique).append(row)
            seen.add(pocket)
        groups[key] = families + unique + repeated
    limit = max(width * 2, 3, len(groups) * 2)
    result = []
    for level in range(max(map(len, groups.values()), default=0)):
        for rows in groups.values():
            if level < len(rows):
                result.append(rows[level])
                if len(result) >= limit:
                    return result
    return result


def inputs(spins,powers=(25.,45.,65.)):
    # Probe ordinary power alternatives before multiplying each by spin.
    for side, top in spins:
        for power in powers:
            yield power, side, top
