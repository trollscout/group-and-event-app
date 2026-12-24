"""Reading who takes part in a camp, from a project in Scoutnet and from a Google sheet."""

import logging

import httpx2
import pytest
from fastapi import HTTPException

from core.server.camps import CampRegister, NewCamp, _column_letters
from core.server.members import FRESH_SECONDS, MAX_AGE_SECONDS, ReadingError, parse_members
from core.server.storage import Encrypter
from core.testing.fakes import services
from core.testing.fakes.people import PERSONAL, member_list, personal_number
from core.testing.plugin import FROM_PROJECT, FROM_SHEET, a_camp

ALVA = personal_number(*PERSONAL[9011][:2])  # 20150517-789x


@pytest.fixture
def settings(settings, google_account):
    return settings.model_copy(update={"GOOGLE_SERVICE_ACCOUNT_FILE": google_account})


@pytest.fixture
def taking_part(app, add_camp):
    """`await taking_part(source)` makes a camp and gives its (member numbers, unknown)."""

    async def read(source: dict, camp_id: int | None = None):
        camp_id = camp_id or await add_camp(source)
        async with app.state.database.connection() as db:
            camp = await app.state.camps.get(db, camp_id)
        found = await app.state.camps.participants(camp, parse_members(member_list(), "1"))
        return [member.member_no for member in found.members], found.unknown

    return read


@pytest.mark.parametrize("source", [FROM_PROJECT, FROM_SHEET])
async def test_participants_are_found_by_member_number(taking_part, signed_up, source):
    signed_up(9022, 9011)
    assert await taking_part(source) == ([9011, 9022], [])


@pytest.mark.parametrize("source", [FROM_PROJECT, FROM_SHEET])
async def test_nobody_has_signed_up_yet(taking_part, signed_up, source):
    assert await taking_part(source) == ([], [])


async def test_a_project_leaves_out_those_who_cancelled_and_names_the_unknown(taking_part, monkeypatch):
    monkeypatch.setattr(services, "project", {9011: False, 9012: True, 12345: False})
    assert await taking_part(FROM_PROJECT) == ([9011], [12345])


async def test_a_sheet_takes_personal_numbers_and_gives_the_rows_it_cannot_match(taking_part, signed_up):
    # As text in two ways, as a number, twice, empty, and nobody's.
    signed_up(ALVA, ALVA[2:], int(ALVA.replace("-", "")), 9012, 9012, "", "vet inte", 12345)
    assert await taking_part(FROM_SHEET) == ([9011, 9012], [8, 9])


def test_columns_are_named_as_in_a_sheet():
    assert [_column_letters(i) for i in (0, 25, 26, 701, 702)] == ["A", "Z", "AA", "ZZ", "AAA"]


@pytest.mark.parametrize(
    ("source", "problem"),
    [
        (FROM_PROJECT | {"project_id": 1}, "refused"),
        (FROM_SHEET | {"sheet_id": "x" * 30}, "not_found"),
        (FROM_SHEET | {"tab": "Finns inte"}, "no_such_tab"),
        (FROM_SHEET | {"column": "Finns inte"}, "no_such_column"),
    ],
)
async def test_a_source_that_cannot_be_read_says_why(taking_part, signed_up, source, problem):
    with pytest.raises(HTTPException) as refused:
        await taking_part(source)
    assert (refused.value.status_code, refused.value.detail) == (503, problem)


async def test_two_columns_with_the_heading_are_refused(taking_part, monkeypatch):
    monkeypatch.setattr(services, "sheet", [[services.COLUMN, services.COLUMN], [9011, 9012]])
    with pytest.raises(HTTPException) as refused:
        await taking_part(FROM_SHEET)
    assert refused.value.detail == "several_columns"


