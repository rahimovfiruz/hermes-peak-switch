"""Peak Switch behaviour, with stand-ins for Hermes: ``python -m unittest discover -s tests``."""
import copy
import importlib.util
import json
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

CONFIG: dict = {}
SESSION = {"HERMES_SESSION_ID": ""}


def _stub(name, **members):
    module = types.ModuleType(name)
    module.__dict__.update(members)
    sys.modules[name] = module


class _RouteError(Exception):
    pass


def _merged(old, new):
    if not (isinstance(old, dict) and isinstance(new, dict)):
        return copy.deepcopy(new)
    return {**copy.deepcopy(old), **{k: _merged(old.get(k), v) for k, v in new.items() if not (v is None and isinstance(old.get(k), dict))}}


def _save(config, merge_existing=False):
    config = _merged(CONFIG, config) if merge_existing else copy.deepcopy(config)
    CONFIG.clear()
    CONFIG.update(config)


class _ModelMap:
    """Stands in for a delegation backend with named routes."""

    route_keys = ("provider", "model")

    def task_parameters(self, config):
        return {"option": {"enum": ["Cheap", "Escalate"]}}

    def description(self, config):
        return ""

    def route_task(self, task, config):
        model = "deepseek-v4.1-pro" if task.get("option") == "Escalate" else "deepseek-v4.1-flash"
        return {"provider": "opencode-go", "model": model, "label": task.get("option") or "Cheap"}


_stub("agent")
_stub("agent.delegation_provider", DelegationProvider=object, DelegationRouteError=_RouteError)
_stub("agent.delegation_registry", backend_status=lambda name: (_ModelMap(), None))
_stub("gateway")
_stub("gateway.session_context", get_session_env=lambda name, default="": SESSION.get(name, default))
_stub("hermes_cli")
DEFAULTS = {}  # what Hermes merges under config.yaml; CONFIG is the file itself
_stub("hermes_cli.config", is_managed=lambda: False, DEFAULT_CONFIG=DEFAULTS, save_config=_save,
      load_config=lambda: _merged(DEFAULTS, CONFIG), load_config_readonly=lambda: _merged(DEFAULTS, CONFIG),
      read_raw_config=lambda: copy.deepcopy(CONFIG))
# As in Hermes: None for a provider with one wire, the model's own wire where there are several.
_stub("hermes_cli.model_switch",
      model_derived_api_mode=lambda provider, model: "anthropic_messages" if "claude" in model else None)

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("peak_switch", ROOT / "__init__.py",
                                              submodule_search_locations=[str(ROOT)])
plugin = importlib.util.module_from_spec(spec)
sys.modules["peak_switch"] = plugin
spec.loader.exec_module(plugin)

from peak_switch import auxiliary, catalog, commands, journal, routing, schedule, settings  # noqa: E402


class Store(dict):
    def set(self, key, value):
        self[key] = copy.deepcopy(value)

    def get(self, key, default=None):
        return copy.deepcopy(super().get(key, default))


class Backends:
    def __init__(self):
        self.name = "model_map"

    def selected(self, kind):
        return self.name

    def select(self, kind, name):
        self.name = name


class Context:
    """Settings live in the fake config.yaml, as in Hermes, so a stale rewrite of it would show."""

    def __init__(self):
        self.state, self.backends = Store(), Backends()

    @property
    def settings(self):
        return CONFIG.get("plugin_settings", {})

    def get_config(self, key, default=None):
        return copy.deepcopy(self.settings.get(key, default))

    def set_config(self, key, value):
        _save({"plugin_settings": {key: value}}, merge_existing=True)


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


PEAK, OFF_PEAK = utc("2027-01-08T02:00"), utc("2027-01-08T05:00")  # a Friday
MODEL_FACTS = {"api": {"chat-completions": {}}, "go": {"zdr": True},
               "cost": {"text": {"input": {"price": 0.1}, "output": {"price": 0.4}}},
               "capabilities": {"tools": {"supported": True}}, "modalities": {"input": ["image"]},
               "limit": {"context": 1_000_000, "output": 65536}}


