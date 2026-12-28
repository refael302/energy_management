"""Constants for the Energy Manager integration."""

DOMAIN = "energy_manager"
NAME = "Energy Manager"

# Operation log: daily TXT files under config_dir/energy_manager_logs/ops_{entry_id}_YYYY-MM-DD.txt
INTEGRATION_LOG_ENABLED = True
INTEGRATION_LOG_SCHEMA_VERSION = 2
INTEGRATION_LOG_MAX_BYTES = 2_000_000
INTEGRATION_LOG_DEDUPE_WINDOW_SEC = 300.0
# Categories throttled: identical (category,event,entity_id,reason_code) within window.
# ACTION is excluded: every real consumer on/off must be logged.
INTEGRATION_LOG_DEDUPE_CATEGORIES = frozenset({"FORECAST", "SYSTEM", "LEARN"})
# Daily ops files older than this many local-calendar days are deleted (0 = disable)
INTEGRATION_LOG_RETENTION_DAYS = 14
# Run directory cleanup at most this often per config entry (seconds)
INTEGRATION_LOG_CLEANUP_INTERVAL_SEC = 3600.0
INTEGRATION_LOG_SUMMARY_MAX_LEN = 200
INTEGRATION_LOG_CONTEXT_MAX_LEN = 480

# In-memory alert feed (mirrors successful ops log writes) + last-alert sensor
INTEGRATION_ALERTS_MAX = 20
INTEGRATION_ALERTS_DISPLAY_MAX = 10
DATA_INTEGRATION_ALERT_LAST = "integration_alert_last"
DATA_INTEGRATION_ALERTS = "integration_alerts"
DATA_INTEGRATION_ALERTS_DISPLAY = "integration_alerts_display"
# Sensor entity key (unique_id suffix)
SENSOR_KEY_INTEGRATION_LAST_ALERT = "integration_last_alert"
INTEGRATION_ALERT_STATE_MAX_LEN = 255

# Service: clear learned per-consumer power (optional manual reset)
SERVICE_RESET_CONSUMER_LEARN = "reset_consumer_learn"
# Service: clear in-memory integration alert ring buffer
SERVICE_CLEAR_INTEGRATION_ALERTS = "clear_integration_alerts"

# Consumer power learning (house meter delta when integration turns a consumer on)
# Delay between consumer actions in wasting (minutes; not user-facing): learned vs unlearned.
# Unlearned interval is also used between turn-offs in Normal mode (LIFO ramp-down).
CONSUMER_ACTION_DELAY_LEARNED_MINUTES = 1
CONSUMER_ACTION_DELAY_UNLEARNED_MINUTES = 5
# Minimum time a consumer must stay on after the integration turns it on, before we may turn it off
# again (wasting / normal LIFO). Saving mode and discharge_over_limit ignore this.
# 20 min avoids short thermal cycles (boiler / heater) when budget oscillates around learned kW.
CONSUMER_MIN_ON_MINUTES = 20
# Longer minimum on for consumers not yet in learned_kw (house-delta / cautious path).
CONSUMER_MIN_ON_UNLEARNED_MINUTES = 20
# Assumed kW for an unlearned consumer when checking discharge headroom before learn-path turn-on.
CONSUMER_UNLEARNED_ASSUMED_KW = 2.0
# While wasting has off consumers but turns none on, log the skip reason at most this often.
CONSUMER_SKIP_LOG_INTERVAL_SEC = 900
# Hysteresis: only adopt new raw budget if relative change >= this ratio vs last locked budget
# (fixed in code; not exposed in config UI)
DEFAULT_CONSUMER_BUDGET_HYSTERESIS_RATIO = 0.15
# Discharge: keep this fraction of max discharge power (kW) as headroom — single source for
# consumer budget ceiling and discharge_state thresholds (not user-configurable).
DISCHARGE_HEADROOM_FRACTION = 0.30
# Hysteresis for discharge_under_limit: band below operational ceiling, as fraction of full max kW
DISCHARGE_DEADBAND_FRACTION_OF_MAX = 0.05
# After any integration turn-off (wasting not-in-target, normal LIFO, discharge shed),
# block re-turn-on for this many minutes (anti-flap). Discharge shed uses the same floor.
CONSUMER_MIN_OFF_MINUTES = 15
DISCHARGE_SHED_COOLDOWN_SEC = CONSUMER_MIN_OFF_MINUTES * 60
# While discharge_state stays "max", shed one more consumer at this interval.
DISCHARGE_SHED_REPEAT_INTERVAL_SEC = 90
# Extra kW slack when greedy-picking consumers vs discharge headroom (sensor / learn error).
CONSUMER_DISCHARGE_HEADROOM_SAFETY_KW = 0.25

