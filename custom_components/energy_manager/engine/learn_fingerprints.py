"""
Fingerprints for persisted learning stores (pure; no Home Assistant imports).

Consumer learn: the store fingerprint covers only the house consumption sensor + a schema
version. Per-consumer validity is tracked separately with a switch → power-sensor map, so
adding/removing one consumer keeps every other consumer's learned power (only removed
consumers, or consumers whose power sensor changed, are dropped).

Baseline profile: fingerprint covers only the house consumption sensor (the residual
profile does not depend on which consumers are configured).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ..const import (
    CONF_CONSUMERS,
    CONF_CONSUMER_POWER_SENSOR_ENTITY_ID,
    CONF_CONSUMER_SWITCH_ENTITY_ID,
    CONF_HOUSE_CONSUMPTION_SENSOR,
)

# Bump when the persisted consumer-learn layout/semantics change.
CONSUMER_LEARN_SCHEMA_VERSION = 2
BASELINE_PROFILE_SCHEMA_VERSION = 2


def _hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()[:24]


def normalize_consumer_defs(raw: Any) -> list[dict[str, str]]:
    """[{switch_entity_id, power_sensor_entity_id('' if none)}] from config."""
    if not raw:
        return []
    if isinstance(raw, str):
        raw = [raw]
    out: list[dict[str, str]] = []
    for item in raw:
        if isinstance(item, str):
            out.append(
                {
                    CONF_CONSUMER_SWITCH_ENTITY_ID: item,
                    CONF_CONSUMER_POWER_SENSOR_ENTITY_ID: "",
                }
            )
        elif isinstance(item, dict):
            switch_eid = item.get(CONF_CONSUMER_SWITCH_ENTITY_ID)
            sensor_eid = item.get(CONF_CONSUMER_POWER_SENSOR_ENTITY_ID) or ""
            if isinstance(switch_eid, str):
                out.append(
                    {
                        CONF_CONSUMER_SWITCH_ENTITY_ID: switch_eid,
                        CONF_CONSUMER_POWER_SENSOR_ENTITY_ID: str(sensor_eid),
                    }
                )
    return out


def consumer_power_sensor_map(config: dict[str, Any]) -> dict[str, str]:
    """switch_entity_id → power sensor entity id ('' when learned via house delta)."""
    return {
        c[CONF_CONSUMER_SWITCH_ENTITY_ID]: c[CONF_CONSUMER_POWER_SENSOR_ENTITY_ID]
        for c in normalize_consumer_defs(config.get(CONF_CONSUMERS))
    }


def consumer_learn_fingerprint(config: dict[str, Any]) -> str:
    """Store-level fingerprint: house sensor + schema version (NOT the consumer list)."""
    house = config.get(CONF_HOUSE_CONSUMPTION_SENSOR) or ""
    return _hash(
        {
            "house_consumption_sensor": str(house),
            "schema": CONSUMER_LEARN_SCHEMA_VERSION,
        }
    )


def legacy_consumer_learn_fingerprint(config: dict[str, Any]) -> str:
    """Pre-1.18.6 fingerprint (consumer list + house sensor) — for migrating old stores."""
    consumers = sorted(
        normalize_consumer_defs(config.get(CONF_CONSUMERS)),
        key=lambda x: x.get(CONF_CONSUMER_SWITCH_ENTITY_ID, ""),
    )
    house = config.get(CONF_HOUSE_CONSUMPTION_SENSOR) or ""
    raw = json.dumps(
        {"consumers": consumers, "house_consumption_sensor": str(house)},
        sort_keys=True,
    ).encode()
    return hashlib.sha256(raw).hexdigest()[:24]


def baseline_profile_fingerprint(config: dict[str, Any]) -> str:
    """Baseline profile depends only on the house consumption sensor."""
    house = config.get(CONF_HOUSE_CONSUMPTION_SENSOR) or ""
    return _hash(
        {
            "house_consumption_sensor": str(house),
            "schema": BASELINE_PROFILE_SCHEMA_VERSION,
        }
    )


def stale_consumer_ids(
    stored_map: dict[str, str] | None,
    current_map: dict[str, str],
    known_ids: set[str],
) -> set[str]:
    """
    Consumer IDs whose learned data must be dropped: no longer configured, or whose power
    sensor mapping changed vs the map stored alongside the data. When stored_map is None
    (legacy store), only removed consumers are dropped.
    """
    out: set[str] = set()
    for eid in known_ids:
        if eid not in current_map:
            out.add(eid)
            continue
        if stored_map is not None and eid in stored_map:
            if stored_map.get(eid, "") != current_map.get(eid, ""):
                out.add(eid)
    return out
