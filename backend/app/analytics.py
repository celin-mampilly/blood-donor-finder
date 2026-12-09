"""Supply and demand figures for the admin planning page.

These are plain functions with no database access, so the maths is easy to test.
routers/analytics.py reads the rows from the database and passes them in.
Only counts are produced: no donor names, phone numbers or emails."""
from collections import defaultdict
from datetime import timedelta

GROUP_ORDER = ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]
ALL_CITIES = "All cities"
SUM_FIELDS = ("donors_registered", "donors_eligible", "open_requests", "units_needed", "requests_30d")


def _new_cell() -> dict:
    return {field: 0 for field in SUM_FIELDS}


def _city_key(city) -> str:
    return " ".join((city or "").split()).lower()


def _city_label(city) -> str:
    return " ".join((city or "").split()).title() or "Unknown"


def _group_rank(group) -> int:
    return GROUP_ORDER.index(group) if group in GROUP_ORDER else len(GROUP_ORDER)


def _status(cell: dict) -> str:
    if cell["shortage"] > 0:
        return "shortage"  # more units needed than eligible donors
    if cell["units_needed"] > 0:
        return "balanced"  # open demand, and enough eligible donors to cover it
    if cell["requests_30d"] > 0 and cell["donors_eligible"] == 0:
        return "watch"  # blood was requested recently and nobody is eligible to give it
    return "no_demand"


def build_supply_demand(donors, requests, today, since, gap_days=90) -> dict:
    """
    donors:   (blood_group, city, is_available, last_donation_date) for every ACTIVE donor
    requests: (blood_group, city, units_needed, units_fulfilled, status, created_at)
    today:    today's date.   since: the start of the "last 30 days" window (timezone-aware).

    An ELIGIBLE donor is available and last donated at least gap_days ago (or never).
    UNITS NEEDED is what is still required on OPEN requests.
    SHORTAGE is units needed minus eligible donors of the same blood group in the same city.
    It is worked out per city, because a surplus in one city cannot cover a shortage in another.
    """
    cutoff = today - timedelta(days=gap_days)
    labels = {}
    cells = defaultdict(_new_cell)

    for group, city, available, last_donation in donors:
        key = (_city_key(city), group)
        labels.setdefault(key[0], _city_label(city))
        cell = cells[key]
        cell["donors_registered"] += 1
        if available and (last_donation is None or last_donation <= cutoff):
            cell["donors_eligible"] += 1

    for group, city, needed, fulfilled, status, created_at in requests:
        key = (_city_key(city), group)
        labels.setdefault(key[0], _city_label(city))
        cell = cells[key]
        if status == "Open":
            cell["open_requests"] += 1
            cell["units_needed"] += max(0, (needed or 0) - (fulfilled or 0))
        if created_at is not None and created_at >= since:
            cell["requests_30d"] += 1

    rows = []
    for (city_key, group), cell in cells.items():
        cell["shortage"] = max(0, cell["units_needed"] - cell["donors_eligible"])
        cell["status"] = _status(cell)
        rows.append({"city": labels[city_key], "blood_group": group, **cell})
    rows.sort(key=lambda r: (r["city"], _group_rank(r["blood_group"])))

    # One row per blood group across all cities. The shortage is the sum of the per-city
    # shortages, so a surplus in one city never hides a shortage in another.
    totals = {}
    for row in rows:
        total = totals.setdefault(row["blood_group"], {**_new_cell(), "shortage": 0})
        for field in SUM_FIELDS:
            total[field] += row[field]
        total["shortage"] += row["shortage"]
    groups = []
    for group, total in totals.items():
        total["status"] = _status(total)
        groups.append({"city": ALL_CITIES, "blood_group": group, **total})
    groups.sort(key=lambda r: _group_rank(r["blood_group"]))

    return {"cities": sorted(labels.values()), "rows": rows, "groups": groups}
