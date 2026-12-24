# Project brief

Status: draft, 2026-12-12. [How it is built](architecture.md) says what exists so far.

## What it is

A web app where a scout group collects health information about its members, and where the leaders who need it can read it at meetings, hikes and camps.

It starts with one scout group, Trollbäckens Scoutkår. It is built so that other groups can run it too, and so that it can be extended with functions other than health information.

## Goals

1. **Useful:** leaders have the right information when they need it, also without mobile coverage.
2. **Safe:** nobody sees more than they need, and every read is logged unless the group turns the log off.
3. **Maintainable by others:** a new developer can run it in 15 minutes, and more than one person can deploy it.

## Decided

- Python back-end and JavaScript front-end in one repository.
- The app is built from modules in one codebase, not iframes. Food and health information is the first module.
- Each scout group runs its own instance, with its own database.
- The core is called `group-and-event-app` and has the MIT license. Trollbäcken's own app, with its modules and settings, is called `trollapp` (2026-12-24).
- Each group or event has an app of its own, built on the core in a repository of its own. Modules are copied and changed between them, not shared (2026-12-24).
- The code lives in the `trollscout` GitHub organization. A move to Scouterna's organization is considered when the architecture is stable.
- Answers are deleted 3 months after the member disappears from Scoutnet's member list (2026-12-15). Only a list Scoutnet actually delivered counts, so an outage does not start the clock. Backups keep deleted answers for another 90 days.
- No real health information is entered before the board has approved purpose, consent text, access and retention.
- Food and health are one module with one form (2026-12-17). Every member answers the food questions, which leaders use at ordinary meetings. The health questions are answered only when the member is asked to, such as when they enrol for a camp; many members never go on one. At a camp every leader looks after every scout, so all of them read about all participants. Short hikes do not need the health questions.
- Answers belong to the member and stay until the member or a guardian changes or clears them, or until the deletion above (2026-12-17). Health answers are not cleared after a camp. When a scout moves to another troop, the new leaders see the answers without anyone collecting them again.
- There is no fixed timeline. What to build next is decided as the work goes along (2026-12-15).

## Who can log in

| Who                           | How                                                                                  |
| ----------------------------- | ------------------------------------------------------------------------------------ |
| Member, any age               | ScoutID, or a one-time link sent to their own primary address in Scoutnet            |
| Guardian of a member under 18 | A one-time link sent to a guardian address in Scoutnet, which signs in as the member |
| Leader, to see anyone else    | ScoutID                                                                              |

A group can choose to let those on its waiting list in Scoutnet log in too, in the same ways as members (2026-12-23).

A link signs in as one member, so a guardian with several children signs in once for each. The app does not tell a guardian from the member. Email sign-in can be turned off for a group. The details are in [Signing in by email](email-login.md).

## Who sees and edits what

| Who                               | Health information                                                                        | When                                          |
| --------------------------------- | ----------------------------------------------------------------------------------------- | --------------------------------------------- |
| Guardians in Scoutnet             | Read and edit everything about their child, with equal rights, by signing in as the child | Until the child turns 18                      |
| The member                        | Read and edit everything about themselves                                                 | Always                                        |
| Troop leader                      | Read everything about the scouts in their troop                                           | While they are a leader of the troop          |
| Lägeransvarig                     | Read everything about the camp's participants                                             | From when the camp is created until 7 days after it ends |
| Lägerkommitté                     | Read the food section, allergies included, about the camp's participants                  | The same                                      |
| Every leader at a camp            | Read everything about those attending. Not built yet                                      | During the camp, plus a few days either side  |
| Group board, system administrator | See who has answered, never the answers                                                   | Always                                        |

Reading or changing anyone's information but one's own requires a ScoutID sign-in. A leader who signed in by email reaches only their own.

A test version can have `ALLOW_IMPERSONATION` on. Those who have one of the `IMPERSONATOR_ROLES` in the group, such as IT-ansvarig, can then become any other member, and see and change what that person can. That is why a test version must never hold real health information. The app refuses to start with it on when `DEMO` is off.

"Troop leader" means avdelningsledare, vice avdelningsledare or ledare. An assisterande ledare, of any age, reads only their own answers.

Leaders and assisterande ledare do not belong to the troop they lead, but to another one. Everyone over 25 who leads belongs to a troop called "Ledare", which has no leaders of its own. So nobody but themselves can read their answers, except the camp roles, when they are on a camp's list of participants.

Those on the waiting list, and their guardians, read and edit their own information as members do. They belong to no troop yet, so nobody else can read it until they are on a camp's list of participants.

Lägeransvarig and Lägerkommitté are roles in the group in Scoutnet, and whoever may hand out roles there decides who has them (2026-12-23). Lägeransvarig creates the camps, and says for each where its sign-up is: a Google sheet or a project in Scoutnet. The list of participants is read from there and cannot be edited in the app, so whoever can edit the sign-up decides whose answers the camp roles can read. Both see who on the list has not answered. Someone who is not on the list cannot be read through a camp.

Leaders are participants too. They fill in the same form as everyone else, but only food and allergies are expected of them.

## Design rules

- **One model for troops and events:** a set of participants, a set of leaders and a time period. A person can be a leader in one and a participant in another.
- **The form has sections**, at least "food and allergies" and "health". Access is given per section, which is what lets the kitchen see one and not the other. The health section says plainly that it is filled in only when asked to.
- **The back-end decides who sees what.** The front-end shows what it is given and holds no access rules of its own.
- **Health answers are encrypted by the app**, so they are not readable in the database or its backups.
- **Every read and change is logged**, with who and when, unless the group turns the log off (`ACCESS_LOG`).
- **No real personal data** in the repository, in tests or in anything an AI agent reads. Tests use made-up members. A running app, in development too, uses the group's real members from ScoutID and Scoutnet (decided 2026-12-15), and a test version keeps `DEMO` on so that it mails only chosen addresses.
- **One image for each app.** It holds the core and that app's modules. Until the modules have moved out of this repository, one image serves all groups.
- **Contributing never requires a paid AI tool.**

## Open questions

1. Can someone on the waiting list be registered on a project in Scoutnet? If not, a camp they can join needs a sheet.
2. Which troop goes first, and who is the second maintainer?
3. Do the troop numbers in Scoutnet's real member list match what the app expects? Signing in against the real list worked on 2026-12-14, and the leader roles were checked in it on 2026-12-15; the troop numbers have not been.
4. Should someone be able to belong to a troop without being a paying member? It might be useful later, for a troop's weekly meetings (2026-12-23). It would be a change in the core, which says who belongs to which troop, and has nothing to do with camps. Today the core ignores any troop or role Scoutnet gives someone on the waiting list (`parse_members` in `core/server/members.py`), so that no leader reads their answers. Allowing it changes who may see what.
