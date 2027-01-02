"""An app whose people come from a project in Scoutnet. Who they are is in core/testing/fakes/project.py.

Ture (9999) leads Norrbyn and belongs to another scout group than Kaj (9007), who is in the camp management.
"""

import json
import sys
from copy import deepcopy
from types import SimpleNamespace

import httpx2
import pytest
from fastapi import APIRouter, HTTPException
from pydantic import ValidationError

from core.server import Member, Members, MenuEntry, Module, Viewer, slug
from core.server.auth import signed_in
from core.server.config import Settings
from core.server.members import FRESH_SECONDS, today
from core.server.project import EventPeople, ProjectReader, condense, load_people, parse_project
from core.testing.check_project import count
from core.testing.fakes import project as camp
from core.testing.plugin import with_project

PEOPLE = EventPeople(camp.QUESTIONS, camp.roles)


def forms() -> list[dict]:
    return [camp.questions(number) for number in camp.FORMS]


def read(answer: dict | None = None, people: EventPeople = PEOPLE, project_forms: list[dict] | None = None):
    kept = condense(answer or camp.participants(), project_forms or forms(), people.questions)
    # As from the cache file.
    return parse_project(json.loads(json.dumps(kept)), people)


# ---- Who gets in, and what they reach, through the API ----

router = APIRouter()


@router.get("/about/viewer")
async def about_viewer(viewer: Viewer) -> dict:
    return {
        "project_roles": sorted(viewer.project_roles),
        "roles": sorted(viewer.roles),
        "answers": viewer.answers,
        "under_18": viewer.under_18(),
    }


@router.get("/{village}")
async def village(village: str, viewer: Viewer, members: Members) -> list[str]:
    """What a module does: those who lead a village, or are in the camp management, see who lives there."""
    if not (viewer.has_role(f"leader:{village}") or viewer.has_role("management")):
        raise HTTPException(404)
    return [member.name for member in members.everyone() if slug(member.answers["village"]) == village]


async def menu(viewer, members):
    return MenuEntry(path="/villages", label="Projektet" if "project_admin" in viewer.project_roles else "Byar")


@pytest.fixture
def settings(settings, monkeypatch):
    monkeypatch.setitem(sys.modules, "people", camp)
    villages = Module(name="villages", router=router, menu=menu)
    monkeypatch.setattr("core.server.app.load_module", {"villages": villages}.__getitem__)
    return with_project(settings).model_copy(update={"MODULES": ["villages"]})


async def test_someone_from_any_group_gets_in_with_the_events_roles(browser):
    ture = await browser(9999)
    assert (await ture.get("/api/me")).json()["name"] == "Ture Främling"
    assert (await ture.get("/api/villages/norrbyn")).json() == ["Moa Påhittad"]
    assert (await ture.get("/api/villages/soderbyn")).status_code == 404


async def test_a_participant_gets_in_but_sees_nobody_else(browser):
    moa = await browser(9101)
    assert (await moa.get("/api/me")).status_code == 200
    assert (await moa.get("/api/villages/norrbyn")).status_code == 404


@pytest.mark.parametrize("member_no", [camp.NOT_CONFIRMED[0], camp.CANCELLED[0], 9011])
async def test_those_who_do_not_take_part_are_refused(browser, member_no):
    """The third is a member of Testkåren, which does not help at the event."""
    client = await browser(member_no)
    for address in ("/api/me", "/api/menu", "/api/villages/norrbyn"):
        response = await client.get(address)
        assert (response.status_code, response.json()["detail"]) == (403, "not_a_member")


async def test_a_role_taken_away_in_scoutnet_is_gone_after_the_next_reading(browser, app, monkeypatch):
    ture = await browser(9999)
    assert (await ture.get("/api/villages/norrbyn")).status_code == 200
    answer = camp.participants()
    answer["participants"]["9999"]["questions"]["2001"] = None
    monkeypatch.setattr(camp, "participants", lambda: answer)
    app.state.scoutnet._next_read = 0  # as after 15 minutes
    assert (await ture.get("/api/villages/norrbyn")).status_code == 404


async def test_cancelling_ends_the_session_after_the_next_reading(browser, app, monkeypatch):
    ture = await browser(9999)
    assert (await ture.get("/api/me")).status_code == 200
    answer = camp.participants()
    answer["participants"]["9999"]["cancelled"] = True
    monkeypatch.setattr(camp, "participants", lambda: answer)
    app.state.scoutnet._next_read = 0
    assert (await ture.get("/api/me")).status_code == 403


