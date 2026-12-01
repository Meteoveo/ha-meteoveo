"""Re-authentication when the station itself is gone (0.3.7).

A station deleted on the service side takes its upload key with it. From then
on the station key is refused, Home Assistant asks to sign in again -- and
before 0.3.7 that sign-in could never finish: renewing the upload key of a
station that does not exist is a 404, the form said "unknown error", and the
person went round in circles with a working password.

The station is not coming back, so the honest ending is to take it off the
entry and say so. The place and the forecast are untouched; only a 404 means
"gone" -- any other failure keeps today's retryable error.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import json
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoveo import client as client_module
from custom_components.meteoveo import entity as entity_module
from custom_components.meteoveo.client import ApiError, InvalidCredentials, ServiceUnavailable
from custom_components.meteoveo.const import (
    CONF_INTEGRATION_KEY,
    CONF_KEY_ID,
    CONF_MEASUREMENTS,
    CONF_PRESSURE_KIND,
    CONF_STATION_ID,
    CONF_STATION_KEY,
    CONF_STATION_REF,
    DOMAIN,
)
from custom_components.meteoveo.wu_payload import PRESSURE_SEA_LEVEL

from test_account_flow import EMAIL, PASSWORD, TOKEN, Service
from test_account_lifecycle import ACCOUNT_DATA, NEW_KEY, STATION_DATA, add_entry, load

STATION_OPTIONS = {
    CONF_MEASUREMENTS: {"temperature": "sensor.outdoor_temperature"},
    CONF_PRESSURE_KIND: PRESSURE_SEA_LEVEL,
}


def _gone() -> Exception:
    # Looked up at call time, so a missing class fails the test that needs
    # it rather than the whole module.
    return client_module.StationGone("station not found (404)")


def _entity_ids(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, str]:
    registry = er.async_get(hass)
    return {
        item.unique_id: item.entity_id
        for item in er.async_entries_for_config_entry(registry, entry.entry_id)
    }


async def _sign_in_again(hass: HomeAssistant, entry: MockConfigEntry, service: Service):
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_login"
    with service, patch(
        # The upload key is refused: that is what opened re-authentication.
        "custom_components.meteoveo.config_flow._verify",
        new=AsyncMock(side_effect=InvalidCredentials("no")),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"email": EMAIL, "password": PASSWORD}
        )
        await hass.async_block_till_done()
    return result


async def test_a_station_that_no_longer_exists_is_taken_off_the_entry(
    hass: HomeAssistant,
) -> None:
    entry = add_entry(hass, {**ACCOUNT_DATA, **STATION_DATA}, options=dict(STATION_OPTIONS))
    await load(hass, entry)
    before = _entity_ids(hass, entry)
    base = entry.unique_id
    station_ids = {f"{base}_{key}" for key in entity_module.STATION_ENTITY_KEYS}
    assert station_ids <= set(before), "the station entities exist before"

    service = Service(
        async_renew_ingest_key=AsyncMock(side_effect=_gone()),
        async_create_integration_key=AsyncMock(return_value=dict(NEW_KEY)),
    )
    result = await _sign_in_again(hass, entry, service)

    # A clear ending instead of an error the person cannot act on.
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "station_removed"

    # The station is off the entry: no id, no key, no reference ...
    for key in (CONF_STATION_ID, CONF_STATION_KEY, CONF_STATION_REF):
        assert key not in entry.data, key
    # ... and nothing that only meant something for it.
    assert CONF_MEASUREMENTS not in entry.options
    assert CONF_PRESSURE_KIND not in entry.options

    # The connection itself was renewed the usual way, without the station.
    service.async_renew_ingest_key.assert_awaited_once_with(TOKEN, 123)
    service.async_delete_integration_key.assert_awaited_once_with(TOKEN, "OLDKEY")
    assert service.async_create_integration_key.await_args.kwargs["station_ref"] is None
    assert entry.data[CONF_INTEGRATION_KEY] == NEW_KEY["key"]
    assert entry.data[CONF_KEY_ID] == "NEWKEY"
    assert (entry.data["latitude"], entry.data["longitude"]) == (38.92, -0.26)
    assert entry.unique_id == "OLDKEY"

    # It reloaded as a forecast-only entry.
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.station is None

    # No ghosts: the station's entities are gone from the registry, and every
    # other entity kept its entity id (automations and history point at it).
    after = _entity_ids(hass, entry)
    assert not station_ids & set(after)
    assert after == {uid: eid for uid, eid in before.items() if uid not in station_ids}

    # Nothing is left asking to sign in again.
    assert not [
        flow
        for flow in hass.config_entries.flow.async_progress()
        if flow["context"]["source"] == "reauth"
    ]


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        pytest.param(ServiceUnavailable("POST: unexpected status 415"), "cannot_connect", id="415"),
        pytest.param(ServiceUnavailable("POST: service answered 503"), "cannot_connect", id="5xx"),
        pytest.param(ApiError(409, "conflict"), "unknown", id="other-refusal"),
    ],
)
async def test_other_renewal_failures_keep_the_station(
    hass: HomeAssistant, failure, error
) -> None:
    # Only "not found" means gone. Anything else is retried by the person, and
    # the station must still be there when they do.
    entry = add_entry(hass, {**ACCOUNT_DATA, **STATION_DATA}, options=dict(STATION_OPTIONS))
    await load(hass, entry)
    before = _entity_ids(hass, entry)

    service = Service(async_renew_ingest_key=AsyncMock(side_effect=failure))
    result = await _sign_in_again(hass, entry, service)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_login"
    assert result["errors"] == {"base": error}
    assert entry.data[CONF_STATION_ID] == STATION_DATA[CONF_STATION_ID]
    assert entry.data[CONF_STATION_KEY] == STATION_DATA[CONF_STATION_KEY]
    assert entry.options == STATION_OPTIONS
    assert _entity_ids(hass, entry) == before


async def test_the_station_entity_list_matches_the_platforms(hass: HomeAssistant) -> None:
    # The clean-up removes exactly these keys. A station entity added later
    # without being listed would be left behind as a ghost; one listed that
    # does not depend on the station would be deleted from a working entry.
    with_station = MockConfigEntry(
        domain=DOMAIN, data={**ACCOUNT_DATA, **STATION_DATA}, unique_id="WITH"
    )
    without = MockConfigEntry(domain=DOMAIN, data=dict(ACCOUNT_DATA), unique_id="WITHOUT")
    for entry in (with_station, without):
        entry.add_to_hass(hass)
        await load(hass, entry)

    def suffixes(entry: MockConfigEntry) -> set[str]:
        prefix = f"{entry.unique_id}_"
        return {uid.removeprefix(prefix) for uid in _entity_ids(hass, entry)}

    only_with_a_station = suffixes(with_station) - suffixes(without)
    assert only_with_a_station == set(entity_module.STATION_ENTITY_KEYS)


@pytest.mark.parametrize("language", ["en", "es", "ca", "hu"])
def test_the_ending_names_the_door_to_a_new_station(language) -> None:
    # The message sends the person to the options menu; it has to name the
    # entry exactly as that menu shows it in the same language.
    folder = Path(__file__).resolve().parents[1] / "custom_components/meteoveo"
    names = [folder / "translations" / f"{language}.json"]
    if language == "en":
        names.append(folder / "strings.json")
    for path in names:
        data = json.loads(path.read_text(encoding="utf-8"))
        text = data["config"]["abort"].get("station_removed", "")
        door = data["options"]["step"]["init"]["menu_options"]["add_station"]
        assert door in text, f"{path.name}: {text!r}"
