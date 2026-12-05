/*
 * Energy Manager – Lovelace dashboard strategy (v1).
 *
 * Usage: create a dashboard, then in its raw configuration editor set
 *   strategy:
 *     type: custom:energy-manager
 *     entry_id: <optional config entry id>
 *
 * SSOT: this file only lays out existing entities. It performs no energy
 * calculations; every value shown comes from Energy Manager entities.
 * Entity IDs are resolved server-side (websocket energy_manager/dashboard_map)
 * from stable unique_ids, so renamed entities keep working.
 */

const TXT = {
  en: {
    title: "Energy Manager",
    overview: "Overview",
    forecast: "Forecast",
    consumers: "Consumers",
    controls: "Controls",
    status: "Status",
    now: "Right now",
    today: "Today",
    decision: "Decision",
    battery: "Battery",
    solar: "Solar",
    house: "House",
    history: "Last 24 hours",
    alerts: "Last alert",
    no_entry: "Energy Manager is not set up (or not loaded yet).",
    no_consumers: "No consumers configured.",
    auto_control: "Auto control",
    overrides: "Manual overrides",
    diagnostics: "Diagnostics",
  },
  he: {
    title: "מנהל אנרגיה",
    overview: "סקירה",
    forecast: "תחזית",
    consumers: "צרכנים",
    controls: "שליטה",
    status: "מצב",
    now: "כרגע",
    today: "היום",
    decision: "החלטה",
    battery: "סוללה",
    solar: "סולארי",
    house: "בית",
    history: "24 שעות אחרונות",
    alerts: "התראה אחרונה",
    no_entry: "Energy Manager לא מוגדר (או שעדיין לא נטען).",
    no_consumers: "לא הוגדרו צרכנים.",
    auto_control: "שליטה אוטומטית",
    overrides: "עקיפות ידניות",
    diagnostics: "אבחון",
  },
};

const pick = (hass) => {
  const lang = ((hass && (hass.language || (hass.locale && hass.locale.language))) || "en")
    .toLowerCase();
  return TXT[lang.startsWith("he") || lang === "iw" ? "he" : "en"];
};

// Keep only entries whose entity exists, so views never show broken cards.
const present = (map, keys) =>
  keys.map((k) => map[k]).filter((e) => typeof e === "string" && e);

const tile = (entity, name) => (name ? { type: "tile", entity, name } : { type: "tile", entity });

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
        views: [
          {
            title: t.overview,
            cards: [{ type: "markdown", content: t.no_entry }],
          },
        ],
      };
    }
    const m = entry.entities || {};
    const grid = (cards, columns) => ({ type: "grid", columns: columns || 2, square: false, cards });
    const tiles = (keys) => present(m, keys).map((e) => tile(e));
    const hist = (keys, title) => {
      const ents = present(m, keys);
      return ents.length
        ? [{ type: "history-graph", title, hours_to_show: 24, entities: ents }]
        : [];
    };

    const overview = {
      title: t.overview,
      path: "overview",
      icon: "mdi:home-lightning-bolt",
      cards: [
        {
          type: "vertical-stack",
          cards: [
            { type: "heading", heading: t.decision },
            grid(tiles(["energy_manager_mode", "strategy_recommendation", "battery_reserve_state"])),
            ...present(m, ["mode_reason"]).map((e) => ({
              type: "entities",
              entities: [e, ...present(m, ["strategy_reason"])],
            })),
          ],
        },
        {
          type: "vertical-stack",
          cards: [
            { type: "heading", heading: t.now },
            ...present(m, ["battery_soc"]).map((e) => ({
              type: "gauge",
              entity: e,
              name: t.battery,
              min: 0,
              max: 100,
              severity: { red: 0, yellow: 20, green: 50 },
            })),
            grid(
              tiles([
                "solar_production_kw",
                "house_consumption_kw",
                "battery_power_kw",
                "battery_runtime_hhmm",
                "battery_time_to_full_hhmm",
              ])
            ),
          ],
        },
        {
          type: "vertical-stack",
          cards: [
            { type: "heading", heading: t.today },
            grid(
              tiles([
                "stats_solar_energy_today_kwh",
                "stats_house_consumption_energy_today_kwh",
                "stats_battery_discharge_energy_today_kwh",
                "stats_wasting_consumer_energy_today_kwh",
              ])
            ),
          ],
        },
        ...hist(
          ["solar_production_kw", "house_consumption_kw", "battery_power_kw", "battery_soc"],
          t.history
        ),
        ...present(m, ["integration_last_alert"]).map((e) => ({
          type: "entities",
          title: t.alerts,
          entities: [e],
        })),
      ],
    };

    const forecast = {
      title: t.forecast,
      path: "forecast",
      icon: "mdi:weather-sunny",
      cards: [
        grid(
          tiles([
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
          ])
        ),
        ...hist(["forecast_current_power_kw", "solar_production_kw"], t.history),
      ],
    };

    const consumerRows = (entry.consumers || []).map((c) => {
      const rows = [{ entity: c.switch }];
      if (c.power_sensor) rows.push({ entity: c.power_sensor });
      if (c.cycle_switch) rows.push({ entity: c.cycle_switch, name: t.auto_control });
      return { type: "entities", entities: rows };
    });
    const consumers = {
      title: t.consumers,
      path: "consumers",
      icon: "mdi:power-plug",
      cards: [
        ...(consumerRows.length
          ? consumerRows
          : [{ type: "markdown", content: t.no_consumers }]),
        grid(
          tiles([
            "consumer_total_actual_power",
            "consumer_learned_power_kw",
            "recommended_to_turn_off",
          ])
        ),
      ],
    };

    const controlRows = present(m, [
      "manual_mode_override",
      "manual_mode",
      "manual_strategy_override",
      "manual_strategy",
    ]);
    const diag = present(m, [
      "battery_power_state",
      "battery_power_limits",
      "hours_until_eod",
      "hours_until_sunrise",
      "hours_until_first_pv",
      "night_bridge_relaxed",
    ]);
    const controls = {
      title: t.controls,
      path: "controls",
      icon: "mdi:tune",
      cards: [
        ...(controlRows.length
          ? [{ type: "entities", title: t.overrides, entities: controlRows }]
          : []),
        ...(diag.length ? [{ type: "entities", title: t.diagnostics, entities: diag }] : []),
      ],
    };

    return { title: entry.title || t.title, views: [overview, forecast, consumers, controls] };
  }
}

if (!customElements.get("ll-strategy-energy-manager")) {
  customElements.define("ll-strategy-energy-manager", EnergyManagerDashboardStrategy);
}
// Newer HA frontends look up "ll-strategy-dashboard-<name>".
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
    description: "Overview, forecast, consumers and controls for Energy Manager.",
  });
}
