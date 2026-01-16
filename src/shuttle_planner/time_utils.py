from __future__ import annotations

import math
from datetime import datetime, timedelta


def parse_hhmm(value: str) -> tuple[int, int]:
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid HH:MM: {value}")
    h = int(parts[0])
    m = int(parts[1])
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError(f"Invalid HH:MM: {value}")
    return h, m


def minutes_between(start_hhmm: str, end_hhmm: str) -> int:
    sh, sm = parse_hhmm(start_hhmm)
    eh, em = parse_hhmm(end_hhmm)
    start = sh * 60 + sm
    end = eh * 60 + em
    if end < start:
        # Treat as next day if someone inputs smaller time.
        end += 24 * 60
    return end - start


def ceil_minutes(value: int, step: int) -> int:
    return int(math.ceil(value / step) * step)


def add_minutes_to_hhmm(base_hhmm: str, delta_minutes: int) -> str:
    h, m = parse_hhmm(base_hhmm)
    base = datetime(2000, 1, 1, h, m)
    dt = base + timedelta(minutes=delta_minutes)
    return dt.strftime("%H:%M")
