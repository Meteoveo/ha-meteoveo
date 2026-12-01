"""Account, integration-key and home-view requests.

Mirrors test_client.py for the 0.2.0 endpoints. What matters is the same as
there: *why* a request failed decides what Home Assistant does next, and no
password, key or token may end up in an exception message.
"""

from __future__ import annotations

import json

import aiohttp
import pytest

from custom_components.meteoveo.auth import Credentials
from custom_components.meteoveo.client import (
    AccountClient,
    ApiError,
    InvalidCredentials,
    MeteoVeoClient,
    ServiceUnavailable,
)
from custom_components.meteoveo.const import API_BASE, USER_AGENT

PASSWORD = "correct-horse-battery"
TOKEN = "jwt.header.payload"
INTEGRATION_KEY = "mvik_EXAMPLEKEY.example-secret-value"
STATION = Credentials(station_id="MVEXAMPLE1", station_key="station-secret-value")


@pytest.fixture(autouse=True)
def mock_home_view():
    """These tests exercise the real home-view request; do not patch it."""
    yield


class FakeResponse:
    def __init__(self, status: int, payload=None, *, headers=None, raw: str | None = None):
        self.status = status
        self._payload = payload
        self._raw = raw
        self.headers = headers or {}

    async def json(self, **kwargs):
        if self._raw is not None:
            raise json.JSONDecodeError("not json", self._raw, 0)
        if self._payload is None:
            raise aiohttp.ContentTypeError(None, (), message="no body")
        return self._payload

    async def text(self):
        return self._raw or json.dumps(self._payload)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class Unreachable(FakeResponse):
    def __init__(self, failure: BaseException):
        super().__init__(0)
        self._failure = failure

    async def __aenter__(self):
        raise self._failure


class FakeSession:
    def __init__(self, *responses):
        self._responses = list(responses)
        self.requests: list[tuple[str, str, dict]] = []

    def request(self, method, url, **kwargs):
        self.requests.append((method, url, kwargs))
        return self._responses.pop(0) if self._responses else FakeResponse(204)


def everything_said(failure: BaseException) -> str:
    return f"{failure!s} {failure!r} {failure.args!r}"


# --- Account ----------------------------------------------------------------


async def test_signup_sends_consent_and_language() -> None:
    session = FakeSession(FakeResponse(202, {"status": "code_sent"}))
    await AccountClient(session).async_signup(
        "ana@example.com", PASSWORD, marketing=False, lang="ca"
    )
    method, url, kwargs = session.requests[0]
    assert (method, url) == ("POST", f"{API_BASE}/auth/signup")
    assert kwargs["json"] == {
        "email": "ana@example.com",
        "password": PASSWORD,
        "marketingConsent": False,
        "lang": "ca",
    }
    assert kwargs["headers"]["User-Agent"] == USER_AGENT
    assert "Authorization" not in kwargs["headers"]
    assert kwargs["timeout"] is not None


@pytest.mark.parametrize(
    "status,body,code",
    [
        (400, {"error": {"code": "weak_password"}}, "weak_password"),
        (403, {"error": {"code": "registration_closed"}}, "registration_closed"),
    ],
)
async def test_signup_refusals_carry_their_code(status, body, code) -> None:
    session = FakeSession(FakeResponse(status, body))
    with pytest.raises(ApiError) as caught:
        await AccountClient(session).async_signup(
            "ana@example.com", PASSWORD, marketing=True, lang="es"
        )
    assert caught.value.code == code
    assert PASSWORD not in everything_said(caught.value)


async def test_verify_reports_a_wrong_code() -> None:
    session = FakeSession(FakeResponse(400, {"error": {"code": "invalid_code"}}))
    with pytest.raises(ApiError) as caught:
        await AccountClient(session).async_verify("ana@example.com", "123456")
    assert caught.value.code == "invalid_code"
    assert session.requests[0][2]["json"] == {"email": "ana@example.com", "code": "123456"}


async def test_login_returns_the_token() -> None:
    session = FakeSession(FakeResponse(200, {"token": TOKEN, "role": "user", "level": "free"}))
    token = await AccountClient(session).async_login("ana@example.com", PASSWORD)
    assert token == TOKEN
    assert session.requests[0][1] == f"{API_BASE}/auth/login/password"


