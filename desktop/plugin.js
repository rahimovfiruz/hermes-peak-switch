/**
 * Peak Switch: a control page for DeepSeek peak hours, and a statusbar chip with quick controls.
 *
 * Everything goes through the plugin's own /peak command, served by dashboard/plugin_api.py:
 *   ctx.rest('/command', { method: 'POST', body: { arg } }) -> { output }
 *   arg: 'json' (state) | 'options' | 'models <provider>' | any other /peak command
 */
import {
  Badge,
  Button,
  ConfirmDialog,
  host,
  Popover,
  PopoverContent,
  PopoverTrigger,
  ROUTES_AREA,
  SegmentedControl,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  SIDEBAR_NAV_AREA,
  STATUSBAR_AREAS,
  Switch,
  Textarea,
  usePluginI18n
} from '@hermes/plugin-sdk'
import { jsx, jsxs } from 'react/jsx-runtime'
import { useCallback, useEffect, useState } from 'react'

const ID = 'peak-switch'
const PAGE = '/peak-switch'
const LEVELS = ['none', 'low', 'medium', 'high']

// --- words -----------------------------------------------------------------------------------------

const STRINGS = {
  en: {
    chipLoading: 'peak …',
    chipOff: 'peak: off',
    chipPaused: 'peak: paused',
    chipPeak: (model, time) => (model ? `PEAK → ${model} until ${time}` : `PEAK until ${time}`),
    chipNext: left => `peak in ${left}`,
    chipTitle: to => `At peak: DeepSeek → ${to}`,
    chipNoModel: 'No peak model chosen yet',
    newOnly: 'new chats only',
    notDeepseek: 'not DeepSeek',
    mainNow: 'Your default now',
    mainModel: 'Peak model',
    mainSame: 'Same provider as your default: open and new chats move.',
    mainOther: 'Only new chats move: this model needs another connection than open chats use. Hermes’ default model is changed for the window and put back.',
    mainMoved: 'The default model is moved now.',
    routes: 'Switching: from → to at peak',
    routeNoSub: 'no model chosen: Models tab',
    routeSubOff: 'chosen, but “Apply to subagents” is off',
    routeAux: count => `Auxiliary (${count})`,
    routeOther: count => `Fallbacks and MoA (${count})`,
    routeNothing: 'nothing moves',
    routeOff: 'Peak Switch is off: nothing is switched.',
    routeIgnored: pairs => `Ignored, Hermes does not know this pair: ${pairs}`,
    span: (days, hours, minutes) => (days ? `${days} d ${hours} h` : hours ? `${hours} h ${minutes} min` : `${minutes} min`),
    title: 'DeepSeek peak hours',
    silent: 'The plugin is not answering. Restart Hermes.',
    stale: 'Hermes still runs the previous version of the plugin. Restart Hermes.',
    peakNow: 'PEAK',
    offPeak: 'off-peak',
    off: 'off',
    forced: 'forced',
    paused: 'paused',
    untilPeak: (time, left) => `until ${time} (${left} left)`,
    untilOff: (time, left) => `next peak ${time}, in ${left}`,
    untilManual: 'until you resume',
    reason_schedule: 'by schedule',
    reason_holiday: 'Chinese holiday',
    reason_off_date: 'your day off',
    reason_day_off: 'day without peak',
    reason_paused: 'paused by you',
    reason_forced: 'forced by you',
    pause1: 'Pause 1 h',
    pauseWindow: 'Pause this window',
    pauseAll: 'Pause until resumed',
    force1: 'Force peak 1 h',
    resume: 'Resume schedule',
    restore: 'Put models back',
    enabled: 'Switching on',
    notify: 'Notify when peak starts and ends',
    tabOverview: 'Overview',
    tabModels: 'Models',
    tabAux: 'Auxiliary',
    tabSchedule: 'Schedule',
    tabJournal: 'Journal',
    presets: 'Presets',
    preset_saver: 'Max saving',
    preset_balanced: 'Balanced',
    preset_main: 'Main model only',
    presetHint:
      'Max saving: everything leaves DeepSeek, low reasoning, 5 min margins. Balanced: same without margins.',
    plan: 'What runs at peak',
    colWhat: 'What',
    colNow: 'Now',
    colPeak: 'At peak',
    area_main: 'Main model',
    area_sub: 'Subagents',
    area_aux: 'Auxiliary',
    stays: 'stays',
    showAll: count => `Show all (${count} more stay as they are)`,
    showChanged: 'Show only what changes',
    mainTitle: 'Main model',
    mainDefault: 'Switch to at peak',
    reasoning: 'Reasoning at peak',
    level_drop: 'model default',
    level_leave: 'as set',
    level_none: 'none',
    level_low: 'low',
    level_medium: 'medium',
    level_high: 'high',
    output: 'Answer limit, tokens',
    platforms: 'Switched platforms',
    platformsHint: 'Click to leave a platform on DeepSeek. Single chat: /peak keep.',
    keptChats: count => `Chats kept on DeepSeek: ${count}`,
    subTitle: 'Subagents',
    subDefault: 'Subagents at peak',
    subModel: 'Subagent model',
    noSwitch: 'Do not switch',
    asMain: 'Same as main chat',
    backend: 'Apply to subagents',
    backendHint: 'Turns on the peak-switch delegation backend, which wraps your current one. From a new chat.',
    tier: name => `Route “${name}”`,
    tierModel: name => `Model for “${name}”`,
    tierDefault: 'as above',
    auxTitle: 'Auxiliary tasks',
    auxSwitch: 'Move auxiliary tasks off DeepSeek',
    auxSwitchHint: 'Only tasks that run on DeepSeek move. config.yaml is changed for the peak window and restored afterwards.',
    auxDefault: 'Auxiliary route at peak',
    auxModel: 'Auxiliary model',
    bulk: 'Reasoning for many tasks (applies all day)',
    bulkLight: 'Light tasks: none',
    bulkBackground: 'Background tasks: low',
    bulkAll: 'All: as before',
    colTask: 'Task',
    colUsual: 'Usually',
    colRule: 'At peak',
    colThink: 'Reasoning',
    colUsed: 'Today',
    rule_auto: 'automatic',
    rule_keep: 'stay',
    rule_route: 'chosen model',
    ruleFor: task => `At peak: ${task}`,
    thinkFor: task => `Reasoning: ${task}`,
    providerFor: task => `Provider for ${task}`,
    modelFor: task => `Model for ${task}`,
    light: 'light',
    moved: 'moved',
    calls: (n, tokens) => `${n} calls, ${tokens} tok`,
    hoursTitle: 'Peak hours (your local time)',
    windowFrom: 'Start of window',
    windowTo: 'End of window',
    addWindow: 'Add window',
    remove: 'Remove',
    addDate: 'Add a day…',
    noModels: 'No models listed',
    notListed: 'not in the current list',
    pickHint: 'Pick any connected provider, then any of its models. The list follows what the provider offers now; DeepSeek itself is left out. Cheapest first where the price is known.',
    hoursReset: 'DeepSeek defaults',
    hoursUtc: text => `In UTC: ${text}`,
    days: 'Days with peak (UTC)',
    day1: 'Mon', day2: 'Tue', day3: 'Wed', day4: 'Thu', day5: 'Fri', day6: 'Sat', day7: 'Sun',
    holidays: 'No peak on Chinese public holidays',
    offDates: 'Your own days without peak',
    offDatesHint: 'Pick a day to treat as off-peak.',
    save: 'Save',
    clear: 'Clear',
    lead: 'Switch before the window, min',
    tail: 'Stay after the window, min',
    upcoming: 'Next peak windows',
    none: 'none',
    today: 'Today',
    week: '7 days',
    usage: 'Usage',
    stat_main: 'Rerouted requests',
    stat_sub: 'Rerouted subtasks',
    stat_aux: 'Auxiliary calls',
    stat_kept: 'Stayed on DeepSeek',
    statLine: (n, inp, out) => `${n} · in ${inp} · out ${out}`,
    noStats: 'No counts yet.',
    events: 'Events',
    event_peak_start: 'Peak started',
    event_peak_end: 'Peak ended',
    event_aux_moved: 'Auxiliary moved',
    event_aux_restored: 'Auxiliary restored',
    event_routes_moved: 'Fallbacks and MoA moved',
    event_routes_restored: 'Fallbacks and MoA restored',
    event_main_moved: 'Default model moved',
    event_main_restored: 'Default model restored',
    event_reasoning: 'Reasoning changed',
    event_pause: 'Paused',
    event_force: 'Forced',
    event_resume: 'Resumed',
    event_on: 'Switched on',
    event_off: 'Switched off',
    event_backend: 'Subagent backend',
    event_preset: 'Preset',
    event_import: 'Settings imported',
    event_reset: 'Reset',
    backup: 'Backup',
    export: 'Copy settings',
    copied: 'Settings copied to the clipboard.',
    import: 'Apply pasted settings',
    importHint: 'Paste a settings backup here',
    clearStats: 'Clear journal',
    reset: 'Reset everything',
    resetTitle: 'Reset Peak Switch?',
    resetText: 'Models and reasoning are put back and every setting returns to its default.',
    openPage: 'Open the full panel',
    choose: 'choose a model',
    loading: 'loading…',
    saving: 'Saving…',
    failed: error => `That did not work: ${error}`,
    listFailed: 'Could not get the model list.',
    notifyStart: 'DeepSeek peak started: models are switched.',
    notifyEnd: 'DeepSeek peak ended: back to your models.'
  },
  ru: {
    chipLoading: 'пик …',
    chipOff: 'пик: выкл',
    chipPaused: 'пик: пауза',
    chipPeak: (model, time) => (model ? `ПИК → ${model} до ${time}` : `ПИК до ${time}`),
    chipNext: left => `до пика ${left}`,
    chipTitle: to => `В пик: DeepSeek → ${to}`,
    chipNoModel: 'Модель на пик ещё не выбрана',
    newOnly: 'только новые чаты',
    notDeepseek: 'не DeepSeek',
    mainNow: 'Сейчас по умолчанию',
    mainModel: 'Модель на пик',
    mainSame: 'Тот же провайдер, что по умолчанию: переходят и открытые, и новые чаты.',
    mainOther: 'Переходят только новые чаты: этой модели нужно другое подключение, чем у открытых. Модель Hermes по умолчанию меняется на время пика и возвращается.',
    mainMoved: 'Модель по умолчанию сейчас переведена.',
    routes: 'Переключение: с чего → на что в пик',
    routeNoSub: 'модель не выбрана: вкладка «Модели»',
    routeSubOff: 'выбрана, но «Применять к subagents» выключено',
    routeAux: count => `Auxiliary (${count})`,
    routeOther: count => `Запасные модели и MoA (${count})`,
    routeNothing: 'ничего не переходит',
    routeOff: 'Peak Switch выключен: ничего не переключается.',
    routeIgnored: pairs => `Пропущено, Hermes не знает такой пары: ${pairs}`,
    span: (days, hours, minutes) => (days ? `${days} д ${hours} ч` : hours ? `${hours} ч ${minutes} мин` : `${minutes} мин`),
    title: 'Пиковые часы DeepSeek',
    silent: 'Плагин не отвечает. Перезапустите Hermes.',
    stale: 'Hermes всё ещё работает со старой версией плагина. Перезапустите Hermes.',
    peakNow: 'ПИК',
    offPeak: 'не пик',
    off: 'выключен',
    forced: 'вручную',
    paused: 'пауза',
    untilPeak: (time, left) => `до ${time} (осталось ${left})`,
    untilOff: (time, left) => `следующий пик ${time}, через ${left}`,
    untilManual: 'до ручного возврата',
    reason_schedule: 'по расписанию',
    reason_holiday: 'праздник Китая',
    reason_off_date: 'ваш выходной',
    reason_day_off: 'день без пика',
    reason_paused: 'пауза по вашей команде',
    reason_forced: 'включено вручную',
    pause1: 'Пауза 1 ч',
    pauseWindow: 'Пауза на это окно',
    pauseAll: 'Пауза до возврата',
    force1: 'Включить пик на 1 ч',
    resume: 'Снова по расписанию',
    restore: 'Вернуть модели',
    enabled: 'Переключение включено',
    notify: 'Уведомлять о начале и конце пика',
    tabOverview: 'Обзор',
    tabModels: 'Модели',
    tabAux: 'Auxiliary',
    tabSchedule: 'Расписание',
    tabJournal: 'Журнал',
    presets: 'Пресеты',
    preset_saver: 'Максимум экономии',
    preset_balanced: 'Баланс',
    preset_main: 'Только основная',
    presetHint:
      'Максимум: всё уходит с DeepSeek, мало рассуждений, запас 5 мин. Баланс: то же без запаса.',
    plan: 'Что работает в пик',
    colWhat: 'Что',
    colNow: 'Сейчас',
    colPeak: 'В пик',
    area_main: 'Основная модель',
    area_sub: 'Subagents',
    area_aux: 'Auxiliary',
    stays: 'остаётся',
    showAll: count => `Показать всё (ещё ${count} без изменений)`,
    showChanged: 'Только то, что меняется',
    mainTitle: 'Основная модель',
    mainDefault: 'Переходить в пик на',
    reasoning: 'Рассуждения в пик',
    level_drop: 'как у модели',
    level_leave: 'как задано',
    level_none: 'нет',
    level_low: 'мало',
    level_medium: 'средне',
    level_high: 'много',
    output: 'Предел ответа, токенов',
    platforms: 'Переключаемые платформы',
    platformsHint: 'Нажмите, чтобы платформа оставалась на DeepSeek. Один чат: /peak keep.',
    keptChats: count => `Чатов, оставленных на DeepSeek: ${count}`,
    subTitle: 'Subagents',
    subDefault: 'Subagents в пик',
    subModel: 'Модель subagents',
    noSwitch: 'Не переключать',
    asMain: 'Как основной чат',
    backend: 'Применять к subagents',
    backendHint: 'Включает delegation backend peak-switch поверх вашего текущего. Действует с нового чата.',
    tier: name => `Маршрут «${name}»`,
    tierModel: name => `Модель для «${name}»`,
    tierDefault: 'как выше',
    auxTitle: 'Auxiliary-задачи',
    auxSwitch: 'Переводить auxiliary с DeepSeek',
    auxSwitchHint: 'Переезжают только задачи на DeepSeek. config.yaml меняется на время пика и потом возвращается.',
    auxDefault: 'Маршрут auxiliary в пик',
    auxModel: 'Модель auxiliary',
    bulk: 'Рассуждения сразу для многих задач (действует весь день)',
    bulkLight: 'Простые задачи: нет',
    bulkBackground: 'Фоновые задачи: мало',
    bulkAll: 'Все: как было',
    colTask: 'Задача',
    colUsual: 'Обычно',
    colRule: 'В пик',
    colThink: 'Рассуждения',
    colUsed: 'Сегодня',
    rule_auto: 'автоматически',
    rule_keep: 'не трогать',
    rule_route: 'своя модель',
    ruleFor: task => `В пик: ${task}`,
    thinkFor: task => `Рассуждения: ${task}`,
    providerFor: task => `Провайдер для ${task}`,
    modelFor: task => `Модель для ${task}`,
    light: 'простая',
    moved: 'переведена',
    calls: (n, tokens) => `вызовов ${n}, ток. ${tokens}`,
    hoursTitle: 'Пиковые часы (ваше местное время)',
    windowFrom: 'Начало окна',
    windowTo: 'Конец окна',
    addWindow: 'Добавить окно',
    remove: 'Убрать',
    addDate: 'Добавить день…',
    noModels: 'Моделей нет',
    notListed: 'нет в текущем списке',
    pickHint: 'Любой подключённый провайдер, потом любая его модель. Список следует тому, что провайдер предлагает сейчас; самого DeepSeek в нём нет. Где цена известна, дешёвые сверху.',
    hoursReset: 'Как у DeepSeek',
    hoursUtc: text => `В UTC: ${text}`,
    days: 'Дни с пиком (по UTC)',
    day1: 'пн', day2: 'вт', day3: 'ср', day4: 'чт', day5: 'пт', day6: 'сб', day7: 'вс',
    holidays: 'Без пика в праздники Китая',
    offDates: 'Ваши дни без пика',
    offDatesHint: 'Выберите день, который считать не пиковым.',
    save: 'Сохранить',
    clear: 'Очистить',
    lead: 'Переключать заранее, мин',
    tail: 'Держать после окна, мин',
    upcoming: 'Ближайшие пиковые окна',
    none: 'нет',
    today: 'Сегодня',
    week: '7 дней',
    usage: 'Расход',
    stat_main: 'Переведённые запросы',
    stat_sub: 'Переведённые подзадачи',
    stat_aux: 'Вызовы auxiliary',
    stat_kept: 'Остались на DeepSeek',
    statLine: (n, inp, out) => `${n} · вход ${inp} · выход ${out}`,
    noStats: 'Счётчиков пока нет.',
    events: 'События',
    event_peak_start: 'Начался пик',
    event_peak_end: 'Пик закончился',
    event_aux_moved: 'Auxiliary переведены',
    event_aux_restored: 'Auxiliary возвращены',
    event_routes_moved: 'Запасные модели и MoA переведены',
    event_routes_restored: 'Запасные модели и MoA возвращены',
    event_main_moved: 'Модель по умолчанию переведена',
    event_main_restored: 'Модель по умолчанию возвращена',
    event_reasoning: 'Изменены рассуждения',
    event_pause: 'Пауза',
    event_force: 'Включено вручную',
    event_resume: 'По расписанию',
    event_on: 'Включён',
    event_off: 'Выключен',
    event_backend: 'Backend subagents',
    event_preset: 'Пресет',
    event_import: 'Настройки загружены',
    event_reset: 'Сброс',
    backup: 'Резервная копия',
    export: 'Копировать настройки',
    copied: 'Настройки скопированы в буфер обмена.',
    import: 'Применить вставленные настройки',
    importHint: 'Вставьте сюда копию настроек',
    clearStats: 'Очистить журнал',
    reset: 'Сбросить всё',
    resetTitle: 'Сбросить Peak Switch?',
    resetText: 'Модели и рассуждения вернутся, все настройки станут по умолчанию.',
    openPage: 'Открыть полную панель',
    choose: 'выберите модель',
    loading: 'загружаю…',
    saving: 'Сохраняю…',
    failed: error => `Не получилось: ${error}`,
    listFailed: 'Не удалось получить список моделей.',
    notifyStart: 'Начался пик DeepSeek: модели переключены.',
    notifyEnd: 'Пик DeepSeek закончился: снова ваши модели.'
  }
}

