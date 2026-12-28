/*
 * Energy Manager – Lovelace dashboard strategy.
 *
 * Usage:
 *   strategy:
 *     type: custom:energy-manager
 *     entry_id: <optional>
 *
 * SSOT: layout only — values come from Energy Manager entities.
 * Entity IDs resolved via websocket energy_manager/dashboard_map (unique_id).
 */

/** Bump with manifest version so a loaded file can be verified in the UI. */
const UI_VERSION = "1.19.14";

const TXT = {
  en: {
    title: "Energy Manager",
    overview: "Overview",
    forecast: "Forecast",
    graphs: "Graphs",
    consumers: "Consumers",
    controls: "Controls",
    status: "Status",
    now: "Right now",
    today: "Today",
    history: "Last 24 hours",
    graphPower: "Power (24h)",
    graphBattery: "Battery SOC (24h)",
    graphForecast: "Forecast vs solar",
    graphForecastHistory: "Forecast vs solar (24h)",
    rangeTodayTomorrow: "Today + tomorrow",
    noForecast: "No solar forecast available right now.",
    noTomorrow: "No forecast for tomorrow yet",
    noHistory: "Could not load today's solar history.",
    nowMarker: "Now",
    alerts: "Last alert",
    no_entry: "Energy Manager is not set up (or not loaded yet).",
    no_consumers: "No consumers configured.",
    auto_control: "Auto control",
    overrides: "Manual overrides",
    diagnostics: "Diagnostics",
    mode: "Mode",
    strategy: "Strategy",
    reserve: "Reserve",
    modeReason: "Mode reason",
    strategyReason: "Strategy reason",
    battery: "Battery",
    solar: "Solar",
    house: "House",
    batteryPower: "Battery power",
    runtime: "Runtime",
    timeToFull: "Time to full",
    solarToday: "Solar today",
    houseToday: "House today",
    dischargeToday: "Discharge today",
    wastingToday: "Wasting consumers",
    fcNow: "Forecast now",
    fcNextHour: "Next hour",
    fcRemaining: "Remaining today",
    fcTomorrow: "Tomorrow",
    fcFullDay: "Forecast full day",
    fcShortfall: "Below forecast",
    pvSafe: "PV safe remaining",
    needed: "Needed today",
    margin: "Daily margin",
    baseline: "Baseline",
    consumersPower: "Consumers power",
    learnedPower: "Learned power",
    recommendOff: "Recommend off",
    modeOverride: "Mode override",
    manualMode: "Manual mode",
    strategyOverride: "Strategy override",
    manualStrategy: "Manual strategy",
    batPowerState: "Battery power state",
    batLimits: "Battery limits",
    untilEod: "Hours to EOD",
    untilSunrise: "Hours to sunrise",
    untilPv: "Hours to first PV",
    nightBridge: "Night bridge",
  },
  he: {
    title: "מנהל אנרגיה",
    overview: "סקירה",
    forecast: "תחזית",
    graphs: "גרפים",
    consumers: "צרכנים",
    controls: "שליטה",
    status: "מצב",
    now: "כרגע",
    today: "היום",
    history: "24 שעות אחרונות",
    graphPower: "הספק (24 שעות)",
    graphBattery: "טעינת סוללה (24 שעות)",
    graphForecast: "תחזית מול סולארי",
    graphForecastHistory: "תחזית מול סולארי (24 שעות)",
    rangeTodayTomorrow: "היום + מחר",
    noForecast: "אין כרגע תחזית סולארית זמינה.",
    noTomorrow: "עדיין אין תחזית למחר",
    noHistory: "לא ניתן לטעון את היסטוריית הייצור של היום.",
    nowMarker: "עכשיו",
    alerts: "התראה אחרונה",
    no_entry: "Energy Manager לא מוגדר (או שעדיין לא נטען).",
    no_consumers: "לא הוגדרו צרכנים.",
    auto_control: "שליטה אוטומטית",
    overrides: "עקיפות ידניות",
    diagnostics: "אבחון",
    mode: "מצב",
    strategy: "אסטרטגיה",
    reserve: "רזרבה",
    modeReason: "סיבת מצב",
    strategyReason: "סיבת אסטרטגיה",
    battery: "סוללה",
    solar: "סולארי",
    house: "בית",
    batteryPower: "הספק סוללה",
    runtime: "זמן ריצה",
    timeToFull: "זמן עד מלא",
    solarToday: "סולארי היום",
    houseToday: "צריכה היום",
    dischargeToday: "פריקה היום",
    wastingToday: "צרכנים בבזבוז",
    fcNow: "תחזית עכשיו",
    fcNextHour: "שעה הבאה",
    fcRemaining: "נותר היום",
    fcTomorrow: "מחר",
    fcFullDay: "תחזית יום מלא",
    fcShortfall: "מתחת לתחזית",
    pvSafe: "PV בטוח שנותר",
    needed: "נדרש היום",
    margin: "מרווח יומי",
    baseline: "בסיס",
    consumersPower: "הספק צרכנים",
    learnedPower: "הספק נלמד",
    recommendOff: "מומלץ לכבות",
    modeOverride: "עקיפת מצב",
    manualMode: "מצב ידני",
    strategyOverride: "עקיפת אסטרטגיה",
    manualStrategy: "אסטרטגיה ידנית",
    batPowerState: "מצב הספק סוללה",
    batLimits: "מגבלות סוללה",
    untilEod: "שעות עד סוף יום",
    untilSunrise: "שעות עד זריחה",
    untilPv: "שעות עד PV ראשון",
    nightBridge: "גשר לילה",
  },
};

