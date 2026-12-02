"""Polling and upload scheduling.

An entry has up to two coordinators:

* :class:`HomeCoordinator` -- every entry. The forecast, the next hour and the
  weather warnings for the entry's place.
* :class:`MeteoVeoCoordinator` -- entries with a station. The station view:
  sensor findings, upload state, the best-model verdict.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import InvalidCredentials, MeteoVeoClient, ServiceUnavailable
from .const import (
    HOME_UPDATE_INTERVAL_S,
    MAX_HOME_UPDATE_INTERVAL_S,
    MIN_HOME_UPDATE_INTERVAL_S,
)
from .radar import RadarView

_LOGGER = logging.getLogger(__name__)

# The station view changes when a reading arrives or a daily score is written.
# Five minutes keeps it current without polling a service that cannot change
# faster than its inputs.
UPDATE_INTERVAL = timedelta(minutes=5)

# Until (and unless) the service says how often to ask, the home view is
# polled every 5 minutes. Since 0.3.8 each reply may say (`refreshSeconds`).
HOME_UPDATE_INTERVAL = timedelta(seconds=HOME_UPDATE_INTERVAL_S)


def home_update_interval(refresh_seconds: Any) -> timedelta:
    """The polling interval a home-view reply asks for.

    The service decides (it can slow every client down at once, or speed them
    up, without a release), but only within 1-15 minutes: a reply that says
    something odd must neither hammer the service nor leave the forecast stale
    for hours. Anything that is not a whole number -- including an older
    service that does not say -- means the default.
    """
    if isinstance(refresh_seconds, bool) or not isinstance(refresh_seconds, int):
        return HOME_UPDATE_INTERVAL
    seconds = max(MIN_HOME_UPDATE_INTERVAL_S, min(MAX_HOME_UPDATE_INTERVAL_S, refresh_seconds))
    return timedelta(seconds=seconds)


@dataclass
class MeteoVeoData:
    """What a loaded entry keeps at hand."""

    client: MeteoVeoClient
    home: HomeCoordinator
    station: MeteoVeoCoordinator | None
    #: Prefix of every entity's unique id and the device identifier. Stable
    #: across re-authentication, so entity history is never orphaned.
    base_id: str
    device_info: DeviceInfo
    #: What the radar playback shows -- how far back, and how wide
    #: (ADR-0866 D6). The two ``select`` entities set it, the ``camera``
    #: renders it; none of them exists unless the account has Plus.
    radar_view: RadarView = field(default_factory=RadarView)
    #: The entry's data and options as loaded. A change that leaves them as
    #: they were (the place refinement's done-mark) does not reload.
    settings: tuple[dict[str, Any], dict[str, Any]] | None = None


type MeteoVeoConfigEntry = ConfigEntry[MeteoVeoData]


class MeteoVeoCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Keeps the station view current."""

    config_entry: MeteoVeoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: MeteoVeoConfigEntry,
        client: MeteoVeoClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name="MeteoVeo station",
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.client.async_get_station()
        except InvalidCredentials as failure:
            # Raising this rather than UpdateFailed is what starts the
            # re-authentication flow instead of retrying forever with a key
            # that has been replaced.
            raise ConfigEntryAuthFailed("station key was rejected") from failure
        except ServiceUnavailable as failure:
            # The coordinator logs the first failure and stays quiet until the
            # service recovers, so an outage does not fill the log.
            raise UpdateFailed(str(failure)) from failure


class HomeCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Keeps the forecast for the entry's place current.

    Conditional requests: the service answers 304 when nothing changed, and
    the previous data is kept. How often it asks is the service's call
    (:func:`home_update_interval`).
    """

    config_entry: MeteoVeoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: MeteoVeoConfigEntry,
        client: MeteoVeoClient,
        *,
        lang: str,
        owns_auth: bool,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name="MeteoVeo forecast",
            update_interval=HOME_UPDATE_INTERVAL,
        )
        self.client = client
        self._lang = lang
        # Whether a rejected credential here means "ask for a new one". For
        # an entry set up with a station key only, the station view is what
        # decides that: a forecast refusal must not make a working station
        # stop uploading while its owner is asked to retype a valid key.
        self._owns_auth = owns_auth
        self._etag: str | None = None

    @property
    def lang(self) -> str:
        """The language the home view (and the radar loop) is asked in."""
        return self._lang

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data, etag = await self.client.async_get_home(
                self._lang, etag=self._etag if self.data else None
            )
        except InvalidCredentials as failure:
            if self._owns_auth:
                raise ConfigEntryAuthFailed("integration key was rejected") from failure
            raise UpdateFailed("forecast refused for this station key") from failure
        except ServiceUnavailable as failure:
            raise UpdateFailed(str(failure)) from failure

        self._etag = etag
        if data is None:
            # 304 Not Modified: nothing new, the interval included.
            return self.data
        # Read by the coordinator when it schedules the next request.
        self.update_interval = home_update_interval(data.get("refreshSeconds"))
        return data