# Pre-first-PV: prefer wasting (load) while SOC is still above morning floor, if forecast safe.
MORNING_DRAIN_MAX_HOURS_BEFORE_FIRST_PV = 6.0
MORNING_DRAIN_SOC_BUFFER_PERCENT = 3.0
MORNING_DRAIN_MAX_SOLAR_KW = 0.5

# Unified battery power direction + level (ENUM sensor); derived from charge_state + discharge_state
BATTERY_POWER_STATE_OFF = "off"
BATTERY_POWER_STATE_CHARGE = "charge"
BATTERY_POWER_STATE_MAX_CHARGE = "max_charge"
BATTERY_POWER_STATE_DISCHARGE = "discharge"
BATTERY_POWER_STATE_MAX_DISCHARGE = "max_discharge"
BATTERY_POWER_STATE_OPTIONS: tuple[str, ...] = (
    BATTERY_POWER_STATE_OFF,
    BATTERY_POWER_STATE_CHARGE,
    BATTERY_POWER_STATE_MAX_CHARGE,
    BATTERY_POWER_STATE_DISCHARGE,
    BATTERY_POWER_STATE_MAX_DISCHARGE,
)

# Legacy: used only for migration seed (old max amps → kW). Runtime logic uses power (kW) only.
DEFAULT_BATTERY_NOMINAL_VOLTAGE = 51.0
# Minimum effective max charge/discharge power (kW) to avoid degenerate thresholds
MIN_EFFECTIVE_MAX_BATTERY_POWER_KW = 0.5
# charge_state "max" when charge kW >= this fraction of the effective (peak) max charge kW.
BATTERY_MAX_STATE_FRACTION_OF_PEAK = 0.95
# Battery peak learning: once established (ticks > this), a single-tick sample above
# peak × OUTLIER_RATIO is treated as a sensor spike and ignored, unless it persists for
# BATTERY_PEAK_OUTLIER_CONFIRM_TICKS consecutive ticks (then it is a real new peak).
BATTERY_PEAK_ESTABLISHED_TICKS = 120
BATTERY_PEAK_OUTLIER_RATIO = 1.5
BATTERY_PEAK_OUTLIER_CONFIRM_TICKS = 3
# Soft decay: every BATTERY_PEAK_DECAY_INTERVAL_TICKS (≈1 day at 30 s) multiply peaks by
# BATTERY_PEAK_DECAY_FACTOR (floored at the bootstrap value) so one bad spike fades out.
BATTERY_PEAK_DECAY_INTERVAL_TICKS = 2880
BATTERY_PEAK_DECAY_FACTOR = 0.995
# Daily margin (kWh) tiers for strategic waste cap — max consumer budget kW per band
CONSUMER_BUDGET_MARGIN_NEG_CAP_KW = 0.0
CONSUMER_BUDGET_MARGIN_HIGH_CAP_KW = 3.0  # daily_margin <= MARGIN_HIGH_THRESHOLD
CONSUMER_BUDGET_MARGIN_MEDIUM_CAP_KW = 8.0  # up to MARGIN_MEDIUM_MAX
CONSUMER_BUDGET_MARGIN_LARGE_CAP_KW = 80.0  # plenty of headroom
# Full-battery PV clip: SOC full, almost no charge, PV≈(house+inverter), then forecast confirms.
FULL_BATTERY_CLIP_MIN_SOC_PERCENT = 95.0
FULL_BATTERY_CLIP_CHARGE_MAX_KW = 0.1  # 0–100 W charge into battery
FULL_BATTERY_CLIP_PV_FACTOR = 0.9  # clip check var = factor × measured solar
FULL_BATTERY_CLIP_INVERTER_SELF_KW = 0.3  # ~300 W inverter self-consumption
FULL_BATTERY_CLIP_PV_HOUSE_TOLERANCE = 0.10  # relative match ≤ 10%