const LABELS = {
  energy_manager_mode: "mode",
  strategy_recommendation: "strategy",
  battery_reserve_state: "reserve",
  mode_reason: "modeReason",
  strategy_reason: "strategyReason",
  battery_soc: "battery",
  solar_production_kw: "solar",
  house_consumption_kw: "house",
  battery_power_kw: "batteryPower",
  battery_runtime_hhmm: "runtime",
  battery_time_to_full_hhmm: "timeToFull",
  stats_solar_energy_today_kwh: "solarToday",
  stats_house_consumption_energy_today_kwh: "houseToday",
  stats_battery_discharge_energy_today_kwh: "dischargeToday",
  stats_wasting_consumer_energy_today_kwh: "wastingToday",
  forecast_current_power_kw: "fcNow",
  forecast_next_hour_kwh: "fcNextHour",
  forecast_remaining_kwh: "fcRemaining",
  forecast_tomorrow_kwh: "fcTomorrow",
  stats_forecast_pv_full_day_kwh: "fcFullDay",
  stats_pv_forecast_shortfall_today_kwh: "fcShortfall",
  pv_remaining_today_safe_kwh: "pvSafe",
  needed_energy_today_kwh: "needed",
  daily_margin_kwh: "margin",
  baseline_forecast_kw: "baseline",
  consumer_total_actual_power: "consumersPower",
  consumer_learned_power_kw: "learnedPower",
  recommended_to_turn_off: "recommendOff",
  manual_mode_override: "modeOverride",
  manual_mode: "manualMode",
  manual_strategy_override: "strategyOverride",
  manual_strategy: "manualStrategy",
  battery_power_state: "batPowerState",
  battery_power_limits: "batLimits",
  hours_until_eod: "untilEod",
  hours_until_sunrise: "untilSunrise",
  hours_until_first_pv: "untilPv",
  night_bridge_relaxed: "nightBridge",
  integration_last_alert: "alerts",
};

const pick = (hass) => {
  const lang = ((hass && (hass.language || (hass.locale && hass.locale.language))) || "en")
    .toLowerCase();
  return TXT[lang.startsWith("he") || lang === "iw" ? "he" : "en"];
};

const presentPairs = (map, keys) =>
  keys
    .filter((k) => typeof map[k] === "string" && map[k])
    .map((k) => ({ key: k, entity: map[k] }));

const labelFor = (t, key) => t[LABELS[key]] || key;

const namedRow = (t, key, entity) => ({ entity, name: labelFor(t, key) });

const entitiesCard = (t, map, keys, title) => {
  const rows = presentPairs(map, keys).map(({ key, entity }) => namedRow(t, key, entity));
  if (!rows.length) return [];
  const card = { type: "entities", entities: rows };
  if (title) card.title = title;
  return [card];
};

const tileGrid = (t, map, keys, columns) => {
  const cards = presentPairs(map, keys).map(({ key, entity }) => ({
    type: "tile",
    entity,
    name: labelFor(t, key),
  }));
  if (!cards.length) return [];
  return [{ type: "grid", columns: columns || 2, square: false, cards }];
};

const hist = (t, map, keys, title) => {
  const ents = presentPairs(map, keys).map(({ key, entity }) => namedRow(t, key, entity));
  return ents.length
    ? [{ type: "history-graph", title, hours_to_show: 24, entities: ents }]
    : [];
};

/* ---------- Forecast vs solar chart ---------- */

const FORECAST_CHART_TAG = "energy-manager-forecast-chart";
const HOUR_MS = 3600 * 1000;
const HISTORY_REFRESH_MS = 10 * 60 * 1000;
const RANGE_STORAGE_KEY = "energy-manager-forecast-range";
const SVG_NS = "http://www.w3.org/2000/svg";

const numOrNull = (raw) => {
  if (raw === null || raw === undefined || raw === "") return null;
  const v = Number(raw);
  return Number.isFinite(v) ? v : null;
};

const toKw = (raw, unit) => {
  const v = numOrNull(raw);
  if (v === null) return null;
  if (unit === "W") return v / 1000;
  if (unit === "MW") return v * 1000;
  return v;
};

const fmtKw = (v) => (v === null || v === undefined ? "—" : `${v.toFixed(2)} kW`);

const tzFormatters = new Map();
const zonedParts = (ms, tz) => {
  let f = tzFormatters.get(tz);
  if (!f) {
    f = new Intl.DateTimeFormat("en-US", {
      timeZone: tz,
      hourCycle: "h23",
      year: "numeric",
      month: "numeric",
      day: "numeric",
      hour: "numeric",
      minute: "numeric",
      second: "numeric",
    });
    tzFormatters.set(tz, f);
  }
  const p = {};
  for (const part of f.formatToParts(ms)) p[part.type] = Number(part.value);
  return { y: p.year, m: p.month, d: p.day, h: p.hour % 24, mi: p.minute, s: p.second };
};

