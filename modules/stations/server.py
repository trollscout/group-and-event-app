"""An example of a module: the stations at Distriktslägret, a made-up camp for several scout groups.

Everyone signed in sees the stations, and a participant sees where their own village goes. A station leader sees
who comes to their station and ticks off those who are there. The camp management does so for every station.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.server import AccessLog, Database, Member, MemberList, MenuEntry, Module, SignedInMember, Viewer

from .camp import PEOPLE, ROUNDS, STATIONS, VILLAGES, Person, station_of

router = APIRouter()


# ---- Who may see what. The table is in modules/README.md ----


def person(member_no: int) -> Person | None:
    return next((person for person in PEOPLE if person.member_no == member_no), None)


def stations_led(member_no: int) -> set[str]:
    """The names of the stations where someone may read and tick off who has come."""
    found = person(member_no)
    if found is None:
        return set()
    if found.camp_management:
        return {station.name for station in STATIONS}
    return {found.leads} if found.leads else set()


def may_open(viewer: SignedInMember) -> set[str]:
    # Seeing others requires ScoutID. The core takes Scoutnet's roles from someone signed in by email, but it does
    # not know the roles of a camp, so a module that has its own must ask.
    return stations_led(viewer.member_no) if viewer.signed_in_with == "scoutid" else set()


def reaches_others(member: Member, members: MemberList) -> bool:
    return bool(stations_led(member.member_no))


async def menu(viewer: Member, members: MemberList) -> MenuEntry:
    return MenuEntry(path="/stations", label="Stationer")


# ---- For everyone signed in ----


class StationInfo(BaseModel):
    name: str
    place: str


class Visit(BaseModel):
    starts: str
    station: StationInfo


class Programme(BaseModel):
    stations: list[StationInfo]
    rounds: list[str]
    # The viewer's own village and where it goes. None for someone who lives in none.
    village: str | None
    visits: list[Visit]
    # Whether there is a list of arrivals for the viewer to open.
    leads_a_station: bool


# Asking for the viewer is what requires someone to be signed in.
@router.get("")
async def programme(viewer: Viewer, database: Database, access_log: AccessLog) -> Programme:
    found = person(viewer.member_no)
    if found:
        # The answer says where they live or what they do at the camp. The stations themselves are about nobody.
        async with database.connection() as db:
            await access_log.record(
                db, viewer=viewer, action="read", module="stations", subjects=[viewer.member_no]
            )
    village = found.village if found else None
    visits = [(starts, station_of(village, turn)) for turn, starts in enumerate(ROUNDS)] if village else []
    return Programme(
        stations=[StationInfo(name=station.name, place=station.place) for station in STATIONS],
        rounds=ROUNDS,
        village=village,
        visits=[
            Visit(starts=starts, station=StationInfo(name=station.name, place=station.place))
            for starts, station in visits
        ],
        leads_a_station=bool(may_open(viewer)),
    )


# ---- For those who lead a station ----


class Participant(BaseModel):
    member_no: int
    name: str
    group: str
    here: bool


class Arrivals(BaseModel):
    """One village at one station."""

    turn: int
    station: str
    leader: str
    village: str
    participants: list[Participant]


def leader_of(station: str) -> Person:
    return next(person for person in PEOPLE if person.leads == station)


@router.get("/arrivals")
async def read_arrivals(viewer: Viewer, database: Database, access_log: AccessLog) -> list[Arrivals]:
    """Every round at the stations the viewer may open."""
    led = may_open(viewer)
    if not led:
        raise HTTPException(404)
    async with database.connection() as db:
        here = set(await (await db.execute("SELECT turn, member_no FROM stations_arrival")).fetchall())
        arrivals = [
            Arrivals(
                turn=turn,
                station=station.name,
                leader=leader_of(station.name).name,
                village=village,
                participants=[
                    Participant(
                        member_no=person.member_no,
                        name=person.name,
                        group=person.group,
                        here=(turn, person.member_no) in here,
                    )
                    for person in PEOPLE
                    if person.village == village
                ],
            )
            for turn in range(len(ROUNDS))
            for village in VILLAGES
            if (station := station_of(village, turn)).name in led
        ]
        # On the same connection as the read, so that nothing is handed out unrecorded. Each person once.
        subjects = {participant.member_no for visit in arrivals for participant in visit.participants}
        # A leader who is not a scout has no number to record them by.
        subjects |= {number for visit in arrivals if (number := leader_of(visit.station).member_no)}
        await access_log.record(db, viewer=viewer, action="read", module="stations", subjects=sorted(subjects))
        return arrivals


class Arrival(BaseModel):
    here: bool


@router.put("/arrivals/{turn}/{member_no}", status_code=204)
async def change_arrival(
    turn: int, member_no: int, arrival: Arrival, viewer: Viewer, database: Database, access_log: AccessLog
) -> None:
    participant = person(member_no)
    # The same answer whether there is no such participant or they are at someone else's station.
    if (
        participant is None
        or participant.village is None
        or turn not in range(len(ROUNDS))
        or station_of(participant.village, turn).name not in may_open(viewer)
    ):
        raise HTTPException(404)
    async with database.connection() as db:
        if arrival.here:
            await db.execute(
                "INSERT INTO stations_arrival (turn, member_no) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (turn, member_no),
            )
        else:
            await db.execute("DELETE FROM stations_arrival WHERE turn = %s AND member_no = %s", (turn, member_no))
        await access_log.record(db, viewer=viewer, action="change", module="stations", subjects=[member_no])


module = Module(
    name="stations",
    router=router,
    menu=menu,
    migrations=Path(__file__).parent / "migrations",
    reaches_others=reaches_others,
)
