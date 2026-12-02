"""The MeteoVeo integration."""

from __future__ import annotations

import copy
import logging
from datetime import timedelta
from typing import Any

from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .auth import Credentials
from .card import async_register_card
from .client import InvalidCredentials, MeteoVeoClient
from .const import (
    CONF_INTEGRATION_KEY,
    CONF_MEASUREMENTS,
    CONF_PLACE_REFINED,
    CONF_PRESSURE_KIND,
    CONF_STATION_ID,
    CONF_STATION_KEY,
    DEFAULT_UPLOAD_INTERVAL_S,
    DOMAIN,
)
from .coordinator import (
    HomeCoordinator,
    MeteoVeoConfigEntry,
    MeteoVeoCoordinator,
    MeteoVeoData,
)
from .entity import base_id_for, device_info_for
from .flow_logic import api_language, has_station, is_account_entry
from .uploader import upload_once
from .wu_payload import PRESSURE_ABSOLUTE

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.WEATHER,
    Platform.EVENT,
    Platform.IMAGE,
]

#: Plus only, and created from the service's answer rather than up front
#: (ADR-0866 D6): the radar playback camera and its window. Forwarded for
#: every account entry, because an account can reach Plus while Home
#: Assistant runs and the entities must be able to appear without a restart.
PLUS_PLATFORMS: list[Platform] = [Platform.CAMERA, Platform.SELECT]


def platforms_for(entry: MeteoVeoConfigEntry) -> list[Platform]:
    """Which platforms this entry needs.

    A 0.1.x station-key entry has no account behind it and so can never
    reach Plus; setting up the camera and select components for it would
    load them for an entry that will never have one of their entities.
    """
    if is_account_entry(entry.data):
        return PLATFORMS + PLUS_PLATFORMS
    return PLATFORMS

# Set up through the UI only; there is no YAML configuration.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Once per Home Assistant start: serve the bundled card."""
    await async_register_card(hass)
    return True


def _client_for(hass: HomeAssistant, entry: MeteoVeoConfigEntry) -> MeteoVeoClient:
    credentials = (
        Credentials(
            station_id=entry.data[CONF_STATION_ID],
            station_key=entry.data[CONF_STATION_KEY],
        )
        if has_station(entry.data)
        else None
    )
    return MeteoVeoClient(
        async_get_clientsession(hass),
        credentials,
        integration_key=entry.data.get(CONF_INTEGRATION_KEY),
    )


async def async_setup_entry(hass: HomeAssistant, entry: MeteoVeoConfigEntry) -> bool:
    """Set up MeteoVeo from a config entry."""
    client = _client_for(hass, entry)
    account = is_account_entry(entry.data)
    home = HomeCoordinator(
        hass,
        entry,
        client,
        lang=api_language(hass.config.language),
        owns_auth=account,
    )
    station = MeteoVeoCoordinator(hass, entry, client) if has_station(entry.data) else None

    # The coordinator that speaks for the entry's credential must succeed:
    # an entry that loads and then produces nothing but errors is harder to
    # diagnose than one that refuses to start and says why. A rejected
    # credential raises ConfigEntryAuthFailed, which opens re-authentication.
    #
    # The other one is allowed to fail on its own: a forecast outage must
    # not stop a station from uploading, and a station-view outage must not
    # take the forecast away. Its entities are unavailable until it recovers.
    primary, secondary = (home, station) if account else (station, home)
    assert primary is not None
    await primary.async_config_entry_first_refresh()
    if secondary is not None:
        await secondary.async_refresh()

    base_id = base_id_for(entry)
    entry.runtime_data = MeteoVeoData(
        client=client,
        home=home,
        station=station,
        base_id=base_id,
        device_info=device_info_for(
            entry,
            base_id,
            station_view=station.data if station else None,
            home=home.data,
        ),
        settings=_settings(entry),
    )
    await hass.config_entries.async_forward_entry_setups(entry, platforms_for(entry))
    entry.async_on_unload(entry.add_update_listener(_async_reload_on_change))

    if account and not entry.data.get(CONF_PLACE_REFINED):
        # In the background: setup never waits for it, nor fails because of it.
        entry.async_create_background_task(
            hass, _async_refine_place(hass, entry, client), "meteoveo place refinement"
        )

    if station is not None:
        _start_uploads(hass, entry, client)
    return True


