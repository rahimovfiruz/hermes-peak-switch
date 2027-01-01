"""What only config.yaml can move, changed for the peak window and put back:

* auxiliary tasks - Hermes has no per-call seam for them (their reasoning level is set all day);
* fallback chains and Mixture of Agents presets - their calls never pass the request rewrite;
* the default model, when the peak model belongs to another provider - a request rewrite cannot
  change a chat's provider.
"""

from __future__ import annotations

import logging
from typing import Any, Mapping

from hermes_cli.config import (DEFAULT_CONFIG, is_managed, load_config, load_config_readonly, read_raw_config,
                               save_config)

from . import catalog, journal, schedule, settings

logger = logging.getLogger(__name__)

# The keys of config.yaml's ``model:`` block that belong to one model and its endpoint.
ROUTE_KEYS = ("default", "model", "provider", "base_url", "api_mode", "context_length", "key_env", "api_key_env")


def blocks(config: Mapping[str, Any]) -> dict:
    return {task: block for task, block in (config.get("auxiliary") or {}).items() if isinstance(block, dict)}


def _model_block(config: Mapping[str, Any]) -> dict:
    model = config.get("model")
    return dict(model) if isinstance(model, dict) else {"default": str(model or "")}


def _model_route(block: Mapping[str, Any]) -> dict:
    return {"provider": str(block.get("provider") or ""),
            "model": str(block.get("default") or block.get("model") or "")}


def main_route(config: Mapping[str, Any]) -> tuple[str, str]:
    """The default model as the user set it, even while a peak one is written over it."""
    block = _model_block(config)
    record = settings.state("main_moved", {})
    if record and _model_route(block) == record["set"]:
        block = record["original"]
    route = _model_route(block)
    return route["provider"], route["model"]


def effective(block: Mapping[str, Any], config: Mapping[str, Any]) -> tuple[str, str]:
    """The provider and model a task runs on; ``auto`` follows the main model."""
    provider = str(block.get("provider") or "auto")
    model = str(block.get("model") or "")
    if provider in ("auto", "main"):
        main_provider, main_model = main_route(config)
        return main_provider, model or main_model
    return provider, model


def on_deepseek(block: Mapping[str, Any], config: Mapping[str, Any]) -> bool:
    if block.get("base_url"):
        return False
    return settings.is_deepseek(effective(block, config)[1])


def _route_of(block: Mapping[str, Any]) -> dict:
    return {"provider": str(block.get("provider") or "auto"), "model": str(block.get("model") or "")}


def default_target(picks=None) -> dict | None:
    """The first usable pick. Tasks without a rule take the auxiliary pick, else the main chat's."""
    for provider, model in picks or (settings.pair("aux_target"), settings.main_target()):
        if provider and catalog.usable(provider, model):
            return {"provider": provider, "model": model}
    return None


def rule_of(task: str) -> dict:
    rule = (settings.get("aux_tasks") or {}).get(task)
    return dict(rule) if isinstance(rule, Mapping) else {"peak": "auto"}


def target_for(task: str, block: Mapping[str, Any], config: Mapping[str, Any]) -> dict | None:
    """Where *task* goes at peak, judged by its usual settings; ``None`` to leave it."""
    if not on_deepseek(block, config):
        return None  # only DeepSeek is moved; a custom endpoint is never counted, it overrides both keys
    rule = rule_of(task)
    if rule.get("peak") == "keep":
        return None
    if rule.get("peak") == "route" and rule.get("provider") and rule.get("model"):
        target = {"provider": str(rule["provider"]), "model": str(rule["model"])}
        return None if effective(block, config) == (target["provider"], target["model"]) else target
    return default_target() if settings.get("aux_switch") else None