class Base(unittest.TestCase):
    def setUp(self):
        CONFIG.clear()
        CONFIG.update({
            "model": {"provider": "opencode-go", "default": "deepseek-v4.1-flash"},
            "auxiliary": {
                "vision": {"provider": "auto", "model": ""},
                "title_generation": {"provider": "opencode-go", "model": "deepseek-v4.1-flash"},
                "compression": {"provider": "opencode-go", "model": "hy4-flash", "reasoning_effort": "none"},
                "approval": {"provider": "openrouter", "model": "deepseek/deepseek-chat"},
                "curator": {"provider": "auto", "model": ""},
                "transient_retries": 2,
            },
            "delegation": {"backends": {"model_map": {"default": "Cheap"}}},
            "plugin_settings": {"main_target": "opencode-go / hy4-flash"},
        })
        SESSION["HERMES_SESSION_ID"] = ""
        self.ctx = settings.CTX = Context()
        journal._pending.clear()
        journal._requests.clear()
        catalog._cache.clear()
        catalog.cached("providers", lambda: [("opencode-go", "Go"), ("gemini", "Gemini")])
        catalog.cached("models:gemini", lambda: ["gemini-3.5-flash-lite"])
        catalog.cached("models:opencode-go", lambda: ["hy4-flash", "mimo", "deepseek-v4.1-flash"])
        catalog.cached("catalog", lambda: [{"id": name, **MODEL_FACTS} for name in ("hy4-flash", "mimo")])
        self.at(PEAK)

    def at(self, moment):
        settings.now = lambda: moment

    def run_command(self, text):
        return commands.command(text)

    def route(self, task):
        block = CONFIG["auxiliary"][task]
        return block["provider"], block["model"]


class Form(Base):
    def test_a_mistyped_pair_never_reaches_a_route(self):
        self.ctx.set_config("aux_switch", True)
        self.ctx.set_config("aux_target", "gemni / gemini-3.5-flash-lite")
        self.ctx.set_config("delegation_target", "gemini / no-such-model")
        catalog.cached("models:gemni", lambda: [])
        self.assertEqual(auxiliary.default_target(), {"provider": "opencode-go", "model": "hy4-flash"})
        self.assertEqual(routing.delegation_choice(), ("", ""))
        self.assertEqual(len(commands.ignored_pairs()), 2)
        self.assertIn("no-such-model", self.run_command("status"))

    def test_a_listed_pair_is_used(self):
        self.ctx.set_config("delegation_target", "gemini / gemini-3.5-flash-lite")
        self.assertEqual(routing.delegation_choice(), ("gemini", "gemini-3.5-flash-lite"))
        self.assertEqual(commands.ignored_pairs(), [])
        self.run_command("delegation off")
        self.assertEqual(settings.get("delegation_target"), "")
        self.assertEqual(routing.delegation_choice(), ("", ""))

    def test_every_model_is_offered_and_follows_the_provider(self):
        prices = {"lite": (0.1, 0.4), "big": (2.0, 12.0), "unknown": (None, None)}

        def usage_cost(provider, model, usage):
            if provider in ("codex", "openai-codex"):
                return {"amount_usd": 0.0, "status": "included", "label": ""}
            read, written = prices[model]
            return {"amount_usd": read if "input_tokens" in usage else written, "status": "estimated", "label": ""}

        self.ctx.models = types.SimpleNamespace(usage_cost=usage_cost)
        catalog.cached("models:gemini-x", lambda: list(prices))
        catalog.cached("models:codex", lambda: ["mini"])
        self.assertEqual(catalog.peak_models("gemini-x"),
                         {"lite": "", "big": "dearer than DeepSeek at peak", "unknown": "price unknown"})
        self.assertEqual(json.loads(self.run_command("models codex"))["notes"], {"mini": "subscription"})
        catalog.cached("models:openai-codex", lambda: ["big", "lite", "lite-900k"])
        self.assertEqual(list(catalog.peak_models("openai-codex")), ["lite", "lite-900k", "big"])
        self.assertEqual(list(catalog.peak_models("opencode-go")), ["hy4-flash", "mimo"])  # no DeepSeek
        catalog._cache.clear()  # fifteen minutes later the list is read again
        catalog.cached("models:gemini-x", lambda: [])
        self.assertEqual(catalog.peak_models("gemini-x"), {})

    def test_the_catalog_marks_what_speaks_against_a_model(self):
        trains = {**MODEL_FACTS, "go": {"zdr": False, "training": True}, "capabilities": {},
                  "limit": {"context": 200_000}}
        catalog._cache.clear()
        catalog.cached("models:opencode-go", lambda: ["hy4-flash", "mimo"])
        catalog.cached("catalog", lambda: [{"id": "hy4-flash", **MODEL_FACTS}, {"id": "mimo", **trains}])
        self.assertEqual(catalog.peak_models("opencode-go"),
                         {"hy4-flash": "", "mimo": "may train on your prompts · context under 1M"})


