"""When is it peak: windows, weekdays, days off, margins and the manual override."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple

from . import settings

# Chinese public holidays are off-peak (State Council notice for 2027). Add each new year's dates.
CN_HOLIDAYS = (
    ("2027-01-01", "2027-01-03"), ("2027-02-05", "2027-02-13"), ("2027-04-03", "2027-04-05"),
    ("2027-05-01", "2027-05-05"), ("2027-06-09", "2027-06-09"), ("2027-09-15", "2027-09-15"),
    ("2027-10-01", "2027-10-07"),
)
_HOLIDAYS = tuple((date.fromisoformat(a), date.fromisoformat(b)) for a, b in CN_HOLIDAYS)
DAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY = 24 * 60


class Rules(NamedTuple):
    windows: tuple  # ((start_minute, end_minute), ...) in UTC
    days: tuple     # ISO weekdays
    holidays: bool  # Chinese holidays are off-peak
    off: tuple      # ((first_day, last_day), ...)
    lead: int       # switch this many minutes before a window
    tail: int       # and stay this many minutes after it


# --- parsing ---------------------------------------------------------------------------------------

def parse_clock(text: str) -> int:
    match = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*", text)
    if not match:
        raise ValueError(f"time {text!r}")
    minutes = int(match[1]) * 60 + int(match[2] or 0)
    if int(match[2] or 0) > 59 or minutes > DAY:
        raise ValueError(f"time {text!r}")
    return minutes


def parse_windows(text: str) -> tuple:
    found = []
    for part in re.split(r"[,;]| and ", str(text)):
        if not part.strip():
            continue
        ends = re.split(r"[-–—]", part)
        if len(ends) != 2:
            raise ValueError(f"window {part.strip()!r}")
        start, end = parse_clock(ends[0]) % DAY, parse_clock(ends[1])
        if start == end % DAY:
            raise ValueError(f"window {part.strip()!r}")
        found.append((start, end))
    if not found:
        raise ValueError("no windows")
    return tuple(sorted(found))


def format_clock(minutes: int) -> str:
    return "24:00" if minutes == DAY else f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


def format_windows(windows) -> str:
    return ", ".join(f"{format_clock(a)}-{format_clock(b)}" for a, b in windows)


def shift(windows, minutes: int) -> tuple:
    """The same windows seen from a clock *minutes* ahead."""
    return tuple(sorted(((start + minutes) % DAY, (end + minutes) % DAY or DAY) for start, end in windows))


def parse_days(text) -> tuple:
    names = {name: i + 1 for i, name in enumerate(DAY_NAMES)}

    def one(word: str) -> int:
        value = names.get(word[:3]) if word[:1].isalpha() else int(word)
        if not value or not 1 <= value <= 7:
            raise ValueError(f"day {word!r}")
        return value

    found = set()
    for part in re.split(r"[,;\s]+", str(text).strip().lower()):
        if not part:
            continue
        ends = part.split("-")
        first, last = one(ends[0]), one(ends[-1])
        found.update(range(first, last + 1))
    if not found:
        raise ValueError("no days")
    return tuple(sorted(found))


def parse_dates(text: str) -> tuple:
    found = []
    for part in re.split(r"[,;\s]+", str(text).strip()):
        if not part:
            continue
        ends = part.split("..")
        first, last = date.fromisoformat(ends[0]), date.fromisoformat(ends[-1])
        found.append((first, last))
    return tuple(found)


def local_offset(moment: datetime) -> int:
    return int(moment.astimezone().utcoffset().total_seconds() // 60)


def rules() -> Rules:
    """The schedule from the settings; a value that does not parse falls back to its default."""
    def read(key, parse):
        try:
            return parse(settings.get(key))
        except (ValueError, TypeError):
            return parse(settings.DEFAULTS[key])

    return Rules(read("windows", parse_windows), read("days", parse_days), bool(settings.get("skip_cn_holidays")),
                 read("off_dates", parse_dates), settings.number("lead_minutes", 0, 120),
                 settings.number("tail_minutes", 0, 120))


# --- the calendar ----------------------------------------------------------------------------------

def off_day(day: date, rules: Rules) -> str | None:
    """Why there is no peak on *day*, if there is none."""
    if rules.holidays and any(first <= day <= last for first, last in _HOLIDAYS):
        return "holiday"
    if any(first <= day <= last for first, last in rules.off):
        return "off_date"
    if day.isoweekday() not in rules.days:
        return "day_off"
    return None


def _in_window(moment: datetime, rules: Rules) -> bool:
    if off_day(moment.date(), rules):
        return False
    minute = moment.hour * 60 + moment.minute
    return any(start <= minute < end if start < end else minute >= start or minute < end
               for start, end in rules.windows)


def is_peak(moment: datetime, rules: Rules) -> bool:
    moment = moment.astimezone(timezone.utc)
    return any(_in_window(moment + timedelta(minutes=delta), rules) for delta in (0, rules.lead, -rules.tail))


def _edges(midnight: datetime, rules: Rules) -> list:
    """The moments of one UTC day at which peak can start or end."""
    edges = {0, DAY}
    for start, end in rules.windows:
        end = end if end > start else end + DAY
        edges.update((start - rules.lead, end + rules.tail))
    return sorted(midnight + timedelta(minutes=edge) for edge in edges)


def next_change(moment: datetime, rules: Rules) -> datetime | None:
    """The next moment peak starts or ends, looking up to six weeks ahead."""
    current = is_peak(moment, rules)
    moment = moment.astimezone(timezone.utc)
    midnight = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    for offset in range(-1, 42):
        for candidate in _edges(midnight + timedelta(days=offset), rules):
            if candidate > moment and is_peak(candidate, rules) != current:
                return candidate
    return None


def upcoming(moment: datetime, rules: Rules, count: int = 5) -> list:
    """The next peak windows as ``(start, end)``; the running one first."""
    found, point = [], moment
    if is_peak(moment, rules):
        end = next_change(moment, rules)
        if end is None:
            return []
        found.append((moment, end))
        point = end
    while len(found) < count:
        start = next_change(point, rules)
        end = next_change(start, rules) if start else None
        if end is None:
            break
        found.append((start, end))
        point = end
    return found


def day_segments(midnight: datetime, rules: Rules) -> list:
    """Peak parts of one local day as ``[from_minute, to_minute]``, to draw a timeline."""
    end = midnight + timedelta(days=1)
    first = midnight.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    inside = {edge for offset in (-1, 0, 1, 2) for edge in _edges(first + timedelta(days=offset), rules)
              if midnight < edge < end}
    segments: list = []
    points = [midnight, *sorted(inside), end]
    for left, right in zip(points, points[1:]):
        if not is_peak(left, rules):
            continue
        a, b = (int((point - midnight).total_seconds() // 60) for point in (left, right))
        if segments and segments[-1][1] == a:
            segments[-1][1] = b
        else:
            segments.append([a, b])
    return segments


# --- now -------------------------------------------------------------------------------------------

def override(moment: datetime) -> tuple:
    """``(mode, until)`` of a manual pause or force that still holds, else ``(None, None)``."""
    stored = settings.state("override", {}) if settings.CTX is not None else {}
    mode = stored.get("mode")
    if mode not in ("pause", "force"):
        return None, None
    until = datetime.fromisoformat(stored["until"]) if stored.get("until") else None
    if until is not None and moment >= until:
        return None, None
    return mode, until


def current() -> dict:
    """What holds now: ``peak``, why, and until when."""
    moment, plan = settings.now(), rules()
    mode, until = override(moment)
    if mode:
        return {"peak": mode == "force", "reason": "forced" if mode == "force" else "paused",
                "until": until, "override": mode}
    peak = is_peak(moment, plan)
    reason = "schedule" if peak else off_day(moment.astimezone(timezone.utc).date(), plan) or "schedule"
    return {"peak": peak, "reason": reason, "until": next_change(moment, plan), "override": None}
