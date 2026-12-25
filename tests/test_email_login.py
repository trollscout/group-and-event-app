"""Signing in by a link sent by email, as docs/email-login.md describes it.

Alva (9011) is 11. Her own address is her mother Maria's, who is also guardian 1; Johan is guardian 2.
Ravi (9004) is 20 and still has a guardian address. Asta (9006) turns 18 on 4 April 2028.
Disa (9021) and Elis (9022) share guardian 1. Lina (9001) leads Bävrarna, and Ines (9005) is it_manager.
"""

import logging
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from core.server.config import Settings
from core.server.email_login import Mailer
from core.testing.fakes.people import PERSONAL, personal_number
from core.testing.plugin import HOME, secret_in, with_email_login

ALVA = personal_number(*PERSONAL[9011][:2])  # 20150517-789x
ASTA = personal_number(*PERSONAL[9006][:2])
RAVI = personal_number(*PERSONAL[9004][:2])
LINK, REFUSAL = "Logga in hos Testkåren", "Inloggningen hos Testkåren gick inte"


@pytest.fixture
def settings(settings, mail_relay):
    return with_email_login(settings, mail_relay)


async def ask(client, number: str, address: str):
    return await client.post("/api/email-login", json={"number": number, "email": address})


async def redeem(client, mail):
    return await client.post("/api/email-login/redeem", json={"secret": secret_in(mail)})


def on(monkeypatch, day: date) -> None:
    monkeypatch.setattr("core.server.members.today", lambda: day)


async def test_a_guardian_signs_in_as_the_child(browser, mail_relay):
    client = await browser()
    assert (await ask(client, ALVA, "johan.ek@example.org")).status_code == 202
    (mail,) = mail_relay.inbox
    assert (mail["To"], mail["Subject"]) == ("johan.ek@example.org", LINK)
    assert "Alva Ek" in mail.get_content() and "it@example.org" in mail.get_content()
    assert (await client.get("/api/me")).status_code == 401

    assert (await redeem(client, mail)).status_code == 204
    me = (await client.get("/api/me")).json()
    assert (me["member_no"], me["signed_in_with"], me["address_field"]) == (9011, "email", "guardian_2")


@pytest.mark.parametrize(
    ("to", "ending"),
    [("/packing?show=all#top", "/packing?show=all#top"), ("/", ""), ("https://example.org/", ""), ("/a b", "")],
)
async def test_the_link_leads_to_the_page_one_wanted(browser, mail_relay, to, ending):
    client = await browser()
    wanted = {"number": "9011", "email": "johan.ek@example.org", "to": to}
    assert (await client.post("/api/email-login", json=wanted)).status_code == 202
    (mail,) = mail_relay.inbox
    assert f"{HOME}/email-link#{secret_in(mail)}{ending}" in mail.get_content().split()
    assert (await redeem(client, mail)).status_code == 204


@pytest.mark.parametrize(
    "number",
    [
        pytest.param("9011", id="member number"),
        pytest.param(ALVA, id="personal number with century and dash"),
        pytest.param(ALVA[2:].replace("-", ""), id="ten digits"),
        pytest.param(f" {ALVA[2:]} ", id="ten digits with dash and spaces"),
    ],
)
async def test_either_number_in_any_usual_form(browser, mail_relay, number):
    await ask(await browser(), number, "Maria.Ek@Example.org ")
    assert [mail["Subject"] for mail in mail_relay.inbox] == [LINK]


async def test_a_childs_own_address_that_is_a_guardians_counts_as_the_guardians(by_email):
    me = (await (await by_email("9011", "maria.ek@example.org")).get("/api/me")).json()
    assert me["address_field"] == "guardian_1"


async def test_an_adult_signs_in_with_their_own_address(by_email):
    me = (await (await by_email("9001", "lina.ledarsson@example.org")).get("/api/me")).json()
    assert (me["member_no"], me["address_field"]) == (9001, "own")


async def test_siblings_with_a_guardian_in_common_are_told_apart_by_the_number(by_email):
    for member_no in (9021, 9022):
        me = (await (await by_email(str(member_no), "kim.lonn-bjork@example.org")).get("/api/me")).json()
        assert me["member_no"] == member_no


@pytest.mark.parametrize(
    ("number", "address"),
    [
        pytest.param("12345", "maria.ek@example.org", id="unknown member number"),
        pytest.param("19000101-0000", "maria.ek@example.org", id="unknown personal number"),
        pytest.param("9011", "lina.ledarsson@example.org", id="someone else's address"),
        pytest.param("9011", "mormor.ek@example.org", id="the alternative address"),
        pytest.param(RAVI, "rani.rover@example.org", id="a guardian's address of someone who is 18"),
        pytest.param("not a number", "maria.ek@example.org", id="no number at all"),
        pytest.param("123456789", "maria.ek@example.org", id="nine digits"),
    ],
)
async def test_no_match_mails_the_address_and_says_nothing_on_the_page(browser, mail_relay, db, number, address):
    client = await browser()
    good = await ask(client, "9011", "johan.ek@example.org")
    bad = await ask(client, number, address)
    assert (bad.status_code, bad.content) == (good.status_code, good.content)

    mail = mail_relay.inbox[-1]
    assert (mail["To"], mail["Subject"]) == (address, REFUSAL)
    assert number.strip() not in mail.get_content()
    assert (await (await db.execute("SELECT count(*) FROM email_link")).fetchone()) == (1,)


