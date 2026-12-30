"""Five-field cron expressions in UTC (minute hour day-of-month month day-of-week), with *, lists, ranges and steps."""
from __future__ import annotations

from datetime import datetime, timedelta

_FIELDS = (("minute", 0, 59), ("hour", 0, 23), ("day of month", 1, 31), ("month", 1, 12), ("day of week", 0, 7))


def parse(expr: str) -> list[set[int]]:
    parts = (expr or "").split()
    if len(parts) != 5:
        raise ValueError("Use five fields: minute hour day month weekday, for example 0 9 * * 1.")
    out: list[set[int]] = []
    for text, (label, lo, hi) in zip(parts, _FIELDS):
        values: set[int] = set()
        for item in text.split(","):
            base, _, step_text = item.partition("/")
            try:
                step = int(step_text) if "/" in item else 1
                if base == "*":
                    start, end = lo, hi
                elif "-" in base:
                    start, end = (int(x) for x in base.split("-"))
                else:
                    start = int(base)
                    end = hi if "/" in item else start
            except ValueError:
                raise ValueError(f"'{item}' is not a valid {label}.") from None
            if step < 1 or not lo <= start <= end <= hi:
                raise ValueError(f"'{item}' is not a valid {label} ({lo}-{hi}).")
            values.update(range(start, end + 1, step))
        out.append(values)
    if 7 in out[4]:  # both 0 and 7 mean Sunday
        out[4] = (out[4] - {7}) | {0}
    return out


def next_run(expr: str, after: datetime) -> datetime:
    """First matching minute strictly after `after`. Raises ValueError when nothing matches (for example 30 February)."""
    minutes, hours, days, months, weekdays = parse(expr)
    dom_any, dow_any = expr.split()[2].startswith("*"), expr.split()[4].startswith("*")
    day = after.replace(hour=0, minute=0, second=0, microsecond=0)
    for _ in range(366 * 5):
        dow = (day.weekday() + 1) % 7
        dom_ok, dow_ok = day.day in days, dow in weekdays
        # Standard cron: when both day fields are restricted, either one matching is enough.
        day_ok = (dom_ok and dow_ok) if (dom_any or dow_any) else (dom_ok or dow_ok)
        if day.month in months and day_ok:
            for h in sorted(hours):
                for m in sorted(minutes):
                    run = day.replace(hour=h, minute=m)
                    if run > after:
                        return run
        day += timedelta(days=1)
    raise ValueError("This schedule never runs.")


def shortest_gap(expr: str, after: datetime, runs: int = 30) -> timedelta:
    times = [after]
    for _ in range(runs):
        times.append(next_run(expr, times[-1]))
    return min(b - a for a, b in zip(times[1:], times[2:]))
