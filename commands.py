"""/peak: every control of the plugin, used from chats and by the Desktop panel."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from hermes_cli.config import is_managed, load_config_readonly

from . import auxiliary, catalog, journal, routing, schedule, settings
from .text import tr

PRESETS = {
    "saver": {"set": {"enabled": True, "aux_switch": True, "lead_minutes": 5, "tail_minutes": 5,
                      "main_reasoning": "low"},
              "light": "none", "background": "low"},
    "balanced": {"set": {"enabled": True, "aux_switch": True, "lead_minutes": 0,
                         "tail_minutes": 0, "main_reasoning": "drop"},
                 "light": "none", "background": "leave"},
    "main": {"set": {"enabled": True, "aux_switch": False, "main_reasoning": "drop"},
             "light": "leave", "background": "leave"},
}


def _switch(args: list[str]) -> bool:
    if args not in (["on"], ["off"]):
        raise ValueError("on|off")
    return args == ["on"]


def _local(moment: datetime | None) -> str:
    return moment.astimezone().strftime("%d.%m %H:%M") if moment else tr("forever")


def _apply() -> None:
    """Bring auxiliary settings in line at once after a change."""
    auxiliary.sync()


def _put(key: str, value) -> str:
    settings.put(key, value)
    _apply()
    return tr("saved")


# --- state for the panel ---------------------------------------------------------------------------

def ignored_pairs() -> list[str]:
    """Provider/model pairs that are filled in but cannot be used, so the user is told."""
    found = []
    for area in ("main", "delegation", "aux"):
        provider, model = settings.pair(f"{area}_target")
        if provider and not catalog.usable(provider, model):
            found.append(f"{area}: {provider} / {model}")
    return found


def _dot(*parts: str) -> str:
    return " \u00b7 ".join(filter(None, parts))


def _moves_open_chats(usual: str, provider: str, model: str) -> bool:
    """Whether the peak model reaches chats already open: their requests can only be renamed."""
    return bool(provider) and provider == usual and catalog.rewritable(provider, model)


@settings.snapshot()
def plan(config=None) -> list:
    """What runs where now and at peak, one row per thing the plugin can move."""
    config = config if config is not None else load_config_readonly()
    provider, model = auxiliary.main_route(config)
    target = routing.target_for(model) if settings.get("enabled") else None
    rows = [{"area": "main", "name": model, "now": _dot(provider, model),
             "peak": _dot(*target) if target else "", "changed": bool(target),
             "deepseek": settings.is_deepseek(model),
             "new_only": bool(target) and not _moves_open_chats(provider, *target)}]
    for name in routing.tier_names() or [""]:
        route = routing.usual_route(name)
        now = " · ".join(str(route[k]) for k in ("provider", "model") if route.get(k))
        target = routing.subagent_target(route, name) if settings.get("enabled") else None
        rows.append({"area": "sub", "name": name, "now": now,
                     "deepseek": settings.is_deepseek(route["model"]) if route.get("model") else None,
                     "peak": " · ".join(target) if target else "",
                     "changed": bool(target) and routing.backend_active()})
    for area, name, found in (("aux", "task", auxiliary.rows(config)), ("other", "name", auxiliary.slot_rows())):
        for row in found:
            target = row["target"]
            rows.append({"area": area, "name": row[name], "now": f"{row['provider']} · {row['model']}",
                         "peak": f"{target['provider']} · {target['model']}" if target else "",
                         "changed": bool(target)})
    return rows


@settings.snapshot()
def state() -> dict:
    config = load_config_readonly()
    rules = schedule.rules()
    now = schedule.current()
    local = settings.now().astimezone()
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    offset = schedule.local_offset(local)
    provider, model = routing.delegation_choice()
    usual = auxiliary.main_route(config)
    main_provider, main_model = settings.main_target()
    return {
        "v": 4,
        "enabled": bool(settings.get("enabled")),
        "notify": bool(settings.get("notify")),
        "peak": now["peak"],
        "reason": now["reason"],
        "override": now["override"],
        "until": now["until"].isoformat() if now["until"] else None,
        "today": schedule.day_segments(midnight, rules),
        "minute": local.hour * 60 + local.minute,
        "upcoming": [[a.isoformat(), b.isoformat()] for a, b in schedule.upcoming(settings.now(), rules, 5)],
        "schedule": {
            "local": schedule.format_windows(schedule.shift(rules.windows, offset)),
            "utc": schedule.format_windows(rules.windows),
            "days": list(rules.days), "holidays": rules.holidays, "off_dates": str(settings.get("off_dates")),
            "lead": rules.lead, "tail": rules.tail,
        },
        "main": {
            "provider": main_provider, "model": main_model,
            "default": _dot(*usual), "default_provider": usual[0],
            "live": _moves_open_chats(usual[0], main_provider, main_model),
            "moved": bool(settings.state("main_moved", {})),
            "reasoning": str(settings.get("main_reasoning")),
            "max_output": settings.number("max_output", 1024, settings.MAX_OUTPUT),
            "skip_platforms": settings.words(settings.get("skip_platforms")),
            "platforms": list(settings.PLATFORMS), "kept_chats": len(settings.state("kept", [])),
        },
        "delegation": {"provider": provider, "model": model, "active": routing.backend_active(),
                       "tiers": routing.tier_names(), "rules": dict(settings.get("delegation_tiers") or {})},
        "aux": {"on": bool(settings.get("aux_switch")),
                **(auxiliary.default_target() or {"provider": "", "model": ""}),
                "rows": auxiliary.rows(config), "light": list(settings.LIGHT_TASKS)},
        "plan": plan(config),
        "ignored": ignored_pairs(),
        "stats": {"today": journal.totals(1), "week": journal.totals(7)},
        "events": journal.events(40),
    }


def _models_text(provider: str) -> str:
    """The panel's second dropdown: the models of the provider picked in the first."""
    found = catalog.peak_models(provider)
    return json.dumps({"slug": provider, "models": list(found), "notes": found}, ensure_ascii=False)


