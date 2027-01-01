"""What the plugin did and what auxiliary tasks cost in tokens. Only counts are kept, never content."""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from datetime import date, timedelta

from . import settings

logger = logging.getLogger(__name__)

KEEP_DAYS = 30
KEEP_EVENTS = 200

_lock = threading.RLock()
_pending: dict = {}                      # {day: {section: {key: {name: number}}}} not saved yet
_requests: OrderedDict = OrderedDict()   # api_request_id -> label, waiting for its usage


def _today() -> str:
    return settings.now().astimezone().date().isoformat()


def _add(target: dict, source: dict) -> None:
    for name, value in source.items():
        if isinstance(value, dict):
            _add(target.setdefault(name, {}), value)
        else:
            target[name] = target.get(name, 0) + value


def count(section: str, key: str, **numbers) -> None:
    with _lock:
        _add(_pending, {_today(): {section: {key: {n: int(v or 0) for n, v in numbers.items()}}}})


def _tokens(usage) -> dict:
    usage = usage or {}
    return {"in": usage.get("prompt_tokens") or usage.get("input_tokens") or 0,
            "out": usage.get("output_tokens") or usage.get("completion_tokens") or 0,
            "reasoning": usage.get("reasoning_tokens") or 0}


def expect(request_id: str, label: str) -> None:
    """Remember a rerouted request, so its usage is counted when the answer arrives."""
    if not request_id:
        return
    with _lock:
        _requests[request_id] = label
        while len(_requests) > 500:
            _requests.popitem(last=False)


def on_api_request(**kwargs) -> None:
    with _lock:
        label = _requests.pop(str(kwargs.get("api_request_id") or ""), None)
    if label:
        count("main", label, **_tokens(kwargs.get("usage")))


def on_auxiliary_call(**kwargs) -> None:
    task = str(kwargs.get("aux_task") or "other")
    failed = 1 if kwargs.get("outcome") == "failed" else 0
    count("aux", task, n=1, failed=failed, **_tokens(kwargs.get("usage")))


def event(kind: str, **data) -> None:
    """Events are rare, so each is written at once."""
    if settings.CTX is None:
        return
    entry = {"at": settings.now().isoformat(timespec="seconds"), "kind": kind, **data}
    with _lock:
        try:
            log = list(settings.state("journal", []))
            log.append(entry)
            settings.keep_state("journal", log[-KEEP_EVENTS:])
        except Exception:
            logger.warning("peak-switch: could not write the journal", exc_info=True)


def flush() -> None:
    """Add the counts gathered in this process to the saved ones."""
    with _lock:
        if not _pending or settings.CTX is None:
            return
        try:
            saved = dict(settings.state("stats", {}))
            _add(saved, _pending)
            settings.keep_state("stats", {day: saved[day] for day in sorted(saved)[-KEEP_DAYS:]})
            _pending.clear()
        except Exception:
            logger.warning("peak-switch: could not save the statistics", exc_info=True)


def totals(days: int = 1) -> dict:
    """Counts of the last *days* days, today included."""
    first = (date.fromisoformat(_today()) - timedelta(days=days - 1)).isoformat()
    result: dict = {}
    with _lock:
        for source in (settings.state("stats", {}), _pending):
            for day, sections in source.items():
                if day >= first:
                    _add(result, sections)
    return result


def events(limit: int = 30) -> list:
    return list(reversed(settings.state("journal", [])[-limit:]))


def clear() -> None:
    with _lock:
        _pending.clear()
        _requests.clear()
        settings.keep_state("stats", {})
        settings.keep_state("journal", [])
