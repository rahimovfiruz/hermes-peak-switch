"""The main chat (a rewritten request) and subagents (a delegation backend around the user's one)."""

from __future__ import annotations

import inspect
import logging
from typing import Any, Mapping

from agent.delegation_provider import DelegationProvider, DelegationRouteError
from hermes_cli.config import load_config_readonly

from . import catalog, journal, schedule, settings
from .text import tr

logger = logging.getLogger(__name__)

# Route keys that belong to the endpoint being left, so they must not follow the new model.
ENDPOINT_KEYS = ("provider", "model", "base_url", "api_key", "api_mode", "request_overrides", "service_tier")
_last_logged = ""


# --- main model ------------------------------------------------------------------------------------

def target_for(model: str) -> tuple[str, str] | None:
    """The (provider, model) that stands in for DeepSeek *model* at peak, or ``None``."""
    target = settings.main_target()
    return target if target[0] and settings.is_deepseek(model) else None


def _excepted(platform: str, session_id: str) -> bool:
    if platform and platform in settings.words(settings.get("skip_platforms")):
        return True
    return bool(session_id) and session_id in settings.state("kept", [])


@settings.snapshot()
def on_llm_request(**kwargs):
    global _last_logged
    request = kwargs.get("request")
    if not isinstance(request, dict):
        return None
    if kwargs.get("api_mode") != "chat_completions":
        return None
    provider = str(kwargs.get("provider") or "")
    current = str(request.get("model") or "")
    if not settings.is_deepseek(current) or not settings.get("enabled"):
        return None
    if not schedule.current()["peak"]:
        _last_logged = ""
        return None
    if _excepted(str(kwargs.get("platform") or ""), str(kwargs.get("session_id") or "")):
        journal.count("kept", current, n=1)
        return None
    target = target_for(current)
    # Another provider or wire needs another client, which a request cannot carry: those cases are
    # the default model, see auxiliary.sync.
    if not target or target[0] != provider or not catalog.rewritable(*target):
        journal.count("kept", current, n=1)
        return None
    label = f"{current} → {target[1]}"

    updated = dict(request)
    updated["model"] = target[1]
    # DeepSeek's reasoning switches mean something else (or nothing) on other models.
    updated.pop("reasoning_effort", None)
    extra = dict(updated.get("extra_body") or {})
    extra.pop("thinking", None)
    extra.pop("reasoning_effort", None)
    level = settings.get("main_reasoning")
    if level in settings.LEVELS and provider in settings.REASONING_PROVIDERS:
        extra["reasoning_effort"] = level
    if extra or "extra_body" in updated:
        updated["extra_body"] = extra
    limit = settings.number("max_output", 1024, settings.MAX_OUTPUT)
    for key in ("max_tokens", "max_completion_tokens"):
        if isinstance(updated.get(key), int) and updated[key] > limit:
            updated[key] = limit
    journal.count("main", label, n=1)
    journal.expect(str(kwargs.get("api_request_id") or ""), label)
    if _last_logged != label:
        logger.info("peak-switch: %s (DeepSeek peak)", label)
        _last_logged = label
    return {"request": updated, "source": settings.NAME, "reason": "DeepSeek peak hours"}


# --- subagents -------------------------------------------------------------------------------------

def delegation_choice() -> tuple[str, str]:
    """The subagent target the user picked; empty when none, or when Hermes does not know the pair."""
    provider, model = settings.pair("delegation_target")
    return (provider, model) if provider and catalog.usable(provider, model) else ("", "")


def inner_name() -> str:
    """The backend Peak switch wraps: the one selected before it. Hermes Settings can select Peak switch
    directly, so any other choice is noted whenever it is seen."""
    selected = settings.CTX.backends.selected("delegation") or "default"
    if selected != settings.NAME:
        if settings.state("last_backend") != selected:
            settings.keep_state("last_backend", selected)
        return selected
    name = str(settings.state("last_backend") or settings.get("delegation_inner"))
    return "default" if name == settings.NAME else name


def backend_active() -> bool:
    return settings.CTX.backends.selected("delegation") == settings.NAME


