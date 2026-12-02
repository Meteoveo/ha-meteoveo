"""Options -> "Which of my stations Home Assistant shows" (0.3.8).

The MeteoVeo app shows an account's own station as the conditions "now" at
its place (MeteoVeo ADR-0836); the integration now does the same, and someone
with several stations picks which one -- or none -- for this Home Assistant.
The choice lives on the service, per integration key, so the form reads it
from there rather than from a copy in the entry.
"""

from __future__ import annotations

import copy
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoveo.client import (
    ApiError,
    InvalidCredentials,
    MeteoVeoClient,
    ServiceUnavailable,
)
from custom_components.meteoveo.const import API_BASE, CONF_STATION_ID, CONF_STATION_KEY, DOMAIN

from conftest import HOME_VIEW
from test_account_lifecycle import ACCOUNT_DATA, add_entry, load
from test_api import INTEGRATION_KEY, FakeResponse, FakeSession

C = "custom_components.meteoveo.client.MeteoVeoClient."

STATIONS = {
    "mode": "station",
    "stationId": 7,
    "stations": [
        {"stationId": 7, "name": "Almiserà wt", "distanceKm": 0.42, "silent": False},
        {"stationId": 9, "name": "Garden", "distanceKm": 1.25, "silent": True},
    ],
}


def options_of(form) -> list[dict]:
    return form["data_schema"].schema["own_station"].config["options"]


async def open_step(hass: HomeAssistant, entry: MockConfigEntry, listing):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    mock = (
        AsyncMock(side_effect=listing)
        if isinstance(listing, Exception)
        else AsyncMock(return_value=copy.deepcopy(listing))
    )
    with patch(C + "async_get_own_stations", new=mock):
        return await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "own_station"}
        )


async def account_entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = add_entry(hass, ACCOUNT_DATA)
    await load(hass, entry)
    return entry


async def test_a_station_key_entry_is_not_offered_it(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_STATION_ID: "MVEXAMPLE1", CONF_STATION_KEY: "key"},
        unique_id="mvexample1",
    )
    entry.add_to_hass(hass)
    await load(hass, entry)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert "own_station" not in result["menu_options"]


async def test_the_list_and_the_current_choice(hass: HomeAssistant) -> None:
    entry = await account_entry(hass)
    form = await open_step(hass, entry, STATIONS)

    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "own_station"
    assert [o["value"] for o in options_of(form)] == ["auto", "7", "9", "off"]
    labels = {o["value"]: o["label"] for o in options_of(form)}
    assert labels["7"] == "Almiserà wt · 0.4 km"
    # A silent station is marked; the step's text says what the mark means.
    assert labels["9"] == "Garden · 1.2 km · ⏸"
    # The choice the service has is preselected.
    assert form["data_schema"]({})["own_station"] == "7"


@pytest.mark.parametrize(
    ("distance", "silent", "label"),
    [
        # A refined place lies at the house: the station is "here", and "0.0 km" said nothing.
        (0.0, False, "Almiserà wt"),
        (0.04, False, "Almiserà wt"),
        (0.0, True, "Almiserà wt · ⏸"),
        (0.1, False, "Almiserà wt · 0.1 km"),
        (0.42, False, "Almiserà wt · 0.4 km"),
    ],
)
async def test_a_station_under_100_m_away_is_shown_without_a_distance(
    hass: HomeAssistant, distance, silent, label
) -> None:
    hass.config.language = "en"
    entry = await account_entry(hass)
    listing = {
        **STATIONS,
        "stations": [{"stationId": 7, "name": "Almiserà wt", "distanceKm": distance, "silent": silent}],
    }
    form = await open_step(hass, entry, listing)
    labels = {o["value"]: o["label"] for o in options_of(form)}
    assert labels["7"] == label


@pytest.mark.parametrize(
    ("language", "near", "far"),
    [
        ("en", "Almiserà wt · 0.4 km", "Garden · 1.2 km · ⏸"),
        ("es", "Almiserà wt · 0,4 km", "Garden · 1,2 km · ⏸"),
        ("ca", "Almiserà wt · 0,4 km", "Garden · 1,2 km · ⏸"),
        ("hu", "Almiserà wt · 0,4 km", "Garden · 1,2 km · ⏸"),
    ],
)
async def test_the_distance_is_written_the_way_the_language_writes_it(
    hass: HomeAssistant, language, near, far
) -> None:
    hass.config.language = language
    entry = await account_entry(hass)
    form = await open_step(hass, entry, STATIONS)
    labels = {o["value"]: o["label"] for o in options_of(form)}
    assert labels["7"] == near
    assert labels["9"] == far


