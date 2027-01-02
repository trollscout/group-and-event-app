"""The made-up project in Scoutnet the tests use: Distriktslägret, with people from three scout groups. Nobody here
exists.

It has two forms, as a real event can: one for participants and one for those who lead. This file is also the
`people.py` of a made-up app for it, which is why `QUESTIONS` and `roles` are here.
"""

from copy import deepcopy

from core.server import Registration, slug

# ---- What an app's people.py holds ----

QUESTIONS = {
    "village": "1002",
    "patrol": "1003",
    "diet": "1004",
    "duty": "2001",
    "leads": "2002",
    "function": "2003",
}


def roles(registration: Registration) -> set[str]:
    if "42" in registration.chosen["duty"]:  # Byledare
        return {f"leader:{slug(registration.answers['leads'])}"}
    if "43" in registration.chosen["duty"]:  # Lägerledning
        function, _, task = (registration.answers["function"] or "").partition("|")
        return {"management", f"management:{slug(function)}:{slug(task)}"}
    return set()


# ---- What Scoutnet holds ----


def _choice(question: str, **options: str) -> dict:
    """`options` are the choices' texts by their ids, written as `c42` since a name cannot start with a digit."""
    choices = {name[1:]: {"value": int(name[1:]), "option": text} for name, text in options.items()}
    return {"question": question, "type": "choice", "choices": choices}


def _text(question: str) -> dict:
    return {"question": question, "type": "text", "choices": []}


FORMS = {
    "1": {
        "1002": _choice("By", c21="Norrbyn", c22="Söderbyn"),
        "1003": _text("Patrull"),
        "1004": _choice("Specialkost", c31="Vegetarian", c32="Laktosfritt"),
        # people.py does not name this one, so the answer must never be found anywhere in the app.
        "1005": _text("Sjukdomar"),
    },
    "2": {
        "2001": _choice("Uppdrag", c42="Byledare", c43="Lägerledning"),
        "2002": _choice("Leder by", c21="Norrbyn", c22="Söderbyn"),
        # Only the project's administrators see and edit this one.
        "2003": _text("Funktion"),
    },
}
UNASKED = "Låtsassjuka"

# (member number, first name, last name, scout group, birth date, answers). The cases:
# - Moa's patrol is linked to her profile, which Scoutnet writes as JSON in a text.
# - Sixten was shown the question about his village and left it alone, which Scoutnet writes as "1".
# - Nils answered nothing, and belongs to no scout group. Scoutnet writes both as [].
# - Omar leads, but nobody has said which village.
# - Kaj has a function and a task, and Ines only a function.
TAKING_PART = [
    (9999, "Ture", "Främling", "Exempelkåren", "1990-02-03", {"2001": "42", "2002": "21"}),
    (9002, "Omar", "Skogsmo", "Testkåren", "1979-11-02", {"2001": "42", "2002": None}),
    (9007, "Kaj", "Lägerstedt", "Testkåren", "1983-02-14", {"2001": "43", "2003": "Stab | Mat & Hälsa"}),
    (9005, "Ines", "Teknik", "Testkåren", "1988-01-25", {"2001": "43", "2003": "IT"}),
    (
        9101,
        "Moa",
        "Påhittad",
        "Exempelkåren",
        "2013-04-05",
        {"1002": "21", "1003": '{"linked_id": 7, "value": "Örnarna"}', "1004": ["31", "32"], "1005": UNASKED},
    ),
    (9201, "Sixten", "Låtsas", "Påhittskåren", "2012-06-07", {"1002": "1", "1003": "", "1004": []}),
    (9102, "Ebba", "Fiktiv", "Exempelkåren", "2014-08-09", {"1002": "22", "1003": "Falkarna"}),
    (9202, "Nils", "Provdal", None, "2013-10-11", []),
]
NOT_CONFIRMED = (9204, "Liv", "Uddén", "Påhittskåren", "2012-12-13", {"2001": "43"})
CANCELLED = (9205, "Otto", "Skiss", "Påhittskåren", "2011-01-15", {"2001": "43"})
# What ScoutID says about those with a role of Scoutnet's own on a project. This one is number 1. Neither has a
# registration, and Rut's role is on project 10.
SCOUTID_CLAIMS = {
    9301: {
        "given_name": "Siri",
        "family_name": "Skenberg",
        "birthdate": "1975-05-06",
        "project_roles": ["1:project_admin", "10:leader"],
    },
    9302: {
        "given_name": "Rut",
        "family_name": "Attrapp",
        "birthdate": "1971-09-08",
        "project_roles": ["10:project_admin"],
    },
}
GROUPS = {"Testkåren": 1, "Exempelkåren": 2, "Påhittskåren": 3}


def participant(number, first, last, group, born, answers, *, confirmed=True, cancelled=False) -> dict:
    """One person, in the shape of Scoutnet's answer."""
    return {
        # Scoutnet writes the number as a number for some and as a text for others.
        "member_no": str(number) if number % 2 else number,
        "first_name": first,
        "last_name": last,
        "date_of_birth": born,
        # Only the last four digits, and wrong on purpose.
        "ssno": "0000",
        "primary_email": f"{first.lower()}@example.org",
        "confirmed": confirmed,
        "cancelled": cancelled,
        "fee_id": 5 if "2001" in answers else 6,
        "primary_membership_info": {"group_id": GROUPS[group], "group_name": group} if group else [],
        "contact_info": {"1": "0700000000"},
        # A copy, so that a test can change what it got.
        "questions": deepcopy(answers),
    }


def participants() -> dict:
    """Scoutnet's `/api/project/get/participants`."""
    everyone = [participant(*person) for person in TAKING_PART]
    everyone.append(participant(*NOT_CONFIRMED, confirmed=False))
    everyone.append(participant(*CANCELLED, cancelled=True))
    return {
        "participants": {str(person["member_no"]): person for person in everyone},
        "labels": {"project_fee": {"5": "Ledare", "6": "Deltagare"}, "contact_type": {"1": "Mobil"}},
    }


def questions(form_id: str | None = None) -> dict:
    """Scoutnet's `/api/project/get/questions`: which forms there are, or one of them."""
    if form_id is None:
        return {"forms": {number: {"id": int(number), "title": f"Formulär {number}"} for number in FORMS}}
    return {"form": {"id": int(form_id)}, "questions": FORMS[form_id], "tabs": [], "sections": []}