async def test_rejected_login_is_invalid_credentials() -> None:
    # The service answers wrong password, unknown account and password-less
    # account the same way.
    session = FakeSession(FakeResponse(401, {"error": "invalid credentials"}))
    with pytest.raises(InvalidCredentials) as caught:
        await AccountClient(session).async_login("ana@example.com", PASSWORD)
    assert PASSWORD not in everything_said(caught.value)


async def test_login_without_a_token_is_an_outage_not_a_success() -> None:
    session = FakeSession(FakeResponse(200, {"role": "user"}))
    with pytest.raises(ServiceUnavailable):
        await AccountClient(session).async_login("ana@example.com", PASSWORD)


@pytest.mark.parametrize(
    "failure",
    [aiohttp.ClientConnectionError("refused"), TimeoutError()],
)
async def test_network_failures_are_outages(failure) -> None:
    session = FakeSession(Unreachable(failure))
    with pytest.raises(ServiceUnavailable) as caught:
        await AccountClient(session).async_login("ana@example.com", PASSWORD)
    assert caught.value.__cause__ is None
    assert PASSWORD not in everything_said(caught.value)


async def test_a_body_that_is_not_json_is_an_outage() -> None:
    session = FakeSession(FakeResponse(200, raw="<html>bad gateway</html>"))
    with pytest.raises(ServiceUnavailable):
        await AccountClient(session).async_login("ana@example.com", PASSWORD)


@pytest.mark.parametrize("status", [429, 500, 502, 503])
async def test_server_side_trouble_is_an_outage(status) -> None:
    session = FakeSession(FakeResponse(status, {"error": {"code": "unavailable"}}))
    with pytest.raises(ServiceUnavailable):
        await AccountClient(session).async_login("ana@example.com", PASSWORD)


async def test_station_creation_uses_the_session_token() -> None:
    session = FakeSession(
        FakeResponse(200, {"stationId": 123, "ingestId": "MVEXAMPLE1", "secret": "s"})
    )
    station = await AccountClient(session).async_create_station(
        TOKEN, name="Casa", lat=38.92, lon=-0.26, sensor_height_cm=200
    )
    assert station["stationId"] == 123
    method, url, kwargs = session.requests[0]
    assert (method, url) == ("POST", f"{API_BASE}/v1/me/stations/direct")
    assert kwargs["headers"]["Authorization"] == f"Bearer {TOKEN}"
    assert kwargs["json"] == {"name": "Casa", "lat": 38.92, "lon": -0.26, "sensorHeightCm": 200}


async def test_integration_key_request_shape() -> None:
    session = FakeSession(
        FakeResponse(201, {"keyId": "EXAMPLEKEY", "key": INTEGRATION_KEY, "place": {"name": "X"}})
    )
    issued = await AccountClient(session).async_create_integration_key(
        TOKEN, lat=38.92, lon=-0.26, label="Home", station_ref=123
    )
    assert issued["key"] == INTEGRATION_KEY
    _, url, kwargs = session.requests[0]
    assert url == f"{API_BASE}/v1/me/integration-keys"
    assert kwargs["json"] == {
        "clientKind": "home_assistant",
        "lat": 38.92,
        "lon": -0.26,
        "label": "Home",
        "stationId": 123,
    }


async def test_integration_key_without_station_omits_it() -> None:
    session = FakeSession(FakeResponse(201, {"keyId": "K", "key": INTEGRATION_KEY}))
    await AccountClient(session).async_create_integration_key(
        TOKEN, lat=38.92, lon=-0.26, label="x" * 200, station_ref=None
    )
    sent = session.requests[0][2]["json"]
    assert "stationId" not in sent
    # The service caps labels at 80 characters.
    assert len(sent["label"]) == 80


@pytest.mark.parametrize(
    "status,code", [(400, "invalid_location"), (404, "unknown_station"), (409, "too_many_keys")]
)
async def test_integration_key_refusals(status, code) -> None:
    session = FakeSession(FakeResponse(status, {"error": {"code": code}}))
    with pytest.raises(ApiError) as caught:
        await AccountClient(session).async_create_integration_key(
            TOKEN, lat=0, lon=0, label=None, station_ref=None
        )
    assert caught.value.code == code