class Calendar(Base):
    def test_windows_weekends_and_holidays(self):
        rules = schedule.rules()
        self.assertTrue(schedule.is_peak(PEAK, rules))
        self.assertFalse(schedule.is_peak(OFF_PEAK, rules))
        self.assertFalse(schedule.is_peak(utc("2027-01-09T02:00"), rules))  # Saturday
        self.assertFalse(schedule.is_peak(utc("2027-01-01T02:00"), rules))  # holiday
        self.assertEqual(schedule.next_change(PEAK, rules), utc("2027-01-08T04:00"))
        self.assertEqual(schedule.next_change(utc("2027-01-08T11:00"), rules), utc("2027-01-11T01:00"))

    def test_margins_days_off_and_own_windows(self):
        self.run_command("buffer 10 5")
        rules = schedule.rules()
        self.assertTrue(schedule.is_peak(utc("2027-01-08T00:51"), rules))
        self.assertTrue(schedule.is_peak(utc("2027-01-08T04:04"), rules))
        self.assertFalse(schedule.is_peak(utc("2027-01-08T04:05"), rules))
        self.assertEqual(schedule.next_change(PEAK, rules), utc("2027-01-08T04:05"))
        self.run_command("offdate 2027-01-08")
        self.assertEqual(schedule.current()["reason"], "off_date")
        self.run_command("offdate clear")
        self.run_command("days sat,sun")
        self.assertFalse(schedule.current()["peak"])

    def test_windows_are_entered_in_local_time(self):
        offset = schedule.local_offset(PEAK)
        self.run_command("hours 06:00-07:30, 12:00-13:00")
        stored = schedule.parse_windows(settings.get("windows"))
        self.assertEqual(schedule.shift(stored, offset), schedule.parse_windows("06:00-07:30, 12:00-13:00"))
        self.run_command("hours reset")
        self.assertEqual(settings.get("windows"), settings.DEFAULTS["windows"])
        self.assertIn("/peak help", self.run_command("hours 25:00-26:00"))

    def test_upcoming_and_timeline(self):
        rules = schedule.rules()
        windows = schedule.upcoming(PEAK, rules, 3)
        self.assertEqual(windows[0], (PEAK, utc("2027-01-08T04:00")))
        self.assertEqual(windows[1], (utc("2027-01-08T06:00"), utc("2027-01-08T10:00")))
        self.assertEqual(schedule.day_segments(utc("2027-01-08T00:00"), rules), [[60, 240], [360, 600]])

    def test_timeline_matches_the_clock_minute_by_minute(self):
        self.run_command("buffer 90 100")  # the margins make the two windows touch
        self.run_command("hours 22:00-02:00, 03:00-05:00")
        self.run_command("offdate 2027-01-12")
        rules = schedule.rules()
        for day in ("2027-01-08", "2027-01-11", "2027-01-12", "2027-01-13"):
            midnight = utc(f"{day}T00:00") - timedelta(hours=5)
            flags = [schedule.is_peak(midnight + timedelta(minutes=i), rules) for i in range(1440)]
            segments = schedule.day_segments(midnight, rules)
            self.assertEqual(flags, [any(a <= i < b for a, b in segments) for i in range(1440)], day)


class Manual(Base):
    def test_pause_force_resume_and_expiry(self):
        self.run_command("pause 30m")
        self.assertEqual(schedule.current()["reason"], "paused")
        self.assertFalse(schedule.current()["peak"])
        self.at(PEAK + timedelta(minutes=31))
        self.assertTrue(schedule.current()["peak"])
        self.at(OFF_PEAK)
        self.run_command("force 1h")
        self.assertTrue(schedule.current()["peak"])
        self.run_command("resume")
        self.assertFalse(schedule.current()["peak"])

    def test_pause_until_the_end_of_the_window(self):
        self.run_command("pause window")
        self.assertEqual(schedule.current()["until"], utc("2027-01-08T04:00"))

    def test_restore_puts_models_back_and_holds_off(self):
        self.run_command("aux on")
        self.assertEqual(self.route("vision"), ("opencode-go", "hy4-flash"))
        self.run_command("restore")
        self.assertEqual(self.route("vision"), ("auto", ""))
        auxiliary.sync()
        self.assertEqual(self.route("vision"), ("auto", ""))