def options() -> dict:
    """The providers that can take over at peak."""
    return {"providers": [{"slug": slug, "name": name} for slug, name in catalog.providers()]}


# --- text reports ----------------------------------------------------------------------------------

@settings.snapshot()
def status() -> str:
    rules, now = schedule.rules(), schedule.current()
    if not settings.get("enabled"):
        head = tr("state_off")
    else:
        head = tr("state_on")
    until = now["until"]
    offset = schedule.local_offset(settings.now())
    hours = tr("hours", hours=schedule.format_windows(schedule.shift(rules.windows, offset)),
               days=", ".join(schedule.DAY_NAMES[d - 1] for d in rules.days))
    if rules.holidays:
        hours += tr("holidays")
    lines = [head, tr("now_peak" if now["peak"] else "now_off", until=_local(until),
                      reason=tr(f"reason_{now['reason']}")), hours]
    if rules.lead or rules.tail:
        lines.append(tr("margins", lead=rules.lead, tail=rules.tail))
    config = load_config_readonly()
    lines.append(_main_line(config))
    subs = [row for row in plan(config) if row["area"] == "sub" and row["peak"]]
    for row in subs:
        lines.append(tr("sub_line", name=row["name"] or tr("sub_default"), now=row["now"], peak=row["peak"]))
    if not subs:
        lines.append(tr("sub_none"))
    elif not routing.backend_active():
        lines.append(tr("sub_inactive"))
    rows = auxiliary.rows(config)
    if ignored_pairs():
        lines.append(tr("ignored", pairs=", ".join(ignored_pairs())))
    lines.append(tr("aux_line", moves=sum(1 for r in rows if r["target"]), total=len(rows)))
    routes = sorted({f"{r['target']['provider']} / {r['target']['model']}" for r in rows if r["target"]})
    if routes:
        lines.append(tr("aux_to", route=", ".join(routes)))
    moved = [r["task"] for r in rows if r["moved"]]
    if moved:
        lines.append(tr("aux_moved", tasks=", ".join(moved)))
    wanted = auxiliary.levels()
    lines.append(tr("think_line", listing=", ".join(f"{t}={v}" for t, v in wanted.items())) if wanted
                 else tr("think_none"))
    others = auxiliary.slot_rows()
    if others:
        lines.append(tr("other_line", count=len(others)))
    today = journal.totals(1)
    lines.append(tr("today", **{
        "requests": sum(v.get("n", 0) for v in today.get("main", {}).values()),
        "subtasks": sum(v.get("n", 0) for v in today.get("sub", {}).values()),
        "aux": sum(v.get("n", 0) for v in today.get("aux", {}).values()),
    }))
    lines.append(tr("see_help"))
    return "\n".join(lines)


