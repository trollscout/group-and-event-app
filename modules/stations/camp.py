"""Distriktslägret: who is there, where they live and what they do. All of it is made up.

A real event would not write its people in a file like this. The core knows only one scout group's members and
their roles in Scoutnet, so an event with people from several groups has to keep its own list until it can. What
an event lacks today is listed in docs/project-brief.md, under "Open questions".

The numbers and names of those from Testkåren are the same as in core/testing/fakes/people.py.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Station:
    name: str
    place: str


@dataclass(frozen=True)
class Person:
    name: str
    # None for a helper who is not a scout.
    group: str | None
    # Their number in Scoutnet, which is how they are known when they sign in.
    member_no: int | None
    # For a participant.
    village: str | None = None
    # For a station leader, the name of the station.
    leads: str | None = None
    camp_management: bool = False


STATIONS = [
    Station("Paddling", "Badbryggan"),
    Station("Klättring", "Norra berget"),
    Station("Matlagning över eld", "Eldplatsen"),
    Station("Spårning", "Skogsbrynet"),
]
ROUNDS = ["09.00", "10.30", "13.00", "14.30"]
VILLAGES = ["Norrbyn", "Söderbyn", "Västerbyn"]

PEOPLE = [
    Person("Kaj Lägerstedt", "Testkåren", 9007, camp_management=True),
    Person("Omar Skogsmo", "Testkåren", 9002, leads="Paddling"),
    Person("Ravi Rover", "Testkåren", 9004, leads="Klättring"),
    # Not a member of any group, so cannot sign in. The camp management ticks off those who come to this station.
    Person("Rut Kokström", None, None, leads="Matlagning över eld"),
    Person("Lina Ledarsson", "Testkåren", 9001, leads="Spårning"),
    Person("Alva Ek", "Testkåren", 9011, village="Norrbyn"),
    Person("Femi Tall", "Testkåren", 9031, village="Norrbyn"),
    Person("Moa Påhittad", "Exempelkåren", 9101, village="Norrbyn"),
    Person("Ture Främling", "Exempelkåren", 9999, village="Norrbyn"),
    Person("Sixten Låtsas", "Påhittskåren", 9201, village="Norrbyn"),
    Person("Bo Gran", "Testkåren", 9012, village="Söderbyn"),
    Person("Disa Lönn", "Testkåren", 9021, village="Söderbyn"),
    Person("Ebba Fiktiv", "Exempelkåren", 9102, village="Söderbyn"),
    Person("Nils Provdal", "Påhittskåren", 9202, village="Söderbyn"),
    Person("Saga Exempel", "Påhittskåren", 9203, village="Söderbyn"),
    Person("Cleo Asp", "Testkåren", 9013, village="Västerbyn"),
    Person("Elis Björk", "Testkåren", 9022, village="Västerbyn"),
    Person("Ivar Testberg", "Exempelkåren", 9103, village="Västerbyn"),
    Person("Liv Uddén", "Påhittskåren", 9204, village="Västerbyn"),
    Person("Otto Skiss", "Påhittskåren", 9205, village="Västerbyn"),
]


def station_of(village: str, turn: int) -> Station:
    """Where a village is in a round, the first being 0. They all move on one station each time."""
    return STATIONS[(VILLAGES.index(village) + turn) % len(STATIONS)]