async def test_the_page_is_told_where_people_come_from(browser):
    assert (await (await browser()).get("/api/installation")).json()["people_from"] == "project"


def says(monkeypatch, member_no: int, roles: object, **claims) -> None:
    """What ScoutID says about someone at their next sign-in."""
    about = {"given_name": "Någon", "family_name": "Annan", "birthdate": "1980-01-02", "project_roles": roles}
    monkeypatch.setitem(camp.SCOUTID_CLAIMS, member_no, about | claims)


async def test_a_role_on_the_project_lets_someone_in_without_a_registration(browser):
    siri = await browser(9301)
    me = (await siri.get("/api/me")).json()
    assert (me["member_no"], me["name"], me["may_impersonate"]) == (9301, "Siri Skenberg", False)
    assert [entry["label"] for entry in (await siri.get("/api/menu")).json()] == ["Projektet"]
    about = (await siri.get("/api/villages/about/viewer")).json()
    # Only the role on this project, and every question is there, as for someone who did not answer.
    assert about == {
        "project_roles": ["project_admin"],
        "roles": [],
        "answers": dict.fromkeys(camp.QUESTIONS),
        "under_18": False,
    }


async def test_a_role_on_the_project_opens_nothing_about_others(browser):
    siri = await browser(9301)
    for village in ("norrbyn", "soderbyn"):
        assert (await siri.get(f"/api/villages/{village}")).status_code == 404


@pytest.mark.parametrize("member_no", [camp.NOT_CONFIRMED[0], camp.CANCELLED[0]])
async def test_a_role_lets_in_those_whose_registration_does_not_count(browser, monkeypatch, member_no):
    says(monkeypatch, member_no, ["1:api_admin"])
    client = await browser(member_no)
    # Their registration says management, which it does not give them.
    about = (await client.get("/api/villages/about/viewer")).json()
    assert (about["project_roles"], about["roles"]) == (["api_admin"], [])
    assert [entry["label"] for entry in (await client.get("/api/menu")).json()] == ["Byar"]


@pytest.mark.parametrize(
    "roles", [[], ["10:project_admin"], ["1:"], ["1"], [None, 1], "1:project_admin", {"1:leader": 1}, None]
)
async def test_what_is_no_role_on_this_project_lets_nobody_in(browser, monkeypatch, roles):
    says(monkeypatch, 9301, roles)
    response = await (await browser(9301)).get("/api/me")
    assert (response.status_code, response.json()["detail"]) == (403, "not_a_member")


async def test_a_role_on_another_project_is_not_enough(browser):
    assert (await (await browser(9302)).get("/api/me")).status_code == 403


@pytest.mark.parametrize("born", [None, "", "okänt"])
async def test_without_a_birth_date_a_role_only_helps_those_registered(browser, monkeypatch, caplog, born):
    for member_no in (9301, 9999):
        says(monkeypatch, member_no, ["1:leader"], birthdate=born)
    assert (await (await browser(9301)).get("/api/me")).status_code == 403
    assert (await (await browser(9999)).get("/api/villages/about/viewer")).json()["project_roles"] == ["leader"]
    assert "okänt" not in caplog.text


async def test_someone_registered_keeps_what_the_registration_gives(browser, monkeypatch):
    says(monkeypatch, 9999, ["1:project_admin"])
    ture = await browser(9999)
    assert (await ture.get("/api/me")).json()["name"] == "Ture Främling"
    about = (await ture.get("/api/villages/about/viewer")).json()
    assert (about["project_roles"], about["roles"]) == (["project_admin"], ["leader:norrbyn"])
    assert (await ture.get("/api/villages/soderbyn")).status_code == 404


async def test_a_role_does_not_outlive_a_change_of_project(browser, app):
    siri = await browser(9301)
    assert (await siri.get("/api/me")).status_code == 200
    app.state.settings.SCOUTNET_PROJECT_ID = "10"
    assert (await siri.get("/api/me")).status_code == 403


def test_signed_in_by_email_there_would_be_no_roles():
    kaj = read().get(9007)
    assert signed_in(kaj, "scoutid").has_role("management")
    assert not signed_in(kaj, "email").has_role("management")