def _main_line(config) -> str:
    provider, model = auxiliary.main_route(config)
    current, picked = _dot(provider, model), settings.main_target()
    if not picked[0]:
        return tr("main_none", current=current)
    target = routing.target_for(model)
    if not target:
        return tr("main_not_deepseek", current=current, target=_dot(*picked))
    lines = [tr("main_line", source=current, target=_dot(*target))]
    if target[0] != provider:
        lines.append(tr("main_new_only"))
    if settings.state("main_moved", {}):
        lines.append(tr("main_moved_now"))
    return "\n".join(lines)


def _plan_text(args) -> str:
    rows = plan()
    lines = []
    for row in rows:
        if row["area"] == "main":
            lines.append(_main_line(load_config_readonly()))
        elif row["area"] == "sub":
            lines.append(tr("sub_line", name=row["name"] or tr("sub_default"), now=row["now"],
                            peak=row["peak"] or tr("keeps")))
    tasks = [row for row in rows if row["area"] == "aux"]
    lines.append(tr("aux_line", moves=sum(1 for r in tasks if r["changed"]), total=len(tasks)))
    lines += [tr("aux_task_line", task=r["name"], now=r["now"], peak=r["peak"]) for r in tasks if r["changed"]]
    others = [row for row in rows if row["area"] == "other"]
    if others:
        lines.append(tr("other_line", count=len(others)))
    lines += [tr("aux_task_line", task=r["name"], now=r["now"], peak=r["peak"] or tr("keeps")) for r in others]
    return "\n".join(lines)


def _stats_text(args) -> str:
    days = min(max(int(args[0]), 1), journal.KEEP_DAYS) if args else 1
    totals = journal.totals(days)
    if not totals:
        return tr("no_stats")
    lines = [tr("stats_title", days=days)]
    for section in ("main", "sub", "kept", "aux"):
        entries = totals.get(section)
        if not entries:
            continue
        lines.append(tr(f"stats_{section}"))
        for key, value in sorted(entries.items(), key=lambda item: -item[1].get("n", 0)):
            if "in" in value or "out" in value:
                lines.append(tr("stats_tokens", name=key, n=value.get("n", 0), inp=value.get("in", 0),
                                out=value.get("out", 0), reasoning=value.get("reasoning", 0)))
            else:
                lines.append(tr("stats_row", name=key, n=value.get("n", 0)))
    return "\n".join(lines)


def _log_text(args) -> str:
    entries = journal.events(int(args[0]) if args else 20)
    if not entries:
        return tr("no_events")
    lines = []
    for entry in entries:
        detail = ", ".join(str(x) for x in entry.get("tasks", [])) or str(entry.get("detail", ""))
        lines.append(f"{_local(datetime.fromisoformat(entry['at']))} {entry['kind']} {detail}".rstrip())
    return "\n".join(lines)


# --- now -------------------------------------------------------------------------------------------

def _duration(word: str) -> datetime | None:
    """``30m``, ``2h``, ``90`` (minutes), ``window`` (the end of this or the next peak), nothing."""
    moment = settings.now()
    if word in ("", "forever"):
        return None
    if word == "window":
        rules = schedule.rules()
        windows = schedule.upcoming(moment, rules, 1)
        if not windows:
            raise ValueError(word)
        return windows[0][1]
    unit = {"m": 1, "h": 60}.get(word[-1])
    minutes = int(word[:-1]) * unit if unit else int(word)
    if not 0 < minutes <= 7 * 24 * 60:
        raise ValueError(word)
    return moment + timedelta(minutes=minutes)


def _override(mode: str | None, until: datetime | None = None) -> None:
    value = {"mode": mode, "until": until.isoformat() if until else ""} if mode else {}
    settings.keep_state("override", value)
    journal.event(mode or "resume", detail=_local(until) if mode and until else "")
    _apply()


def _pause(args) -> str:
    until = _duration(args[0] if args else "")
    _override("pause", until)
    return tr("paused", until=_local(until))


def _force(args) -> str:
    until = _duration(args[0] if args else "1h")
    _override("force", until)
    return tr("forced", until=_local(until))


def _resume(args) -> str:
    _override(None)
    return tr("resumed")