// --- the plugin's state, shared by the chip and the page -------------------------------------------

// Set at register(): calls into this plugin's own /api/plugins namespace.
let rest = null

async function peak(arg) {
  const result = await rest('/command', { method: 'POST', body: { arg }, timeoutMs: 60000 })
  return String(result?.output ?? '')
}

const store = { state: null, stale: false, listeners: new Set(), timer: null, translate: null }

async function refresh() {
  let next = null
  try {
    next = JSON.parse(await peak('json'))
  } catch {
    // shown as "not answering"
  }
  // The panel reloads as soon as its file changes; the Python half only when Hermes restarts.
  store.stale = !!next && next.v !== 4
  if (store.stale) next = null
  const previous = store.state
  if (previous && next && next.notify && next.enabled && previous.peak !== next.peak && store.translate) {
    host.notify({ kind: 'info', message: store.translate(next.peak ? 'notifyStart' : 'notifyEnd') })
  }
  store.state = next
  store.listeners.forEach(listener => listener(next))
}

function usePeakState(t) {
  const [state, setState] = useState(store.state)
  useEffect(() => {
    store.translate = t
    store.listeners.add(setState)
    if (!store.timer) store.timer = setInterval(refresh, 30000)
    refresh()
    return () => {
      store.listeners.delete(setState)
      if (!store.listeners.size) {
        clearInterval(store.timer)
        store.timer = null
      }
    }
  }, [])
  return state
}

