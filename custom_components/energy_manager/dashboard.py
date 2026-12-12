"""Lovelace dashboard support: ships the strategy JS and exposes an entity map.

The dashboard UI reads entities only (SSOT). Entity IDs are user-renamable, so the
frontend asks this websocket command for ``key -> entity_id`` resolved through the
entity registry by stable ``unique_id`` (never changed by this feature).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_CONSUMER_POWER_SENSOR_ENTITY_ID,
    CONF_CONSUMER_SWITCH_ENTITY_ID,
    CONF_CONSUMERS,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

WS_TYPE_DASHBOARD_MAP = f"{DOMAIN}/dashboard_map"
_FRONTEND_DIR = Path(__file__).parent / "frontend"
_STRATEGY_FILE = "energy-manager-dashboard.js"
_FLAG = f"{DOMAIN}_dashboard_registered"


def _manifest_version() -> str:
    try:
        data = json.loads(
            (Path(__file__).parent / "manifest.json").read_text(encoding="utf-8")
        )
        return str(data.get("version") or "0")
    except OSError:
        return "0"


def build_dashboard_map(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return one descriptor per config entry (key -> entity_id)."""
    from .coordinator import _normalize_consumers
    from .entities.switches import _entity_slug

    ent_reg = er.async_get(hass)
    result: list[dict[str, Any]] = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        prefix = f"{entry.entry_id}_"
        entities: dict[str, str] = {}
        for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
            uid = ent.unique_id or ""
            if uid.startswith(prefix):
                entities[uid[len(prefix) :]] = ent.entity_id
        merged = {**entry.data, **(entry.options or {})}
        consumers = []
        for c in _normalize_consumers(merged.get(CONF_CONSUMERS)):
            sw = c.get(CONF_CONSUMER_SWITCH_ENTITY_ID)
            if not isinstance(sw, str) or not sw:
                continue
            consumers.append(
                {
                    "switch": sw,
                    "power_sensor": c.get(CONF_CONSUMER_POWER_SENSOR_ENTITY_ID),
                    "cycle_switch": entities.get(f"consumer_cycle_{_entity_slug(sw)}"),
                }
            )
        result.append(
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "entities": entities,
                "consumers": consumers,
            }
        )
    return result


@websocket_api.websocket_command({vol.Required("type"): WS_TYPE_DASHBOARD_MAP})
@callback
def _ws_dashboard_map(hass, connection, msg) -> None:
    connection.send_result(msg["id"], {"entries": build_dashboard_map(hass)})


async def async_register_dashboard(hass: HomeAssistant) -> None:
    """Serve the strategy JS, auto-load it in the frontend, add websocket API (once)."""
    if hass.data.get(_FLAG):
        return
    hass.data[_FLAG] = True
    try:
        websocket_api.async_register_command(hass, _ws_dashboard_map)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Energy Manager: websocket registration failed")
    try:
        from homeassistant.components.frontend import add_extra_js_url
        from homeassistant.components.http import StaticPathConfig

        strategy_path = _FRONTEND_DIR / _STRATEGY_FILE
        if getattr(hass, "http", None) is None or not strategy_path.is_file():
            return
        # Version in the URL path (not ?v=) so browsers/module loaders cannot keep a stale copy.
        version = _manifest_version()
        url_prefix = f"/{DOMAIN}_static/{version}"
        await hass.http.async_register_static_paths(
            [StaticPathConfig(url_prefix, str(_FRONTEND_DIR), False)]
        )
        add_extra_js_url(hass, f"{url_prefix}/{_STRATEGY_FILE}")
        _LOGGER.info(
            "Energy Manager dashboard strategy registered at %s/%s",
            url_prefix,
            _STRATEGY_FILE,
        )
    except Exception:  # noqa: BLE001
        _LOGGER.warning(
            "Energy Manager: dashboard frontend registration failed", exc_info=True
        )