def _restore(args) -> str:
    """Put auxiliary models back now, and hold off until the running window is over."""
    now = schedule.current()
    auxiliary.sync(restore=True)
    if not now["peak"]:
        return tr("restored_only")
    until = now["until"] or settings.now() + timedelta(hours=1)
    _override("pause", until)
    return tr("restored", until=_local(until))


def _keep(args) -> str:
    try:
        from gateway.session_context import get_session_env
        session = get_session_env("HERMES_SESSION_ID", "")
    except ImportError:
        session = ""
    if not session:
        return tr("keep_unknown")
    kept = [s for s in settings.state("kept", []) if s != session]
    on = args != ["off"]
    if on:
        kept.append(session)
    settings.keep_state("kept", kept[-50:])
    return tr("keep_on" if on else "keep_off")


def _enable(args, on: bool) -> str:
    settings.put("enabled", on)
    journal.event("on" if on else "off")
    _apply()
    return tr("enabled" if on else "disabled")


# --- schedule --------------------------------------------------------------------------------------

def _hours(args) -> str:
    text = " ".join(args)
    if text == "reset":
        return _put("windows", settings.DEFAULTS["windows"])
    local = schedule.parse_windows(text)
    utc = schedule.shift(local, -schedule.local_offset(settings.now()))
    return _put("windows", schedule.format_windows(utc))


def _days(args) -> str:
    return _put("days", ",".join(str(d) for d in schedule.parse_days(" ".join(args))))


def _offdate(args) -> str:
    if args == ["clear"]:
        return _put("off_dates", "")
    if not args:
        raise ValueError("date")
    text = ", ".join(filter(None, [str(settings.get("off_dates")), *args]))
    schedule.parse_dates(text)
    return _put("off_dates", text)


def _offdates(args) -> str:
    text = " ".join(args)
    schedule.parse_dates(text)
    return _put("off_dates", text)


def _buffer(args) -> str:
    lead, tail = (int(x) for x in args)
    if not (0 <= lead <= 120 and 0 <= tail <= 120):
        raise ValueError("0-120")
    settings.put("lead_minutes", lead)
    return _put("tail_minutes", tail)


# --- main model ------------------------------------------------------------------------------------

def _ask_pair(command: str, question: str, models_of, off, chosen) -> str:
    """Provider, then one of its models, asked with buttons where the surface has them."""
    rows = catalog.providers()
    usage = tr("providers_usage", providers=catalog.provider_names(), command=command)
    choices = [{"value": slug, "label": name} for slug, name in rows]
    provider = settings.CTX.ask_choice(question, choices + [{"value": "off", "label": tr("dont_switch")}])
    if provider == "off":
        return off()
    models = list(models_of(provider)) if provider in dict(rows) else []
    if not models:
        return usage
    model = settings.CTX.ask_choice(tr("ask_model", provider=provider), models)
    if not model:
        return tr("models_of", provider=provider, models=", ".join(models)) + "\n" + usage
    return chosen(provider, model)


def _set_main(provider: str, model: str) -> str:
    problem = _check_pair(provider, model)
    if problem:
        return problem
    settings.put("main_target", f"{provider} / {model}")
    _apply()
    live = _moves_open_chats(auxiliary.main_route(load_config_readonly())[0], provider, model)
    return tr("main_set", provider=provider, model=model) + ("" if live else "\n" + tr("main_new_only"))


def _choose_main(args) -> str:
    if args == ["off"]:
        settings.put("main_target", "")
        _apply()
        return tr("main_cleared")
    if len(args) == 1:  # a model of the default provider
        return _set_main(auxiliary.main_route(load_config_readonly())[0], args[0])
    if len(args) == 2:
        return _set_main(*args)
    if args:
        raise ValueError("provider model | off")
    return _ask_pair("main", tr("ask_main"), catalog.peak_models, lambda: _choose_main(["off"]), _set_main)


def _hide(args) -> str:
    name, on = args[0], _switch(args[1:])
    hidden = [p for p in settings.words(settings.get("hidden_providers")) if p != name]
    if on:
        hidden.append(name)
    return _put("hidden_providers", hidden)


def _reasoning(args) -> str:
    (level,) = args
    if level != "drop" and level not in settings.LEVELS:
        raise ValueError(level)
    return _put("main_reasoning", level)