@pytest.mark.parametrize(
    "address",
    [
        "lina.ledarsson@example.org, other@example.org",
        "other@example.org; lina.ledarsson@example.org",
        "a b@example.org",
    ],
)
async def test_only_one_address_can_be_asked_for(browser, mail_relay, address):
    assert (await ask(await browser(), "12345", address)).status_code == 422
    assert mail_relay.inbox == []


async def test_every_refusal_is_worded_the_same(browser, mail_relay):
    client = await browser()
    await ask(client, "12345", "a@example.org")
    await ask(client, RAVI, "rani.rover@example.org")
    assert mail_relay.inbox[0].get_content() == mail_relay.inbox[1].get_content()


async def test_a_link_works_once(browser, mail_relay):
    client = await browser()
    await ask(client, "9011", "maria.ek@example.org")
    assert (await redeem(client, mail_relay.inbox[0])).status_code == 204
    other = await browser()
    response = await redeem(other, mail_relay.inbox[0])
    assert (response.status_code, response.json()["detail"]) == (400, "link_not_valid")
    assert (await other.get("/api/me")).status_code == 401


async def test_a_link_works_for_15_minutes(browser, mail_relay, db):
    client = await browser()
    await ask(client, "9011", "maria.ek@example.org")
    (left,) = await (await db.execute("SELECT expires_at - now() FROM email_link")).fetchone()
    assert timedelta(minutes=14) < left <= timedelta(minutes=15)
    await db.execute("UPDATE email_link SET expires_at = now() - interval '1 second'")
    assert (await redeem(client, mail_relay.inbox[0])).status_code == 400


async def test_the_database_keeps_neither_the_link_nor_the_address(browser, mail_relay, db):
    await ask(await browser(), "9011", "maria.ek@example.org")
    (row,) = await (await db.execute("SELECT * FROM email_link")).fetchall()
    stored = repr(row).encode()
    assert b"maria" not in stored and secret_in(mail_relay.inbox[0]).encode() not in stored


async def test_turning_18_before_using_a_guardians_link(browser, mail_relay, monkeypatch):
    client = await browser()
    on(monkeypatch, date(2028, 4, 3))
    await ask(client, ASTA, "hedda.hjalpsam@example.org")
    on(monkeypatch, date(2028, 4, 4))
    assert (await redeem(client, mail_relay.inbox[0])).status_code == 400


async def test_turning_18_ends_a_guardians_session_but_not_ones_own(by_email, monkeypatch):
    on(monkeypatch, date(2028, 4, 3))
    guardian = await by_email(ASTA, "hedda.hjalpsam@example.org")
    own = await by_email(ASTA, "asta.hjalpsam@example.org")
    on(monkeypatch, date(2028, 4, 4))
    assert (await guardian.get("/api/me")).status_code == 401
    assert (await own.get("/api/me")).status_code == 200


async def test_born_on_29_february_turns_18_on_1_march(by_email, monkeypatch):
    on(monkeypatch, date(2034, 2, 28))
    client = await by_email("9013", "sam.asp@example.org")
    on(monkeypatch, date(2034, 3, 1))
    assert (await client.get("/api/me")).status_code == 401


async def test_an_address_removed_in_scoutnet_ends_the_session(by_email, app, monkeypatch):
    client = await by_email("9011", "johan.ek@example.org")
    changed = PERSONAL | {9011: (*PERSONAL[9011][:4], "ny.foralder@example.org", None)}
    monkeypatch.setattr("core.testing.fakes.people.PERSONAL", changed)
    app.state.scoutnet._next_read = 0  # as when the list is read again after 15 minutes
    assert (await client.get("/api/me")).status_code == 401


async def test_a_link_replaces_whoever_was_signed_in(browser, mail_relay):
    client = await browser(9001)
    await ask(client, "9011", "maria.ek@example.org")
    await redeem(client, mail_relay.inbox[0])
    assert (await client.get("/api/me")).json()["member_no"] == 9011


async def test_signing_out_does_not_go_by_scoutid(by_email):
    client = await by_email("9011", "maria.ek@example.org")
    response = await client.post("/auth/logout")
    assert response.headers["location"] == "http://localhost:5173/"
    assert (await client.get("/api/me")).status_code == 401