async def test_the_last_reading_is_kept_for_a_day_when_the_source_fails(app, taking_part, signed_up, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("core.server.members.time.monotonic", lambda: now[0])
    signed_up(9011)
    camp_id = await app_camp(app)
    assert await taking_part(FROM_PROJECT, camp_id) == ([9011], [])
    monkeypatch.setattr(services, "PROJECT_KEY", "changed at Scoutnet")
    now[0] += FRESH_SECONDS
    assert await taking_part(FROM_PROJECT, camp_id) == ([9011], [])
    now[0] += MAX_AGE_SECONDS
    with pytest.raises(HTTPException):
        await taking_part(FROM_PROJECT, camp_id)


async def app_camp(app) -> int:
    async with app.state.database.connection() as db:
        return await app.state.camps.save(db, NewCamp(**a_camp()))


async def test_a_changed_source_is_read_at_once(app, taking_part, signed_up, monkeypatch):
    signed_up(9011)
    monkeypatch.setattr(services, "sheet", [[services.COLUMN], [9012]])
    camp_id = await app_camp(app)
    assert await taking_part(FROM_PROJECT, camp_id) == ([9011], [])
    async with app.state.database.connection() as db:
        old = await app.state.camps.get(db, camp_id)
        await app.state.camps.save(db, NewCamp(**a_camp(FROM_SHEET)), old)
    assert await taking_part(FROM_SHEET, camp_id) == ([9012], [])


async def test_a_projects_key_is_encrypted_kept_on_change_and_not_moved_to_another_project(app, db):
    camp_id = await app_camp(app)
    (stored,) = await (await db.execute("SELECT key_encrypted FROM camp")).fetchone()
    assert services.PROJECT_KEY.encode() not in stored
    async with app.state.database.connection() as connection:
        old = await app.state.camps.get(connection, camp_id)
        await app.state.camps.save(connection, NewCamp(**a_camp(name="Nytt namn", key=None)), old)
        assert (await app.state.camps.get(connection, camp_id)).key_encrypted == old.key_encrypted
        other = NewCamp(**a_camp(FROM_PROJECT | {"project_id": 1}, key=None))
        with pytest.raises(ReadingError, match="key_needed"):
            await app.state.camps.save(connection, other, old)


async def test_nothing_from_the_source_is_logged(taking_part, signed_up, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)
    signed_up(ALVA.replace("-", ""), "hemligt")
    await taking_part(FROM_SHEET)
    monkeypatch.setattr(services, "sheet", [["Hemlig rubrik"], ["hemligt"]])
    with pytest.raises(HTTPException):
        await taking_part(FROM_SHEET)
    text = caplog.text.lower()
    assert "no_such_column" in text
    assert "hemlig" not in text and ALVA.replace("-", "") not in text


async def test_sheets_need_a_google_account(settings):
    without = settings.model_copy(update={"GOOGLE_SERVICE_ACCOUNT_FILE": None})
    camps = CampRegister(httpx2.AsyncClient(), without, Encrypter(settings.ENCRYPTION_KEYS))
    assert camps.google_address is None
    with pytest.raises(ReadingError, match="google_account"):
        await camps.save(None, NewCamp(**a_camp(FROM_SHEET)))


def test_the_address_of_a_sheet_will_do():
    address = f"https://docs.google.com/spreadsheets/d/{services.SHEET}/edit?gid=0#gid=0"
    assert NewCamp(**a_camp(FROM_SHEET | {"sheet_id": address})).source.sheet_id == services.SHEET


@pytest.mark.parametrize(
    "wrong",
    [
        pytest.param({"name": "  "}, id="no name"),
        pytest.param({"days": -1}, id="ends before it starts"),
        pytest.param({"starts_in": -9, "days": 8}, id="already over"),
        pytest.param({"starts_in": 800}, id="too far away"),
        pytest.param({"source": FROM_SHEET | {"sheet_id": "../../x"}}, id="not a sheet"),
    ],
)
def test_a_camp_that_cannot_be_right_is_refused(wrong):
    with pytest.raises(ValueError, match="validation error"):
        NewCamp(**a_camp(**wrong))
