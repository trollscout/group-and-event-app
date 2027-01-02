# Project brief

Status: draft, 2027-01-01. [How it is built](architecture.md) says what exists so far.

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
- An app's people come from one scout group's member list, or from one project in Scoutnet for an event. Never both in the same app (2027-01-01).
- Modules run in the app's own page, not in iframes.
- The user interface builds on Campfire's: a small set of components with its names and look, which a module is put together from (2026-12-24).
- The code lives in the `trollscout` GitHub organization. A move to Scouterna's organization is considered when the architecture is stable.
- There is no fixed timeline. What to build next is decided as the work goes along (2026-12-15).

## Who can log in

To a scout group's app:

| Who                           | How                                                                                  |
| ----------------------------- | ------------------------------------------------------------------------------------ |
| Member, any age               | ScoutID, or a one-time link sent to their own primary address in Scoutnet            |
| Guardian of a member under 18 | A one-time link sent to a guardian address in Scoutnet, which signs in as the member |
| Leader, to see anyone else    | ScoutID                                                                              |

A group can choose to let those on its waiting list in Scoutnet log in too, in the same ways as members (2026-12-23).

A link signs in as one member, so a guardian with several children signs in once for each. The app does not tell a guardian from the member. Email sign-in can be turned off for a group. The details are in [Signing in by email](email-login.md).

To an event's app (2027-01-01):

| Who                                                                                                                   | How     |
| --------------------------------------------------------------------------------------------------------------------- | ------- |
| Anyone whose registration on the project is confirmed, and not cancelled                                              | ScoutID |
| Anyone who holds a role on the project in Scoutnet, such as `project_admin`, also without a registration (2027-01-02) | ScoutID |

It does not matter which scout group they belong to. Nobody else gets in, and being a leader at home gives nothing at the event.

A role on the project only lets someone in. It shows them nothing about others until the app's own brief says what it opens.

## Roles and access

The core says who someone is, and which roles they have. In a scout group's app Scoutnet gives the roles. Each module decides what a role lets someone see, and its app writes that down.

In an event's app, the app itself makes roles of what people's registrations say, since no two events have the same (2027-01-01). Roles that open anything about others should come from a question that only the project's administrators can see and edit. So **whoever administers the project decides who sees what**, also those who were made administrators to handle payments. The roles do not end by themselves after the event. A module can have an end date, and the app should be shut down when it is no longer needed.

Scoutnet's own roles on the project come from ScoutID when someone signs in, and only for that person. The app cannot list who holds them. One that is taken away in Scoutnet works here until the session ends, at most 12 hours, plus the up to one hour that ScoutID's data may be old. That must be shortened before such a role opens anything about others.

A project's key opens every answer there is, health included. The app names the questions it uses, and the core drops the other answers as they are read (2027-01-01). Modules can read the named ones, so an app names no more than it needs, and its brief says who may see them.

Reaching anyone's information but one's own requires a ScoutID sign-in, so someone signed in by email has no roles.

A test version can have `ALLOW_IMPERSONATION` on. Those who have one of the `IMPERSONATOR_ROLES` in the group, such as IT-ansvarig, or at the event, can then become any other member, and see and change what that person can. That is why a test version must never hold real health information. The app refuses to start with it on when `DEMO` is off.

## Design rules

- **One model for troops and events:** a set of participants, a set of leaders and a time period. A person can be a leader in one and a participant in another.
- **The back-end decides who sees what.** The front-end shows what it is given and holds no access rules of its own.
- **What is sensitive is encrypted by the app**, so it is not readable in the database or its backups.
- **Each app decides what its modules record in the access log** (2026-12-28), and its own project brief says what: both reads and changes, only changes, or nothing. The more sensitive the information, the more reason to record who reads it. The log says who and when, never what the information was. An app can turn it off (`ACCESS_LOG`).
- **No real personal data** in the repository, in tests or in anything an AI agent reads. Tests use made-up members. A running app, in development too, uses real members from ScoutID and Scoutnet (decided 2026-12-15). Only [the demo](https://github.com/trollscout/group-and-event-app-demo) runs with made-up people (2026-12-25). A test version keeps `DEMO` on so that it mails only chosen addresses.
- **Contributing never requires a paid AI tool.**

## Open questions

1. What an event's app still lacks:
   - **What Scoutnet's own roles on a project open**, such as `project_admin`, `api_admin` and `leader`. They let someone in (2027-01-02), and no more.
   - **Sign-in by email.** A project has each person's own address, but no certain address to a guardian. An address typed in a registration is weaker proof than one in the member list.
   - **Someone who is no member does not exist**, such as a helper in the kitchen. The access log cannot say that someone read about them either, since it knows people by member number.
   - **Giving roles in the app.** They are changed in Scoutnet, and take up to 15 minutes to reach the app.
   - **The demo** still keeps its camp's people in a file of its own, and should move to a made-up project.