CONSUMER_LEARN_MIN_SAMPLES = 3
CONSUMER_LEARN_MAX_SAMPLES = 12
# House-meter delta learning (no per-consumer power sensor): max samples before learn or unmeasurable
CONSUMER_HOUSE_DELTA_MAX_SAMPLES = 4
# After integration turn-on: ignore house sensor updates until this many seconds passed
# (avoid reading while the switch / mesh is still applying).
CONSUMER_HOUSE_DELTA_MIN_GUARD_SEC = 3.0
# If last_changed never moves after the guard (slow or static sensor), sample anyway.
CONSUMER_HOUSE_DELTA_FALLBACK_SEC = 120.0
# Triple is consistent when (max-min)/mean <= this ratio; with 4 samples drop one outlier if needed
CONSUMER_LEARN_SPREAD_MAX = 0.10
# Wait for house sensor to publish a new state after turn_on
CONSUMER_LEARN_TIMEOUT_SEC = 120.0
# Power-sensor learn: require this much active draw time before exposing as learned kW
CONSUMER_LEARN_MIN_ACTIVE_SECONDS = 300.0
# Core sensors unavailable for this many coordinator ticks → integration alert
SENSORS_STALE_ALERT_TICKS = 3

# Update interval for coordinator (seconds)
UPDATE_INTERVAL = 30
# While staying in emergency_saving, repeat bulk consumer/super-saving turn-off at most this often.
EMERGENCY_SAVING_BULK_INTERVAL_SEC = 300
# Forecast and strategy cache (minutes) – fetch/update every 15 min, use cache between
FORECAST_STRATEGY_CACHE_MINUTES = 15

# Battery strategy levels (same as YAML: low, medium, high, full)
STRATEGY_LOW = "low"
STRATEGY_MEDIUM = "medium"
STRATEGY_HIGH = "high"
STRATEGY_FULL = "full"
STRATEGY_OPTIONS = [STRATEGY_LOW, STRATEGY_MEDIUM, STRATEGY_HIGH, STRATEGY_FULL]

# Battery status levels (from PV Battery Status logic)
BATTERY_VERY_LOW = "very low"
BATTERY_LOW = "low"
BATTERY_MEDIUM = "medium"
BATTERY_HIGH = "high"
BATTERY_FULL = "full"
# SOC % below which status is BATTERY_VERY_LOW (also base for emergency planning reserve)
BATTERY_SOC_VERY_LOW_PERCENT = 15
# Planning emergency reserve offset above very-low threshold (not user-config).
EMERGENCY_RESERVE_OFFSET_ABOVE_VERY_LOW_PERCENT = 5
EMERGENCY_RESERVE_PLANNING_PERCENT = float(
    BATTERY_SOC_VERY_LOW_PERCENT + EMERGENCY_RESERVE_OFFSET_ABOVE_VERY_LOW_PERCENT
)
# Morning planning floor target (% SOC). For now, keep same value as legacy emergency reserve
# planning percent for behavior compatibility, but use this name in new planning logic.
MORNING_TARGET_PLANNING_PERCENT = EMERGENCY_RESERVE_PLANNING_PERCENT
# Planning target for end of local day (% SOC). Matches EnergyModel battery_status "full" (SOC >= 95).
EOD_BATTERY_TARGET_PLANNING_PERCENT = 95.0

# Energy mode (energy_saver equivalent)
MODE_OFF = "Off"
MODE_ENERGY_SAVING = "Energy saving"
MODE_SUPER_ENERGY_SAVING = "Super energy saving"
MODE_ENERGY_WASTING = "Energy wasting"
MODE_MAX_ENERGY_WASTING = "Max energy wasting"
ENERGY_MODES = [
    MODE_OFF,
    MODE_ENERGY_SAVING,
    MODE_SUPER_ENERGY_SAVING,
    MODE_ENERGY_WASTING,
    MODE_MAX_ENERGY_WASTING,
]