class TestImpersonation:
    @pytest.fixture
    def settings(self, settings):
        return settings.model_copy(update={"ALLOW_IMPERSONATION": True, "IMPERSONATOR_ROLES": ["management:stab"]})

    async def test_those_with_the_role_or_one_beneath_it_may(self, browser):
        kaj = await browser(9007)
        targets = {target["member_no"]: target for target in (await kaj.get("/api/impersonation")).json()}
        assert (targets[9999]["home_group"], targets[9999]["roles"]) == ("Exempelkåren", ["leader:norrbyn"])
        assert (await kaj.post("/api/impersonation", json={"member_no": 9999})).status_code == 204
        assert (await kaj.get("/api/villages/soderbyn")).status_code == 404

    async def test_a_role_on_the_project_stays_with_the_one_who_holds_it(self, browser, monkeypatch):
        says(monkeypatch, 9007, ["1:project_admin"])
        kaj = await browser(9007)

        async def project_roles() -> list[str]:
            return (await kaj.get("/api/villages/about/viewer")).json()["project_roles"]

        for other in (9999, 9101):
            assert (await kaj.post("/api/impersonation", json={"member_no": other})).status_code == 204
            assert await project_roles() == []
        assert (await kaj.delete("/api/impersonation")).status_code == 204
        assert await project_roles() == ["project_admin"]

    async def test_nobody_can_become_someone_the_registrations_do_not_have(self, browser):
        kaj = await browser(9007)
        assert (await kaj.post("/api/impersonation", json={"member_no": 9301})).status_code == 404

    @pytest.mark.parametrize("member_no", [9005, 9999, 9101, 9301])
    async def test_others_may_not(self, browser, member_no):
        assert (await (await browser(member_no)).get("/api/impersonation")).status_code == 403


# ---- Roles ----


def someone(*roles: str) -> Member:
    return Member(1, "A", "B", None, {}, frozenset(), today(), roles=frozenset(roles))


def test_a_role_covers_those_beneath_it_part_by_part():
    member = someone("cmt:support:health")
    assert member.has_role("cmt") and member.has_role("cmt:support") and member.has_role("cmt:support:health")
    assert not member.has_role("cmt:supp")
    assert not member.has_role("cmt:support:health:chief")
    assert not someone("cmt:supportx").has_role("cmt:support")


def test_roles_come_from_the_apps_people_py():
    members = read()
    assert members.get(9999).roles == {"leader:norrbyn"}
    assert members.get(9007).roles == {"management", "management:stab:mat-halsa"}
    assert members.get(9101).roles == set()


def test_a_role_with_an_empty_part_is_not_given(caplog):
    members = read()
    assert members.get(9002).roles == set()  # leads, but no village
    assert members.get(9005).roles == {"management"}
    # Those who lead no village must not match those who live in none.
    assert not any(m.has_role(f"leader:{slug(None)}") for m in members.everyone())
    assert "2 roles were not given" in caplog.text


@pytest.mark.parametrize(
    ("text", "part"),
    [("Mat & Hälsa", "mat-halsa"), ("12:cmt", "12-cmt"), (" ", ""), (None, ""), (["Röd", "Blå"], "rod-bla")],
)
def test_an_answer_becomes_one_part_of_a_role(text, part):
    assert slug(text) == part


# ---- Reading what Scoutnet sends ----


def test_answers_are_read_as_people_gave_them():
    members = read()
    moa = members.get(9101)
    assert (moa.answers["village"], moa.answers["patrol"]) == ("Norrbyn", "Örnarna")
    assert moa.answers["diet"] == ["Vegetarian", "Laktosfritt"]
    assert (moa.home_group, str(moa.born), moa.under_18()) == ("Exempelkåren", "2013-04-05", True)
    # Shown and left alone is no answer, and neither is an empty one.
    assert set(members.get(9201).answers.values()) == {None}
    nils = members.get(9202)
    assert (set(nils.answers.values()), nils.home_group) == ({None}, None)


def test_people_py_sees_the_fee_and_the_scout_group():
    seen = []
    read(people=EventPeople({}, lambda registration: seen.append(registration) or []))
    assert {(r.fee_id, r.fee, r.home_group_id, r.home_group) for r in seen} >= {
        (5, "Ledare", 2, "Exempelkåren"),
        (6, "Deltagare", None, None),
    }


@pytest.mark.parametrize("nobody", [[], None, {}])
def test_an_empty_project(nobody):
    assert read({"participants": nobody, "labels": []}).everyone() == []