def _start_uploads(
    hass: HomeAssistant, entry: MeteoVeoConfigEntry, client: MeteoVeoClient
) -> None:
    # Uploads run on a timer rather than on every state change: a station
    # reporting several sensors would otherwise fire a burst of requests
    # carrying almost the same reading.
    async def _upload(_now) -> None:
        selection = entry.options.get(CONF_MEASUREMENTS, {})
        if not selection:
            return
        try:
            await upload_once(
                client,
                hass.states,
                selection,
                now_iso=dt_util.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
                # Absolute when unanswered: that is what every station sent
                # before the option existed (MeteoVeo ADR-0844).
                pressure_kind=entry.options.get(CONF_PRESSURE_KIND, PRESSURE_ABSOLUTE),
            )
        except InvalidCredentials:
            # This timer is not the coordinator: an exception left to escape
            # here would only reach the log, once a minute, and never ask for
            # a new key. Home Assistant opens at most one re-authentication
            # flow per entry, so a key that stays rejected does not stack up
            # prompts.
            entry.async_start_reauth(hass)

    entry.async_on_unload(
        async_track_time_interval(
            hass, _upload, timedelta(seconds=DEFAULT_UPLOAD_INTERVAL_S)
        )
    )


async def async_unload_entry(hass: HomeAssistant, entry: MeteoVeoConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, platforms_for(entry))


async def async_remove_entry(hass: HomeAssistant, entry: MeteoVeoConfigEntry) -> None:
    """Revoke the integration key when the integration is deleted.

    Only the key: the account, any station and its readings stay. Best effort
    with a short timeout -- removal never fails or hangs because the service
    cannot be reached; an unused key is visible as such on the service side.
    Entries set up with a station key only have nothing to revoke.
    """
    if not is_account_entry(entry.data):
        return
    client = MeteoVeoClient(
        async_get_clientsession(hass),
        integration_key=entry.data[CONF_INTEGRATION_KEY],
    )
    try:
        await client.async_revoke_key()
    except Exception as failure:  # noqa: BLE001 - removal must never fail
        _LOGGER.debug("could not revoke the integration key: %s", type(failure).__name__)


def _settings(entry: MeteoVeoConfigEntry) -> tuple[dict[str, Any], dict[str, Any]]:
    """What the loaded entry was set up from -- all of it but the refinement's
    done-mark, which changes nothing a reload would pick up."""
    data = {k: v for k, v in entry.data.items() if k != CONF_PLACE_REFINED}
    return copy.deepcopy(data), copy.deepcopy(dict(entry.options))


async def _async_reload_on_change(
    hass: HomeAssistant, entry: MeteoVeoConfigEntry
) -> None:
    """Re-read the configuration after the options or the place changed."""
    runtime = getattr(entry, "runtime_data", None)
    if runtime is not None and runtime.settings == _settings(entry):
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def _async_refine_place(
    hass: HomeAssistant, entry: MeteoVeoConfigEntry, client: MeteoVeoClient
) -> None:
    """Move a pre-0.3.8 place from 0.01 to 0.001 degrees, once (0.3.8).

    Until 0.3.8 the key's place was rounded to 0.01 degrees (~1 km). The
    service corrects the current temperature for the point's elevation, and
    in hilly country that point can lie a hundred metres above or below the
    house -- a degree or more off. Most entries were set up on Home
    Assistant's own home, so when that home lies in the entry's own 0.01-degree
    cell, the place is moved to it, rounded to 0.001 degrees (~100 m; the
    exact home is still never sent). The service takes a move inside the cell
    as a refinement, not as a change of place, so it never counts against the
    place-change limit.

    * Home in another cell (the place was pinned elsewhere): left alone, and
      marked so it is never tried again.
    * Any failure: logged at debug level, the place stays, and the next
      start tries again.
    * The place is already finer: nothing to do.

    The successful move reloads the entry once (the place changed), which
    fetches the forecast for the refined place at once.
    """
    try:
        lat = float(entry.data[CONF_LATITUDE])
        lon = float(entry.data[CONF_LONGITUDE])
    except (KeyError, TypeError, ValueError):
        return
    if round(lat, 2) != lat or round(lon, 2) != lon:
        return

    home_lat, home_lon = hass.config.latitude, hass.config.longitude
    if (
        home_lat is None
        or home_lon is None
        or round(home_lat, 2) != lat
        or round(home_lon, 2) != lon
    ):
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_PLACE_REFINED: True}
        )
        return

    new_lat, new_lon = round(home_lat, 3), round(home_lon, 3)
    try:
        place = await client.async_set_location(new_lat, new_lon)
    except Exception as failure:  # noqa: BLE001 - a start must never fail over it
        _LOGGER.debug("the place could not be refined yet: %s", type(failure).__name__)
        return
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            CONF_LATITUDE: place.get("lat", new_lat),
            CONF_LONGITUDE: place.get("lon", new_lon),
            CONF_PLACE_REFINED: True,
        },
    )
