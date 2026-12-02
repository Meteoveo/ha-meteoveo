"""The home view's polling interval comes from the service (0.3.8).

The service says how often a client should ask (`refreshSeconds`). It is
kept between 60 seconds and 15 minutes whatever the reply says, and an older
service that does not say keeps the 5-minute default.
"""

from __future__ import annotations

import copy
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant

from conftest import HOME_VIEW
from test_account_lifecycle import ACCOUNT_DATA, add_entry, load

GET_HOME = "custom_components.meteoveo.client.MeteoVeoClient.async_get_home"


def view(**extra) -> dict:
    return {**copy.deepcopy(HOME_VIEW), **extra}


@pytest.mark.parametrize(
    ("refresh", "seconds"),
    [
        (120, 120),
        (60, 60),
        (900, 900),
        (30, 60),
        (5000, 900),
        # Not an integer: the default.
        ("120", 300),
        (True, 300),
        (None, 300),
    ],
)
async def test_the_interval_follows_the_service(
    hass: HomeAssistant, refresh, seconds: int
) -> None:
    entry = add_entry(hass, ACCOUNT_DATA)
    with patch(GET_HOME, new=AsyncMock(return_value=(view(refreshSeconds=refresh), '"e1"'))):
        await load(hass, entry)
    assert entry.runtime_data.home.update_interval == timedelta(seconds=seconds)


async def test_an_older_service_keeps_five_minutes(hass: HomeAssistant) -> None:
    entry = add_entry(hass, ACCOUNT_DATA)
    await load(hass, entry)  # HOME_VIEW has no refreshSeconds
    assert entry.runtime_data.home.update_interval == timedelta(seconds=300)


async def test_not_modified_keeps_the_interval(hass: HomeAssistant) -> None:
    entry = add_entry(hass, ACCOUNT_DATA)
    with patch(GET_HOME, new=AsyncMock(return_value=(view(refreshSeconds=120), '"e1"'))):
        await load(hass, entry)
    home = entry.runtime_data.home
    with patch(GET_HOME, new=AsyncMock(return_value=(None, '"e1"'))):
        await home.async_refresh()
    assert home.last_update_success is True
    assert home.update_interval == timedelta(seconds=120)


async def test_a_later_answer_changes_it_again(hass: HomeAssistant) -> None:
    entry = add_entry(hass, ACCOUNT_DATA)
    with patch(GET_HOME, new=AsyncMock(return_value=(view(refreshSeconds=120), '"e1"'))):
        await load(hass, entry)
    home = entry.runtime_data.home
    with patch(GET_HOME, new=AsyncMock(return_value=(view(refreshSeconds=600), '"e2"'))):
        await home.async_refresh()
    assert home.update_interval == timedelta(seconds=600)