def peak_block(block: Mapping[str, Any]) -> dict | None:
    """What the ``model:`` block becomes at peak when renaming the request is not enough (another
    provider, or another wire of the same one); ``None`` when nothing is to be written over it."""
    route = _model_route(block)
    provider, model = settings.main_target()
    if provider in ("", "custom") or not settings.is_deepseek(route["model"]):
        return None
    same = provider == route["provider"]
    if same and catalog.rewritable(provider, model):
        return None
    if block.get("api_key") or block.get("api"):
        return None  # an inline key belongs to this endpoint, and plugin state is no place for a copy
    if not catalog.usable(provider, model):
        return None
    # The same provider keeps its endpoint and key; only the wire follows the new model.
    dropped = ("default", "model", "api_mode", "context_length") if same else ROUTE_KEYS
    kept = {k: v for k, v in block.items() if k not in dropped}
    return {**kept, "provider": provider, "default": model}


def _sync_default(active: bool) -> list[str]:
    record = settings.state("main_moved", {})
    if not (active or record):
        return []
    config = load_config()
    block = _model_block(config)
    ours = bool(record) and _model_route(block) == record["set"]
    usual = record["original"] if ours else block  # a model picked by hand meanwhile is the new usual one
    wanted = peak_block(usual) if active else None
    if wanted is None:
        if ours:
            config["model"] = usual
            save_config(config)
        if record:
            settings.keep_state("main_moved", {})
        if not ours:
            return []
        kind, moved = "main_restored", usual
    else:
        if ours and _model_route(block) == _model_route(wanted):
            return []
        # Saved before the write, so a crash in between can still be restored.
        settings.keep_state("main_moved", {"original": dict(usual), "set": _model_route(wanted)})
        config["model"] = wanted
        save_config(config)
        kind, moved = "main_moved", wanted
    detail = " \u00b7 ".join(filter(None, _model_route(moved).values()))
    logger.info("peak-switch: default model %s: %s", kind.split("_")[1], detail)
    journal.event(kind, detail=detail)
    return ["default model"]


# --- writing, and leaving config.yaml as it was ------------------------------------------------------

def _missing(patch: Mapping, config: Any, path: tuple = ()):
    """The key paths of *patch* that *config* does not have."""
    for key, value in patch.items():
        if not isinstance(config, Mapping) or key not in config:
            yield [*path, key]
        elif isinstance(value, Mapping):
            yield from _missing(value, config[key], (*path, key))


def _write(patch: dict) -> None:
    """Write only *patch* over config.yaml, noting the keys it had to add for the restore to take out."""
    added = settings.state("added_keys", [])
    new = [path for path in _missing(patch, read_raw_config()) if path not in added]
    if new:
        settings.keep_state("added_keys", added + new)
    save_config(patch, merge_existing=True)


def _repeats(value: Any, default: Any) -> bool:
    """Whether *value* says nothing that *default* does not already say."""
    if isinstance(value, Mapping) and isinstance(default, Mapping):
        return all(key in default and _repeats(item, default[key]) for key, item in value.items())
    return value == default


def _drop_added() -> None:
    """Take out the keys a peak write added to config.yaml, unless they now say more than the default."""
    added = settings.state("added_keys", [])
    if not added:
        return
    config = read_raw_config()
    dropped = False
    for path in sorted(added, key=len, reverse=True):
        holder, default = config, DEFAULT_CONFIG
        for key in path[:-1]:
            holder = holder.get(key) if isinstance(holder, dict) else None
            default = default.get(key) if isinstance(default, Mapping) else None
        key = path[-1]
        if (isinstance(holder, dict) and isinstance(default, Mapping) and key in holder and key in default
                and _repeats(holder[key], default[key])):
            del holder[key]
            dropped = True
    if dropped:
        save_config(config)
    settings.keep_state("added_keys", [])


# --- fallback chains and Mixture of Agents ----------------------------------------------------------

def slots(config: Mapping[str, Any]):
    """``(name, root, block)`` for each ``{provider, model}`` named in a fallback chain or a Mixture of
    Agents preset; *root* is the keys of the setting that holds it. Give it config.yaml as written:
    Hermes' built-in presets name DeepSeek too, and those are not the user's to have rewritten."""
    roots = [("fallback_providers",), ("fallback_model",), ("moa",), ("delegation", "fallback_providers")]
    roots += [("auxiliary", task, "fallback_chain") for task in blocks(config)]

    def walk(node, path):
        if isinstance(node, dict):
            if "provider" in node and "model" in node:
                yield path, node
            for key, value in node.items():
                yield from walk(value, path + (str(key),))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                yield from walk(value, path + (str(index),))

    for root in roots:
        node = config
        for key in root:
            node = node.get(key) if isinstance(node, Mapping) else None
        for path, block in walk(node, root):
            yield ".".join(path), root, block