/** Model lists and the sender every control uses. */
function useControls(t) {
  const [options, setOptions] = useState(null)
  const [models, setModels] = useState({})
  const [notes, setNotes] = useState({})
  const [note, setNote] = useState('')

  const loadModels = useCallback(async slug => {
    try {
      const answer = JSON.parse(await peak(`models ${slug}`))
      setModels(current => ({ ...current, [answer.slug]: answer.models }))
      setNotes(current => ({ ...current, [answer.slug]: answer.notes ?? {} }))
    } catch {
      setNote(t('listFailed'))
    }
  }, [])

  useEffect(() => {
    peak('options')
      .then(text => setOptions(JSON.parse(text)))
      .catch(() => setNote(t('listFailed')))
  }, [])

  const apply = async arg => {
    setNote(t('saving'))
    try {
      const answer = await peak(arg)
      setNote(answer.split('\n').slice(0, 2).join(' '))
    } catch (error) {
      setNote(t('failed', error?.message ?? String(error)))
    }
    await refresh()
  }

  return { options, models, notes, loadModels, apply, note, setNote }
}

// --- small pieces ----------------------------------------------------------------------------------

function h(type, props, ...children) {
  const { key, ...rest } = props || {}
  if (children.length === 0) return jsx(type, rest, key)
  if (children.length === 1) return jsx(type, { ...rest, children: children[0] }, key)
  return jsxs(type, { ...rest, children }, key)
}