# Simplified modes for decision engine output (saving / normal / wasting / emergency_saving)
SYSTEM_MODE_SAVING = "saving"
SYSTEM_MODE_NORMAL = "normal"
SYSTEM_MODE_WASTING = "wasting"
SYSTEM_MODE_EMERGENCY_SAVING = "emergency_saving"

# Minimum seconds before switching between wasting and normal/saving (0 = disabled).
# Reduces mode flap that causes rapid consumer off→on at the wasting boundary (incl. the
# max-charge → wasting → saving loop). emergency_saving always switches immediately.
SYSTEM_MODE_NORMAL_WASTING_DWELL_SEC = 300

# Daily margin thresholds for strategy recommendation (kWh)
MARGIN_HIGH_THRESHOLD = 20
MARGIN_MEDIUM_MAX = 40

# Open-Meteo API
OPEN_METEO_BASE_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_HOURLY = "shortwave_radiation,direct_radiation,diffuse_radiation,direct_normal_irradiance"
OPEN_METEO_FORECAST_DAYS = 2

# Config keys
CONF_BATTERY_SOC_SENSOR = "battery_soc_sensor"
CONF_BATTERY_POWER_SENSOR = "battery_power_sensor"
CONF_SOLAR_PRODUCTION_SENSOR = "solar_production_sensor"
CONF_HOUSE_CONSUMPTION_SENSOR = "house_consumption_sensor"
CONF_CONSUMER_SWITCHES = "consumer_switches"
CONF_CONSUMERS = "consumers"
CONF_CONSUMER_SWITCH_ENTITY_ID = "switch_entity_id"
CONF_CONSUMER_POWER_SENSOR_ENTITY_ID = "power_sensor_entity_id"
CONF_BATTERY_CAPACITY = "battery_capacity"
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_STRINGS = "strings"
CONF_SYSTEM_SIZE_KW = "system_size_kw"
CONF_TILT = "tilt"
CONF_AZIMUTH = "azimuth"
CONF_MAX_BATTERY_DISCHARGE_POWER_KW = "max_battery_discharge_power_kw"
CONF_MAX_BATTERY_CHARGE_POWER_KW = "max_battery_charge_power_kw"
CONF_MANUAL_OVERRIDE = "manual_override"  # legacy: when True, both overrides on
CONF_MANUAL_MODE_OVERRIDE = "manual_mode_override"
CONF_MANUAL_STRATEGY_OVERRIDE = "manual_strategy_override"
CONF_CONSUMER_CYCLE_ENABLED = "consumer_cycle_enabled"
CONF_MANUAL_MODE = "manual_mode"
CONF_MANUAL_STRATEGY = "manual_strategy"
# Options that entities flip at runtime — must not trigger full config-entry reload.
RUNTIME_OPTION_KEYS = frozenset(
    {
        CONF_MANUAL_OVERRIDE,
        CONF_MANUAL_MODE_OVERRIDE,
        CONF_MANUAL_STRATEGY_OVERRIDE,
        CONF_MANUAL_MODE,
        CONF_MANUAL_STRATEGY,
        CONF_CONSUMER_CYCLE_ENABLED,
    }
)
CONF_LIGHTS_TO_TURN_OFF = "lights_to_turn_off"
CONF_RECOMMENDED_TO_TURN_OFF = "recommended_to_turn_off"
CONF_INVERTER_SIZE_KW = "inverter_size_kw"
CONF_FORECAST_PR = "forecast_pr"
CONF_BATTERY_HORIZON_VERBOSE_ATTRIBUTES = "battery_horizon_verbose_attributes"
# When True, negate battery power after parsing (for inverters reporting discharge < 0).
# Internal convention: positive = discharge, negative = charge.
CONF_INVERT_BATTERY_POWER = "invert_battery_power"
DEFAULT_INVERT_BATTERY_POWER = False

# Defaults (from YAML initial values)
DEFAULT_LATITUDE = 32.08
DEFAULT_LONGITUDE = 34.78
DEFAULT_BATTERY_CAPACITY = 20.0