def _output(args) -> str:
    value = int(args[0])
    if not 1024 <= value <= settings.MAX_OUTPUT:
        raise ValueError(f"1024-{settings.MAX_OUTPUT}")
    return _put("max_output", value)


def _platform(args) -> str:
    name, switch = args[0], _switch(args[1:])
    skipped = [p for p in settings.words(settings.get("skip_platforms")) if p != name]
    if not switch:  # "off" = do not switch this platform
        skipped.append(name)
    return _put("skip_platforms", skipped)


# --- subagents -------------------------------------------------------------------------------------

def _check_pair(provider: str, model: str) -> str | None:
    if settings.is_deepseek(model):
        return tr("deepseek_target")
    if model not in catalog.models(provider):
        return tr("bad_pair", provider=provider, model=model, providers=catalog.provider_names())
    return None


def _set_delegation(provider: str, model: str) -> str:
    problem = _check_pair(provider, model)
    if problem:
        return problem
    settings.put("delegation_target", f"{provider} / {model}")
    note = "" if routing.backend_active() else "\n" + tr("sub_need_backend")
    return tr("sub_set", provider=provider, model=model) + note


def _delegation(args) -> str:
    if args == ["off"]:
        settings.put("delegation_target", "")
        return tr("sub_cleared")
    if len(args) == 2:
        return _set_delegation(args[0], args[1])
    if args:
        raise ValueError("provider model | off")
    return _ask_pair("delegation", tr("ask_sub_provider"), catalog.models,
                     lambda: _delegation(["off"]), _set_delegation)


def _tier(args) -> str:
    name, rest = args[0], args[1:]
    tiers = dict(settings.get("delegation_tiers") or {})
    if rest == ["default"]:
        tiers.pop(name, None)
    elif len(rest) == 2:
        problem = _check_pair(*rest)
        if problem:
            return problem
        tiers[name] = {"provider": rest[0], "model": rest[1]}
    else:
        raise ValueError("provider model | default")
    return _put("delegation_tiers", tiers)


def _backend(args) -> str:
    on = _switch(args)
    current = settings.CTX.backends.selected("delegation")
    try:
        with settings.LOCK:
            if on and current != settings.NAME:
                settings.put("delegation_inner", current or "default")
                settings.keep_state("last_backend", current or "default")
                settings.CTX.backends.select("delegation", settings.NAME)
            elif not on and current == settings.NAME:
                settings.CTX.backends.select("delegation", routing.inner_name())
    except (PermissionError, ValueError) as exc:
        return tr("backend_failed", error=exc)
    journal.event("backend", detail="on" if on else "off")
    return tr("backend_on" if on else "backend_off", inner=routing.inner_name())


# --- auxiliary -------------------------------------------------------------------------------------

def _aux(args) -> str:
    if is_managed():
        return tr("managed")
    if args in (["on"], ["off"]):
        return _put("aux_switch", args == ["on"])
    if len(args) == 3 and args[0] == "model":
        problem = _check_pair(args[1], args[2])
        if problem:
            return problem
        return _put("aux_target", f"{args[1]} / {args[2]}")
    if args in (["lean", "on"], ["lean", "off"]):
        return _think(["light", "none" if args[1] == "on" else "leave"])
    raise ValueError("on | off | model <provider> <model>")


def _task(args) -> str:
    if is_managed():
        return tr("managed")
    name, rest = args[0], args[1:]
    if name not in auxiliary.blocks(load_config_readonly()):
        return tr("no_task", task=name)
    rules = dict(settings.get("aux_tasks") or {})
    if rest == ["auto"]:
        rules.pop(name, None)
    elif rest == ["keep"]:
        rules[name] = {"peak": "keep"}
    elif len(rest) == 2:
        problem = _check_pair(*rest)
        if problem:
            return problem
        rules[name] = {"peak": "route", "provider": rest[0], "model": rest[1]}
    else:
        raise ValueError("auto | keep | provider model")
    return _put("aux_tasks", rules)