class MainModel(Base):
    def request(self, model="deepseek-v4.1-flash", platform="telegram", session="s1", **extra):
        return routing.on_llm_request(provider="opencode-go", api_mode="chat_completions", platform=platform,
                                      session_id=session, api_request_id="r1", request={"model": model, **extra})

    def test_rewritten_only_at_peak(self):
        got = self.request(reasoning_effort="high", max_tokens=400_000, extra_body={"thinking": 1})["request"]
        self.assertEqual((got["model"], got["max_tokens"], got["extra_body"]), ("hy4-flash", 65536, {}))
        self.assertNotIn("reasoning_effort", got)
        self.at(OFF_PEAK)
        self.assertIsNone(self.request())

    def test_reasoning_and_output(self):
        self.run_command("main mimo")  # a model of the default provider
        self.run_command("reasoning none")
        self.run_command("output 2000")
        got = self.request("deepseek-v4.1-pro", max_completion_tokens=5000)["request"]
        self.assertEqual((got["model"], got["max_completion_tokens"]), ("mimo", 2000))
        self.assertEqual(got["extra_body"], {"reasoning_effort": "none"})
        self.run_command("main off")
        self.assertIsNone(self.request())
        self.assertIn("/peak help", self.run_command("main a b c"))

    def test_platform_and_chat_exceptions(self):
        self.run_command("platform telegram off")
        self.assertIsNone(self.request())
        self.assertIsNotNone(self.request(platform="cli"))
        SESSION["HERMES_SESSION_ID"] = "s2"
        self.run_command("keep")
        self.assertIsNone(self.request(platform="cli", session="s2"))
        self.run_command("keep off")
        self.assertIsNotNone(self.request(platform="cli", session="s2"))

    def test_tokens_of_rerouted_requests_are_counted(self):
        self.request()
        journal.on_api_request(api_request_id="r1", usage={"prompt_tokens": 100, "output_tokens": 7})
        journal.flush()
        row = journal.totals()["main"]["deepseek-v4.1-flash → hy4-flash"]
        self.assertEqual((row["n"], row["in"], row["out"]), (1, 100, 7))


class Subagents(Base):
    def setUp(self):
        super().setUp()
        self.ctx.set_config("delegation_inner", "model_map")

    def move(self, option=""):
        return routing.PeakDelegationProvider().route_task({"option": option}, CONFIG["delegation"])

    def test_default_and_per_route_models(self):
        self.assertEqual(self.move()["model"], "hy4-flash")  # no pick of their own: as the main chat
        self.run_command("delegation gemini gemini-3.5-flash-lite")
        self.assertEqual(self.move()["model"], "gemini-3.5-flash-lite")
        self.run_command("tier Escalate opencode-go mimo")
        self.assertEqual(self.move("Escalate")["model"], "mimo")
        self.assertEqual(self.move("Cheap")["model"], "gemini-3.5-flash-lite")
        other = {"provider": "gemini", "model": "gemini-3-pro"}
        self.assertEqual(routing.move_route(dict(other)), other)  # not DeepSeek: left alone
        self.run_command("delegation off")
        self.run_command("main off")
        self.assertEqual(self.move()["model"], "deepseek-v4.1-flash")  # nothing to move to
        self.run_command("delegation gemini gemini-3.5-flash-lite")
        self.at(OFF_PEAK)
        self.assertEqual(self.move("Escalate")["model"], "deepseek-v4.1-pro")

    def test_backend_and_plan(self):
        self.run_command("delegation gemini gemini-3.5-flash-lite")
        self.run_command("backend on")
        self.assertEqual(self.ctx.backends.name, "peak-switch")
        names = [row["name"] for row in commands.plan() if row["area"] == "sub"]
        self.assertEqual(names, ["Cheap", "Escalate"])
        self.run_command("backend off")
        self.assertEqual(self.ctx.backends.name, "model_map")

    def test_picking_the_backend_in_settings_keeps_the_previous_one(self):
        self.assertEqual(routing.PeakDelegationProvider().summary.split("'")[1], "model_map")
        self.ctx.backends.select("delegation", "peak-switch")  # Settings, not /peak backend on
        self.assertEqual(routing.inner_name(), "model_map")
        self.run_command("backend off")
        self.assertEqual(self.ctx.backends.name, "model_map")

    def test_deepseek_is_not_a_target(self):
        self.assertIn("DeepSeek", self.run_command("tier Cheap opencode-go deepseek-v4.1-flash"))


