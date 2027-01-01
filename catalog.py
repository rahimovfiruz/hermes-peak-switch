"""Which models can be picked."""

from __future__ import annotations

import json
import logging
import time
import urllib.request

from . import settings
from .text import tr

# Hermes has no prices for OpenCode Go; its public catalog does. Read only when that provider is listed.
CATALOG_PROVIDER = "opencode-go"
CATALOG_URL = "https://opencode.ai/zen/go/v1/models"
# DeepSeek V4.1 Flash at peak, USD per 1M tokens: a dearer model is marked.
PEAK_PRICE_IN, PEAK_PRICE_OUT = 0.30, 1.20
# Hermes takes seconds to list providers and models, so an answer is reused for this long.
CACHE_SECONDS = 900

logger = logging.getLogger(__name__)

_cache: dict = {}


def cached(key: str, fetch):
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    value = fetch()
    _cache[key] = (time.monotonic(), value)
    return value


def _fetch_catalog() -> list:
    request = urllib.request.Request(CATALOG_URL, headers={"User-Agent": "peak-switch/3.0"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)["data"]


def catalog() -> list:
    return cached("catalog", _fetch_catalog)


def _providers() -> list:
    return [(row.id, row.label) for row in settings.CTX.models.providers() if row.model_count]


def connected() -> list:
    """``(id, name)`` of every connected provider."""
    return cached("providers", _providers)


def providers() -> list:
    """The connected providers a peak model can be picked from."""
    hidden = settings.hidden()
    return [row for row in connected() if row[0] not in hidden]


def _listed(provider: str) -> list:
    return cached(f"models:{provider}", lambda: list(settings.CTX.models.models(provider)))


def models(provider: str) -> list:
    return [] if provider in settings.hidden() else _listed(provider)


def usable(provider: str, model: str) -> bool:
    """Whether the pair can be a peak target: the settings form takes free text, so it may not exist
    or may be DeepSeek again."""
    if settings.is_deepseek(model):
        return False
    try:
        return model in models(provider)
    except Exception:
        logger.debug("peak-switch: could not list the models of %s", provider, exc_info=True)
        return False


def _wire(provider: str, model: str) -> str | None:
    from hermes_cli.model_switch import model_derived_api_mode  # Hermes has no public way to ask

    return model_derived_api_mode(provider, model)


def rewritable(provider: str, model: str) -> bool:
    """Whether a chat-completions request to *provider* stays valid with *model* named in it. Some providers
    serve their models over different wires, and a request keeps its own."""
    try:
        return cached(f"wire:{provider}:{model}", lambda: _wire(provider, model)) in (None, "chat_completions")
    except Exception:
        logger.debug("peak-switch: could not tell the wire of %s %s", provider, model, exc_info=True)
        return False  # the default model is changed instead, which works over any wire


# A subscription bills nothing per call, but a dearer model still spends more of it: judge these
# by the vendor's list price.
LIST_PRICE_OF = {"openai-codex": "openai"}


def _per_million(provider: str, model: str, kind: str):
    return settings.CTX.models.usage_cost(provider, model, {kind: 1_000_000})


def _catalog_entries(provider: str) -> dict:
    """``{model: entry}`` from the provider's own catalog, where Hermes has no prices."""
    if provider != CATALOG_PROVIDER:
        return {}
    try:
        return {entry["id"]: entry for entry in catalog()}
    except (OSError, ValueError, KeyError, TypeError):
        logger.debug("peak-switch: could not read the public catalog", exc_info=True)
        return {}


def _warnings(entry: dict) -> list:
    """What the catalog says against a model as a stand-in for DeepSeek."""
    go, limit = entry.get("go") or {}, entry.get("limit") or {}
    tools = (entry.get("capabilities") or {}).get("tools") or {}
    found = (
        ("own_peak", (entry.get("cost") or {}).get("multipliers")),
        ("trains", go.get("training") or not go.get("zdr", True)),
        ("regions", go.get("limited_regions")),
        ("no_tools", tools.get("supported") is False),
        ("small_context", 0 < (limit.get("context") or 0) < 1_000_000),
    )
    return [tr(key) for key, applies in found if applies]


def _described(provider: str, model: str, entry: dict | None) -> tuple:
    """``(cost, notes)``: input plus output per 1M tokens (``None`` when unknown) and what to say about it."""
    notes, priced_as = [], (provider, model)
    if entry:
        text = (entry.get("cost") or {}).get("text") or {}
        price = tuple((text.get(side) or {}).get("price") for side in ("input", "output"))
    else:
        if _per_million(provider, model, "input_tokens")["status"] == "included":
            notes.append(tr("subscription"))
            if provider not in LIST_PRICE_OF:  # no list to compare with
                return 0.0, notes
            priced_as = (LIST_PRICE_OF[provider], model.removesuffix("-900k"))  # same model, longer context
        price = tuple(_per_million(*priced_as, kind)["amount_usd"] for kind in ("input_tokens", "output_tokens"))
    if None in price:
        cost = None
        if not notes:
            notes.append(tr("no_price"))
    else:
        cost = price[0] + price[1]
        if price[0] > PEAK_PRICE_IN or price[1] > PEAK_PRICE_OUT:
            notes.append(tr("dearer"))
    return cost, notes + _warnings(entry or {})


def _listing(provider: str) -> dict:
    entries, found = _catalog_entries(provider), []
    for index, model in enumerate(models(provider)):
        if settings.is_deepseek(model):
            continue
        cost, notes = _described(provider, model, entries.get(model))
        found.append((cost is None, cost or 0.0, index, model, " \u00b7 ".join(notes)))
    return {model: note for *_, model, note in sorted(found)}


def peak_models(provider: str) -> dict:
    """``{model: note}``: every model the provider offers now, DeepSeek aside (read again every 15 minutes).
    Cheapest first, then the ones with no known price, in the provider's own order."""
    if provider in settings.hidden():
        return {}
    return cached(f"peak:{provider}", lambda: _listing(provider))


def provider_names() -> str:
    return ", ".join(slug for slug, _ in providers()) or tr("none")