async def test_account_deletion_request_and_refusals() -> None:
    session = FakeSession(
        FakeResponse(403, {"error": {"code": "invalid_password"}}),
        FakeResponse(200, {"ok": True}),
    )
    client = AccountClient(session)
    with pytest.raises(ApiError) as caught:
        await client.async_delete_account(TOKEN, password=PASSWORD, confirm="ana@example.com")
    assert caught.value.code == "invalid_password"
    assert PASSWORD not in everything_said(caught.value)

    await client.async_delete_account(TOKEN, password=PASSWORD, confirm="ana@example.com")
    method, url, kwargs = session.requests[1]
    assert (method, url) == ("POST", f"{API_BASE}/v1/me/delete")
    assert kwargs["json"] == {"password": PASSWORD, "confirm": "ana@example.com"}


# --- Home view and the integration key --------------------------------------


async def test_home_uses_the_integration_key_and_the_language() -> None:
    session = FakeSession(FakeResponse(200, {"v": 1}, headers={"ETag": '"abc"'}))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    data, etag = await client.async_get_home("en")
    assert data == {"v": 1}
    assert etag == '"abc"'
    method, url, kwargs = session.requests[0]
    assert (method, url) == ("GET", f"{API_BASE}/v1/integration/home")
    assert kwargs["params"] == {"lang": "en"}
    assert kwargs["headers"]["Authorization"] == f"Bearer {INTEGRATION_KEY}"
    assert "If-None-Match" not in kwargs["headers"]


async def test_home_falls_back_to_the_station_token() -> None:
    # Station-key entries (0.1.x) get the forecast too.
    session = FakeSession(FakeResponse(200, {"v": 1}))
    await MeteoVeoClient(session, STATION).async_get_home("es")
    auth = session.requests[0][2]["headers"]["Authorization"]
    assert auth == f"Bearer {STATION.station_id}.{STATION.station_key}"


async def test_home_not_modified_returns_nothing_new() -> None:
    session = FakeSession(FakeResponse(304, None, headers={"ETag": '"abc"'}))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    data, etag = await client.async_get_home("es", etag='"abc"')
    assert data is None
    assert etag == '"abc"'
    assert session.requests[0][2]["headers"]["If-None-Match"] == '"abc"'


async def test_home_rejected_key() -> None:
    session = FakeSession(FakeResponse(401, {"error": {"code": "invalid_key"}}))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    with pytest.raises(InvalidCredentials) as caught:
        await client.async_get_home("es")
    assert INTEGRATION_KEY not in everything_said(caught.value)


async def test_home_that_is_not_an_object_is_an_outage() -> None:
    session = FakeSession(FakeResponse(200, ["not", "an", "object"]))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    with pytest.raises(ServiceUnavailable):
        await client.async_get_home("es")


async def test_location_change() -> None:
    session = FakeSession(FakeResponse(200, {"place": {"name": "Gandia"}}))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    place = await client.async_set_location(38.97, -0.18)
    assert place == {"name": "Gandia"}
    method, url, kwargs = session.requests[0]
    assert (method, url) == ("PUT", f"{API_BASE}/v1/integration/location")
    assert kwargs["json"] == {"lat": 38.97, "lon": -0.18}


async def test_location_outside_the_service_area() -> None:
    session = FakeSession(FakeResponse(400, {"error": {"code": "invalid_location"}}))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    with pytest.raises(ApiError) as caught:
        await client.async_set_location(48.85, 2.35)
    assert caught.value.code == "invalid_location"


async def test_location_change_limit_is_a_reason_not_an_outage() -> None:
    """ADR-0834 D2: too many place changes -> 429 with a code; the flow shows it."""
    session = FakeSession(FakeResponse(429, {"error": {"code": "location_change_limit"}}))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    with pytest.raises(ApiError) as caught:
        await client.async_set_location(40.42, -3.7)
    assert caught.value.code == "location_change_limit"


async def test_a_plain_429_is_still_an_outage() -> None:
    """ADR-0834 D3: a quota 429 is temporary -- retried on the next round."""
    session = FakeSession(FakeResponse(429, {"error": {"code": "rate_limited"}}))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    with pytest.raises(ServiceUnavailable):
        await client.async_get_home("es")


async def test_revoke_uses_a_short_timeout() -> None:
    session = FakeSession(FakeResponse(204))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    await client.async_revoke_key()
    method, url, kwargs = session.requests[0]
    assert (method, url) == ("DELETE", f"{API_BASE}/v1/integration/key")
    assert kwargs["timeout"].total <= 10