class Auxiliary(Base):
    def test_rules_can_be_removed_again(self):
        self.ctx.set_config("delegation_inner", "model_map")
        for command in ("tier Cheap opencode-go mimo", "task curator keep", "think curator low",
                        "tier Cheap default", "task curator auto", "think curator leave"):
            self.run_command(command)
        for key in settings.NO_RULE:
            self.assertEqual(settings.get(key) or {}, {}, key)
        self.assertNotIn("reasoning_effort", CONFIG["auxiliary"]["curator"].get("extra_body", {}))

    def test_moved_for_the_window_and_restored(self):
        self.run_command("aux on")
        self.run_command("aux off")
        start = copy.deepcopy(CONFIG)
        start["plugin_settings"]["aux_switch"] = True
        self.run_command("aux on")
        self.assertEqual(self.route("vision"), ("opencode-go", "hy4-flash"))
        self.assertEqual(self.route("approval"), ("opencode-go", "hy4-flash"))  # DeepSeek from another provider
        self.assertEqual(self.route("compression"), ("opencode-go", "hy4-flash"))  # was not on DeepSeek
        self.assertEqual(auxiliary.sync(), [])
        self.at(OFF_PEAK)
        auxiliary.sync()
        self.assertEqual(CONFIG, start)

    def test_rules_per_task(self):
        self.run_command("aux on")
        self.run_command("task vision keep")
        self.assertEqual(self.route("vision"), ("auto", ""))
        self.run_command("task curator gemini gemini-3.5-flash-lite")
        self.assertEqual(self.route("curator"), ("gemini", "gemini-3.5-flash-lite"))
        self.run_command("task compression gemini gemini-3.5-flash-lite")  # not on DeepSeek: left alone
        self.assertEqual(self.route("compression"), ("opencode-go", "hy4-flash"))
        self.run_command("aux off")  # tasks with a rule of their own still move
        self.assertEqual(self.route("title_generation"), ("opencode-go", "deepseek-v4.1-flash"))
        self.assertEqual(self.route("curator"), ("gemini", "gemini-3.5-flash-lite"))
        self.run_command("task curator auto")
        self.assertEqual(self.route("curator"), ("auto", ""))

    def test_fallbacks_and_the_mixture_of_agents_move_too(self):
        deepseek = {"provider": "opencode-go", "model": "deepseek-v4.1-flash"}
        other = {"provider": "gemini", "model": "gemini-3-pro"}
        CONFIG["fallback_providers"] = [dict(deepseek), dict(other)]
        CONFIG["moa"] = {"presets": {"default": {"reference_models": [dict(deepseek)], "aggregator": dict(other)}}}
        CONFIG["auxiliary"]["vision"]["fallback_chain"] = [dict(deepseek)]
        start = copy.deepcopy(CONFIG)
        auxiliary.sync()
        peak = {"provider": "opencode-go", "model": "hy4-flash"}
        self.assertEqual(CONFIG["fallback_providers"], [peak, other])
        self.assertEqual(CONFIG["moa"]["presets"]["default"], {"reference_models": [peak], "aggregator": other})
        self.assertEqual(CONFIG["auxiliary"]["vision"]["fallback_chain"], [peak])
        rows = [row["peak"] for row in commands.plan() if row["area"] == "other"]
        self.assertEqual(rows, ["opencode-go \u00b7 hy4-flash"] * 3)
        self.at(OFF_PEAK)
        auxiliary.sync()
        self.assertEqual(CONFIG, start)

    def test_config_yaml_is_left_as_it_was(self):
        """Tasks that exist only as Hermes defaults are written for the window and taken out after it;
        built-in presets are not written at all."""
        builtin = {"provider": "openrouter", "model": "deepseek/deepseek-v4-pro"}
        DEFAULTS.update({
            "auxiliary": {task: {"provider": "auto", "model": "", "timeout": 30} for task in ("vision", "mcp")},
            "moa": {"presets": {"default": {"reference_models": [builtin]}}},
        })
        self.addCleanup(DEFAULTS.clear)
        for setup in (None, {"vision": {"extra_body": {"x": 1}}}):
            with self.subTest(auxiliary=setup):
                self.at(PEAK)
                CONFIG.pop("auxiliary", None)
                if setup:
                    CONFIG["auxiliary"] = copy.deepcopy(setup)
                start = copy.deepcopy(CONFIG)
                self.assertEqual(sorted(auxiliary.sync()), ["mcp", "vision"])
                self.assertEqual(CONFIG["auxiliary"]["vision"]["model"], "hy4-flash")
                self.assertNotIn("moa", CONFIG)
                self.at(OFF_PEAK)
                auxiliary.sync()
                self.assertEqual(CONFIG, start)

    def test_a_hand_edit_is_kept(self):
        self.run_command("aux on")
        CONFIG["auxiliary"]["curator"].update(provider="gemini", model="gemini-3.5-flash-lite")
        self.at(OFF_PEAK)
        auxiliary.sync()
        self.assertEqual(self.route("curator"), ("gemini", "gemini-3.5-flash-lite"))
        self.assertEqual(self.route("vision"), ("auto", ""))

    def test_nothing_moves_when_off(self):
        self.ctx.set_config("aux_switch", False)
        self.assertEqual(auxiliary.sync(), [])
        self.assertEqual(self.route("vision"), ("auto", ""))

    def test_deepseek_tasks_move_without_being_asked(self):
        self.assertEqual(auxiliary.sync(), ["vision", "title_generation", "approval", "curator"])
        self.assertEqual(self.route("compression"), ("opencode-go", "hy4-flash"))  # was not on DeepSeek

    def test_reasoning_levels_are_remembered(self):
        self.run_command("think curator low")
        self.assertEqual(auxiliary.levels(), {"curator": "low"})

    def test_reasoning_levels_and_their_way_back(self):
        start = copy.deepcopy(CONFIG)
        self.run_command("think light none")
        self.assertEqual(CONFIG["auxiliary"]["compression"]["extra_body"], {"reasoning_effort": "none"})
        self.assertEqual(CONFIG["auxiliary"]["compression"]["reasoning_effort"], "")
        self.assertEqual(auxiliary.levels(), {"compression": "none", "title_generation": "none", "vision": "none"})
        self.run_command("think vision high")
        self.assertEqual(CONFIG["auxiliary"]["vision"]["extra_body"], {"reasoning_effort": "high"})
        self.run_command("think all leave")
        for task, block in start["auxiliary"].items():
            if isinstance(block, dict):
                got = CONFIG["auxiliary"][task]
                self.assertEqual(got.get("reasoning_effort", ""), block.get("reasoning_effort", ""), task)
                self.assertEqual(got.get("extra_body", {}), block.get("extra_body", {}), task)

    def test_tasks_handled_by_the_old_token_saver_are_known(self):
        self.ctx.state.set("lean", {"vision": {"reasoning_effort": "", "extra_body": {}}})
        self.assertEqual(auxiliary.levels(), {"vision": "none"})