def _think(args) -> str:
    if is_managed():
        return tr("managed")
    scope, level = args
    if level != "leave" and level not in settings.LEVELS:
        raise ValueError(level)
    tasks = auxiliary.blocks(load_config_readonly())
    if scope == "light":
        names = [t for t in settings.LIGHT_TASKS if t in tasks]
    elif scope == "background":
        names = [t for t in settings.BACKGROUND_TASKS if t in tasks]
    elif scope == "all":
        names = list(tasks)
    elif scope in tasks:
        names = [scope]
    else:
        return tr("no_task", task=scope)
    changed, skipped = auxiliary.set_levels({name: level for name in names})
    lines = [tr("think_done", tasks=", ".join(changed)) if changed else tr("think_nothing")]
    if skipped:
        lines.append(tr("think_skipped", tasks=", ".join(skipped)))
    return "\n".join(lines)


# --- presets, backup, reset ------------------------------------------------------------------------

def _preset(args) -> str:
    (name,) = args
    preset = PRESETS.get(name)
    if preset is None:
        raise ValueError(" | ".join(PRESETS))
    for key, value in preset["set"].items():
        settings.put(key, value)
    if "light" in preset and not is_managed():
        _think(["light", preset["light"]])
        _think(["background", preset["background"]])
    journal.event("preset", detail=name)
    _apply()
    return tr("preset_done", name=name)


def _export(args) -> str:
    data = {key: settings.get(key) for key in settings.DEFAULTS if key != "delegation_inner"}
    data["aux_reasoning"] = auxiliary.levels()
    return json.dumps(data, ensure_ascii=False)


def _import(text: str) -> str:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("object")
    known = {k: v for k, v in data.items()
             if k in settings.DEFAULTS and k != "delegation_inner"
             and (k == "aux_reasoning" or type(v) is type(settings.DEFAULTS[k]))}
    wanted = known.pop("aux_reasoning", None)
    for key, value in known.items():
        settings.put(key, value)
    if isinstance(wanted, dict) and not is_managed():
        changes = {task: "leave" for task in auxiliary.levels()}
        changes.update({task: level for task, level in wanted.items() if level in settings.LEVELS})
        auxiliary.set_levels(changes)
    journal.event("import")
    _apply()
    return tr("imported", count=len(known) + (wanted is not None))


def _clear(args) -> str:
    journal.clear()
    return tr("cleared")


def _reset(args) -> str:
    if args != ["confirm"]:
        return tr("reset_ask")
    auxiliary.sync(restore=True)
    if not is_managed():
        auxiliary.set_levels({task: "leave" for task in auxiliary.levels()})
    if routing.backend_active():
        _backend(["off"])
    for key, value in settings.DEFAULTS.items():
        if key != "delegation_inner":
            settings.put(key, {} if value is None else value)
    settings.keep_state("override", {})
    settings.keep_state("kept", [])
    journal.event("reset")
    return tr("reset_done")


HANDLERS = {
    "status": lambda args: status(),
    "help": lambda args: tr("help"),
    "json": lambda args: json.dumps(state(), ensure_ascii=False),
    "options": lambda args: json.dumps(options(), ensure_ascii=False),
    "models": lambda args: _models_text(args[0]),
    "plan": _plan_text,
    "stats": _stats_text,
    "log": _log_text,
    "on": lambda args: _enable(args, True),
    "off": lambda args: _enable(args, False),
    "notify": lambda args: _put("notify", _switch(args)),
    "pause": _pause,
    "force": _force,
    "resume": _resume,
    "restore": _restore,
    "keep": _keep,
    "hours": _hours,
    "days": _days,
    "holidays": lambda args: _put("skip_cn_holidays", _switch(args)),
    "offdate": _offdate,
    "offdates": _offdates,
    "buffer": _buffer,
    "main": _choose_main,
    "model": _choose_main,
    "hide": _hide,
    "reasoning": _reasoning,
    "output": _output,
    "platform": _platform,
    "delegation": _delegation,
    "tier": _tier,
    "backend": _backend,
    "aux": _aux,
    "task": _task,
    "think": _think,
    "preset": _preset,
    "export": _export,
    "clear": _clear,
    "reset": _reset,
}


def command(raw: str = "", **_) -> str:
    text = str(raw or "").strip()
    if text.lower().startswith("set "):
        text = text[4:].strip()
    head, _, rest = text.partition(" ")
    head = head.lower() or "status"
    handler = HANDLERS.get(head)
    try:
        if head == "import":
            return _import(rest)
        if handler is None:
            return tr("unknown", word=head) + "\n" + tr("help")
        return handler(rest.split())
    except (ValueError, IndexError, TypeError) as exc:
        return tr("bad_value", error=exc)