# --- The radar loop: window and area ---------------------------------------


class BinaryResponse(FakeResponse):
    """A picture answer; the client reads the body as bytes."""

    def __init__(self, status: int, body: bytes = b"RIFF....WEBP", **kwargs):
        super().__init__(status, None, **kwargs)
        self._body = body

    async def read(self):
        return self._body


async def test_the_default_radar_request_is_the_one_released_clients_make() -> None:
    # Neither window nor extent is sent for the free one-hour local loop, so
    # the request is byte for byte the one 0.2.1 makes.
    session = FakeSession(BinaryResponse(200, headers={"ETag": '"radar-1"'}))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    body, etag, content_type = await client.async_get_radar("es")
    assert body == b"RIFF....WEBP"
    assert etag == '"radar-1"'
    method, url, kwargs = session.requests[0]
    assert (method, url) == ("GET", f"{API_BASE}/v1/integration/radar.webp")
    assert kwargs["params"] == {"lang": "es"}


async def test_a_wider_or_longer_radar_request_names_it() -> None:
    session = FakeSession(BinaryResponse(200))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    await client.async_get_radar("en", window_hours=24, extent="spain")
    assert session.requests[0][2]["params"] == {
        "lang": "en",
        "window": "24",
        "extent": "spain",
    }


async def test_the_local_area_is_never_named_even_with_a_long_window() -> None:
    session = FakeSession(BinaryResponse(200))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    await client.async_get_radar("ca", window_hours=6, extent="local")
    assert session.requests[0][2]["params"] == {"lang": "ca", "window": "6"}


async def test_a_plus_refusal_is_a_reason_not_a_rejected_key() -> None:
    # The body carries the code at the top level. Read as "key rejected" it
    # would open a re-authentication prompt for a free account.
    session = FakeSession(
        FakeResponse(403, {"error": "plus required", "code": "plus_required"})
    )
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    with pytest.raises(ApiError) as caught:
        await client.async_get_radar("es", window_hours=6, extent="region")
    assert caught.value.code == "plus_required"
    assert not isinstance(caught.value, InvalidCredentials)


async def test_an_unknown_area_is_reported_as_such() -> None:
    session = FakeSession(FakeResponse(400, {"error": "bad extent", "code": "bad_extent"}))
    client = MeteoVeoClient(session, integration_key=INTEGRATION_KEY)
    with pytest.raises(ApiError) as caught:
        await client.async_get_radar("es", extent="canarias")
    assert caught.value.code == "bad_extent"


# --- A fiok allomasai es a bekotes (ADR-0866 D12/D13) -----------------------


async def test_list_stations_keeps_only_usable_rows() -> None:
    """Azonosito nelkuli sor nem valaszthato - inkabb ne is latszodjon."""
    session = FakeSession(
        FakeResponse(
            200,
            {
                "stations": [
                    {"id": 304010, "name": "Almisera", "town": "Almiserà"},
                    {"id": None, "name": "fel-kesz"},
                    "nem is objektum",
                    {"id": 16276469, "name": "", "town": None},
                ]
            },
        )
    )
    stations = await AccountClient(session).async_list_stations("token")

    assert [s["id"] for s in stations] == [304010, 16276469]
    assert stations[0]["town"] == "Almiserà"
    assert (stations[1]["name"], stations[1]["town"]) == ("", "")
    method, url, _ = session.requests[0]
    assert (method, url.endswith("/v1/me/stations")) == ("GET", True)


async def test_adopt_station_returns_the_ingest_pair() -> None:
    session = FakeSession(FakeResponse(200, {"ingestId": "MVEXAMPLE9", "secret": "friss"}))
    adopted = await AccountClient(session).async_adopt_station("token", 304010)

    assert adopted == {"stationId": 304010, "ingestId": "MVEXAMPLE9", "secret": "friss"}
    method, url, _ = session.requests[0]
    assert method == "POST"
    assert url.endswith("/v1/me/stations/304010/ingest-key")


async def test_adopt_station_without_an_ingest_id_is_not_usable() -> None:
    """Azonosito nelkul a bejegyzes nem tudna feltolteni: inkabb hiba."""
    session = FakeSession(FakeResponse(200, {"secret": "friss"}))
    with pytest.raises(ServiceUnavailable):
        await AccountClient(session).async_adopt_station("token", 304010)