const COLOR = {
  peak: 'var(--ui-orange)',
  ok: 'var(--ui-green)',
  line: 'var(--ui-stroke-secondary)',
  track: 'var(--ui-bg-tertiary)',
  muted: 'var(--ui-text-tertiary)'
}

const row = (style = {}) => ({ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', ...style })
const column = (gap = 8) => ({ display: 'flex', flexDirection: 'column', gap })
const muted = { color: COLOR.muted, fontSize: 11 }

const clock = iso => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
const date = iso => new Date(iso).toLocaleDateString([], { day: '2-digit', month: '2-digit' })
const when = iso => (new Date(iso).toDateString() === new Date().toDateString() ? clock(iso) : `${date(iso)} ${clock(iso)}`)
const count = value => (value >= 1e6 ? `${(value / 1e6).toFixed(1)}M` : value >= 1e3 ? `${(value / 1e3).toFixed(1)}k` : String(value || 0))

function span(t, iso) {
  const total = Math.max(0, Math.round((new Date(iso) - Date.now()) / 60000))
  return t('span', Math.floor(total / 1440), Math.floor((total % 1440) / 60), total % 60)
}

const button = (label, onClick, extra = {}) =>
  h(Button, { key: label, size: 'xs', variant: 'outline', onClick, ...extra }, label)

function Card({ title, hint, children }) {
  return h(
    'section',
    { style: { ...column(8), border: `1px solid ${COLOR.line}`, borderRadius: 8, padding: 12 } },
    title && h('div', { style: { fontWeight: 600, fontSize: 13 } }, title),
    hint && h('div', { style: muted }, hint),
    children
  )
}

function Field({ label, hint, children }) {
  return h(
    'div',
    { style: row({ justifyContent: 'space-between', fontSize: 12 }) },
    h('div', { style: { minWidth: 0, flex: 1 } }, h('div', null, label), hint && h('div', { style: muted }, hint)),
    children
  )
}

function Toggle({ label, hint, checked, onChange }) {
  return h(Field, { label, hint }, h(Switch, { 'aria-label': label, checked: !!checked, onCheckedChange: onChange }))
}

/** A dropdown. `items` are `{ value, label }`; a value that is not listed is added, so it always shows. */
function Pick({ label, value, items, onPick, placeholder, width = 230 }) {
  const known = !value || items.some(item => item.value === value)
  const all = known ? items : [{ value, label: value }, ...items]
  return h(
    Select,
    { value: value || '', onValueChange: onPick },
    h(SelectTrigger, { 'aria-label': label, style: { width, height: 28, fontSize: 12 } }, h(SelectValue, { placeholder })),
    h(
      SelectContent,
      { style: { maxHeight: 288 } },
      all.map(item => h(SelectItem, { key: item.value, value: item.value }, item.label))
    )
  )
}

const plain = values => values.map(value => ({ value, label: value }))

/** Provider, then that provider's model. `extra` are choices that are not providers. */
function ModelPick({ t, controls, label, modelLabel, value, provider, model, extra = [], onExtra, onPick, width }) {
  const { options, models, notes, loadModels } = controls
  const [picked, setPicked] = useState('')
  const chosen = picked || value || provider || ''
  const isProvider = chosen && !extra.some(item => item.value === chosen)

  useEffect(() => {
    if (isProvider) loadModels(chosen)
  }, [chosen, isProvider, loadModels])
  useEffect(() => setPicked(''), [value, provider, model])

  const providers = (options?.providers ?? []).map(item => ({ value: item.slug, label: item.name }))
  const current = chosen === provider ? model : ''
  const offered = models[chosen] ?? []
  const outside = Boolean(current && models[chosen] && !offered.includes(current))
  const listed = current && !offered.includes(current) ? [current, ...offered] : offered
  const note = id => (outside && id === current ? t('notListed') : notes[chosen]?.[id])

  return h(
    'div',
    { style: row({ justifyContent: 'flex-end' }) },
    h(Pick, {
      label,
      width,
      value: chosen,
      placeholder: t('choose'),
      items: [...extra, ...providers],
      onPick: next => {
        setPicked(next)
        if (extra.some(item => item.value === next)) onExtra?.(next)
      }
    }),
    isProvider &&
      h(Pick, {
        label: modelLabel,
        width,
        value: current,
        placeholder: !models[chosen] ? t('loading') : listed.length ? t('choose') : t('noModels'),
        items: listed.map(id => ({ value: id, label: note(id) ? `${id} \u00b7 ${note(id)}` : id })),
        onPick: next => onPick(chosen, next)
      })
  )
}

function Table({ head, rows }) {
  const cell = { padding: '4px 8px 4px 0', borderBottom: `1px solid ${COLOR.line}`, verticalAlign: 'middle' }
  return h(
    'div',
    { style: { overflowX: 'auto' } },
    h(
      'table',
      { style: { width: '100%', borderCollapse: 'collapse', fontSize: 12 } },
      h(
        'thead',
        null,
        h('tr', null, head.map(title => h('th', { key: title, style: { ...cell, ...muted, textAlign: 'left' } }, title)))
      ),
      h(
        'tbody',
        null,
        rows.map(({ key, cells }) =>
          h('tr', { key }, cells.map((content, i) => h('td', { key: i, style: cell }, content)))
        )
      )
    )
  )
}

// --- header ----------------------------------------------------------------------------------------

function Timeline({ segments, minute }) {
  const at = value => `${(value / 1440) * 100}%`
  return h(
    'div',
    { style: column(2) },
    h(
      'div',
      { style: { position: 'relative', height: 10, borderRadius: 5, background: COLOR.track }, 'data-testid': 'timeline' },
      segments.map(([from, to]) =>
        h('div', {
          key: from,
          'data-testid': 'segment',
          style: { position: 'absolute', top: 0, bottom: 0, left: at(from), width: at(to - from), background: COLOR.peak }
        })
      ),
      h('div', {
        style: { position: 'absolute', top: -3, bottom: -3, left: at(minute), width: 2, background: 'currentColor' }
      })
    ),
    h(
      'div',
      { style: { ...muted, display: 'flex', justifyContent: 'space-between' } },
      ['00', '06', '12', '18', '24'].map(hour => h('span', { key: hour }, hour))
    )
  )
}

function Status({ t, state }) {
  const badge = !state.enabled
    ? ['muted', t('off')]
    : state.override === 'pause'
      ? ['muted', t('paused')]
      : state.peak
        ? ['warn', t('peakNow')]
        : ['success', t('offPeak')]
  const until = !state.until
    ? t('untilManual')
    : state.peak || state.override
      ? t('untilPeak', when(state.until), span(t, state.until))
      : t('untilOff', when(state.until), span(t, state.until))
  return h(
    'div',
    { style: row() },
    h(Badge, { variant: badge[0] }, badge[1]),
    state.override === 'force' && h(Badge, { variant: 'outline' }, t('forced')),
    h('span', { style: { fontSize: 12 } }, until),
    h('span', { style: muted }, t(`reason_${state.reason}`))
  )
}

function Actions({ t, state, apply }) {
  return h(
    'div',
    { style: row({ gap: 6 }) },
    state.override
      ? button(t('resume'), () => apply('resume'), { variant: 'default' })
      : [
          button(t('pause1'), () => apply('pause 1h')),
          button(t('pauseWindow'), () => apply('pause window')),
          button(t('pauseAll'), () => apply('pause forever')),
          button(t('force1'), () => apply('force 1h'))
        ],
    button(t('restore'), () => apply('restore'))
  )
}

/** What runs on which provider now, and where it goes at peak: the first thing to see. */
function Routes({ t, state }) {
  const of = area => state.plan.filter(item => item.area === area)
  const lines = of('main').map(item => [
    t('area_main'),
    item.now || '—',
    item.peak,
    item.peak ? (item.new_only ? t('newOnly') : '') : t(!item.deepseek ? 'notDeepseek' : state.main.provider ? 'stays' : 'routeNoSub')
  ])
  for (const item of of('sub')) {
    const label = item.name ? `${t('area_sub')} · ${item.name}` : t('area_sub')
    const off = item.peak && !state.delegation.active
    const stays = t(item.deepseek === false ? 'notDeepseek' : 'routeNoSub')
    lines.push([label, item.now || '—', off ? '' : item.peak, off ? `${item.peak}: ${t('routeSubOff')}` : item.peak ? '' : stays])
  }
  const grouped = (area, title) => {
    const groups = new Map()
    for (const item of of(area).filter(entry => entry.changed)) {
      const key = `${item.now}|${item.peak}`
      groups.set(key, [...(groups.get(key) ?? []), item.name])
    }
    for (const [key, names] of groups) lines.push([t(title, names.length), ...key.split('|'), '', names.join(', ')])
    return groups.size
  }
  if (!grouped('aux', 'routeAux')) lines.push([t('area_aux'), '—', '', t('routeNothing')])
  grouped('other', 'routeOther')

  return h(
    'div',
    { style: column(4), 'data-testid': 'routes' },
    h('div', { style: { fontWeight: 600, fontSize: 12 } }, t('routes')),
    !state.enabled && h('div', { style: { fontSize: 12, color: COLOR.peak } }, t('routeOff')),
    state.ignored?.length > 0 &&
      h('div', { style: { fontSize: 12, color: COLOR.peak } }, t('routeIgnored', state.ignored.join(', '))),
    lines.map(([label, from, to, note, title], i) =>
      h(
        'div',
        { key: i, title, style: { fontSize: 12, lineHeight: 1.4 } },
        h('span', { style: muted }, `${label}: `),
        h('span', null, from),
        h('span', { style: muted }, ' → '),
        to && h('strong', { style: { color: COLOR.peak } }, to),
        note && h('span', { style: muted }, to ? ` (${note})` : note)
      )
    )
  )
}

// --- tabs ------------------------------------------------------------------------------------------

function Overview({ t, state, controls }) {
  const [all, setAll] = useState(false)
  const shown = all ? state.plan : state.plan.filter(item => item.changed || item.area !== 'aux')
  const hidden = state.plan.length - state.plan.filter(item => item.changed || item.area !== 'aux').length
  return h(
    'div',
    { style: column(12) },
    h(
      Card,
      { title: t('presets'), hint: t('presetHint') },
      h(
        'div',
        { style: row({ gap: 6 }) },
        ['saver', 'balanced', 'main'].map(name =>
          button(t(`preset_${name}`), () => controls.apply(`preset ${name}`))
        )
      )
    ),
    h(
      Card,
      { title: t('plan') },
      h(Table, {
        head: [t('colWhat'), t('colNow'), t('colPeak')],
        rows: shown.map(item => ({
          key: `${item.area}:${item.name}`,
          cells: [
            h('div', null, h('span', { style: muted }, `${t(`area_${item.area}`)} `), item.name),
            item.now || '—',
            item.changed
              ? h('span', { style: { color: COLOR.peak } }, item.peak)
              : h('span', { style: muted }, item.peak || t('stays'))
          ]
        }))
      }),
      hidden > 0 &&
        h('div', null, button(all ? t('showChanged') : t('showAll', hidden), () => setAll(!all), { variant: 'text' }))
    )
  )
}

/** The main chat's peak model: any provider, then its model. */
function MainPick({ t, main, controls, width }) {
  return h(ModelPick, {
    t,
    controls,
    width,
    label: t('mainDefault'),
    modelLabel: t('mainModel'),
    value: main.provider ? '' : 'off',
    provider: main.provider,
    model: main.model,
    extra: [{ value: 'off', label: t('noSwitch') }],
    onExtra: () => controls.apply('main off'),
    onPick: (provider, model) => controls.apply(`main ${provider} ${model}`)
  })
}

function Models({ t, state, controls }) {
  const { apply } = controls
  const { main, delegation } = state
  const levels = ['drop', ...LEVELS].map(id => ({ id, label: t(`level_${id}`) }))
  const limits = [...new Set([main.max_output, 65536, 32768, 16384, 8192, 4096])].sort((a, b) => b - a)
  const off = [{ value: 'off', label: t('asMain') }]
  return h(
    'div',
    { style: column(12) },
    h(
      Card,
      { title: t('mainTitle') },
      h('div', { style: muted }, t('pickHint')),
      h(Field, { label: t('mainNow') }, h('span', { style: { fontSize: 12 } }, main.default || '—')),
      h(
        Field,
        {
          label: t('mainDefault'),
          hint: main.provider ? t((main.live ?? main.provider === main.default_provider) ? 'mainSame' : 'mainOther') : undefined
        },
        h(MainPick, { t, main, controls })
      ),
      main.moved && h('div', { style: muted }, t('mainMoved')),
      h(
        Field,
        { label: t('reasoning') },
        h(SegmentedControl, {
          options: levels,
          value: main.reasoning,
          sizing: 'content',
          onChange: level => apply(`reasoning ${level}`)
        })
      ),
      h(
        Field,
        { label: t('output') },
        h(Pick, {
          label: t('output'),
          width: 120,
          value: String(main.max_output),
          items: plain(limits.map(String)),
          onPick: value => apply(`output ${value}`)
        })
      ),
      h(
        Field,
        { label: t('platforms'), hint: t('platformsHint') },
        h(
          'div',
          { style: row({ gap: 4, justifyContent: 'flex-end', maxWidth: 360 }) },
          main.platforms.map(name => {
            const on = !main.skip_platforms.includes(name)
            return button(name, () => apply(`platform ${name} ${on ? 'off' : 'on'}`), {
              variant: on ? 'secondary' : 'outline',
              'aria-pressed': on,
              style: on ? undefined : { textDecoration: 'line-through', opacity: 0.6 }
            })
          })
        )
      ),
      main.kept_chats > 0 && h('div', { style: muted }, t('keptChats', main.kept_chats))
    ),
    h(
      Card,
      { title: t('subTitle') },
      h(
        Field,
        { label: t('subDefault') },
        h(ModelPick, {
          t,
          controls,
          label: t('subDefault'),
          modelLabel: t('subModel'),
          value: delegation.provider ? '' : 'off',
          provider: delegation.provider,
          model: delegation.model,
          extra: off,
          onExtra: () => apply('delegation off'),
          onPick: (provider, model) => apply(`delegation ${provider} ${model}`)
        })
      ),
      delegation.tiers.map(name => {
        const rule = delegation.rules[name]
        const own = rule && typeof rule === 'object'
        return h(
          Field,
          { key: name, label: t('tier', name) },
          h(ModelPick, {
            t,
            controls,
            label: t('tier', name),
            modelLabel: t('tierModel', name),
            value: own ? '' : 'default',
            provider: own ? rule.provider : '',
            model: own ? rule.model : '',
            extra: [{ value: 'default', label: t('tierDefault') }],
            onExtra: choice => apply(`tier ${name} ${choice}`),
            onPick: (provider, model) => apply(`tier ${name} ${provider} ${model}`)
          })
        )
      }),
      h(Toggle, {
        label: t('backend'),
        hint: t('backendHint'),
        checked: delegation.active,
        onChange: on => apply(`backend ${on ? 'on' : 'off'}`)
      })
    )
  )
}

function TaskRule({ t, task, controls }) {
  const [custom, setCustom] = useState(false)
  const rule = custom ? 'route' : task.rule
  useEffect(() => setCustom(false), [task.rule, task.rule_provider, task.rule_model])
  return h(
    'div',
    { style: column(4) },
    h(Pick, {
      label: t('ruleFor', task.task),
      width: 150,
      value: rule,
      items: ['auto', 'keep', 'route'].map(value => ({ value, label: t(`rule_${value}`) })),
      onPick: value => {
        if (value === 'route') setCustom(true)
        else controls.apply(`task ${task.task} ${value}`)
      }
    }),
    rule === 'route' &&
      h(ModelPick, {
        t,
        controls,
        width: 150,
        label: t('providerFor', task.task),
        modelLabel: t('modelFor', task.task),
        provider: task.rule_provider,
        model: task.rule_model,
        onPick: (provider, model) => controls.apply(`task ${task.task} ${provider} ${model}`)
      })
  )
}

function Auxiliary({ t, state, controls }) {
  const { apply } = controls
  const { aux } = state
  const used = state.stats.today.aux ?? {}
  return h(
    'div',
    { style: column(12) },
    h(
      Card,
      { title: t('auxTitle') },
      h(Toggle, {
        label: t('auxSwitch'),
        hint: t('auxSwitchHint'),
        checked: aux.on,
        onChange: on => apply(`aux ${on ? 'on' : 'off'}`)
      }),
      h(
        Field,
        { label: t('auxDefault') },
        h(ModelPick, {
          t,
          controls,
          label: t('auxDefault'),
          modelLabel: t('auxModel'),
          provider: aux.provider,
          model: aux.model,
          onPick: (provider, model) => apply(`aux model ${provider} ${model}`)
        })
      ),
      h('div', { style: muted }, t('bulk')),
      h(
        'div',
        { style: row({ gap: 6 }) },
        button(t('bulkLight'), () => apply('think light none')),
        button(t('bulkBackground'), () => apply('think background low')),
        button(t('bulkAll'), () => apply('think all leave'))
      )
    ),
    h(
      Card,
      null,
      h(Table, {
        head: [t('colTask'), t('colUsual'), t('colRule'), t('colThink'), t('colUsed')],
        rows: aux.rows.map(task => ({
          key: task.task,
          cells: [
            h(
              'div',
              { style: row({ gap: 4 }) },
              h('span', null, task.task),
              task.light && h(Badge, { variant: 'muted' }, t('light')),
              task.moved && h(Badge, { variant: 'warn' }, t('moved'))
            ),
            h(
              'div',
              null,
              h('div', null, task.model || '—'),
              h('div', { style: muted }, task.provider)
            ),
            h(TaskRule, { t, task, controls }),
            h(Pick, {
              label: t('thinkFor', task.task),
              width: 120,
              value: task.level,
              items: ['leave', ...LEVELS].map(value => ({ value, label: t(`level_${value}`) })),
              onPick: level => apply(`think ${task.task} ${level}`)
            }),
            used[task.task]
              ? t('calls', used[task.task].n, count((used[task.task].in || 0) + (used[task.task].out || 0)))
              : h('span', { style: muted }, '—')
          ]
        }))
      })
    )
  )
}

const HALF_HOURS = Array.from(
  { length: 48 },
  (_, i) => `${String(Math.floor(i / 2)).padStart(2, '0')}:${i % 2 ? '30' : '00'}`
)

/** The peak windows as pairs of dropdowns; every change saves the whole list. */
function Hours({ t, text, apply }) {
  const windows = text.split(',').map(item => item.trim().split('-')).filter(pair => pair.length === 2)
  const save = next => apply(`hours ${next.map(pair => pair.join('-')).join(', ')}`)
  const time = (index, side) =>
    h(Pick, {
      label: `${t(side ? 'windowTo' : 'windowFrom')} ${index + 1}`,
      width: 96,
      value: windows[index][side],
      items: plain(HALF_HOURS),
      onPick: value =>
        save(windows.map((pair, i) => (i === index ? (side ? [pair[0], value] : [value, pair[1]]) : pair)))
    })
  return h(
    'div',
    { style: column(6) },
    windows.map((pair, index) =>
      h(
        'div',
        { key: index, style: row({ gap: 6 }) },
        time(index, 0),
        h('span', { style: muted }, '–'),
        time(index, 1),
        windows.length > 1 &&
          button(t('remove'), () => save(windows.filter((_, i) => i !== index)), {
            'aria-label': `${t('remove')} ${pair.join('-')}`
          })
      )
    ),
    h(
      'div',
      { style: row({ gap: 6 }) },
      button(t('addWindow'), () => save([...windows, ['18:00', '19:00']])),
      button(t('hoursReset'), () => apply('hours reset'))
    )
  )
}

/** Your own days without peak: pick one from the coming days, remove any. */
function DaysOff({ t, text, apply }) {
  const listed = text.split(',').map(item => item.trim()).filter(Boolean)
  const save = next => apply(next.length ? `offdates ${next.join(', ')}` : 'offdate clear')
  const today = new Date()
  const coming = Array.from({ length: 120 }, (_, i) => {
    const day = new Date(today.getFullYear(), today.getMonth(), today.getDate() + i)
    const value = [day.getFullYear(), day.getMonth() + 1, day.getDate()]
      .map(part => String(part).padStart(2, '0'))
      .join('-')
    return { value, label: day.toLocaleDateString([], { weekday: 'short', day: '2-digit', month: 'short' }) }
  }).filter(item => !listed.includes(item.value))
  return h(
    'div',
    { style: column(6) },
    h(
      'div',
      { style: row({ gap: 6 }) },
      h(Pick, {
        label: t('offDates'),
        width: 200,
        value: '',
        placeholder: t('addDate'),
        items: coming,
        onPick: value => save([...listed, value])
      }),
      listed.length > 0 && button(t('clear'), () => apply('offdate clear'))
    ),
    listed.map(item =>
      h(
        'div',
        { key: item, style: row({ gap: 6 }) },
        h('span', { style: { fontSize: 12 } }, item),
        button(t('remove'), () => save(listed.filter(other => other !== item)), {
          'aria-label': `${t('remove')} ${item}`
        })
      )
    )
  )
}

function Schedule({ t, state, controls }) {
  const { apply } = controls
  const { schedule } = state
  const minutes = current => [...new Set([current, 0, 5, 10, 15, 30, 60])].sort((a, b) => a - b).map(String)
  const toggleDay = number => {
    const days = schedule.days.includes(number)
      ? schedule.days.filter(item => item !== number)
      : [...schedule.days, number].sort()
    if (days.length) apply(`days ${days.join(',')}`)
  }
  return h(
    'div',
    { style: column(12) },
    h(
      Card,
      { title: t('hoursTitle'), hint: t('hoursUtc', schedule.utc) },
      h(Hours, { t, text: schedule.local, apply })
    ),
    h(
      Card,
      { title: t('days') },
      h(
        'div',
        { style: row({ gap: 4 }) },
        [1, 2, 3, 4, 5, 6, 7].map(number =>
          button(t(`day${number}`), () => toggleDay(number), {
            variant: schedule.days.includes(number) ? 'default' : 'outline',
            'aria-pressed': schedule.days.includes(number)
          })
        )
      ),
      h(Toggle, {
        label: t('holidays'),
        checked: schedule.holidays,
        onChange: on => apply(`holidays ${on ? 'on' : 'off'}`)
      }),
      h('div', { style: { fontSize: 12 } }, t('offDates')),
      h('div', { style: muted }, t('offDatesHint')),
      h(DaysOff, { t, text: schedule.off_dates, apply })
    ),
    h(
      Card,
      null,
      h(
        Field,
        { label: t('lead') },
        h(Pick, {
          label: t('lead'),
          width: 100,
          value: String(schedule.lead),
          items: plain(minutes(schedule.lead)),
          onPick: value => apply(`buffer ${value} ${schedule.tail}`)
        })
      ),
      h(
        Field,
        { label: t('tail') },
        h(Pick, {
          label: t('tail'),
          width: 100,
          value: String(schedule.tail),
          items: plain(minutes(schedule.tail)),
          onPick: value => apply(`buffer ${schedule.lead} ${value}`)
        })
      )
    ),
    h(
      Card,
      { title: t('upcoming') },
      state.upcoming.length
        ? state.upcoming.map(([from, to]) =>
            h('div', { key: from, style: { fontSize: 12 } }, `${date(from)}  ${clock(from)} – ${clock(to)}`)
          )
        : h('div', { style: muted }, t('none'))
    )
  )
}

function Journal({ t, state, controls }) {
  const { apply, setNote } = controls
  const [period, setPeriod] = useState('today')
  const [backup, setBackup] = useState('')
  const [asking, setAsking] = useState(false)
  const totals = state.stats[period]
  const sections = ['main', 'sub', 'aux', 'kept'].filter(name => totals[name])
  const copy = async () => {
    const text = await peak('export')
    try {
      await navigator.clipboard.writeText(text)
      setNote(t('copied'))
    } catch {
      setBackup(text)
    }
  }
  return h(
    'div',
    { style: column(12) },
    h(
      Card,
      { title: t('usage') },
      h(SegmentedControl, {
        options: [
          { id: 'today', label: t('today') },
          { id: 'week', label: t('week') }
        ],
        value: period,
        onChange: setPeriod
      }),
      sections.length === 0 && h('div', { style: muted }, t('noStats')),
      sections.map(name =>
        h(
          'div',
          { key: name, style: column(2) },
          h('div', { style: { fontSize: 12, fontWeight: 600 } }, t(`stat_${name}`)),
          Object.entries(totals[name])
            .sort((a, b) => (b[1].n || 0) - (a[1].n || 0))
            .map(([key, value]) =>
              h(
                'div',
                { key, style: row({ justifyContent: 'space-between', fontSize: 12 }) },
                h('span', null, key),
                h(
                  'span',
                  { style: muted },
                  'in' in value || 'out' in value
                    ? t('statLine', value.n || 0, count(value.in), count(value.out))
                    : String(value.n || 0)
                )
              )
            )
        )
      )
    ),
    h(
      Card,
      { title: t('events') },
      state.events.length === 0 && h('div', { style: muted }, t('none')),
      h(
        'div',
        { style: { ...column(2), maxHeight: 220, overflowY: 'auto' } },
        state.events.map((event, i) =>
          h(
            'div',
            { key: i, style: { fontSize: 12 } },
            h('span', { style: muted }, `${when(event.at)}  `),
            t(`event_${event.kind}`),
            (event.tasks?.length || event.detail) &&
              h('span', { style: muted }, ` — ${event.tasks?.join(', ') || event.detail}`)
          )
        )
      )
    ),
    h(
      Card,
      { title: t('backup') },
      h(
        'div',
        { style: row({ gap: 6 }) },
        button(t('export'), copy),
        button(t('clearStats'), () => apply('clear')),
        button(t('reset'), () => setAsking(true), { variant: 'destructive' })
      ),
      h(Textarea, {
        'aria-label': t('importHint'),
        placeholder: t('importHint'),
        value: backup,
        rows: 3,
        onChange: event => setBackup(event.target.value),
        style: { fontSize: 11, fontFamily: 'monospace' }
      }),
      backup.trim() && h('div', null, button(t('import'), () => apply(`import ${backup.trim()}`), { variant: 'default' }))
    ),
    h(ConfirmDialog, {
      open: asking,
      title: t('resetTitle'),
      description: t('resetText'),
      confirmLabel: t('reset'),
      destructive: true,
      dismissOnConfirm: true,
      onClose: () => setAsking(false),
      onConfirm: () => apply('reset confirm')
    })
  )
}

// --- the page and the chip -------------------------------------------------------------------------

const TABS = { overview: Overview, models: Models, aux: Auxiliary, schedule: Schedule, journal: Journal }
let lastTab = 'overview'

function Page() {
  const t = usePluginI18n(ID)
  const state = usePeakState(t)
  const controls = useControls(t)
  const [tab, setTab] = useState(lastTab)

  if (!state) return h('div', { style: { padding: 16, fontSize: 12 } }, t(store.stale ? 'stale' : 'silent'))

  const Tab = TABS[tab]
  return h(
    'div',
    { style: { height: '100%', overflowY: 'auto' } },
    h(
      'div',
      { style: { ...column(12), maxWidth: 820, margin: '0 auto', padding: 16 } },
      h('div', { style: { fontSize: 16, fontWeight: 600 } }, t('title')),
      h(
        Card,
        null,
        h(Status, { t, state }),
        h(Routes, { t, state }),
        h(Timeline, { segments: state.today, minute: state.minute }),
        h(Actions, { t, state, apply: controls.apply }),
        h(Toggle, { label: t('enabled'), checked: state.enabled, onChange: on => controls.apply(on ? 'on' : 'off') }),
        h(Toggle, {
          label: t('notify'),
          checked: state.notify,
          onChange: on => controls.apply(`notify ${on ? 'on' : 'off'}`)
        })
      ),
      controls.note && h('div', { role: 'status', style: { fontSize: 12 } }, controls.note),
      h(SegmentedControl, {
        options: Object.keys(TABS).map(id => ({ id, label: t(`tab${id[0].toUpperCase()}${id.slice(1)}`) })),
        value: tab,
        sizing: 'content',
        onChange: id => {
          lastTab = id
          setTab(id)
        }
      }),
      h(Tab, { t, state, controls })
    )
  )
}

function Quick({ t, state, onOpen }) {
  const controls = useControls(t)
  if (!state) return h('div', { style: { fontSize: 12 } }, t(store.stale ? 'stale' : 'silent'))
  return h(
    'div',
    { style: column(8) },
    h(Status, { t, state }),
    h(Routes, { t, state }),
    h(Timeline, { segments: state.today, minute: state.minute }),
    h(Actions, { t, state, apply: controls.apply }),
    h(Toggle, { label: t('enabled'), checked: state.enabled, onChange: on => controls.apply(on ? 'on' : 'off') }),
    h(Toggle, { label: t('auxSwitch'), checked: state.aux.on, onChange: on => controls.apply(`aux ${on ? 'on' : 'off'}`) }),
    h(Field, { label: t('mainDefault') }, h(MainPick, { t, main: state.main, controls, width: 160 })),
    controls.note && h('div', { role: 'status', style: { fontSize: 12 } }, controls.note),
    button(t('openPage'), onOpen, { variant: 'default' })
  )
}

function chipText(t, state) {
  if (!state) return t('chipLoading')
  if (!state.enabled) return t('chipOff')
  if (state.override === 'pause') return t('chipPaused')
  if (state.peak) return t('chipPeak', state.main.model, state.until ? clock(state.until) : '∞')
  return t('chipNext', span(t, state.until))
}

function Chip() {
  const t = usePluginI18n(ID)
  const state = usePeakState(t)
  const [open, setOpen] = useState(false)
  return h(
    Popover,
    { open, onOpenChange: setOpen },
    h(
      PopoverTrigger,
      { asChild: true },
      h(
        'button',
        {
          type: 'button',
          title: !state
            ? t('title')
            : state.main.provider
              ? t('chipTitle', `${state.main.provider} · ${state.main.model}`)
              : t('chipNoModel'),
          className: 'px-1.5 text-xs whitespace-nowrap hover:opacity-80',
          style: state?.peak && state.enabled ? { color: COLOR.peak, fontWeight: 600 } : undefined
        },
        chipText(t, state)
      )
    ),
    h(
      PopoverContent,
      { align: 'end', side: 'top', style: { width: 400, maxHeight: '70vh', overflowY: 'auto' } },
      h(Quick, {
        t,
        state,
        onOpen: () => {
          setOpen(false)
          host.navigate(PAGE)
        }
      })
    )
  )
}

export default {
  id: ID,
  name: 'Peak Switch',
  description: 'Control what runs during DeepSeek peak hours.',

  register(ctx) {
    rest = ctx.rest
    ctx.i18n.register(STRINGS)
    const page = () => h(Page, null)
    ctx.register({ id: 'chip', area: STATUSBAR_AREAS.right, order: 115, render: () => h(Chip, null) })
    ctx.register({ id: 'page', area: ROUTES_AREA, data: { path: PAGE }, render: page })
    ctx.register({ id: 'nav', area: SIDEBAR_NAV_AREA, data: { codicon: 'pulse', label: 'Peak Switch', path: PAGE } })
    ctx.registerSettingsPage?.({ id: 'main', title: 'Peak Switch', icon: 'pulse', render: page })
  }
}
