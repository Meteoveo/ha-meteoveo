"""Diagnostics download.

People attach this file to public bug reports, so everything that could
identify or authenticate them is redacted: keys, the station id, the email
address and the coordinates of their home.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant

from .const import (
    CONF_EMAIL,
    CONF_INTEGRATION_KEY,
    CONF_KEY_ID,
    CONF_STATION_ID,
    CONF_STATION_KEY,
    CONF_STATION_REF,
)
from .coordinator import MeteoVeoConfigEntry

TO_REDACT = {
    CONF_INTEGRATION_KEY,
    CONF_KEY_ID,
    CONF_EMAIL,
    CONF_STATION_ID,
    CONF_STATION_KEY,
    CONF_STATION_REF,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    # Inside the service's responses.
    "lat",
    "lon",
    "name",
    "ingestId",
    "secret",
    "token",
    "key",
    "keyId",
    "stationId",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MeteoVeoConfigEntry
) -> dict[str, Any]:
    """Return redacted diagnostics for a config entry."""
    runtime = entry.runtime_data
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "home": {
            "last_update_success": runtime.home.last_update_success,
            "data": async_redact_data(runtime.home.data or {}, TO_REDACT),
        },
        # ADR-0866: which level the service grants, and what the radar
        # playback is set to show. Neither is a secret, and both decide
        # which entities exist at all.
        "level": (runtime.home.data or {}).get("level"),
        # 0.3.8: whether one of the account's own stations gives the place
        # its "now" (its name is redacted), and how often the service asked
        # to be polled.
        "own_station": async_redact_data(
            (runtime.home.data or {}).get("ownStation") or {}, TO_REDACT
        )
        or None,
        "refresh_seconds": (
            int(runtime.home.update_interval.total_seconds())
            if runtime.home.update_interval
            else None
        ),
        "radar_view": {
            "window": runtime.radar_view.window,
            "extent": runtime.radar_view.extent,
            "refused": runtime.radar_view.refused,
        },
        "station": (
            None
            if runtime.station is None
            else {
                "last_update_success": runtime.station.last_update_success,
                "data": async_redact_data(runtime.station.data or {}, TO_REDACT),
            }
        ),
    }