class AnyProvider(Base):
    """DeepSeek wherever it comes from, moved to a model wherever the user has one."""

    DIRECT = {"provider": "deepseek", "default": "deepseek-chat", "base_url": "https://api.deepseek.com/v1",
              "api_mode": "chat_completions", "context_length": 128000, "temperature": 0.2}

    def setUp(self):
        super().setUp()
        catalog.cached("models:deepseek", lambda: ["deepseek-chat", "deepseek-reasoner"])
        catalog.cached("models:openrouter", lambda: ["deepseek/deepseek-chat", "qwen/qwen-flash"])
        CONFIG["plugin_settings"] = {}

    def request(self, provider, model):
        return routing.on_llm_request(provider=provider, api_mode="chat_completions", platform="cli",
                                      session_id="s1", request={"model": model})

    def direct(self):
        CONFIG["model"] = dict(self.DIRECT)
        return self.run_command("main gemini gemini-3.5-flash-lite")

    def test_nothing_moves_until_a_model_is_picked(self):
        self.run_command("aux on")
        self.assertIsNone(self.request("opencode-go", "deepseek-v4.1-flash"))
        self.assertEqual(auxiliary.sync(), [])
        self.assertEqual(self.route("title_generation"), ("opencode-go", "deepseek-v4.1-flash"))
        self.assertIn("/peak main", self.run_command("status"))

    def test_every_spelling_of_deepseek(self):
        for name in ("deepseek-v4.1-flash", "deepseek/deepseek-chat", "deepseek-ai/DeepSeek-V3", "us.deepseek.r1",
                     "@cf/deepseek-ai/deepseek-r1"):
            self.assertTrue(settings.is_deepseek(name), name)
        for name in ("hy4-flash", "qwen/qwen-flash", "", None):
            self.assertFalse(settings.is_deepseek(name), name)

    def test_a_chat_is_rewritten_on_whichever_provider_the_peak_model_is(self):
        self.run_command("main openrouter qwen/qwen-flash")
        got = self.request("openrouter", "deepseek/deepseek-chat")["request"]
        self.assertEqual(got["model"], "qwen/qwen-flash")
        self.assertIsNone(self.request("opencode-go", "deepseek-v4.1-flash"))  # a request cannot change provider

    def test_another_provider_takes_over_the_default_model_and_gives_it_back(self):
        self.assertIn("only new chats", self.direct())
        self.assertEqual(CONFIG["model"], {"provider": "gemini", "default": "gemini-3.5-flash-lite", "temperature": 0.2})
        self.assertEqual(auxiliary.main_route(CONFIG), ("deepseek", "deepseek-chat"))
        self.assertEqual(auxiliary.sync(), [])
        self.assertIn("only new chats", self.run_command("status"))
        self.assertTrue(json.loads(self.run_command("json"))["main"]["moved"])
        self.at(OFF_PEAK)
        # The default model and the tasks that follow it come back together.
        self.assertEqual(auxiliary.sync(), ["default model", "vision", "title_generation", "approval", "curator"])
        self.assertEqual(CONFIG["model"], self.DIRECT)
        self.assertEqual(settings.state("main_moved", {}), {})
        self.assertIn("main_restored", self.run_command("log"))

    def test_auxiliary_follows_the_users_default_while_it_is_moved(self):
        CONFIG["model"] = dict(self.DIRECT)
        self.run_command("aux on")
        self.run_command("main gemini gemini-3.5-flash-lite")
        auxiliary.sync()
        self.assertEqual(self.route("vision"), ("gemini", "gemini-3.5-flash-lite"))  # "auto" was on DeepSeek
        self.at(OFF_PEAK)
        auxiliary.sync()
        self.assertEqual((CONFIG["model"], self.route("vision")), (self.DIRECT, ("auto", "")))

    def test_pause_and_off_give_the_default_model_back(self):
        self.direct()
        self.run_command("pause 1h")
        self.assertEqual(CONFIG["model"], self.DIRECT)
        self.run_command("resume")
        self.assertEqual(CONFIG["model"]["provider"], "gemini")
        self.run_command("off")
        self.assertEqual(CONFIG["model"], self.DIRECT)

    def test_a_model_picked_by_hand_in_the_window_is_kept(self):
        self.direct()
        CONFIG["model"] = {"provider": "openrouter", "default": "qwen/qwen-flash"}
        self.at(OFF_PEAK)
        auxiliary.sync()
        self.assertEqual(CONFIG["model"], {"provider": "openrouter", "default": "qwen/qwen-flash"})

    def test_an_inline_key_is_never_copied_or_moved(self):
        CONFIG["model"] = {**self.DIRECT, "api_key": "secret-value"}
        self.run_command("main gemini gemini-3.5-flash-lite")
        self.assertEqual(CONFIG["model"]["provider"], "deepseek")
        self.assertNotIn("secret-value", json.dumps(dict(self.ctx.state)))

    def test_a_hidden_provider_is_not_offered(self):
        self.assertEqual([slug for slug, _ in catalog.providers()], ["opencode-go", "gemini"])
        self.run_command("hide gemini on")
        self.assertEqual([slug for slug, _ in catalog.providers()], ["opencode-go"])
        self.assertEqual(catalog.peak_models("gemini"), {})
        self.assertIn("not available", self.run_command("main gemini gemini-3.5-flash-lite"))
        self.run_command("hide gemini off")
        self.assertIn("gemini", [slug for slug, _ in catalog.providers()])

    def test_a_provider_without_prices_still_offers_its_models(self):
        self.ctx.models = types.SimpleNamespace(
            usage_cost=lambda *_: {"amount_usd": None, "status": "unknown", "label": ""})
        self.assertEqual(catalog.peak_models("openrouter"), {"qwen/qwen-flash": "price unknown"})

    def test_another_wire_of_the_same_provider_moves_new_chats_only(self):
        usual = {"provider": "nous", "default": "deepseek/deepseek-v4.1-flash", "base_url": "https://x/v1",
                 "api_mode": "chat_completions"}
        CONFIG["model"] = dict(usual)
        catalog.cached("providers", lambda: [("nous", "Nous")])
        catalog.cached("models:nous", lambda: ["anthropic/claude-x", "qwen/qwen-flash"])
        self.ctx.models = types.SimpleNamespace(
            usage_cost=lambda *_: {"amount_usd": None, "status": "unknown", "label": ""})
        self.assertIn("only new chats", self.run_command("main nous anthropic/claude-x"))
        self.assertIsNone(self.request("nous", "deepseek/deepseek-v4.1-flash"))
        self.assertEqual(CONFIG["model"], {"provider": "nous", "default": "anthropic/claude-x",
                                           "base_url": "https://x/v1"})
        self.assertFalse(commands.state()["main"]["live"])
        self.at(OFF_PEAK)
        auxiliary.sync()
        self.assertEqual(CONFIG["model"], usual)
        self.at(PEAK)
        self.run_command("main nous qwen/qwen-flash")  # the same wire: the request is renamed instead
        self.assertEqual(CONFIG["model"], usual)
        self.assertEqual(self.request("nous", "deepseek/deepseek-v4.1-flash")["request"]["model"], "qwen/qwen-flash")
        self.assertTrue(commands.state()["main"]["live"])


