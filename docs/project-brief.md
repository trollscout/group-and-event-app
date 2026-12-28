# Project brief

Status: draft, 2026-12-24. [How it is built](architecture.md) says what exists so far.

## What it is

The common core of apps for scout groups and events. A group or an event builds its own app on it, from modules made for its own needs. No single version is meant to suit everyone.

It began as Trollbäckens Scoutkår's app for food and health information. That is now a module in the group's own app, where who may see the answers is decided too.

## Goals

1. **Useful:** people have the right information when they need it, also without mobile coverage.
2. **Safe:** nobody sees more than they need, and an access log can say who read or changed what is sensitive.
3. **Maintainable by others:** a new developer can run it in 15 minutes, and a volunteer without special skills in user interfaces can build a module.

## Decided

- The core is called `group-and-event-app` and has the MIT license. One team looks after it, and each app's own team after that app (2026-12-24).
- Modules are copied and changed between apps, not shared (2026-12-24).
- The core's repository holds the core and what an app needs to build on it. What demonstrates something is in a repository of its own, `group-and-event-app-demo` (2026-12-25).
- Each app runs its own instance, with its own database, or its own schema in a database that a group's apps share (2026-12-25).
- Modules run in the app's own page, not in iframes.
- The user interface builds on Campfire's: a small set of components with its names and look, which a module is put together from (2026-12-24).
- The code lives in the `trollscout` GitHub organization. A move to Scouterna's organization is considered when the architecture is stable.
- There is no fixed timeline. What to build next is decided as the work goes along (2026-12-15).

## Who can log in

| Who                           | How                                                                                  |
| ----------------------------- | ------------------------------------------------------------------------------------ |
| Member, any age               | ScoutID, or a one-time link sent to their own primary address in Scoutnet            |
| Guardian of a member under 18 | A one-time link sent to a guardian address in Scoutnet, which signs in as the member |
| Leader, to see anyone else    | ScoutID                                                                              |

A group can choose to let those on its waiting list in Scoutnet log in too, in the same ways as members (2026-12-23).

A link signs in as one member, so a guardian with several children signs in once for each. The app does not tell a guardian from the member. Email sign-in can be turned off for a group. The details are in [Signing in by email](email-login.md).

## Roles and access

The core says who someone is, and which roles Scoutnet gives them. Each module decides what a role lets someone see, and its app writes that down.

Reaching anyone's information but one's own requires a ScoutID sign-in, so someone signed in by email has no roles.

A test version can have `ALLOW_IMPERSONATION` on. Those who have one of the `IMPERSONATOR_ROLES` in the group, such as IT-ansvarig, can then become any other member, and see and change what that person can. That is why a test version must never hold real health information. The app refuses to start with it on when `DEMO` is off.

## Design rules

- **One model for troops and events:** a set of participants, a set of leaders and a time period. A person can be a leader in one and a participant in another.
- **The back-end decides who sees what.** The front-end shows what it is given and holds no access rules of its own.
- **What is sensitive is encrypted by the app**, so it is not readable in the database or its backups.
- **Each app decides what its modules record in the access log** (2026-12-28), and its own project brief says what: both reads and changes, only changes, or nothing. The more sensitive the information, the more reason to record who reads it. The log says who and when, never what the information was. An app can turn it off (`ACCESS_LOG`).
- **No real personal data** in the repository, in tests or in anything an AI agent reads. Tests use made-up members. A running app, in development too, uses real members from ScoutID and Scoutnet (decided 2026-12-15). Only [the demo](https://github.com/trollscout/group-and-event-app-demo) runs with made-up people (2026-12-25). A test version keeps `DEMO` on so that it mails only chosen addresses.
- **Contributing never requires a paid AI tool.**

## Open questions

1. How does the core learn about people and roles that do not come from one group in Scoutnet, as at an event? [The demo](https://github.com/trollscout/group-and-event-app-demo), an app for a made-up camp, shows what is missing:
   - **People from several groups cannot sign in.** The core reads one group's member list and refuses everyone else, and guardians only get a link if their child is on it.
   - **Someone who is no member does not exist**, such as a helper in the kitchen. The access log cannot say that someone read about them either, since it knows people by member number.
   - **An event's own roles and villages are unknown.** The module keeps them in a file. The core takes away Scoutnet's roles when someone signs in by email, but it cannot do so for these, so each module has to check it (`may_open` in the demo's `modules/stations/server.py`). One that forgets gives away more than it should.
   - **Two modules cannot share an event's people**, since no module may know another.
   - **The app as a whole has no beginning or end.**
   - **Some texts in the core fit only a scout group**, such as "avdelning" and "inte medlem i".
2. Should someone be able to belong to a troop without being a paying member? It might be useful later, for a troop's weekly meetings (2026-12-23). It would be a change in the core, which says who belongs to which troop. Today the core ignores any troop or role Scoutnet gives someone on the waiting list (`parse_members` in `core/server/members.py`), so that no leader reads their answers. Allowing it changes who may see what.