async def test_signed_in_through_scoutid_says_so(browser):
    me = (await (await browser(9011)).get("/api/me")).json()
    assert (me["signed_in_with"], me["address_field"], me["more_with_scoutid"]) == ("scoutid", None, False)


async def test_too_many_mails_to_one_address(browser, mail_relay, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("core.server.email_login.time.monotonic", lambda: now[0])
    client = await browser()
    for _hour in range(4):
        for _ in range(4):
            await ask(client, "9011", "maria.ek@example.org")
        now[0] += 60 * 60
    # 3 an hour, but 10 a day.
    assert len(mail_relay.inbox) == 10


async def test_too_many_mails_from_one_place(browser, mail_relay):
    client = await browser()
    for n in range(31):
        assert (await ask(client, "12345", f"someone{n}@example.org")).status_code == 202
    assert len(mail_relay.inbox) == 30


async def test_nothing_personal_is_logged(browser, mail_relay, caplog):
    caplog.set_level(logging.DEBUG)
    client = await browser()
    await ask(client, ALVA, "maria.ek@example.org")
    await redeem(client, mail_relay.inbox[0])
    await ask(client, ALVA, "lina.ledarsson@example.org")
    for secret in (ALVA, ALVA.replace("-", ""), "maria.ek", "lina.ledarsson", secret_in(mail_relay.inbox[0])):
        assert secret not in caplog.text


async def test_installation_says_how_to_sign_in(browser):
    installation = (await (await browser()).get("/api/installation")).json()
    assert (installation["email_login"], installation["contact_email"]) == (True, "it@example.org")


async def test_a_mail_that_cannot_be_sent_is_lost_quietly(browser, mail_relay, app, caplog):
    app.state.mailer = Mailer(app.state.settings.model_copy(update={"SMTP_PORT": 1}))
    response = await ask(await browser(), "9011", "maria.ek@example.org")
    assert response.status_code == 202
    assert "Could not send a mail: ConnectionRefusedError" in caplog.text


class TestSwitchedOff:
    @pytest.fixture
    def settings(self, settings):
        return settings.model_copy(update={"EMAIL_LOGIN": False})

    async def test_the_routes_do_not_exist(self, browser, mail_relay):
        client = await browser()
        # 405 when the front-end is built, since its start page answers GET on every address.
        assert (await ask(client, "9011", "maria.ek@example.org")).status_code in (404, 405)
        assert (await client.get("/api/installation")).json()["email_login"] is False
        assert mail_relay.inbox == []


def test_switching_it_on_needs_the_mail_settings(settings):
    with pytest.raises(ValidationError, match="EMAIL_LOGIN needs"):
        Settings(_env_file=None, **settings.model_dump() | {"SMTP_HOST": ""})


async def test_a_test_version_mails_only_the_listed_addresses(settings, mail_relay):
    mailer = Mailer(settings.model_copy(update={"DEMO_MAIL_TO": ["Lina.Ledarsson@example.org"]}))
    await mailer.send("maria.ek@example.org", "Ämne", "Text")
    await mailer.send("lina.ledarsson@example.org", "Ämne", "Text")
    assert [mail["To"] for mail in mail_relay.inbox] == ["lina.ledarsson@example.org"]

    await Mailer(settings.model_copy(update={"DEMO": False, "DEMO_MAIL_TO": []})).send("a@b.se", "Ämne", "Text")
    assert mail_relay.inbox[-1]["To"] == "a@b.se"


class TestImpersonation:
    """Ines (9005) is it_manager in the group."""

    @pytest.fixture
    def settings(self, settings):
        return settings.model_copy(update={"ALLOW_IMPERSONATION": True, "IMPERSONATOR_ROLES": ["it_manager"]})

    async def test_signed_in_by_email_one_cannot_become_someone_else(self, by_email):
        client = await by_email("9005", "ines.teknik@example.org")
        me = (await client.get("/api/me")).json()
        assert (me["may_impersonate"], me["more_with_scoutid"]) == (False, True)
        assert (await client.get("/api/impersonation")).status_code == 403
        assert (await client.post("/api/impersonation", json={"member_no": 9011})).status_code == 403

    async def test_becoming_someone_signed_in_by_email_and_back(self, browser, db):
        client = await browser(9005)
        body = {"member_no": 9001, "signed_in_with": "email"}
        assert (await client.post("/api/impersonation", json=body)).status_code == 204
        me = (await client.get("/api/me")).json()
        assert (me["member_no"], me["signed_in_with"], me["impersonated"]) == (9001, "email", True)
        assert me["may_impersonate"] is True

        await client.delete("/api/impersonation")
        me = (await client.get("/api/me")).json()
        assert (me["member_no"], me["signed_in_with"], me["impersonated"]) == (9005, "scoutid", False)
        rows = await db.execute("SELECT actor, action, subject, signed_in_with FROM access_log")
        assert await rows.fetchall() == [(9005, "impersonate", 9001, "scoutid")]