/** Epoch ms of local midnight (y-m-d) in time zone tz. */
const zonedMidnight = (y, m, d, tz) => {
  const wall = Date.UTC(y, m - 1, d);
  let guess = wall;
  for (let i = 0; i < 3; i++) {
    const p = zonedParts(guess, tz);
    const seen = Date.UTC(p.y, p.m - 1, p.d, p.h, p.mi, p.s);
    guess += wall - seen;
  }
  return guess;
};

const dayBounds = (now, tz) => {
  const p = zonedParts(now, tz);
  const at = (offset) => {
    const d = new Date(Date.UTC(p.y, p.m - 1, p.d + offset));
    return zonedMidnight(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate(), tz);
  };
  return { start: at(0), mid: at(1), end: at(2) };
};

/** Hourly forecast slots. Each timestamp marks the END of the hour it describes. */
const forecastSlots = (values, times) => {
  if (!Array.isArray(values) || !Array.isArray(times)) return [];
  const out = [];
  for (let i = 0; i < Math.min(values.length, times.length); i++) {
    const end = Date.parse(times[i]);
    const kw = numOrNull(values[i]);
    if (Number.isFinite(end) && kw !== null) out.push({ start: end - HOUR_MS, end, kw });
  }
  return out;
};

const mergeSlots = (lists) => {
  const byEnd = new Map();
  for (const list of lists) for (const s of list) byEnd.set(s.end, s);
  return [...byEnd.values()].sort((a, b) => a.end - b.end);
};

const parseHistory = (rows, unit) =>
  (rows || [])
    .map((r) => {
      const t =
        typeof r.lu === "number" || typeof r.lc === "number"
          ? (r.lu ?? r.lc) * 1000
          : Date.parse(r.last_updated || r.last_changed);
      return { t, v: toKw(r.s ?? r.state, unit) };
    })
    .filter((p) => Number.isFinite(p.t))
    .sort((a, b) => a.t - b.t);

/** Keep first/min/max/last per pixel column so peaks survive downsampling. */
const downsample = (points, bucketMs) => {
  if (points.length < 2 || bucketMs <= 0) return points;
  const out = [];
  let i = 0;
  while (i < points.length) {
    const p = points[i];
    if (p.v === null) {
      out.push(p);
      i++;
      continue;
    }
    const bucket = Math.floor(p.t / bucketMs);
    let j = i;
    let lo = i;
    let hi = i;
    while (j < points.length && points[j].v !== null && Math.floor(points[j].t / bucketMs) === bucket) {
      if (points[j].v < points[lo].v) lo = j;
      if (points[j].v > points[hi].v) hi = j;
      j++;
    }
    const idx = [...new Set([i, lo, hi, j - 1])].sort((a, b) => a - b);
    for (const k of idx) out.push(points[k]);
    i = j;
  }
  return out;
};

const niceScale = (max) => {
  const target = Math.max(max, 0.5);
  const raw = target / 4;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const n = raw / mag;
  const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
  const top = Math.ceil(target / step - 1e-9) * step;
  const ticks = [];
  for (let v = 0; v <= top + step / 2; v += step) ticks.push(Number(v.toFixed(6)));
  return { top, ticks };
};

const svgEl = (name, attrs, parent) => {
  const el = document.createElementNS(SVG_NS, name);
  for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, v);
  if (parent) parent.appendChild(el);
  return el;
};

const el = (tag, cls, parent) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (parent) parent.appendChild(node);
  return node;
};

const FORECAST_CHART_CSS = `
  :host {
    display: block;
    --em-forecast: var(--graph-color-1, #4269d0);
    --em-solar: var(--graph-color-2, #f4bd4a);
  }
  ha-card { display: block; padding: 16px; overflow: hidden; }
  .head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px; margin-block-end: 8px; }
  .title { font-size: 1.5em; line-height: 1.3; color: var(--primary-text-color); margin: 0; font-weight: 400; }
  .range { display: inline-flex; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); border-radius: 16px; overflow: hidden; }
  .range button {
    font: inherit; font-size: 13px; padding: 6px 12px; border: 0; background: none;
    color: var(--secondary-text-color); cursor: pointer;
  }
  .range button[aria-pressed="true"] { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
  .plot { position: relative; direction: ltr; touch-action: pan-y; }
  svg { display: block; width: 100%; overflow: visible; }
  svg text { fill: var(--secondary-text-color, #888); font-size: 11px; }
  svg text.day { fill: var(--primary-text-color, #444); font-size: 12px; }
  .grid { stroke: var(--divider-color, rgba(127,127,127,.25)); stroke-width: 1; }
  .divider { stroke: var(--secondary-text-color, #888); stroke-width: 1; opacity: .5; }
  .fc-area { fill: var(--em-forecast); opacity: .22; }
  .fc-line { fill: none; stroke: var(--em-forecast); stroke-width: 2; stroke-linejoin: round; }
  .solar-line { fill: none; stroke: var(--em-solar); stroke-width: 1.8; stroke-linejoin: round; }
  .solar-dot { fill: var(--em-solar); stroke: var(--card-background-color, #fff); stroke-width: 1.5; }
  .now { stroke: var(--primary-text-color, #444); stroke-width: 1; stroke-dasharray: 4 3; opacity: .7; }
  svg text.now-label { paint-order: stroke; stroke: var(--card-background-color, #fff); stroke-width: 3px; }
  .cursor { stroke: var(--secondary-text-color, #888); stroke-width: 1; }
  .tip {
    position: absolute; inset-block-start: 4px; pointer-events: none; z-index: 1;
    background: var(--card-background-color, #fff); color: var(--primary-text-color);
    border: 1px solid var(--divider-color, rgba(127,127,127,.3)); border-radius: 8px;
    padding: 6px 10px; font-size: 12px; line-height: 1.5; white-space: nowrap;
    box-shadow: 0 2px 6px rgba(0,0,0,.2);
  }
  .tip[hidden], .note[hidden] { display: none; }
  .note { color: var(--secondary-text-color); font-size: 13px; margin-block-start: 6px; }
  .legend { display: flex; flex-wrap: wrap; justify-content: center; gap: 4px 20px; margin-block-start: 8px; }
  .legend button {
    font: inherit; font-size: 14px; background: none; border: 0; padding: 4px 0;
    color: var(--primary-text-color); cursor: pointer; display: inline-flex; align-items: center; gap: 6px;
  }
  .swatch { width: 12px; height: 12px; border-radius: 50%; display: inline-block; }
  .swatch.fc { background: var(--em-forecast); }
  .swatch.solar { background: var(--em-solar); }
  .value { color: var(--secondary-text-color); direction: ltr; unicode-bidi: isolate; }
  .tip .swatch { width: 8px; height: 8px; margin-inline-end: 6px; }
`;