@pytest.mark.parametrize(
    ("mode", "station_id", "preselected"),
    [("auto", None, "auto"), ("off", None, "off"), ("station", 404, "auto")],
)
async def test_preselection(hass: HomeAssistant, mode, station_id, preselected) -> None:
    entry = await account_entry(hass)
    form = await open_step(hass, entry, {**STATIONS, "mode": mode, "stationId": station_id})
    assert form["data_schema"]({})["own_station"] == preselected


@pytest.mark.parametrize(
    ("choice", "sent"),
    [("auto", ("auto", None)), ("off", ("off", None)), ("9", ("station", 9))],
)
async def test_saving_each_choice(hass: HomeAssistant, mock_home_view, choice, sent) -> None:
    entry = await account_entry(hass)
    form = await open_step(hass, entry, STATIONS)
    calls_before = mock_home_view.await_count

    saved = AsyncMock(return_value={"mode": sent[0], "stationId": sent[1]})
    with patch(C + "async_set_own_station", new=saved):
        result = await hass.config_entries.options.async_configure(
            form["flow_id"], {"own_station": choice}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    saved.assert_awaited_once_with(*sent)
    assert result["data"] == dict(entry.options)
    # The forecast is fetched again at once, so the change shows.
    assert mock_home_view.await_count > calls_before


async def test_a_station_the_service_does_not_accept(hass: HomeAssistant) -> None:
    entry = await account_entry(hass)
    form = await open_step(hass, entry, STATIONS)
    with patch(
        C + "async_set_own_station", new=AsyncMock(side_effect=ApiError(404, "unknown_station"))
    ):
        result = await hass.config_entries.options.async_configure(
            form["flow_id"], {"own_station": "9"}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unknown_station"}


async def test_a_failed_save_says_so(hass: HomeAssistant) -> None:
    entry = await account_entry(hass)
    form = await open_step(hass, entry, STATIONS)
    with patch(C + "async_set_own_station", new=AsyncMock(side_effect=ServiceUnavailable("x"))):
        result = await hass.config_entries.options.async_configure(
            form["flow_id"], {"own_station": "auto"}
        )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_no_own_station_at_this_place(hass: HomeAssistant) -> None:
    entry = await account_entry(hass)
    result = await open_step(hass, entry, {"mode": "auto", "stationId": None, "stations": []})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_own_station"


async def test_the_list_cannot_be_read(hass: HomeAssistant) -> None:
    entry = await account_entry(hass)
    form = await open_step(hass, entry, ServiceUnavailable("down"))
    assert form["type"] is FlowResultType.FORM
    assert form["errors"] == {"base": "cannot_connect"}
    assert "own_station" not in form["data_schema"].schema

    # Submitting the empty form asks again.
    with patch(C + "async_get_own_stations", new=AsyncMock(return_value=copy.deepcopy(STATIONS))):
        retry = await hass.config_entries.options.async_configure(form["flow_id"], {})
    assert retry["type"] is FlowResultType.FORM
    assert retry["errors"] == {}
    assert retry["data_schema"]({})["own_station"] == "7"


async def test_a_rejected_key_asks_for_re_authentication(hass: HomeAssistant) -> None:
    entry = await account_entry(hass)
    result = await open_step(hass, entry, InvalidCredentials("no"))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_required"


# --- The requests -------------------------------------------------------------


async def test_listing_request_and_parsing() -> None:
    session = FakeSession(
        FakeResponse(
            200,
            {
                "mode": "station",
                "stationId": 7,
                "stations": [
                    {"stationId": 7, "name": "Almiserà wt", "distanceKm": 0.42, "silent": False},
                    {"stationId": None, "name": "no id"},
                    "not an object",
                    {"stationId": 9, "name": None, "distanceKm": None},
                ],
            },
        )
    )
    listing = await MeteoVeoClient(session, integration_key=INTEGRATION_KEY).async_get_own_stations()
    method, url, kwargs = session.requests[0]
    assert (method, url) == ("GET", f"{API_BASE}/v1/integration/stations")
    assert kwargs["headers"]["Authorization"] == f"Bearer {INTEGRATION_KEY}"
    assert listing["mode"] == "station"
    assert listing["stationId"] == 7
    assert listing["stations"] == [
        {"stationId": 7, "name": "Almiserà wt", "distanceKm": 0.42, "silent": False},
        {"stationId": 9, "name": "", "distanceKm": None, "silent": False},
    ]


async def test_an_unknown_mode_reads_as_automatic() -> None:
    session = FakeSession(FakeResponse(200, {"mode": "later", "stations": []}))
    listing = await MeteoVeoClient(session, integration_key=INTEGRATION_KEY).async_get_own_stations()
    assert (listing["mode"], listing["stationId"], listing["stations"]) == ("auto", None, [])


@pytest.mark.parametrize(
    ("args", "body"),
    [
        (("auto", None), {"mode": "auto"}),
        (("off", None), {"mode": "off"}),
        (("station", 9), {"mode": "station", "stationId": 9}),
    ],
)
async def test_choice_request(args, body) -> None:
    session = FakeSession(FakeResponse(200, {"mode": args[0], "stationId": args[1]}))
    saved = await MeteoVeoClient(session, integration_key=INTEGRATION_KEY).async_set_own_station(
        *args
    )
    method, url, kwargs = session.requests[0]
    assert (method, url) == ("PUT", f"{API_BASE}/v1/integration/own-station")
    assert kwargs["json"] == body
    assert saved == {"mode": args[0], "stationId": args[1]}


async def test_choice_refusals_carry_their_code() -> None:
    session = FakeSession(FakeResponse(404, {"error": {"code": "unknown_station", "message": "x"}}))
    with pytest.raises(ApiError) as caught:
        await MeteoVeoClient(session, integration_key=INTEGRATION_KEY).async_set_own_station(
            "station", 1
        )
    assert caught.value.code == "unknown_station"


# --- Where the own station shows -------------------------------------------------

OWN = {"name": "Almiserà wt", "observedAt": "2026-10-23T12:40:00Z", "ageMinutes": 1, "silent": False}


async def test_the_weather_entity_names_the_own_station(hass: HomeAssistant) -> None:
    entry = add_entry(hass, ACCOUNT_DATA)
    with patch(
        C + "async_get_home",
        new=AsyncMock(return_value=({**copy.deepcopy(HOME_VIEW), "ownStation": OWN}, '"e"')),
    ):
        await load(hass, entry)
    state = hass.states.get("weather.meteoveo_villa_ejemplo")
    assert state.attributes["own_station"] == "Almiserà wt"
    assert state.attributes["own_station_silent"] is False


async def test_without_an_own_station_there_is_no_attribute(hass: HomeAssistant) -> None:
    entry = add_entry(hass, ACCOUNT_DATA)
    with patch(
        C + "async_get_home",
        new=AsyncMock(return_value=({**copy.deepcopy(HOME_VIEW), "ownStation": None}, '"e"')),
    ):
        await load(hass, entry)
    state = hass.states.get("weather.meteoveo_villa_ejemplo")
    assert "own_station" not in state.attributes
    assert "own_station_silent" not in state.attributes


async def test_diagnostics_say_whether_the_own_station_is_used(hass: HomeAssistant) -> None:
    from custom_components.meteoveo.diagnostics import async_get_config_entry_diagnostics

    entry = add_entry(hass, ACCOUNT_DATA)
    silent = {**OWN, "silent": True, "ageMinutes": 45}
    with patch(
        C + "async_get_home",
        new=AsyncMock(
            return_value=({**copy.deepcopy(HOME_VIEW), "ownStation": silent, "refreshSeconds": 120}, '"e"')
        ),
    ):
        await load(hass, entry)
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["own_station"]["silent"] is True
    assert diagnostics["own_station"]["ageMinutes"] == 45
    assert diagnostics["refresh_seconds"] == 120
    # People attach this file to public reports: the station's name is theirs.
    assert "Almiserà wt" not in repr(diagnostics)
