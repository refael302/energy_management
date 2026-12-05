"""Persist learned power (kW) and in-progress learn samples to disk.

Store fingerprint = house consumption sensor + schema version (see learn_fingerprints);
per-consumer data is pruned by switch ID / power-sensor mapping instead of wiping the
whole store whenever the consumer list changes.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from ..const import DOMAIN
from .learn_fingerprints import (
    consumer_learn_fingerprint,
    consumer_power_sensor_map,
    legacy_consumer_learn_fingerprint,
)

# HA Store version (layout is versioned via the fingerprint schema; Store has no migrate func).
CONSUMER_LEARN_DISK_VERSION = 1

__all__ = [
    "CONSUMER_LEARN_DISK_VERSION",
    "consumer_learn_fingerprint",
    "consumer_power_sensor_map",
    "create_consumer_learn_store",
    "legacy_consumer_learn_fingerprint",
]


def create_consumer_learn_store(hass: HomeAssistant, entry_id: str) -> Store:
    return Store(hass, CONSUMER_LEARN_DISK_VERSION, f"{DOMAIN}.{entry_id}.consumer_learn")