def _slot(block: Mapping[str, Any], record) -> tuple[dict, dict, bool]:
    """``(route now, the user's own route, whether the one now is ours)``."""
    now = {"provider": str(block.get("provider") or ""), "model": str(block.get("model") or "")}
    ours = bool(record) and now == record["set"]
    return now, record["original"] if ours else now, ours


def _slot_movable(block: Mapping[str, Any], usual: Mapping[str, str]) -> bool:
    # An endpoint or key of its own would stay behind and answer for the new model.
    return settings.is_deepseek(usual["model"]) and not (block.get("base_url") or block.get("api_key"))


def _slot_target() -> dict | None:
    """The main chat's pick, else the auxiliary one: these entries stand in for the main model."""
    return default_target((settings.main_target(), settings.pair("aux_target")))


def slot_rows() -> list:
    """The fallback and Mixture of Agents entries that are DeepSeek, and where they go at peak."""
    stored, found = settings.state("slots_moved", {}), []
    target = _slot_target() if settings.get("enabled") else None
    for name, _, block in slots(read_raw_config()):
        usual = _slot(block, stored.get(name))[1]
        if _slot_movable(block, usual):
            found.append({"name": name, **usual, "target": target})
    return found


def _sync_slots(active: bool) -> list[str]:
    stored = settings.state("slots_moved", {})
    if not active and not stored:
        return []
    config = read_raw_config()
    target = _slot_target() if active else None
    moved, moves, returns, changed = {}, [], [], set()
    for name, root, block in slots(config):
        now, usual, ours = _slot(block, stored.get(name))
        if target and _slot_movable(block, usual):
            moved[name] = {"original": usual, "set": target}
            if now != target:
                block.update(target)
                moves.append(name)
                changed.add(root)
        elif ours:
            block.update(usual)
            returns.append(name)
            changed.add(root)
    if changed:
        # Saved before the write, so a crash in between can still be restored.
        settings.keep_state("slots_moved", {**stored, **moved})
        patch: dict = {}
        for root in changed:  # only these settings are written, as for the tasks
            source, holder = config, patch
            for key in root[:-1]:
                source, holder = source[key], holder.setdefault(key, {})
            holder[root[-1]] = source[root[-1]]
        _write(patch)
    if moved != settings.state("slots_moved", {}):
        settings.keep_state("slots_moved", moved)
    for kind, names in (("routes_moved", moves), ("routes_restored", returns)):
        if names:
            logger.info("peak-switch: fallbacks and MoA %s: %s", kind.split("_")[1], ", ".join(names))
            journal.event(kind, tasks=names)
    return moves + returns


def sync(restore: bool = False) -> list[str]:
    """Bring config.yaml in line with the moment; what was changed."""
    with settings.LOCK:
        if is_managed():
            return []
        active = (not restore and bool(settings.get("enabled"))
                  and schedule.current()["peak"])
        changed = _sync_default(active) + _sync_slots(active) + _sync_tasks(active)
        if not active:
            _drop_added()
        return changed


def _sync_tasks(active: bool) -> list[str]:
    stored = settings.state("aux_moved", {})
    if not active and not stored:
        return []
    config = load_config()
    tasks = blocks(config)
    moved = {task: dict(record) for task, record in stored.items()}
    moves, returns = [], []
    for task, block in tasks.items():
        current = _route_of(block)
        record = moved.get(task)
        ours = bool(record) and current == record["set"]
        usual = record["original"] if ours else current
        target = target_for(task, {**block, **usual}, config) if active else None
        if target is None:
            moved.pop(task, None)  # nothing to do, or the user gave it another model: leave it alone
            if ours:
                block.update(usual)
                returns.append(task)
        else:
            moved[task] = {"original": usual, "set": target}
            if current != target:
                block.update(target)
                moves.append(task)
    if not active:
        moved = {}
    if moves or returns:
        # Saved before the write, so a crash in between can still be restored.
        settings.keep_state("aux_moved", {**stored, **moved})
        # Only these keys are written, so a change made meanwhile by another process survives.
        _write({"auxiliary": {task: _route_of(tasks[task]) for task in moves + returns}})
    if moved != settings.state("aux_moved", {}):
        settings.keep_state("aux_moved", moved)
    if moves:
        logger.info("peak-switch: auxiliary moved for the peak: %s", ", ".join(moves))
        journal.event("aux_moved", tasks=moves)
    if returns:
        logger.info("peak-switch: auxiliary restored: %s", ", ".join(returns))
        journal.event("aux_restored", tasks=returns)
    return moves + returns