class EnergyManagerForecastChart extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._range = "both";
    try {
      if (localStorage.getItem(RANGE_STORAGE_KEY) === "today") this._range = "today";
    } catch (err) {
      /* storage unavailable */
    }
    this._history = [];
    this._live = [];
    this._historyStart = null;
    this._historyAt = 0;
    this._historyToken = 0;
    this._historyError = false;
    this._seen = [];
    this._onVisible = () => {
      if (!document.hidden) this._maybeLoadHistory();
    };
  }

  setConfig(config) {
    if (!config || !config.forecast) throw new Error("forecast entity is required");
    this._config = config;
    this._historyStart = null;
    this._seen = [];
    this._build();
    if (this._hass) this._update();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: "full", min_columns: 6 };
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    const c = this._config;
    const seen = [c.forecast, c.tomorrow, c.current, c.solar].map((id) => (id ? hass.states[id] : null));
    const lang = pick(hass);
    if (lang === this._t && seen.every((s, i) => s === this._seen[i])) return;
    this._seen = seen;
    this._update();
  }

  connectedCallback() {
    this._resize = new ResizeObserver(() => {
      const w = this._plot ? this._plot.clientWidth : 0;
      if (w && w !== this._width) this._schedule();
    });
    this._resize.observe(this);
    this._timer = setInterval(() => {
      this._maybeLoadHistory();
      this._schedule();
    }, 60 * 1000);
    document.addEventListener("visibilitychange", this._onVisible);
    if (this._hass && this._config) this._update();
  }

  disconnectedCallback() {
    if (this._resize) this._resize.disconnect();
    clearInterval(this._timer);
    clearTimeout(this._tipTimer);
    cancelAnimationFrame(this._raf);
    this._raf = 0;
    document.removeEventListener("visibilitychange", this._onVisible);
  }

  _build() {
    const root = this.shadowRoot;
    root.textContent = "";
    el("style", null, root).textContent = FORECAST_CHART_CSS;
    const card = el("ha-card", null, root);
    const head = el("div", "head", card);
    this._title = el("h1", "title", head);
    const range = el("div", "range", head);
    range.setAttribute("role", "group");
    this._buttons = {};
    for (const key of ["today", "both"]) {
      const b = el("button", null, range);
      b.type = "button";
      b.addEventListener("click", () => this._setRange(key));
      this._buttons[key] = b;
    }
    this._plot = el("div", "plot", card);
    this._svg = svgEl("svg", { role: "img" }, this._plot);
    this._tip = el("div", "tip", this._plot);
    this._tip.hidden = true;
    this._plot.addEventListener("pointermove", (e) => this._hover(e));
    this._plot.addEventListener("pointerdown", (e) => this._hover(e));
    this._plot.addEventListener("pointerleave", (e) => {
      if (e.pointerType === "mouse") this._hideTip();
    });
    this._plot.addEventListener("pointercancel", () => this._hideTip());
    this._plot.addEventListener("pointerup", (e) => {
      if (e.pointerType !== "mouse") this._tipTimer = setTimeout(() => this._hideTip(), 4000);
    });
    this._note = el("div", "note", card);
    this._note.hidden = true;
    const legend = el("div", "legend", card);
    this._legendFc = this._legendItem(legend, "fc", this._config.current || this._config.forecast);
    this._legendSolar = this._config.solar
      ? this._legendItem(legend, "solar", this._config.solar)
      : null;
  }

  _legendItem(parent, kind, entityId) {
    const b = el("button", null, parent);
    b.type = "button";
    el("span", `swatch ${kind}`, b);
    const label = el("span", null, b);
    const value = el("span", "value", b);
    b.addEventListener("click", () =>
      this.dispatchEvent(
        new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true })
      )
    );
    return { label, value };
  }

  _setRange(range) {
    this._range = range;
    try {
      localStorage.setItem(RANGE_STORAGE_KEY, range);
    } catch (err) {
      /* storage unavailable */
    }
    this._hideTip();
    this._render();
  }

  _state(id) {
    return id && this._hass ? this._hass.states[id] : undefined;
  }

  _tz() {
    const tz = this._hass && this._hass.config && this._hass.config.time_zone;
    try {
      if (tz) {
        zonedParts(0, tz);
        return tz;
      }
    } catch (err) {
      /* fall back to the browser zone */
    }
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  }

  _solarUnit() {
    const s = this._state(this._config.solar);
    return (s && s.attributes && s.attributes.unit_of_measurement) || "kW";
  }

  _update() {
    const t = pick(this._hass);
    this._t = t;
    this._title.textContent = this._config.title || t.graphForecast;
    this._buttons.today.textContent = t.today;
    this._buttons.both.textContent = t.rangeTodayTomorrow;
    this._legendFc.label.textContent = t.fcNow;
    if (this._legendSolar) this._legendSolar.label.textContent = t.solar;
    this._svg.setAttribute("aria-label", this._title.textContent);

    const s = this._state(this._config.solar);
    if (s) {
      const ts = Date.parse(s.last_updated || s.last_changed);
      const last = this._live[this._live.length - 1] || this._history[this._history.length - 1];
      if (Number.isFinite(ts) && (!last || ts > last.t)) {
        this._live.push({ t: ts, v: toKw(s.state, this._solarUnit()) });
      }
    }
    this._maybeLoadHistory();
    this._schedule();
  }

  _maybeLoadHistory() {
    if (!this._hass || !this._config || !this._config.solar || !this.isConnected) return;
    const now = Date.now();
    const { start } = dayBounds(now, this._tz());
    if (start === this._historyStart && now - this._historyAt < HISTORY_REFRESH_MS) return;
    if (start !== this._historyStart) {
      this._history = [];
      this._live = this._live.filter((p) => p.t >= start);
    }
    this._historyStart = start;
    this._historyAt = now;
    this._loadHistory(start, now);
  }

  async _loadHistory(start, now) {
    const token = ++this._historyToken;
    const id = this._config.solar;
    const startIso = new Date(start).toISOString();
    const endIso = new Date(now).toISOString();
    let rows;
    try {
      try {
        const res = await this._hass.callWS({
          type: "history/history_during_period",
          start_time: startIso,
          end_time: endIso,
          entity_ids: [id],
          minimal_response: true,
          no_attributes: true,
          significant_changes_only: false,
        });
        rows = (res && res[id]) || [];
      } catch (err) {
        const res = await this._hass.callApi(
          "GET",
          `history/period/${encodeURIComponent(startIso)}?filter_entity_id=${encodeURIComponent(id)}` +
            `&end_time=${encodeURIComponent(endIso)}&minimal_response&no_attributes`
        );
        rows = (res && res[0]) || [];
      }
    } catch (err) {
      if (token !== this._historyToken) return;
      this._historyError = !this._history.length;
      this._schedule();
      return;
    }
    if (token !== this._historyToken) return;
    this._historyError = false;
    this._history = parseHistory(rows, this._solarUnit());
    const lastT = this._history.length ? this._history[this._history.length - 1].t : -Infinity;
    this._live = this._live.filter((p) => p.t > lastT);
    this._schedule();
  }

  _schedule() {
    if (this._raf) return;
    this._raf = requestAnimationFrame(() => {
      this._raf = 0;
      this._render();
    });
  }

  _timeFormatter() {
    const hass = this._hass;
    const locale = (hass && hass.locale) || {};
    const lang = locale.language || hass.language || "en";
    const opts = { hour: "numeric", minute: "2-digit", timeZone: this._tz() };
    if (locale.time_format === "24") opts.hourCycle = "h23";
    if (locale.time_format === "12") opts.hourCycle = "h12";
    const key = `${lang}|${opts.timeZone}|${opts.hourCycle}`;
    if (this._fmtKey !== key) {
      this._fmt = new Intl.DateTimeFormat(locale.time_format === "system" ? undefined : lang, opts);
      this._fmtKey = key;
    }
    return this._fmt;
  }

  _render() {
    if (!this._hass || !this._config || !this._plot) return;
    const t = this._t || pick(this._hass);
    const c = this._config;
    const now = Date.now();
    const tz = this._tz();
    const days = dayBounds(now, tz);
    const both = this._range === "both" && !!c.tomorrow;
    this._buttons.both.hidden = !c.tomorrow;
    this._buttons.today.setAttribute("aria-pressed", String(!both));
    this._buttons.both.setAttribute("aria-pressed", String(both));

    const start = days.start;
    const end = both ? days.end : days.mid;

    const fcState = this._state(c.forecast);
    const fcAttrs = (fcState && fcState.attributes) || {};
    const tmState = this._state(c.tomorrow);
    const tmAttrs = (tmState && tmState.attributes) || {};
    const allSlots = mergeSlots([
      forecastSlots(fcAttrs.hourly_forecast_today_full, fcAttrs.forecast_today_hourly_times_iso),
      forecastSlots(tmAttrs.hourly_forecast, tmAttrs.forecast_tomorrow_hourly_times_iso),
    ]);
    const slots = allSlots.filter((s) => s.end > start && s.start < end);

    const solar = [...this._history, ...this._live].filter((p) => p.t <= now);
    let firstIdx = solar.findIndex((p) => p.t >= start);
    if (firstIdx < 0) firstIdx = solar.length;
    const solarPts = solar.slice(Math.max(0, firstIdx - 1));
    if (solarPts.length && solarPts[0].t < start) solarPts[0] = { t: start, v: solarPts[0].v };
    const tail = solarPts[solarPts.length - 1];
    if (tail && tail.v !== null && tail.t < now) solarPts.push({ t: now, v: tail.v });

    const curState = this._state(c.current);
    const nowSlot = allSlots.find((s) => s.start <= now && now < s.end);
    const fcNow = curState
      ? toKw(curState.state, curState.attributes && curState.attributes.unit_of_measurement)
      : nowSlot
        ? nowSlot.kw
        : null;
    this._legendFc.value.textContent = fmtKw(fcNow);
    const solarState = this._state(c.solar);
    const solarNow = solarState ? toKw(solarState.state, this._solarUnit()) : null;
    if (this._legendSolar) this._legendSolar.value.textContent = fmtKw(solarNow);

    const notes = [];
    if (!slots.length) notes.push(t.noForecast);
    if (this._historyError) notes.push(t.noHistory);
    this._note.textContent = notes.join(" ");
    this._note.hidden = !notes.length;

    const width = this._plot.clientWidth || 360;
    this._width = this._plot.clientWidth;
    const height = width < 500 ? 240 : 300;
    const pad = { l: 34, r: 10, t: 24, b: 26 };
    const pw = Math.max(10, width - pad.l - pad.r);
    const ph = height - pad.t - pad.b;

    let max = 0;
    for (const s of slots) max = Math.max(max, s.kw);
    for (const p of solarPts) if (p.v !== null) max = Math.max(max, p.v);
    const { top, ticks } = niceScale(max);
    const x = (ms) => pad.l + ((ms - start) / (end - start)) * pw;
    const y = (kw) => pad.t + ph - (Math.max(0, kw) / top) * ph;
    const r1 = (v) => Math.round(v * 10) / 10;

    const svg = this._svg;
    svg.textContent = "";
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.setAttribute("height", height);

    const unit = svgEl("text", { x: 0, y: 12 }, svg);
    unit.textContent = "kW";
    for (const v of ticks) {
      svgEl("line", { class: "grid", x1: pad.l, x2: width - pad.r, y1: y(v), y2: y(v) }, svg);
      const label = svgEl("text", { x: pad.l - 6, y: y(v) + 4, "text-anchor": "end" }, svg);
      label.textContent = String(v);
    }

    const fmt = this._timeFormatter();
    const hours = (end - start) / HOUR_MS;
    const maxLabels = Math.max(2, Math.floor(pw / 64));
    const stepH = [1, 2, 3, 4, 6, 8, 12, 24].find((h) => hours / h <= maxLabels) || 24;
    for (let ms = start; ms < end; ms += HOUR_MS) {
      const h = zonedParts(ms, tz).h;
      if (h % stepH !== 0 || ms === start) continue;
      const px = x(ms);
      if (px - pad.l < 28 || width - pad.r - px < 28) continue;
      svgEl("line", { class: "grid", x1: px, x2: px, y1: pad.t, y2: pad.t + ph }, svg);
      const label = svgEl("text", { x: px, y: height - 8, "text-anchor": "middle" }, svg);
      label.textContent = fmt.format(ms);
    }

    if (both) {
      const mx = x(days.mid);
      svgEl("line", { class: "divider", x1: mx, x2: mx, y1: 4, y2: pad.t + ph }, svg);
      const d1 = svgEl("text", { class: "day", x: (pad.l + mx) / 2, y: 14, "text-anchor": "middle" }, svg);
      d1.textContent = t.today;
      const d2 = svgEl("text", { class: "day", x: (mx + width - pad.r) / 2, y: 14, "text-anchor": "middle" }, svg);
      d2.textContent = t.fcTomorrow;
      const hasTomorrow = slots.some((s) => s.start >= days.mid);
      if (slots.length && !hasTomorrow) {
        const msg = svgEl("text", { x: (mx + width - pad.r) / 2, y: pad.t + ph / 2, "text-anchor": "middle" }, svg);
        msg.textContent = t.noTomorrow;
      }
    }

    // Forecast: one step per hourly slot.
    let line = "";
    let area = "";
    let runStart = null;
    let prevEnd = null;
    const closeRun = () => {
      if (runStart !== null) area += `L${r1(x(prevEnd))},${r1(y(0))}Z`;
      runStart = null;
    };
    for (const s of slots) {
      const a = Math.max(s.start, start);
      const b = Math.min(s.end, end);
      const yy = r1(y(s.kw));
      if (runStart === null || a !== prevEnd) {
        closeRun();
        runStart = a;
        line += `M${r1(x(a))},${yy}`;
        area += `M${r1(x(a))},${r1(y(0))}L${r1(x(a))},${yy}`;
      } else {
        line += `L${r1(x(a))},${yy}`;
        area += `L${r1(x(a))},${yy}`;
      }
      line += `L${r1(x(b))},${yy}`;
      area += `L${r1(x(b))},${yy}`;
      prevEnd = b;
    }
    closeRun();
    if (line) {
      svgEl("path", { class: "fc-area", d: area }, svg);
      svgEl("path", { class: "fc-line", d: line }, svg);
    }

    const nx = x(now);
    svgEl("line", { class: "now", x1: nx, x2: nx, y1: pad.t, y2: pad.t + ph }, svg);
    const nearRight = nx > width - 50;
    const nowLabel = svgEl(
      "text",
      {
        class: "now-label",
        x: nearRight ? nx - 4 : nx + 4,
        y: pad.t + 12,
        "text-anchor": nearRight ? "end" : "start",
      },
      svg
    );
    nowLabel.textContent = t.nowMarker;

    let solarPath = "";
    let pen = false;
    for (const p of downsample(solarPts, (end - start) / pw)) {
      if (p.v === null) {
        pen = false;
        continue;
      }
      solarPath += `${pen ? "L" : "M"}${r1(x(p.t))},${r1(y(p.v))}`;
      pen = true;
    }
    if (solarPath) svgEl("path", { class: "solar-line", d: solarPath }, svg);
    if (solarNow !== null) svgEl("circle", { class: "solar-dot", cx: nx, cy: y(solarNow), r: 4 }, svg);
    svg.appendChild(nowLabel);

    this._cursor = svgEl("line", { class: "cursor", y1: pad.t, y2: pad.t + ph, visibility: "hidden" }, svg);
    this._view = { start, end, now, pad, pw, width, slots, solarPts, x, days };
    if (this._hoverMs != null) this._showTip(this._hoverMs);
  }

  _hover(e) {
    const v = this._view;
    if (!v) return;
    clearTimeout(this._tipTimer);
    const rect = this._svg.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / (rect.width || 1)) * v.width;
    const frac = Math.min(1, Math.max(0, (px - v.pad.l) / v.pw));
    this._showTip(v.start + frac * (v.end - v.start));
  }

  _showTip(ms) {
    const v = this._view;
    const t = this._t;
    this._hoverMs = ms;
    const cx = v.x(ms);
    this._cursor.setAttribute("x1", cx);
    this._cursor.setAttribute("x2", cx);
    this._cursor.setAttribute("visibility", "visible");

    const slot = v.slots.find((s) => s.start <= ms && ms < s.end);
    let solarV = null;
    if (ms <= v.now) {
      for (const p of v.solarPts) {
        if (p.t > ms) break;
        solarV = p.v;
      }
    }

    const tip = this._tip;
    tip.textContent = "";
    const body = el("div", null, tip);
    body.dir = getComputedStyle(this).direction || "ltr";
    const when = el("div", null, body);
    const day = ms >= v.days.mid ? t.fcTomorrow : t.today;
    when.textContent = `${day} ${this._timeFormatter().format(ms)}`;
    const row = (kind, label, value) => {
      const r = el("div", null, body);
      el("span", `swatch ${kind}`, r);
      el("span", null, r).textContent = `${label} `;
      el("span", "value", r).textContent = fmtKw(value);
    };
    row("fc", t.forecast, slot ? slot.kw : null);
    if (this._config.solar && ms <= v.now) row("solar", t.solar, solarV);
    tip.hidden = false;
    const tw = tip.offsetWidth;
    const left = cx + 10 + tw > v.width ? cx - 10 - tw : cx + 10;
    tip.style.insetInlineStart = `${Math.max(0, left)}px`;
  }

  _hideTip() {
    this._hoverMs = null;
    if (this._tip) this._tip.hidden = true;
    if (this._cursor) this._cursor.setAttribute("visibility", "hidden");
  }
}

