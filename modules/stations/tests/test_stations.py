"""Who may see what at Distriktslägret, checked through the API. The table is in modules/README.md."""

import pytest

from core.testing.fakes.people import PEOPLE as MEMBERS
from core.testing.plugin import with_email_login
from modules.stations.camp import PEOPLE, ROUNDS, STATIONS, VILLAGES, station_of

ALVA, OMAR, KAJ, TURE, NOBODY = 9011, 9002, 9007, 9999, 9005
ARRIVALS = "/api/stations/arrivals"


@pytest.fixture
def settings(settings, mail_relay):
    return with_email_login(settings, mail_relay).model_copy(update={"MODULES": ["stations"]})


async def tick(client, turn: int, member_no: int, here: bool = True) -> int:
    return (await client.put(f"{ARRIVALS}/{turn}/{member_no}", json={"here": here})).status_code


async def those_here(client) -> list[tuple[int, str]]:
    visits = (await client.get(ARRIVALS)).json()
    return [
        (visit["turn"], person["name"]) for visit in visits for person in visit["participants"] if person["here"]
    ]


# ---- The programme ----


async def test_a_participant_sees_where_their_village_goes(browser):
    client = await browser(ALVA)
    programme = (await client.get("/api/stations")).json()
    assert programme["village"] == "Norrbyn"
    assert [(visit["starts"], visit["station"]["name"]) for visit in programme["visits"]][:2] == [
        ("09.00", "Paddling"),
        ("10.30", "Klättring"),
    ]
    menu = (await client.get("/api/menu")).json()
    assert menu == [{"name": "stations", "path": "/stations", "label": "Stationer"}]


async def test_someone_who_is_not_at_the_camp_sees_the_stations_and_no_names(browser):
    answer = await (await browser(NOBODY)).get("/api/stations")
    assert len(answer.json()["stations"]) == 4
    assert answer.json()["village"] is None
    assert not [person.name for person in PEOPLE if person.name in answer.text]


async def test_it_needs_someone_signed_in(browser):
    client = await browser()
    assert (await client.get("/api/stations")).status_code == 401
    assert (await client.get(ARRIVALS)).status_code == 401
    assert await tick(client, 0, ALVA) == 401


# ---- Who has come ----


async def test_a_station_leader_ticks_off_those_who_come_to_their_station(browser):
    omar = await browser(OMAR)
    visits = (await omar.get(ARRIVALS)).json()
    assert {visit["station"] for visit in visits} == {"Paddling"}
    assert [(visit["turn"], visit["village"]) for visit in visits] == [
        (0, "Norrbyn"),
        (2, "Västerbyn"),
        (3, "Söderbyn"),
    ]
    assert await tick(omar, 0, ALVA) == 204
    # Twice is as good as once.
    assert await tick(omar, 0, ALVA) == 204
    assert await those_here(omar) == [(0, "Alva Ek")]
    assert await tick(omar, 0, ALVA, here=False) == 204
    assert await those_here(omar) == []


async def test_the_camp_management_sees_every_station(browser):
    assert await tick(await browser(OMAR), 0, ALVA) == 204
    kaj = await browser(KAJ)
    assert {visit["station"] for visit in (await kaj.get(ARRIVALS)).json()} == {s.name for s in STATIONS}
    # Bo's station leader is not a scout and cannot sign in.
    assert await tick(kaj, 1, 9012) == 204
    assert await those_here(kaj) == [(0, "Alva Ek"), (1, "Bo Gran")]


@pytest.mark.parametrize(
    "viewer", [pytest.param(ALVA, id="a participant"), pytest.param(NOBODY, id="not at the camp")]
)
async def test_nobody_else_sees_or_ticks_off_anyone(browser, viewer):
    client = await browser(viewer)
    assert (await client.get(ARRIVALS)).status_code == 404
    assert await tick(client, 0, ALVA) == 404


@pytest.mark.parametrize(
    ("turn", "member_no"),
    [
        pytest.param(1, ALVA, id="at another station then"),
        pytest.param(0, 9012, id="another village"),
        pytest.param(0, KAJ, id="not a participant"),
        pytest.param(0, 1, id="nobody"),
        pytest.param(4, ALVA, id="no such round"),
        pytest.param(-1, ALVA, id="before the first round"),
    ],
)
async def test_a_station_leader_ticks_off_nobody_else(browser, turn, member_no):
    assert await tick(await browser(OMAR), turn, member_no) == 404


async def test_signed_in_by_email_a_station_leader_sees_nobody(browser, by_email):
    omar = await by_email(str(OMAR), "omar.skogsmo@example.org")
    assert (await omar.get(ARRIVALS)).status_code == 404
    assert await tick(omar, 0, ALVA) == 404
    assert (await omar.get("/api/stations")).json()["leads_a_station"] is False
    # So they are told that ScoutID shows more.
    assert (await omar.get("/api/me")).json()["more_with_scoutid"] is True


async def test_reads_and_changes_are_recorded(browser, db):
    omar = await browser(OMAR)
    await tick(omar, 0, ALVA)
    await omar.get(ARRIVALS)
    rows = await (await db.execute("SELECT actor, action, module, subject FROM access_log ORDER BY id")).fetchall()
    assert rows[0] == (OMAR, "change", "stations", ALVA)
    # Everyone who comes to the station during the day, and its leader, each once.
    assert sorted(row[3] for row in rows[1:]) == sorted([OMAR, *(p.member_no for p in PEOPLE if p.village)])
    assert {row[:3] for row in rows[1:]} == {(OMAR, "read", "stations")}


async def test_the_leaders_the_camp_management_sees_are_recorded(browser, db):
    await (await browser(KAJ)).get(ARRIVALS)
    rows = await (await db.execute("SELECT subject FROM access_log")).fetchall()
    # Except Rut, who has no number.
    leaders = {person.member_no for person in PEOPLE if person.leads and person.member_no}
    assert len(leaders) == 3
    assert leaders <= {row[0] for row in rows}


async def test_reading_ones_own_village_is_recorded(browser, db):
    await (await browser(ALVA)).get("/api/stations")
    await (await browser(NOBODY)).get("/api/stations")
    rows = await (await db.execute("SELECT actor, action, module, subject FROM access_log")).fetchall()
    assert rows == [(ALVA, "read", "stations", ALVA)]


# ---- What the core lacks for an event ----


async def test_a_participant_from_another_group_cannot_sign_in(browser):
    """Ture is on Omar's list. An open question in docs/project-brief.md."""
    omar = await browser(OMAR)
    norrbyn = (await omar.get(ARRIVALS)).json()[0]
    assert TURE in [person["member_no"] for person in norrbyn["participants"]]
    assert (await (await browser(TURE)).get("/api/stations")).status_code == 403


# ---- The camp's own list ----


def test_the_camp_fits_together():
    members = {number: f"{first} {last}" for number, first, last, *_ in MEMBERS}
    for person in PEOPLE:
        assert person.village is None or (person.village in VILLAGES and person.member_no and person.group)
        if person.group == "Testkåren":
            assert members[person.member_no] == person.name
    assert [person.leads for person in PEOPLE if person.leads] == [station.name for station in STATIONS]
    for turn in range(len(ROUNDS)):
        assert len({station_of(village, turn).name for village in VILLAGES}) == len(VILLAGES)