# --- reasoning level, all day ----------------------------------------------------------------------

def levels() -> dict:
    """``{task: level}`` for the tasks whose reasoning the plugin sets."""
    value = settings.get("aux_reasoning")
    if value is None:  # the token saver of earlier versions: only "none"
        return {task: "none" for task in settings.state("lean", {})}
    return dict(value)


def set_levels(changes: Mapping[str, str]) -> tuple[list[str], list[str]]:
    """Set or (``leave``) give back the reasoning of tasks. ``(changed, skipped)``.

    ``reasoning_effort`` in the task block is sent as ``reasoning: {...}``, which some models
    ignore; ``extra_body.reasoning_effort`` is what they honour.
    """
    with settings.LOCK:
        saved = dict(settings.state("lean", {}))
        wanted = levels()
        config = load_config()
        tasks = blocks(config)
        changed, skipped = [], []
        for task, level in changes.items():
            block = tasks.get(task)
            if block is None:
                continue
            extra = dict(block.get("extra_body") or {})
            if level == "leave":
                original = saved.pop(task, None)
                was = wanted.pop(task, None)
                if original is not None and extra.get("reasoning_effort") == was:
                    block.update(original)
                    changed.append(task)
                continue
            if level not in settings.LEVELS:
                raise ValueError(f"level {level!r}")
            if effective(block, config)[0] not in settings.REASONING_PROVIDERS:
                skipped.append(task)
                continue
            wanted[task] = level
            if extra.get("reasoning_effort") == level and not block.get("reasoning_effort"):
                continue
            saved.setdefault(task, {"reasoning_effort": block.get("reasoning_effort", ""),
                                    "extra_body": dict(block.get("extra_body") or {})})
            extra.pop("reasoning", None)
            extra["reasoning_effort"] = level
            block["reasoning_effort"] = ""
            block["extra_body"] = extra
            changed.append(task)
        settings.keep_state("lean", saved)
        if changed:
            save_config(config)
            journal.event("reasoning", tasks=changed)
        settings.put("aux_reasoning", wanted)  # after the write above, which holds the old value
        return changed, skipped


# --- for the panel and /peak -----------------------------------------------------------------------

def rows(config: Mapping[str, Any] | None = None) -> list:
    config = config if config is not None else load_config_readonly()
    moved = settings.state("aux_moved", {})
    wanted = levels()
    found = []
    for task, block in blocks(config).items():
        record = moved.get(task)
        ours = bool(record) and _route_of(block) == record["set"]
        usual = {**block, **record["original"]} if ours else block
        provider, model = effective(usual, config)
        rule = rule_of(task)
        target = target_for(task, usual, config) if settings.get("enabled") else None
        found.append({
            "task": task,
            "light": task in settings.LIGHT_TASKS,
            "follows_main": str(usual.get("provider") or "auto") in ("auto", "main"),
            "provider": provider,
            "model": model,
            "deepseek": on_deepseek(usual, config),
            "rule": rule.get("peak", "auto"),
            "rule_provider": rule.get("provider", ""),
            "rule_model": rule.get("model", ""),
            "target": target,
            "moved": ours,
            "level": wanted.get(task, "leave"),
        })
    order = {task: i for i, task in enumerate(settings.LIGHT_TASKS + settings.BACKGROUND_TASKS)}
    return sorted(found, key=lambda row: (order.get(row["task"], len(order)), row["task"]))