def test_an_answer_nobody_asked_for_is_kept_nowhere():
    kept = json.dumps(condense(camp.participants(), forms(), camp.QUESTIONS), ensure_ascii=False)
    assert "Örnarna" in kept
    for unwanted in (camp.UNASKED, "@example.org", "0700000000", "Uddén", "Skiss"):
        assert unwanted not in kept
    assert "Örnarna" not in repr(read().get(9101))


@pytest.mark.parametrize("value", ["0", "nej", "", []])
def test_an_odd_confirmation_lets_nobody_in(value):
    answer = camp.participants()
    answer["participants"]["9999"]["confirmed"] = value
    assert read(answer).get(9999) is None


def broken(how_many: int) -> dict:
    """A project where some registrations are not what they should be."""
    answer = camp.participants()
    for number in range(how_many):
        person = camp.participant(8000 + number, "Hemlig", "Hemligsson", None, "2010-01-01", {"1003": "Hemligt"})
        person["questions"] = "Hemligt"
        answer["participants"][str(8000 + number)] = person
    return answer


def test_one_odd_registration_does_not_keep_the_others_out(caplog):
    assert read(broken(1)).get(9999)
    assert "1 participants could not be read" in caplog.text
    assert "emlig" not in caplog.text


def test_many_odd_registrations_are_no_reading():
    assert read(broken(10)).get(9999)
    with pytest.raises(ValueError, match="too many"):
        read(broken(11))


def test_an_error_in_people_py_is_logged_by_its_line_and_not_its_message(caplog):
    def roles(registration):
        raise LookupError(registration.answers["patrol"])

    with pytest.raises(ValueError, match="too many"):
        read(people=EventPeople(camp.QUESTIONS, roles))
    assert "LookupError at test_project.py:" in caplog.text
    assert "Örnarna" not in caplog.text


def test_one_text_is_not_a_set_of_roles():
    with pytest.raises(ValueError, match="too many"):
        read(people=EventPeople(camp.QUESTIONS, lambda registration: "management"))


def test_those_without_a_birth_date_are_left_out(caplog):
    answer = camp.participants()
    for number in ("9002", "9007", "9005", "9101"):
        answer["participants"][number]["date_of_birth"] = None
    assert [member.member_no for member in read(answer).everyone()] == [9102, 9202, 9201, 9999]
    assert "4 participants were left out" in caplog.text


@pytest.mark.parametrize("with_birth_date", [[], ["9999"]])
def test_birth_dates_missing_for_most_is_no_reading(with_birth_date):
    """As when Scoutnet stops sending them. The last reading is then better than an almost empty one."""
    answer = camp.participants()
    for number, person in answer["participants"].items():
        if number not in with_birth_date:
            person["date_of_birth"] = ""
    with pytest.raises(ValueError, match="too many"):
        read(answer)


def test_a_question_removed_from_the_form_is_logged_and_gives_no_role(caplog):
    changed = deepcopy(forms())
    del changed[1]["questions"]["2001"]
    members = read(project_forms=changed)
    assert members.get(9007).roles == set()
    assert "no form in the project has: 2001" in caplog.text


class Scoutnet:
    """A Scoutnet that can be switched off, and a clock that can be moved."""

    def __init__(self, monkeypatch, settings, people=PEOPLE):
        self.up, self.asked, self.now = True, [], 1000.0
        monkeypatch.setattr("core.server.members.time.monotonic", lambda: self.now)
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(self._answer))
        self.reader = ProjectReader(http, settings, people)

    def _answer(self, request):
        self.asked.append(str(request.url))
        if not self.up:
            return httpx2.Response(401)
        if request.url.path.endswith("/participants"):
            return httpx2.Response(200, json=camp.participants())
        return httpx2.Response(200, json=camp.questions(request.url.params.get("form_id")))


async def test_the_last_reading_is_kept_while_scoutnet_is_down(monkeypatch, settings):
    scoutnet = Scoutnet(monkeypatch, settings)
    before = await scoutnet.reader.current()
    scoutnet.up = False
    scoutnet.now += FRESH_SECONDS
    assert await scoutnet.reader.current() is before


async def test_the_last_reading_is_kept_when_too_many_cannot_be_read(monkeypatch, settings):
    scoutnet = Scoutnet(monkeypatch, settings)
    before = await scoutnet.reader.current()
    answer = broken(11)
    monkeypatch.setattr(camp, "participants", lambda: answer)
    scoutnet.now += FRESH_SECONDS
    assert await scoutnet.reader.current() is before