class Reports(Base):
    def test_auxiliary_usage_and_journal(self):
        journal.on_auxiliary_call(aux_task="compression", outcome="success",
                                  usage={"prompt_tokens": 50, "output_tokens": 5, "reasoning_tokens": 2})
        journal.on_auxiliary_call(aux_task="compression", usage=None, outcome="failed")
        journal.flush()
        row = journal.totals()["aux"]["compression"]
        self.assertEqual((row["n"], row["failed"], row["in"], row["reasoning"]), (2, 1, 50, 2))
        self.assertIn("compression", self.run_command("stats 7"))
        plugin.tick()
        self.assertIn("peak_start", self.run_command("log"))
        self.run_command("clear")
        self.assertEqual(journal.totals(), {})

    def test_state_for_the_panel(self):
        state = json.loads(self.run_command("json"))
        self.assertEqual(state["v"], 4)
        self.assertEqual((state["main"]["provider"], state["main"]["model"]), ("opencode-go", "hy4-flash"))
        self.assertEqual(state["main"]["default"], "opencode-go · deepseek-v4.1-flash")
        self.assertTrue(state["peak"])
        self.assertEqual([row["task"] for row in state["aux"]["rows"]][:2], ["compression", "title_generation"])
        self.assertTrue(any(row["area"] == "main" and row["changed"] for row in state["plan"]))
        for text in ("status", "plan", "help"):
            self.assertTrue(self.run_command(text))

    def test_presets_backup_and_reset(self):
        self.run_command("preset saver")
        self.assertEqual(settings.get("lead_minutes"), 5)
        self.assertEqual(auxiliary.levels()["curator"], "low")
        self.assertEqual(self.route("vision"), ("opencode-go", "hy4-flash"))
        backup = self.run_command("export")
        self.assertIn("/peak reset confirm", self.run_command("reset"))
        self.run_command("reset confirm")
        self.assertEqual(settings.get("lead_minutes"), 0)
        self.assertEqual(auxiliary.levels(), {})
        self.assertEqual(self.route("vision"), ("auto", ""))
        self.run_command("import " + backup)
        self.assertEqual(settings.get("lead_minutes"), 5)
        self.assertEqual(auxiliary.levels()["curator"], "low")

    def test_unknown_and_bad_input(self):
        self.assertIn("/peak", self.run_command("frobnicate"))
        for text in ("pause soon", "buffer 500 0", "preset nothing", "days funday", "import [1]"):
            self.assertIn("/peak help", self.run_command(text), text)


if __name__ == "__main__":
    unittest.main()
