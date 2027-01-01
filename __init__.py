"""peak-switch: during DeepSeek peak hours, use cheaper models instead of DeepSeek.

Public plugin surfaces only (one lazy read of the delegation registry, see routing.lookup):

* main model - DeepSeek from any provider. A peak model of the same provider is written into the
  outgoing request (``llm_request`` middleware), so there is nothing to switch back; a model of
  another provider is written over Hermes' default model for the window (new chats only);
* subagents - a delegation backend that wraps the one already selected;
* auxiliary tasks - Hermes has no per-call seam, so their settings in config.yaml are changed
  for the peak window and put back afterwards.
"""

from __future__ import annotations

import atexit
import contextvars
import logging
import threading

from . import auxiliary, commands, journal, routing, schedule, settings

logger = logging.getLogger(__name__)

# How often the clock is checked against config.yaml, and the counts are saved.
WATCH_SECONDS = 30


def tick() -> None:
    """One pass of the background thread."""
    peak = schedule.current()["peak"] and bool(settings.get("enabled"))
    if settings.state("last_peak", False) != peak:
        settings.keep_state("last_peak", peak)
        journal.event("peak_start" if peak else "peak_end")
    auxiliary.sync()
    routing.inner_name()  # notes the subagent backend, in case Peak switch is picked in Settings next
    journal.flush()


def _watch(stop: threading.Event) -> None:
    # Waits first: one-shot commands also load plugins and should exit without touching config.yaml.
    while not stop.wait(WATCH_SECONDS):
        try:
            tick()
        except Exception:
            logger.warning("peak-switch: the periodic check failed", exc_info=True)


def _unload(stop: threading.Event) -> None:
    stop.set()
    try:
        auxiliary.sync(restore=True)
        journal.flush()
    except Exception:
        logger.warning("peak-switch: could not restore the models", exc_info=True)


def register(ctx):
    settings.CTX = ctx
    ctx.register_middleware("llm_request", routing.on_llm_request)
    ctx.register_hook("post_api_request", journal.on_api_request)
    ctx.register_hook("post_auxiliary_call", journal.on_auxiliary_call)
    ctx.register_delegation_provider(routing.PeakDelegationProvider())
    ctx.register_command("peak", commands.command,
                         description="DeepSeek peak hours: schedule, models used during them, statistics",
                         args_hint="[status|plan|stats|pause|force|resume|keep|preset|help]")
    stop = threading.Event()
    # The copied contexts keep the thread and the exit hook in the profile that loaded the plugin.
    threading.Thread(target=contextvars.copy_context().run, args=(_watch, stop), name="peak-switch",
                     daemon=True).start()
    atexit.register(contextvars.copy_context().run, journal.flush)
    ctx.on_unload(lambda: _unload(stop))