const forecastChart = (t, map) => {
  if (!map.forecast_remaining_kwh) {
    return hist(t, map, ["forecast_current_power_kw", "solar_production_kw"], t.graphForecastHistory);
  }
  return [
    {
      type: `custom:${FORECAST_CHART_TAG}`,
      title: t.graphForecast,
      forecast: map.forecast_remaining_kwh,
      tomorrow: map.forecast_tomorrow_kwh,
      current: map.forecast_current_power_kw,
      solar: map.solar_production_kw,
    },
  ];
};

class EnergyManagerDashboardStrategy extends HTMLElement {
  static async generate(config, hass) {
    const t = pick(hass);
    let entries = [];
    try {
      const res = await hass.callWS({ type: "energy_manager/dashboard_map" });
      entries = (res && res.entries) || [];
    } catch (err) {
      entries = [];
    }
    const entry =
      entries.find((e) => config && config.entry_id && e.entry_id === config.entry_id) ||
      entries[0];
    if (!entry) {
      return {
        title: t.title,
        views: [{ title: t.overview, cards: [{ type: "markdown", content: t.no_entry }] }],
      };
    }
    const m = entry.entities || {};

    // Separate stacks so masonry/sections can use full desktop width (not one narrow column).
    const statusStack = {
      type: "vertical-stack",
      cards: [
        { type: "heading", heading: t.status },
        ...entitiesCard(t, m, [
          "energy_manager_mode",
          "strategy_recommendation",
          "battery_reserve_state",
          "mode_reason",
          "strategy_reason",
        ]),
        ...entitiesCard(t, m, ["integration_last_alert"], t.alerts),
      ],
    };

    const nowStack = {
      type: "vertical-stack",
      cards: [
        { type: "heading", heading: t.now },
        ...presentPairs(m, ["battery_soc"]).map(({ entity }) => ({
          type: "gauge",
          entity,
          name: t.battery,
          min: 0,
          max: 100,
          severity: { red: 0, yellow: 20, green: 50 },
        })),
        ...tileGrid(
          t,
          m,
          [
            "solar_production_kw",
            "house_consumption_kw",
            "battery_power_kw",
            "battery_runtime_hhmm",
            "battery_time_to_full_hhmm",
          ],
          2
        ),
      ],
    };

    const todayStack = {
      type: "vertical-stack",
      cards: [
        { type: "heading", heading: t.today },
        ...entitiesCard(t, m, [
          "stats_solar_energy_today_kwh",
          "stats_house_consumption_energy_today_kwh",
          "stats_battery_discharge_energy_today_kwh",
          "stats_wasting_consumer_energy_today_kwh",
        ]),
        { type: "markdown", content: `_${t.title} UI ${UI_VERSION}_` },
      ],
    };

    const forecastCards = entitiesCard(t, m, [
      "forecast_current_power_kw",
      "forecast_next_hour_kwh",
      "forecast_remaining_kwh",
      "forecast_tomorrow_kwh",
      "stats_forecast_pv_full_day_kwh",
      "stats_pv_forecast_shortfall_today_kwh",
      "pv_remaining_today_safe_kwh",
      "needed_energy_today_kwh",
      "daily_margin_kwh",
      "baseline_forecast_kw",
    ]);

    const graphCards = [
      ...hist(
        t,
        m,
        ["solar_production_kw", "house_consumption_kw", "battery_power_kw"],
        t.graphPower
      ),
      ...hist(t, m, ["battery_soc"], t.graphBattery),
      ...forecastChart(t, m),
    ];

    const consumerRows = (entry.consumers || []).map((c) => {
      const rows = [{ entity: c.switch }];
      if (c.power_sensor) rows.push({ entity: c.power_sensor });
      if (c.cycle_switch) rows.push({ entity: c.cycle_switch, name: t.auto_control });
      return { type: "entities", entities: rows };
    });

    const consumerSummary = entitiesCard(t, m, [
      "consumer_total_actual_power",
      "consumer_learned_power_kw",
      "recommended_to_turn_off",
    ]);
    const overrideCards = entitiesCard(
      t,
      m,
      [
        "manual_mode_override",
        "manual_mode",
        "manual_strategy_override",
        "manual_strategy",
      ],
      t.overrides
    );
    const diagCards = entitiesCard(
      t,
      m,
      [
        "battery_power_state",
        "battery_power_limits",
        "hours_until_eod",
        "hours_until_sunrise",
        "hours_until_first_pv",
        "night_bridge_relaxed",
      ],
      t.diagnostics
    );

    return {
      title: entry.title || t.title,
      views: [
        {
          title: t.overview,
          path: "overview",
          icon: "mdi:home-lightning-bolt",
          type: "sections",
          max_columns: 3,
          sections: [
            { type: "grid", cards: [statusStack] },
            { type: "grid", cards: [nowStack] },
            { type: "grid", cards: [todayStack] },
          ],
        },
        {
          title: t.forecast,
          path: "forecast",
          icon: "mdi:weather-sunny",
          type: "sections",
          max_columns: 2,
          sections: [
            {
              type: "grid",
              cards: forecastCards.length
                ? forecastCards
                : [{ type: "markdown", content: t.no_entry }],
            },
          ],
        },
        {
          title: t.graphs,
          path: "graphs",
          icon: "mdi:chart-line",
          type: "sections",
          max_columns: 1,
          sections: [
            {
              type: "grid",
              cards: graphCards.length
                ? graphCards.map((c) => ({
                    ...c,
                    grid_options: { columns: "full" },
                  }))
                : [{ type: "markdown", content: t.no_entry }],
            },
          ],
        },
        {
          title: t.consumers,
          path: "consumers",
          icon: "mdi:power-plug",
          type: "sections",
          max_columns: 2,
          sections: [
            {
              type: "grid",
              cards: consumerRows.length
                ? consumerRows
                : [{ type: "markdown", content: t.no_consumers }],
            },
            ...(consumerSummary.length ? [{ type: "grid", cards: consumerSummary }] : []),
          ],
        },
        {
          title: t.controls,
          path: "controls",
          icon: "mdi:tune",
          type: "sections",
          max_columns: 2,
          sections: [
            ...(overrideCards.length ? [{ type: "grid", cards: overrideCards }] : []),
            ...(diagCards.length ? [{ type: "grid", cards: diagCards }] : []),
          ],
        },
      ],
    };
  }
}

if (!customElements.get(FORECAST_CHART_TAG)) {
  customElements.define(FORECAST_CHART_TAG, EnergyManagerForecastChart);
}
if (!customElements.get("ll-strategy-energy-manager")) {
  customElements.define("ll-strategy-energy-manager", EnergyManagerDashboardStrategy);
}
if (!customElements.get("ll-strategy-dashboard-energy-manager")) {
  customElements.define(
    "ll-strategy-dashboard-energy-manager",
    class extends EnergyManagerDashboardStrategy {}
  );
}

window.customStrategies = window.customStrategies || [];
if (!window.customStrategies.some((s) => s && s.type === "energy-manager")) {
  window.customStrategies.push({
    type: "energy-manager",
    strategyType: "dashboard",
    name: "Energy Manager",
    description: "Overview, forecast, graphs, consumers and controls for Energy Manager.",
  });
}
