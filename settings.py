"""Shared constants, the plugin context and its settings."""

from __future__ import annotations

import contextvars
import re
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Mapping

NAME = "peak-switch"
# "deepseek-v4.1-flash", "deepseek/deepseek-chat", "us.deepseek.r1": the model is what matters,
# whichever provider serves it.
DEEPSEEK = re.compile(r"(^|[/.:@])deepseek", re.IGNORECASE)
# Not a single model, so never a target.
# Auxiliary tasks that need no reasoning, and background tasks for which a little is enough.
LIGHT_TASKS = ("compression", "title_generation", "vision", "camofox_vision", "approval", "mcp",
               "profile_describer", "triage_specifier", "kanban_decomposer", "voice_chat")
BACKGROUND_TASKS = ("background_review", "curator", "review", "memory_query_rewrite", "monitor")
# Providers verified to accept extra_body.reasoning_effort.
REASONING_PROVIDERS = ("opencode-go", "deepseek", "gemini")
LEVELS = ("none", "low", "medium", "high")
# Every model offered for the main route accepts at least this much output.
MAX_OUTPUT = 65536
PLATFORMS = ("cli", "tui", "desktop", "telegram", "discord", "slack", "whatsapp", "signal", "email", "cron",
             "api_server", "subagent")

DEFAULTS = {
    "enabled": True,
    "notify": True,
    # schedule (UTC, Monday = 1)
    "skip_cn_holidays": True,
    "windows": "01:00-04:00, 06:00-10:00",
    "days": "1,2,3,4,5",
    "off_dates": "",
    "lead_minutes": 0,
    "tail_minutes": 0,
    # main model
    "main_target": "",  # "provider / model"; nothing moves until one is picked
    "main_reasoning": "drop",
    "max_output": MAX_OUTPUT,
    "skip_platforms": [],
    # providers
    "hidden_providers": [],  # never offered as a peak target
    # subagents
    "delegation_target": "",  # "provider / model"
    "delegation_tiers": {},
    "delegation_inner": "default",
    # auxiliary
    "aux_switch": True,
    "aux_target": "",
    "aux_tasks": {},
    # None until the user sets a level, so the tasks the old token saver handled are still known.
    "aux_reasoning": None,
}

CTX = None
# Held while config.yaml is read, changed and written, so one writer in this process cannot undo another.
LOCK = threading.RLock()
# Hermes merges a saved mapping into the stored one, so an entry cannot be removed:
# it is overwritten with the value that means "no rule" and left out when read.
NO_RULE = {"delegation_tiers": "default", "aux_tasks": "auto", "aux_reasoning": "leave"}


# Each read of a setting costs Hermes about a millisecond, so one answer reads each of them once.
_snapshot: contextvars.ContextVar = contextvars.ContextVar("peak_switch_settings", default=None)


@contextmanager
def snapshot():
    token = _snapshot.set({})
    try:
        yield
    finally:
        _snapshot.reset(token)


def now() -> datetime:
    return datetime.now(timezone.utc)


def get(key: str):
    cache = _snapshot.get()
    if cache is None:
        return _read(key)
    if key not in cache:
        cache[key] = _read(key)
    return cache[key]


def _read(key: str):
    default = DEFAULTS[key]
    value = CTX.get_config(key, default) if CTX is not None else default
    if value is None or value == "":
        return default
    if key in NO_RULE:
        if not isinstance(value, Mapping):
            return default
        return {k: v for k, v in value.items() if v != NO_RULE[key]}
    return value


def pair(key: str) -> tuple[str, str]:
    """The ``provider / model`` picked for a target setting, or two empty strings."""
    provider, separator, model = str(get(key)).partition(" / ")
    return (provider.strip(), model.strip()) if separator else ("", "")


def is_deepseek(model) -> bool:
    return bool(DEEPSEEK.search(str(model or "")))


def main_target() -> tuple[str, str]:
    """The provider and model picked for the main chat; empty when none, or when it is DeepSeek again."""
    provider, model = pair("main_target")
    return (provider, model) if provider and model and not is_deepseek(model) else ("", "")


def hidden() -> tuple[str, ...]:
    return tuple(words(get("hidden_providers")))


def put(key: str, value) -> None:
    with LOCK:
        if key in NO_RULE:
            stored = CTX.get_config(key, None)
            if isinstance(stored, Mapping):
                value = {**{k: NO_RULE[key] for k in stored}, **value}
        CTX.set_config(key, value)
        if _snapshot.get() is not None:
            _snapshot.get().pop(key, None)


def state(key: str, default=None):
    value = CTX.state.get(key)
    return default if value is None else value


def keep_state(key: str, value) -> None:
    CTX.state.set(key, value)


def words(value) -> list[str]:
    """A list setting, also accepted as comma separated text."""
    if isinstance(value, str):
        value = value.replace(";", ",").split(",")
    return [str(item).strip() for item in (value or []) if str(item).strip()]


def number(key: str, low: int, high: int) -> int:
    try:
        value = int(get(key))
    except (TypeError, ValueError):
        value = int(DEFAULTS[key])
    return min(max(value, low), high)
