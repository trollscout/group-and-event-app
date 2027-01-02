import time
from types import SimpleNamespace
from urllib.parse import quote

import httpx2
import pytest
from pydantic import ValidationError

from core.server.auth import SESSION_SECONDS, current_session
from core.server.config import Settings
from core.testing.fakes import project
from core.testing.plugin import HOME, pick_person, with_email_login


async def test_nothing_personal_without_signing_in(browser):
    client = await browser()
    assert (await client.get("/api/me")).status_code == 401


async def test_signed_in_member_sees_who_they_are(browser):
    me = (await (await browser(9002)).get("/api/me")).json()
    assert (me["member_no"], me["name"]) == (9002, "Omar Skogsmo")


async def test_member_of_another_group_is_refused(browser):
    response = await (await browser(9999)).get("/api/me")
    assert (response.status_code, response.json()["detail"]) == (403, "not_a_member")


async def test_a_role_on_a_project_does_not_help_in_a_groups_app(browser, monkeypatch):
    for member_no in (9999, 9001):
        claims = {"birthdate": "1990-02-03", "project_roles": [":leader", "1:project_admin"]}
        monkeypatch.setitem(project.SCOUTID_CLAIMS, member_no, claims)
    assert (await (await browser(9999)).get("/api/me")).status_code == 403
    assert (await (await browser(9001)).get("/api/me")).json()["name"] == "Lina Ledarsson"


async def test_someone_on_the_waiting_list_is_not_a_member(browser):
    response = await (await browser(9051)).get("/api/me")
    assert (response.status_code, response.json()["detail"]) == (403, "not_a_member")


class TestWithTheWaitingList:
    @pytest.fixture
    def settings(self, settings, mail_relay):
        settings = with_email_login(settings, mail_relay)
        return settings.model_copy(update={"SCOUTNET_WAITING_LIST": True})

    async def test_they_can_sign_in(self, browser):
        assert (await (await browser(9051)).get("/api/me")).json()["name"] == "Hugo Väntar"

    async def test_their_guardian_can_sign_in(self, by_email):
        client = await by_email("9051", "vera.vantar@example.org")
        assert (await client.get("/api/me")).json()["address_field"] == "guardian_1"

    async def test_others_are_still_refused(self, browser):
        assert (await (await browser(9999)).get("/api/me")).status_code == 403


async def test_sign_in_started_by_someone_else_is_refused(browser):
    attacker, victim = await browser(), await browser()
    response = await victim.get(await pick_person(attacker, 9001))
    assert response.headers["location"].endswith("?login=failed")
    assert (await victim.get("/api/me")).status_code == 401


WANTED = "/packing/days/1?show=all#top"


async def test_sign_in_leads_to_the_page_one_wanted(browser):
    client = await browser()
    back = await pick_person(client, 9001, f"/auth/login?to={quote(WANTED, safe='')}")
    assert (await client.get(back)).headers["location"] == HOME + WANTED
    assert (await client.get("/api/me")).status_code == 200


async def test_a_failed_sign_in_keeps_the_page_one_wanted(browser):
    client = await browser()
    await client.get("/auth/login", params={"to": WANTED})
    response = await client.get("/auth/callback?error=access_denied")
    assert response.headers["location"] == f"{HOME}/packing/days/1?show=all&login=failed#top"


@pytest.mark.parametrize(
    ("to", "leads_to"),
    [
        ("https://example.org/", "/"),
        ("@example.org", "/"),
        (".example.org", "/"),
        ("/a\r\nSet-Cookie: a=b", "/"),
        ("/" + "a" * 1000, "/"),
        # Another site if it stood alone, but not after our own address.
        ("//example.org", "//example.org"),
    ],
)
async def test_sign_in_never_leads_to_another_site(browser, to, leads_to):
    client = await browser()
    back = await pick_person(client, 9001, f"/auth/login?to={quote(to, safe='')}")
    assert (await client.get(back)).headers["location"] == HOME + leads_to


async def test_sign_out_ends_the_session_here_and_at_scoutid(browser):
    client = await browser(9001)
    response = await client.post("/auth/logout")
    assert "/fake-scoutid/logout?" in response.headers["location"]
    assert (await client.get("/api/me")).status_code == 401


async def test_sign_out_works_here_while_scoutid_cannot_be_reached(browser, app, monkeypatch):
    client = await browser(9001)

    async def unreachable():
        raise httpx2.ConnectError("unreachable")

    monkeypatch.setattr(app.state.oauth.scoutid, "load_server_metadata", unreachable)
    response = await client.post("/auth/logout")
    assert (response.status_code, response.headers["location"]) == (303, f"{HOME}/")
    assert (await client.get("/api/me")).status_code == 401


async def test_becoming_someone_else_is_impossible_unless_switched_on(browser):
    client = await browser(9011)
    assert (await client.get("/api/impersonation")).status_code == 404
    # 405 when the front-end is built, since its start page answers GET on every address.
    assert (await client.post("/api/impersonation", json={"member_no": 9001})).status_code in (404, 405)
    assert (await client.get("/api/me")).json()["member_no"] == 9011


async def test_old_session_ends(browser, monkeypatch):
    client = await browser(9001)
    later = time.time() + SESSION_SECONDS + 1
    monkeypatch.setattr("core.server.auth.time.time", lambda: later)
    assert (await client.get("/api/me")).status_code == 401


def test_a_session_from_before_project_roles_still_works():
    before = {"member_no": 9001, "method": "scoutid", "address_field": None, "address_tag": None}
    session = current_session(
        SimpleNamespace(session=before | {"impersonator": None, "signed_in_at": time.time()})
    )
    assert (session.member_no, session.role_holder) == (9001, None)


async def test_session_cookie_is_out_of_reach_for_scripts_and_other_sites(browser):
    client = await browser()
    cookie = (await client.get(await pick_person(client, 9001))).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_plain_http_is_refused_outside_localhost(settings):
    with pytest.raises(ValidationError, match="must be https"):
        Settings(_env_file=None, **settings.model_dump() | {"PUBLIC_URL": "http://example.org"})
    assert Settings(_env_file=None, **settings.model_dump() | {"PUBLIC_URL": "https://example.org"}).secure_cookies
