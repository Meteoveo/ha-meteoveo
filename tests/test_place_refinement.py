"""The key's place at 0.001 degrees, and the one-time refinement (0.3.8).

Before 0.3.8 the integration key's place was rounded to 0.01 degrees (~1 km).
In hilly country that point can lie a hundred metres above or below the house,
and the service corrects the current temperature for the point's elevation --
so the reading was off by the height difference (8.7 vs 10.0 degrees in one
reported case). The place now goes out at 0.001 degrees (~100 m).

Entries made before 0.3.8 still hold the coarse place. Once, in the background,
an entry is moved to Home Assistant's own home position rounded to 0.001 --
but only if that home lies in the very 0.01-degree cell the entry already has,
which is exactly the move the service accepts as a refinement (no place-change
limit). Someone who pinned another place keeps it.
"""

from __future__ import annotations

import copy
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoveo.client import ApiError, ServiceUnavailable
from custom_components.meteoveo.const import (
    CONF_STATION_ID,
    CONF_STATION_KEY,
    DOMAIN,
)

from conftest import STATION_VIEW
from test_account_lifecycle import ACCOUNT_DATA

# The entry-data key that says "done" (const.CONF_PLACE_REFINED).
CONF_PLACE_REFINED = "place_refined"

SET_LOCATION = "custom_components.meteoveo.client.MeteoVeoClient.async_set_location"


def home_at(hass: HomeAssistant, lat: float, lon: float) -> None:
    hass.config.latitude = lat
    hass.config.longitude = lon


def entry_with(hass: HomeAssistant, data: dict) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data=data, unique_id="OLDKEY", title="Villa Ejemplo")
    entry.add_to_hass(hass)
    return entry


async def start(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    with patch(
        "custom_components.meteoveo.client.MeteoVeoClient.async_get_station",
        new=AsyncMock(return_value=copy.deepcopy(STATION_VIEW)),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_an_old_entry_is_refined_to_the_home_once(hass: HomeAssistant) -> None:
    home_at(hass, 38.9234, -0.2612)  # inside the entry's 38.92 / -0.26 cell
    entry = entry_with(hass, dict(ACCOUNT_DATA))
    moved = AsyncMock(return_value={"name": "Villa Ejemplo", "lat": 38.923, "lon": -0.261})
    with patch(SET_LOCATION, new=moved):
        await start(hass, entry)
        # The data change reloads the entry once; the refined entry does not
        # ask again.
        await hass.async_block_till_done(wait_background_tasks=True)

    moved.assert_awaited_once_with(38.923, -0.261)
    assert (entry.data["latitude"], entry.data["longitude"]) == (38.923, -0.261)
    assert entry.data[CONF_PLACE_REFINED] is True
    assert entry.state is ConfigEntryState.LOADED


async def test_the_answer_without_a_place_still_stores_the_sent_one(
    hass: HomeAssistant,
) -> None:
    home_at(hass, 38.9234, -0.2612)
    entry = entry_with(hass, dict(ACCOUNT_DATA))
    with patch(SET_LOCATION, new=AsyncMock(return_value={})):
        await start(hass, entry)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert (entry.data["latitude"], entry.data["longitude"]) == (38.923, -0.261)


async def test_a_place_pinned_elsewhere_is_left_alone_for_good(hass: HomeAssistant) -> None:
    home_at(hass, 39.4699, -0.3763)  # Home Assistant's home is in another cell
    entry = entry_with(hass, dict(ACCOUNT_DATA))
    moved = AsyncMock()
    with patch(SET_LOCATION, new=moved):
        await start(hass, entry)
        assert entry.data[CONF_PLACE_REFINED] is True
        # Marked done without a reload, and never asked again.
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)

    moved.assert_not_awaited()
    assert (entry.data["latitude"], entry.data["longitude"]) == (38.92, -0.26)
    assert entry.state is ConfigEntryState.LOADED


@pytest.mark.parametrize(
    "failure",
    [ApiError(429, "location_change_limit"), ServiceUnavailable("down"), RuntimeError("bug")],
)
async def test_a_failed_refinement_keeps_the_place_and_retries_at_the_next_start(
    hass: HomeAssistant, failure: Exception
) -> None:
    home_at(hass, 38.9234, -0.2612)
    entry = entry_with(hass, dict(ACCOUNT_DATA))
    moved = AsyncMock(side_effect=failure)
    with patch(SET_LOCATION, new=moved):
        await start(hass, entry)
        # Setup is never failed by it.
        assert entry.state is ConfigEntryState.LOADED
        assert (entry.data["latitude"], entry.data["longitude"]) == (38.92, -0.26)
        assert CONF_PLACE_REFINED not in entry.data

        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)

    assert moved.await_count == 2


@pytest.mark.parametrize(
    "data",
    [
        # Made by 0.3.8: already fine.
        {**ACCOUNT_DATA, "latitude": 38.923, "longitude": -0.261},
        # Marked done earlier (also: a place chosen in 0.3.8 that happens to
        # end in a zero, such as 38.920).
        {**ACCOUNT_DATA, CONF_PLACE_REFINED: True},
    ],
)
async def test_nothing_to_refine(hass: HomeAssistant, data: dict) -> None:
    home_at(hass, 38.9234, -0.2612)
    entry = entry_with(hass, data)
    moved = AsyncMock()
    with patch(SET_LOCATION, new=moved):
        await start(hass, entry)
    moved.assert_not_awaited()
    assert dict(entry.data) == data


async def test_a_station_key_entry_is_untouched(hass: HomeAssistant) -> None:
    home_at(hass, 38.9234, -0.2612)
    data = {CONF_STATION_ID: "MVEXAMPLE1", CONF_STATION_KEY: "station-secret"}
    entry = MockConfigEntry(domain=DOMAIN, data=data, unique_id="mvexample1")
    entry.add_to_hass(hass)
    moved = AsyncMock()
    with patch(SET_LOCATION, new=moved):
        await start(hass, entry)
    moved.assert_not_awaited()
    assert dict(entry.data) == data