async def test_no_key_is_in_an_address(monkeypatch, settings):
    scoutnet = Scoutnet(monkeypatch, settings)
    await scoutnet.reader.current()
    assert len(scoutnet.asked) == 4  # the participants, which forms there are, and each form
    assert not any(settings.SCOUTNET_QUESTIONS_KEY in address for address in scoutnet.asked)


async def test_cache_file_follows_the_questions_and_holds_no_other_answers(monkeypatch, settings, tmp_path):
    cache_file = tmp_path / "project.json"
    settings = settings.model_copy(update={"SCOUTNET_CACHE_FILE": cache_file})
    fewer = EventPeople({"village": "1002"}, lambda registration: set())
    for people, requests in ((PEOPLE, 4), (PEOPLE, 0), (fewer, 4), (fewer, 0)):
        scoutnet = Scoutnet(monkeypatch, settings, people)
        assert (await scoutnet.reader.current()).get(9101).answers.keys() == people.questions.keys()
        assert len(scoutnet.asked) == requests
    assert cache_file.stat().st_mode & 0o777 == 0o600
    assert camp.UNASKED not in cache_file.read_text()


async def test_cache_file_of_another_project_is_not_used(monkeypatch, settings, tmp_path):
    settings = settings.model_copy(update={"SCOUTNET_CACHE_FILE": tmp_path / "project.json"})
    for project, requests in (("1", 4), ("2", 4), ("2", 0)):
        scoutnet = Scoutnet(monkeypatch, settings.model_copy(update={"SCOUTNET_PROJECT_ID": project}))
        await scoutnet.reader.current()
        assert len(scoutnet.asked) == requests


# ---- Settings, and the app's people.py ----


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"SCOUTNET_GROUP_ID": "1"}, "only the one or the other"),
        ({"SCOUTNET_QUESTIONS_KEY": ""}, "A project needs"),
        ({"SCOUTNET_PROJECT_ID": ""}, "A project needs"),
        (
            {"SCOUTNET_PROJECT_ID": "", "SCOUTNET_PARTICIPANTS_KEY": "", "SCOUTNET_QUESTIONS_KEY": ""},
            "SCOUTNET_GROUP_ID and SCOUTNET_MEMBERLIST_KEY are needed",
        ),
        ({"SCOUTNET_WAITING_LIST": True}, "has no such list"),
        ({"EMAIL_LOGIN": True}, "does not work with a project"),
    ],
)
def test_settings_that_do_not_go_together_are_refused(settings, change, message):
    with pytest.raises(ValidationError, match=message) as error:
        Settings(_env_file=None, **settings.model_dump() | change)
    assert "not-a-secret" not in str(error.value)


@pytest.mark.parametrize(
    "people",
    [
        SimpleNamespace(roles=camp.roles),
        SimpleNamespace(QUESTIONS={"patrol": 1003}, roles=camp.roles),
        SimpleNamespace(QUESTIONS=camp.QUESTIONS),
    ],
)
def test_an_incomplete_people_py_is_refused(monkeypatch, people):
    monkeypatch.setitem(sys.modules, "people", people)
    with pytest.raises(ValueError, match="people.py needs"):
        load_people()


def test_a_project_needs_a_people_py(monkeypatch):
    monkeypatch.delitem(sys.modules, "people", raising=False)
    with pytest.raises(ValueError, match="needs a people.py"):
        load_people()


# ---- The check of a real project ----


def test_the_check_shows_counts_and_nobody():
    said = "\n".join(count(camp.participants(), forms(), PEOPLE))
    assert "10 registered, 8 may sign in" in said
    assert "2 management" in said
    people = [*camp.TAKING_PART, camp.NOT_CONFIRMED, camp.CANCELLED]
    words = {
        word for number, first, last, group, *_ in people for word in (str(number), first, last, group or "-")
    }
    for word in (words - {"-"}) | {camp.UNASKED, "Örnarna", "Falkarna", "Norrbyn", "norrbyn", "Stab", "stab"}:
        assert word not in said


def test_the_check_shows_no_role_that_starts_with_an_answer():
    people = EventPeople(camp.QUESTIONS, lambda registration: {f"{slug(registration.answers['patrol'])}:member"})
    said = "\n".join(count(camp.participants(), forms(), people))
    assert "2 (made of an answer)" in said
    # Through `slug`, since the check shows what this file, where the roles are made, spells out.
    assert slug("Örnarna") not in said and slug("Falkarna") not in said
