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
const UI_VERSION = "1.19.10";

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
    graphForecast: "Forecast vs solar (24h)",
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
    graphForecast: "תחזית מול סולארי (24 שעות)",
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
      ...hist(t, m, ["forecast_current_power_kw", "solar_production_kw"], t.graphForecast),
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