# --- 0.3.7: bodiless requests, and a station the account no longer has -------


async def _on_the_wire(monkeypatch, call) -> list[tuple[str, str, str | None]]:
    """Run ``call`` against a local server and return what actually arrived.

    The fakes above see the keyword arguments, not the request aiohttp builds
    from them -- and the header that broke renewals (``Content-Type:
    application/octet-stream`` on a POST without a body) is added by aiohttp
    itself, below anything a fake can observe. So this goes through a real
    client session to a server on the loopback interface; nothing leaves the
    machine: the harness only lets a test that asks for ``socket_enabled``
    open a socket at all, and connections stay limited to 127.0.0.1.
    """
    from aiohttp import web
    from aiohttp.test_utils import TestServer

    seen: list[tuple[str, str, str | None]] = []

    async def handler(request: web.Request) -> web.Response:
        seen.append((request.method, request.path, request.headers.get("Content-Type")))
        return web.json_response(
            {"secret": "s", "ingestId": "MVEXAMPLE9", "keyId": "K", "key": "k", "stations": []}
        )

    app = web.Application()
    app.router.add_route("*", "/{tail:.*}", handler)
    async with TestServer(app, host="127.0.0.1") as server:
        monkeypatch.setattr(
            "custom_components.meteoveo.client.API_BASE", str(server.make_url("")).rstrip("/")
        )
        async with aiohttp.ClientSession() as session:
            await call(session)
    return seen


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(
            lambda s: AccountClient(s).async_renew_ingest_key(TOKEN, 123), id="renew-key"
        ),
        pytest.param(
            lambda s: AccountClient(s).async_adopt_station(TOKEN, 123), id="adopt-station"
        ),
        pytest.param(
            lambda s: AccountClient(s).async_delete_integration_key(TOKEN, "K"),
            id="delete-key",
        ),
        pytest.param(
            lambda s: MeteoVeoClient(s, integration_key=INTEGRATION_KEY).async_revoke_key(),
            id="revoke-key",
        ),
    ],
)
async def test_a_request_without_a_body_declares_no_content_type(
    monkeypatch, socket_enabled, call
) -> None:
    # A body type for a body that does not exist is a claim the service may
    # refuse -- and did: Fastify answers 415 before the handler runs, so the
    # renewal of an upload key could never succeed.
    seen = await _on_the_wire(monkeypatch, call)
    assert len(seen) == 1
    method, _, content_type = seen[0]
    assert content_type is None, f"{method} sent Content-Type: {content_type}"


async def test_a_request_with_a_json_body_still_says_so(monkeypatch, socket_enabled) -> None:
    seen = await _on_the_wire(
        monkeypatch,
        lambda s: AccountClient(s).async_create_integration_key(
            TOKEN, lat=38.92, lon=-0.26, label=None, station_ref=None
        ),
    )
    assert seen[0][2] == "application/json"


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"error": "ismeretlen allomas"}, id="text-reason"),
        pytest.param({"error": {"code": "station_not_found"}}, id="coded-reason"),
        pytest.param(None, id="no-body"),
    ],
)
async def test_renewing_the_key_of_a_station_that_is_gone(body) -> None:
    # The status decides, not the wording: the service's reason text is not a
    # contract, and a 404 for this path means the station is not (or no
    # longer) on the account.
    from custom_components.meteoveo import client as client_module

    session = FakeSession(FakeResponse(404, body))
    with pytest.raises(client_module.StationGone):
        await AccountClient(session).async_renew_ingest_key(TOKEN, 123)


@pytest.mark.parametrize("status", [400, 415, 500, 503])
async def test_other_renewal_failures_do_not_mean_the_station_is_gone(status) -> None:
    # A 415 (the header fault above) or a server outage says nothing about the
    # station; taking it off the entry for that would be unrecoverable.
    from custom_components.meteoveo import client as client_module

    session = FakeSession(FakeResponse(status, {"error": "valami"}))
    with pytest.raises(client_module.MeteoVeoError) as raised:
        await AccountClient(session).async_renew_ingest_key(TOKEN, 123)
    assert not isinstance(raised.value, getattr(client_module, "StationGone", ()))