def lookup(name: str):
    """``(provider, reason it cannot run)`` for another delegation backend. Hermes has no public way to
    reach one, so this reads its registry; imported here so a rename breaks only delegation."""
    try:
        from agent.delegation_registry import backend_status
    except ImportError as exc:
        return None, f"this Hermes has no delegation registry ({exc})"
    return backend_status(name)


def tier_names() -> list[str]:
    """The named routes (``option``) of the wrapped backend, if it has any."""
    try:
        provider, reason = lookup(inner_name())
        if provider is None or reason:
            return []
        parameters = provider.task_parameters(load_config_readonly().get("delegation") or {})
        return list(parameters.get("option", {}).get("enum", []))
    except Exception:
        logger.debug("peak-switch: could not list delegation routes", exc_info=True)
        return []


def usual_route(option: str) -> dict:
    """The route a subagent gets off-peak, for the plan; empty when it cannot be told."""
    try:
        provider, reason = lookup(inner_name())
        if provider is None or reason:
            return {}
        config = load_config_readonly().get("delegation") or {}
        return dict(provider.route_task({"goal": "", "context": "", "index": 0, "option": option}, config))
    except Exception:
        return {}


def subagent_target(route: Mapping[str, Any], option: str) -> tuple[str, str] | None:
    """Where a subagent on *route* goes at peak, or ``None`` to leave it: the named route's own pick, else
    the subagent pick, else the main chat's."""
    if not settings.is_deepseek(route.get("model")):
        return None
    rule = (settings.get("delegation_tiers") or {}).get(option) if option else None
    if isinstance(rule, Mapping) and rule.get("provider") and rule.get("model"):
        return str(rule["provider"]), str(rule["model"])
    provider, model = delegation_choice()
    if not provider:  # no pick of their own: subagents go where the main chat goes
        provider, model = settings.main_target()
    return (provider, model) if provider and catalog.usable(provider, model) else None


def move_route(route: dict, option: str = "") -> dict:
    """The wrapped backend's route, moved off DeepSeek while it bills double."""
    if not settings.get("enabled") or not schedule.current()["peak"]:
        return route
    target = subagent_target(route, option)
    if target is None:
        return route
    provider, model = target
    moved = {k: v for k, v in route.items() if k not in ENDPOINT_KEYS}
    moved.update(provider=provider, model=model)
    if route.get("label"):
        moved["label"] = f"{route['label']} · {tr('peak_tag')}"
    journal.count("sub", f"{provider} · {model}", n=1)
    logger.info("peak-switch: subagent %s -> %s %s (DeepSeek peak)", route.get("model"), provider, model)
    return moved


class PeakDelegationProvider(DelegationProvider):
    """``delegation.backend: peak-switch``: the wrapped backend decides, peak hours only move it off DeepSeek."""

    @property
    def name(self) -> str:
        return settings.NAME

    @property
    def display_name(self) -> str:
        return "Peak switch"

    @property
    def summary(self) -> str:
        return f"Backend {inner_name()!r}, moved off DeepSeek during its peak hours."

    def _inner(self):
        provider, reason = lookup(inner_name())
        if provider is None or reason:
            raise DelegationRouteError(
                f"peak-switch wraps delegation backend {inner_name()!r}, which cannot run: {reason} "
                f"No subagent was started. The user can pick another backend with /delegation.")
        return provider

    def is_available(self) -> bool:
        provider, reason = lookup(inner_name())
        return provider is not None and not reason

    @property
    def route_keys(self) -> tuple[str, ...]:
        return self._inner().route_keys

    def task_parameters(self, config: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
        return self._inner().task_parameters(config)

    def description(self, config: Mapping[str, Any]) -> str:
        return self._inner().description(config)

    def route_task(self, task: Mapping[str, Any], config: Mapping[str, Any], context: Any = None) -> dict[str, Any]:
        inner = self._inner()
        extra = {"context": context} if "context" in inspect.signature(inner.route_task).parameters else {}
        option = str(task.get("option") or "")
        if not option:
            default = ((config.get("backends") or {}).get(inner_name()) or {}).get("default")
            option = str(default or "")
        return move_route(dict(inner.route_task(task, config, **extra)), option)
