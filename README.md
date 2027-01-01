# Peak Switch

A Hermes Agent plugin that decides what runs while DeepSeek bills at the peak rate.

It is tied to DeepSeek, not to a provider: DeepSeek served by any connected provider (DeepSeek
directly, an aggregator, a subscription) can be moved to a model on any connected provider. Nothing
moves until you pick a peak model.

DeepSeek's peak hours are Monday to Friday, 01:00-04:00 and 06:00-10:00 UTC, except Chinese public
holidays. The plugin shows them in your local time, and you can change them.

## What it switches

Only what runs on DeepSeek: wherever it is used, it moves for the peak window and comes back after
it. Everything else is left as it is.

| Work | How | Where it can go |
|---|---|---|
| Main chat, peak model of the same provider | The outgoing request is rewritten, in open and new chats. The session stays on DeepSeek. | A model of that provider |
| Main chat, peak model of another provider | Hermes' default model (`model.provider`, `model.default`) is changed for the peak window and restored afterwards. New chats only. | Any connected provider |
| Subagents | A `peak-switch` delegation backend wraps the backend you already use. | Any connected provider |
| Auxiliary tasks (vision, titles, curator, ...) | Their `auxiliary.<task>` provider and model are changed for the peak window and restored afterwards. On by default. | Any connected provider |
| Fallback models and your Mixture of Agents presets | Their DeepSeek entries in config.yaml are changed for the window and restored afterwards. | The main peak model, else the auxiliary one |

## What you can control

- **Main chat:** one peak model for every DeepSeek model. Reasoning level and answer limit for
  rewritten requests. Platforms that stay on DeepSeek, and single chats with `/peak keep`.
- **Providers:** DeepSeek is moved whichever provider serves it, and comes back after the window.
  `/peak hide <name> on` keeps a provider from being offered as a target.
- **Subagents:** they go where the main chat goes unless you pick a model for them; if your
  delegation backend has named routes, each can have its own.
- **Per auxiliary task:** automatic, never move, or a model of your choice, and a reasoning level
  (all day). `reasoning_effort` on a task is not honoured by every model; the plugin sets
  `extra_body.reasoning_effort`, which `hy4-flash`, DeepSeek and Gemini flash-lite accept.
- **Time:** your own peak hours, weekdays, holidays, extra days without peak, minutes to switch
  early or to stay late.
- **Right now:** pause (an hour, until the window ends, or until you resume), force peak mode,
  put the models back.
- **Safety:** presets; settings
  backup and restore; full reset.
- **Statistics:** rerouted requests and subtasks, auxiliary calls with token counts (7 and 30 days)
  and a journal of what the plugin changed.

## Install

```bash
hermes plugins install rahimovfiruz/hermes-peak-switch
hermes plugins enable peak-switch
hermes gateway restart
```

Restart Hermes Desktop too, if you use it. Each Hermes profile has its own plugins: for another one,
put `-p <profile>` after `hermes`.

**Desktop: switch the panel on.** Hermes ships the Desktop half of a plugin switched off. Open
Capabilities > Plugins, find Peak Switch and turn on its Desktop switch. Until then Desktop shows
only the switches of the short settings form built from the manifest: models are picked in the panel.

**Picking a model** takes two dropdowns: the provider, then any of its models. Every connected
provider is offered, with every model it lists except DeepSeek; the list is read again every 15
minutes. Cheapest first where the price is known (Hermes' price table; for a ChatGPT subscription,
OpenAI's list price). Nothing is filtered out, so read the marks: "dearer than DeepSeek at peak",
"price unknown", and for OpenCode Go also "may train on your prompts", "has its own peak price",
"not in every region", "no tools" and "context under 1M".

## Use

**Desktop:** *Peak Switch* in the sidebar (also Settings > Plugins) opens the panel with the tabs
Overview, Models, Auxiliary, Schedule and Journal. The statusbar label shows the countdown and opens
quick controls. English and Russian, following the app language.

**Any chat surface:**

```
/peak                  status
/peak plan             what would move at peak
/peak stats [days]     counts
/peak log              journal
/peak help             every command
```

The most used: `/peak main <provider> <model>`, `/peak pause 1h`, `/peak resume`, `/peak aux on`,
`/peak task <task> keep`, `/peak think light none`, `/peak hours 06:00-09:00, 11:00-15:00` (your
local time).

## What it changes and sends

Read this before installing.

- **config.yaml.** Its own settings under `plugins.entries.peak-switch`. With a peak model of
  another provider than your default, or one served over another wire: the `model:` block, at the start and end of each peak window
  (skipped when that block holds an inline `api_key`, which is never copied). With auxiliary switching
  on, or a model chosen for a task: the provider and model of that task if it runs on DeepSeek, at
  the start and end of each peak window. DeepSeek entries you have under `fallback_providers`,
  `fallback_model`, a task's `fallback_chain` and `moa`: their provider and model, the same way (an
  entry with its own `base_url` or key is left alone; Hermes' built-in presets are not written). A
  key the window had to add is removed again. When you set a reasoning level: `reasoning_effort` and
  `extra_body` of that auxiliary task. With the subagent backend: `delegation.backend`. Previous values are kept in the
  plugin's state and put back; a model you changed by hand in the meantime is left as you set it.
- **Data.** Requests, subagent tasks and auxiliary content (including images for vision) go to the
  provider you pick instead of DeepSeek.
- **What it records.** Counts of requests and tokens, and a list of its own changes, in its plugin
  state. No prompts, answers or files. It reads the usage numbers through the `post_api_request`
  and `post_auxiliary_call` hooks.
- **Network.** Only when OpenCode Go is connected: to price and mark its models it reads
  `https://opencode.ai/zen/go/v1/models` (no key, no data sent). Providers and models are listed
  through Hermes.
- **Background work.** A thread compares the clock with the peak window every 30 seconds.
- **Internal imports.** Hermes has no public way to wrap another delegation backend or to ask which
  wire a model uses, so the plugin reads `agent.delegation_registry` and `hermes_cli.model_switch`,
  and the panel's route looks up its command in `hermes_cli.plugins`. If a release moves the first,
  subagent switching stops; the second, only new chats move; the third, the panel stops answering.

## Limits

- A few calls Hermes makes on request have no setting to change (the kanban dashboard's task
  estimate, a plugin's side question): they run on the chat's model at peak too.
- A request cannot change provider or wire. So a peak model of another provider (or wire) reaches
  new chats that use the default model; chats already open, and chats you gave a model of their own,
  stay on DeepSeek. Platform and single-chat exceptions do not apply to that case.
- A DeepSeek model is recognised by its name, whatever the provider prefix.
- Reasoning levels are set only for providers checked to accept them (OpenCode Go, DeepSeek, Gemini).
- The Chinese holiday list covers 2027.
- If Hermes is killed during a peak window, changed values are restored the next time it starts.
- A new pause or schedule reaches other running Hermes processes at their next request or within
  30 seconds.

## Uninstall

```
/peak reset confirm
```

puts models, reasoning and the delegation backend back; then `hermes plugins remove peak-switch`.

## Tests

```bash
python -m unittest discover -s tests
```

The tests use stand-ins for Hermes and need no installation or API key.
