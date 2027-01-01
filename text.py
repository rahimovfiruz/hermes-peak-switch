"""What /peak says, in English and Russian (following Hermes' display language)."""

from __future__ import annotations

from hermes_cli.config import load_config_readonly

# (English, Russian)
TEXT = {
    "help": (
        "/peak - status | plan | stats [days] | log\n"
        "now: pause [30m|2h|window] | force [1h] | resume | restore | keep [off] | on | off\n"
        "schedule: hours <06:00-09:00, ...|reset> | days <mon-fri> | holidays on|off | offdate <date|a..b|clear> "
        "| buffer <before> <after>\n"
        "main: main [<provider> <model>|off] | reasoning drop|none|low|medium|high "
        "| output <tokens> | platform <name> on|off\n"
        "providers: hide <name> on|off (never offer it)\n"
        "subagents: delegation [provider model|off] | tier <name> <provider model|default> | backend on|off\n"
        "auxiliary: aux on|off | aux model <provider> <model> | task <task> auto|keep|<provider model> "
        "| think <task|light|all> leave|none|low|medium|high\n"
        "other: preset saver|balanced|main | notify on|off | export | import <json> | clear | reset confirm",
        "/peak — статус | plan — что будет в пик | stats [дней] | log — журнал\n"
        "сейчас: pause [30m|2h|window] | force [1h] | resume | restore | keep [off] | on | off\n"
        "расписание: hours <06:00-09:00, ...|reset> | days <mon-fri> | holidays on|off | offdate <дата|a..b|clear> "
        "| buffer <до> <после>\n"
        "основная модель: main [<провайдер> <модель>|off] "
        "| reasoning drop|none|low|medium|high | output <токены> | platform <имя> on|off\n"
        "провайдеры: hide <имя> on|off (не предлагать)\n"
        "subagents: delegation [провайдер модель|off] | tier <имя> <провайдер модель|default> | backend on|off\n"
        "auxiliary: aux on|off | aux model <провайдер> <модель> | task <задача> auto|keep|<провайдер модель> "
        "| think <задача|light|all> leave|none|low|medium|high\n"
        "прочее: preset saver|balanced|main | notify on|off | export | import <json> | clear | reset confirm"),
    "unknown": ("peak-switch: unknown command {word!r}.", "peak-switch: неизвестная команда {word!r}."),
    "bad_value": ("peak-switch: not accepted ({error}). /peak help", "peak-switch: не принято ({error}). /peak help"),
    "saved": ("peak-switch: saved.", "peak-switch: сохранено."),
    "enabled": ("peak-switch enabled.", "peak-switch включён."),
    "disabled": ("peak-switch disabled.", "peak-switch выключен."),
    "state_on": ("peak-switch: on", "peak-switch: включён"),
    "state_off": ("peak-switch: off", "peak-switch: выключен"),
    "now_peak": ("now: PEAK until {until} ({reason})", "сейчас: ПИК до {until} ({reason})"),
    "now_off": ("now: off-peak until {until} ({reason})", "сейчас: не пик до {until} ({reason})"),
    "forever": ("you resume", "ручного возврата"),
    "reason_schedule": ("schedule", "по расписанию"),
    "reason_holiday": ("Chinese holiday", "праздник Китая"),
    "reason_off_date": ("your day off", "ваш выходной"),
    "reason_day_off": ("day without peak", "день без пика"),
    "reason_paused": ("paused by you", "пауза по вашей команде"),
    "reason_forced": ("forced by you", "включено вручную"),
    "hours": ("peak hours (local time): {hours}; days: {days}", "пиковые часы (местное время): {hours}; дни: {days}"),
    "holidays": ("; except Chinese holidays", "; кроме праздников Китая"),
    "margins": ("margins: {lead} min before, {tail} min after", "запас: {lead} мин до, {tail} мин после"),
    "main_line": ("main: {source} → {target}", "основная модель: {source} → {target}"),
    "main_none": ("main: {current} stays, no peak model chosen: /peak main <provider> <model>",
                  "основная модель: {current} остаётся, модель на пик не выбрана: /peak main <провайдер> <модель>"),
    "main_not_deepseek": ("main: your default {current} stays (not DeepSeek); peak model: {target}",
                          "основная модель: ваша модель по умолчанию {current} остаётся (не DeepSeek); "
                          "модель на пик: {target}"),
    "main_new_only": ("  only new chats move (another provider or wire); Hermes' default model is changed for the "
                      "window and put back",
                      "  переходят только новые чаты (другой провайдер или протокол); модель Hermes по умолчанию "
                      "меняется на время пика и возвращается"),
    "main_moved_now": ("  the default model is moved now", "  модель по умолчанию сейчас переведена"),
    "main_cleared": ("peak-switch: the main chat keeps its model at peak.",
                     "peak-switch: основная модель в пик больше не меняется."),
    "subscription": ("subscription", "по подписке"),
    "ignored": ("ignored, Hermes does not know this pair: {pairs}", "пропущено, Hermes не знает такой пары: {pairs}"),
    "aux_to": ("  auxiliary go to: {route}", "  auxiliary переходят на: {route}"),
    "keeps": ("stays", "остаётся"),
    "sub_line": ("subagents {name}: {now} → {peak}", "subagents {name}: {now} → {peak}"),
    "sub_default": ("(default)", "(по умолчанию)"),
    "sub_inactive": ("  subagents are not switched until /peak backend on",
                     "  subagents не переключаются, пока не сделано /peak backend on"),
    "sub_none": ("subagents: nothing to move", "subagents: переключать нечего"),
    "aux_line": ("auxiliary at peak: {moves} of {total} tasks move", "auxiliary в пик: переходят {moves} из {total} задач"),
    "aux_task_line": ("  {task}: {now} → {peak}", "  {task}: {now} → {peak}"),
    "aux_moved": ("  moved now: {tasks}", "  сейчас переведены: {tasks}"),
    "other_line": ("fallbacks and Mixture of Agents on DeepSeek: {count}",
                   "запасные модели и Mixture of Agents на DeepSeek: {count}"),
    "think_line": ("reasoning set by the plugin: {listing}", "рассуждения, заданные плагином: {listing}"),
    "think_none": ("reasoning: left as you set it", "рассуждения: как заданы у вас"),
    "today": ("today: {requests} requests rerouted, {subtasks} subtasks, {aux} auxiliary calls",
              "сегодня: запросов переведено {requests}, подзадач {subtasks}, вызовов auxiliary {aux}"),
    "see_help": ("/peak help - all commands", "/peak help — все команды"),
    "ask_main": ("Provider for the main chat at peak?", "Провайдер основного чата в пиковые часы?"),
    "main_set": ("peak-switch: main model at peak is {provider} · {model}.",
                 "peak-switch: основная модель в пиковые часы — {provider} · {model}."),
    "no_price": ("price unknown", "цена неизвестна"),
    "dearer": ("dearer than DeepSeek at peak", "дороже DeepSeek в пик"),
    "own_peak": ("has its own peak price", "своя пиковая цена"),
    "trains": ("may train on your prompts", "может учиться на ваших запросах"),
    "regions": ("not in every region", "не во всех регионах"),
    "no_tools": ("no tools", "без инструментов"),
    "small_context": ("context under 1M", "контекст меньше 1M"),
    "bad_pair": ("peak-switch: {provider} · {model} is not available. Providers: {providers}.",
                 "peak-switch: {provider} · {model} не подходит. Провайдеры: {providers}."),
    "deepseek_target": ("peak-switch: the peak model cannot be DeepSeek.",
                        "peak-switch: модель на время пика не может быть DeepSeek."),
    "none": ("none", "нет"),
    "sub_set": ("peak-switch: subagents at peak use {provider} · {model}.",
                "peak-switch: subagents в пиковые часы — {provider} · {model}."),
    "sub_need_backend": ("To apply it: /peak backend on, then start a new chat.",
                         "Чтобы это заработало: /peak backend on, потом новый чат."),
    "sub_cleared": ("peak-switch: subagents go where the main chat goes at peak.",
                    "peak-switch: subagents в пик идут туда же, куда основной чат."),
    "providers_usage": (
        "Providers: {providers}\nChoose: /peak {command} <provider> <model> | cancel: /peak {command} off",
        "Провайдеры: {providers}\nВыбрать: /peak {command} <провайдер> <модель> | отменить: /peak {command} off"),
    "ask_sub_provider": ("Provider for subagents at peak?", "Провайдер для subagents в пиковые часы?"),
    "ask_model": ("Which {provider} model?", "Какая модель {provider}?"),
    "dont_switch": ("Do not switch", "Не переключать"),
    "models_of": ("{provider} models: {models}", "Модели {provider}: {models}"),
    "backend_failed": ("peak-switch: could not switch the delegation backend: {error}",
                       "peak-switch: не удалось переключить delegation backend: {error}"),
    "backend_on": ("peak-switch: delegation backend is peak-switch (wrapping {inner}). Applies from a new chat.",
                   "peak-switch: delegation backend — peak-switch (поверх {inner}). Действует с нового чата."),
    "backend_off": ("peak-switch: delegation backend is {inner}. Applies from a new chat.",
                    "peak-switch: delegation backend — {inner}. Действует с нового чата."),
    "managed": ("peak-switch: this is a managed install, its config cannot be changed.",
                "peak-switch: это управляемая установка, её настройки менять нельзя."),
    "think_done": ("peak-switch: reasoning updated for: {tasks}.", "peak-switch: рассуждения изменены у: {tasks}."),
    "think_nothing": ("peak-switch: nothing to change.", "peak-switch: менять нечего."),
    "think_skipped": ("Left as they are (provider not verified): {tasks}.",
                      "Оставлены как есть (провайдер не проверен): {tasks}."),
    "no_task": ("peak-switch: no auxiliary task {task!r}.", "peak-switch: нет auxiliary-задачи {task!r}."),
    "paused": ("peak-switch: paused until {until}. DeepSeek stays as you set it.",
               "peak-switch: пауза до {until}. Всё работает как у вас настроено."),
    "forced": ("peak-switch: peak mode forced until {until}.", "peak-switch: режим пика включён до {until}."),
    "resumed": ("peak-switch: back to the schedule.", "peak-switch: снова по расписанию."),
    "restored": ("peak-switch: models put back; paused until {until}.",
                 "peak-switch: модели возвращены; пауза до {until}."),
    "restored_only": ("peak-switch: models put back.", "peak-switch: модели возвращены."),
    "keep_on": ("peak-switch: this chat stays on DeepSeek at peak.", "peak-switch: этот чат в пик остаётся на DeepSeek."),
    "keep_off": ("peak-switch: this chat is switched as usual.", "peak-switch: этот чат переключается как обычно."),
    "keep_unknown": ("peak-switch: no chat id here; use this inside a chat.",
                     "peak-switch: здесь нет идентификатора чата; используйте внутри чата."),
    "preset_done": ("peak-switch: preset {name} applied.", "peak-switch: пресет {name} применён."),
    "no_stats": ("No counts yet.", "Счётчиков пока нет."),
    "stats_title": ("peak-switch, last {days} d.", "peak-switch за {days} дн."),
    "stats_main": ("rerouted requests", "переведённые запросы"),
    "stats_kept": ("stayed on DeepSeek", "остались на DeepSeek"),
    "stats_sub": ("rerouted subtasks", "переведённые подзадачи"),
    "stats_aux": ("auxiliary calls (all day)", "вызовы auxiliary (за весь день)"),
    "stats_row": ("  {name}: {n}", "  {name}: {n}"),
    "stats_tokens": ("  {name}: {n} · in {inp} · out {out} · reasoning {reasoning}",
                     "  {name}: {n} · вход {inp} · выход {out} · рассуждения {reasoning}"),
    "no_events": ("The journal is empty.", "Журнал пуст."),
    "cleared": ("peak-switch: statistics and journal cleared.", "peak-switch: статистика и журнал очищены."),
    "reset_ask": ("This restores the models and reasoning, and puts every setting back to default. "
                  "Confirm: /peak reset confirm",
                  "Вернутся модели и рассуждения, все настройки плагина станут по умолчанию. "
                  "Подтвердить: /peak reset confirm"),
    "reset_done": ("peak-switch: everything is back to default.", "peak-switch: всё возвращено к значениям по умолчанию."),
    "imported": ("peak-switch: imported {count} settings.", "peak-switch: загружено настроек: {count}."),
    "peak_tag": ("peak", "пик"),
}


def language() -> str:
    try:
        value = str((load_config_readonly().get("display") or {}).get("language") or "")
    except Exception:
        return "en"
    return "ru" if value.lower().startswith("ru") else "en"


def tr(key: str, **values) -> str:
    return TEXT[key][1 if language() == "ru" else 0].format(**values)