# Learned hourly baseline: bootstrap kW per hour until enough completed days; rolling window length
BASELINE_PROFILE_BOOTSTRAP_KW = 0.5
BASELINE_PROFILE_WINDOW_DAYS = 7
# PV forecast safety margin (percent of Open-Meteo kWh); fixed — not user-configurable
DEFAULT_SAFETY_FORECAST_FACTOR = 90
# Legacy default max battery current (A) — only for migration seed; not in UI
DEFAULT_MAX_BATTERY_CURRENT_AMPS = 36
DEFAULT_INVERTER_SIZE_KW = 0  # 0 = no cap
DEFAULT_FORECAST_PR = 0.75
# String (PV) defaults – used in config flow when no strings configured yet
DEFAULT_SYSTEM_SIZE_KW = 5.0
DEFAULT_TILT = 30.0
DEFAULT_AZIMUTH = 0.0

# Runtime sensor: battery usable down to this SOC %
BATTERY_RUNTIME_MIN_SOC_PERCENT = 10

# Max strings (phase 1: 2)
MAX_STRINGS = 2

# Night bridge: relax "no PV next hour" strategy when safe to drain toward sunrise
NIGHT_BRIDGE_HOURS_BEFORE_SUNRISE = 2.0
# First forecast hour with PV above this (kW) counts as solar production started
NIGHT_BRIDGE_FORECAST_PV_THRESHOLD_KW = 0.05
# Solar sensor (kW) must be below this while sun is below horizon for "dark" guard
NIGHT_BRIDGE_SOLAR_SENSOR_THRESHOLD_KW = 0.05

# Consumer telemetry (internal power is kW; ~10 W on threshold)
CONSUMER_ACTIVE_POWER_THRESHOLD_KW = 0.01

# Ops log taxonomy (must match integration_log._VALID_*)
OPS_LOG_LEVELS: tuple[str, ...] = ("INFO", "WARN", "ERROR")
OPS_LOG_CATEGORIES: tuple[str, ...] = ("MODE", "ACTION", "FORECAST", "LEARN", "SYSTEM")

# Telegram (optional): outbound ops-log mirror + inbound commands (Bot API direct)
CONF_TELEGRAM_ENABLED = "telegram_enabled"
CONF_TELEGRAM_BOT_TOKEN = "telegram_bot_token"
CONF_TELEGRAM_CHAT_IDS = "telegram_chat_ids"
CONF_TELEGRAM_NOTIFY_MODE = "telegram_notify_mode"
CONF_TELEGRAM_OUT_CATEGORIES = "telegram_out_categories"
CONF_TELEGRAM_OUT_LEVELS = "telegram_out_levels"
CONF_TELEGRAM_EVENTS_DENYLIST = "telegram_events_denylist"
CONF_TELEGRAM_MIN_INTERVAL_SEC = "telegram_min_interval_sec"
CONF_TELEGRAM_COMMANDS_ENABLED = "telegram_commands_enabled"
TELEGRAM_NOTIFY_ALL = "all"
TELEGRAM_NOTIFY_EMERGENCY = "emergency"
TELEGRAM_NOTIFY_MODES: tuple[str, ...] = (TELEGRAM_NOTIFY_ALL, TELEGRAM_NOTIFY_EMERGENCY)
DEFAULT_TELEGRAM_NOTIFY_MODE = TELEGRAM_NOTIFY_ALL
DEFAULT_TELEGRAM_MIN_INTERVAL_SEC = 60.0
TELEGRAM_BURST_MAX_MESSAGES = 8
TELEGRAM_BURST_WINDOW_SEC = 300.0
TELEGRAM_MESSAGE_MAX_LEN = 4000
TELEGRAM_POLL_IDLE_SEC = 1.0
# Ops-log events mirrored to Telegram only when not in this set (still written to file log).
TELEGRAM_DEFAULT_DENY_EVENTS: frozenset[str] = frozenset(
    {
        "consumer_turn_on_no_effect",
        "consumer_sensor_metrics_updated",
        "consumer_house_delta_learned",
        "events_suppressed",
    }
)
