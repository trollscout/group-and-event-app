"""The made-up scout group the tests and the demo use. Nobody here exists, and an
app for real members never sees them.

A person is (member number, first name, last name, troop id, {troop id: [role ids]}).
Role ids are Scoutnet's: 2 avdelningsledare, 3 ledare, 4 vice, 5 assisterande, 96 medlemsregistrerare.
"""

GROUP = 1
TROOPS = {101: "Bävrarna", 102: "Uggleflocken", 103: "Vargflocken", 104: "Ledare"}

PEOPLE = [
    (9001, "Lina", "Ledarsson", 101, {101: ["2"]}),
    (9002, "Omar", "Skogsmo", 102, {102: ["2"], 103: ["4"]}),
    (9003, "Petra", "Papper", 101, {101: ["96"]}),
    (9004, "Ravi", "Rover", 103, {101: ["3"]}),
    (9005, "Ines", "Teknik", None, {}),
    (9006, "Asta", "Hjälpsam", 103, {103: ["5"]}),
    (9007, "Kaj", "Lägerstedt", 104, {}),
    (9008, "Mila", "Grytnäs", 104, {}),
    (9011, "Alva", "Ek", 101, {}),
    (9012, "Bo", "Gran", 101, {}),
    (9013, "Cleo", "Asp", 101, {}),
    (9021, "Disa", "Lönn", 102, {}),
    (9022, "Elis", "Björk", 102, {}),
    (9031, "Femi", "Tall", 103, {}),
    (9041, "Gull-Britt", "Utan Avdelning", None, {}),
]

# On the waiting list, so they have no troop and no roles.
WAITING = [(9051, "Hugo", "Väntar", None, {})]

# {member number: {group id: {role id: role key}}}. Petra's roles are in another group and must not count here.
GROUP_ROLES = {
    9005: {GROUP: {136: "it_manager"}},
    9003: {2: {136: "it_manager", 267: "group_camp_leader"}},
    9007: {GROUP: {267: "group_camp_leader"}},
    9008: {GROUP: {281: "group_camp_committee"}},
}

# Has a ScoutID but belongs to another group, so they can sign in there and must be refused here.
OUTSIDER = (9999, "Ture", "Främling", None, {})


def personal_number(born: str, serial: str) -> str:
    """Scoutnet's form, YYYYMMDD-NNNN, with a check digit that is wrong on purpose so that no real person
    has the number. The app does not check it.
    """
    digits = born.replace("-", "")[2:] + serial
    total = sum(sum(divmod(int(digit) * (2 - i % 2), 10)) for i, digit in enumerate(digits))
    return f"{born.replace('-', '')}-{serial}{(-total + 1) % 10}"


# {member number: (birth date, serial, own address, guardian 1, guardian 2, alternative address)}.
# Every address is at example.org, which cannot receive mail. The cases:
# - Alva's own address is her mother's, as is common for children.
# - Bo has no address of his own.
# - Cleo was born on 29 February.
# - Disa and Elis are siblings with a guardian in common.
# - Ravi is over 18 and still has a guardian address, as many young leaders do.
# - Asta is under 18 and an assisterande ledare.
# - Hugo is on the waiting list, and only his guardian has an address.
PERSONAL = {
    9001: ("1985-03-12", "123", "lina.ledarsson@example.org", None, None, None),
    9002: ("1979-11-02", "234", "omar.skogsmo@example.org", None, None, None),
    9003: ("1990-06-30", "345", "petra.papper@example.org", None, None, None),
    9004: ("2006-08-19", "456", "ravi.rover@example.org", "rani.rover@example.org", None, None),
    9005: ("1988-01-25", "567", "ines.teknik@example.org", None, None, None),
    9006: ("2010-04-04", "678", "asta.hjalpsam@example.org", "hedda.hjalpsam@example.org", None, None),
    9007: ("1983-02-14", "681", "kaj.lagerstedt@example.org", None, None, None),
    9008: ("1992-08-08", "792", "mila.grytnas@example.org", None, None, None),
    9011: (
        "2015-05-17",
        "789",
        "maria.ek@example.org",
        "maria.ek@example.org",
        "johan.ek@example.org",
        "mormor.ek@example.org",
    ),
    9012: ("2015-09-09", "891", None, "gun.gran@example.org", None, None),
    9013: ("2016-02-29", "912", None, "sam.asp@example.org", "kim.asp@example.org", None),
    9021: ("2013-07-07", "135", None, "kim.lonn-bjork@example.org", None, None),
    9022: ("2014-10-10", "246", None, "kim.lonn-bjork@example.org", "alex.bjork@example.org", None),
    9031: ("2012-12-01", "357", "femi.tall@example.org", "noa.tall@example.org", None, None),
    9041: ("1950-05-05", "468", "gullbritt@example.org", None, None, None),
    9051: ("2018-03-03", "579", None, "vera.vantar@example.org", None, None),
}


def member_list(*, waiting: bool = False) -> dict:
    """The made-up group in the shape of Scoutnet's `/api/group/memberlist`, quirks included. With `waiting`,
    only those on the waiting list, as with `?waiting=1`.
    """

    def field(value, raw=None):
        return {"value": value, "raw_value": str(value if raw is None else raw)}

    data = {}
    for number, first, last, troop, leads in WAITING if waiting else PEOPLE:
        roles = {"troop": {str(t): {r: {"role_id": r} for r in held} for t, held in leads.items()}}
        if number in GROUP_ROLES:
            roles["group"] = {
                str(group): {str(r): {"role_id": r, "role_key": key} for r, key in held.items()}
                for group, held in GROUP_ROLES[number].items()
            }
        data[str(number)] = {
            "member_no": field(str(number)),
            "first_name": field(first),
            "last_name": field(last),
            # Scoutnet writes an empty object as [].
            "roles": {"value": {level: held for level, held in roles.items() if held} or []},
        }
        if troop:
            data[str(number)]["unit"] = field(TROOPS[troop], troop)
        born, serial, *addresses = PERSONAL[number]
        data[str(number)] |= {"ssno": field(personal_number(born, serial)), "date_of_birth": field(born)}
        keys = ("email", "contact_email_mum", "contact_email_dad", "contact_alt_email")
        data[str(number)] |= {key: field(address) for key, address in zip(keys, addresses, strict=True) if address}
    return {"data": data, "labels": {}}
