# How it is built

One Python back-end (FastAPI, PostgreSQL) and one JavaScript front-end (React, TypeScript). This is the core. A scout group or an event builds an app of its own on it, in a repository of its own, and runs it with its own database, or its own schema in a shared one.

## The parts

```text
core/
  server/    sign-in (ScoutID and email), members, mail, encryption, access log, migrations
  web/       the page around the modules, the user interface (ui/), and the typed API client
  testing/   made-up members, stand-ins for ScoutID and Scoutnet, and a mail catcher, for tests and development
modules/
  <name>/
    server.py   the module's back-end: routes, access rules and menu
    forms/      its forms, if it asks questions
    migrations/ its database tables
    web/        the module's pages
    tests/
             here only `smoke`, for the core's own checks
web/         starts the core's front-end, and holds the types of the whole back-end
index.html   the page itself, with the app's name and what it is for
scripts/     pnpm dev, pnpm check and generate-api
config/      the settings of Vite, TypeScript and Biome
```

The core's back-end is a few files, each about one thing:

| File | What it holds |
|---|---|
| `core/server/__init__.py` | What a module may use, and what a module is (`Module`, `MenuEntry`) |
| `core/server/app.py` | Puts the core and the modules together: loading modules, the core's own routes, headers, serving the front-end |
| `core/server/config.py` | The settings, read from the environment |
| `core/server/members.py` | Who the members are and which roles they hold, and reading a scout group's member list |
| `core/server/project.py` | Reading an event's people from a project in Scoutnet instead |
| `core/server/auth.py` | Who is signed in: the session, ScoutID, the access log and impersonation |
| `core/server/email_login.py` | Signing in by a link sent by email, and sending mail |
| `core/server/storage.py` | The database, its migrations, and encryption |
| `core/server/forms.py` | The form definition language: reading a module's form, and checking answers against it |

A module's back-end is one file, `modules/<name>/server.py`, with its migrations, if it keeps anything in the database, in `modules/<name>/migrations/`.

A **module** is one feature, back-end and front-end together. The core knows no module, and no module knows another. A module uses only what `core/server/__init__.py` and `core/web/index.ts` offer. `tests/test_boundaries.py` fails when that is broken.

The core holds no module's rules either. It says who someone is and which roles they have, as Scoutnet or [the event's own `people.py`](#an-events-people) gives them. What a role lets someone see is for each module to decide. The tests under `tests/` run the core with no module at all, so the core cannot come to depend on one.

## The core as a package

The core can be installed from a Git tag of this repository by an app in a repository of its own, which holds that app's modules. [The demo](https://github.com/trollscout/group-and-event-app-demo) is a small one, and shows the files an app has. This repository runs as an app too, for `pnpm dev` and `pnpm check`. Its only module, `modules/smoke`, is there to check that a module is found by its folder. It shows nothing and is not installed with the core: what demonstrates something belongs in the demo.

- **Two halves, one version.** `pyproject.toml` makes `core.server` and `core.testing` a Python package. `package.json` offers `core/web` as source, with the settings and commands in `config/` and `scripts/`. An app names the same tag for both.
- **One dependency.** An app gets React, FastAPI, Vite, pytest and the rest through the core, in the versions the core is tested with.
- **Two settings an app must have.** `publicHoistPattern: ["*"]` in its `pnpm-workspace.yaml`, or the commands and the modules cannot find the tools and libraries that come through the core. The `[tool.ruff]` and `[tool.pytest.ini_options]` parts of the core's `pyproject.toml`, since those tools read only the app's own.
- **The current folder is the app.** The core looks there for `modules/`, `dist/`, `index.html`, `web/` and the logo, `logo.png` or `.svg`, `.jpg`, `.jpeg` or `.webp`, and so do the commands `app-dev`, `app-check` and `app-generate-api`.
- **An app can have a development database of its own.** `[tool.group-and-event-app.database]` in its `pyproject.toml` names a `container` and a `port`, which `app-dev`, `app-check` and the tests use. The port in the app's `.env.example` and `.env` must be the same. Without it the app shares the core's container, on port 5433.
- **The app names itself in its `index.html`.** `<title>` is its name and `<meta name="description">` is what the sign-in page says it is for. The group's or event's own name is `GROUP_NAME`.
- **Two API descriptions.** `core/web/backend/` describes the core's own routes. `web/` describes them with the modules' routes, and `web/api.d.ts` gives those types to `api` from `@core`.

A module may depend on what `core/server/__init__.py` and `core/web/index.ts` offer, the form language, and the CSS classes the modules use. A version that breaks one of them says so, and what a module must do.

To change the core and an app's module together, run the core's own script from the app's folder: `../group-and-event-app/scripts/dev`. It uses that checkout instead of the installed core. The type check still uses the installed one, so release the core before the app's change.

## An event's people

An app for an event reads its people from a project in Scoutnet. It sets `SCOUTNET_PROJECT_ID` and the project's two keys instead of the group's, and has a file `people.py` beside its `index.html`:

```python
from core.server import Registration, slug

# The questions the app uses, by names of its own. Every other answer is dropped as it is read.
QUESTIONS = {"village": "1002", "patrol": "1003", "duty": "2001", "leads": "2002", "function": "2003"}


def roles(registration: Registration) -> set[str]:
    if "42" in registration.chosen["duty"]:  # Byledare
        return {f"leader:{slug(registration.answers['leads'])}"}
    if "43" in registration.chosen["duty"]:  # Lägerledning
        return {"management", f"management:{slug(registration.answers['function'])}"}
    return set()
```

`roles` is called for each person with what their registration says: the answers as text (`answers`), the ids of the choices they made (`chosen`), the fee and their own scout group. It gives the roles the event has, in words of its own. Go by a choice's id rather than its text, since someone may reword it. Put an answer through `slug` before it becomes a part of a role. Two names that differ only in accents, case or punctuation, such as Åby and Aby, become the same there, so go by the choices' ids if the event has such names.

A module then asks the core, as in a group's app:

- `viewer.has_role("management")` is true for that role and every one beneath it, such as `management:kitchen`.
- `viewer.has_role(f"leader:{slug(member.answers['village'])}")` is true for those who lead the village that `member` lives in. A role with an empty part is never given, so a leader without a village does not match a participant without one.
- `member.answers["patrol"]` is an answer. They can be sensitive, so a module treats them like anything else it keeps about someone.
- `member.home_group` is their own scout group. The troop and the roles from Scoutnet's member list are empty.

Those with a role of Scoutnet's own on the project, such as `project_admin`, get in also without a registration. ScoutID tells the app which roles the person has on its project when they sign in, in the claim `project_roles`. For the app to get it, add the scope `scoutnet-projects` as a _default_ scope on its client in ScoutID. The app does not ask for the scope, since ScoutID refuses every sign-in that asks for one the client lacks. Without the claim, only those registered get in.

- `viewer.project_roles` holds them, for the person who is signed in. `Member` does not have it, since the app cannot know it of anyone else.
- Someone who gets in this way is not in `members`, so `members.get(viewer.member_no)` is None. They have no roles from `people.py`, and every answer is None.

To see that the questions are the right ones, run `uv run python -m core.testing.check_project` in the app's folder. It asks the real project and prints how many have answered each question and how many have each kind of role, but no names and no answers.

An app's tests get the settings for a project from `with_project` in `core.testing.plugin`. The made-up project is in `core/testing/fakes/project.py`.

## Adding a module

1. Create `modules/<name>/server.py` with a `module`, and its tables, if it has any, in `modules/<name>/migrations/001_tables.sql`. Its routes answer under `/api/<name>`. The core has pages of its own, so a module cannot be called `more`, `profile`, `impersonation`, `email-link` or `ui`. Its `menu` gives the module's one menu entry, or None to hide it from the signed-in member. A module with more pages leads to them from its own page. If the app has decided that the module's reads or changes are recorded, its routes call `access_log.record`. If someone's roles let them reach others' information in the module, its `reaches_others` says so, and someone signed in by email is then told that ScoutID shows more.
2. Create `modules/<name>/web/index.tsx` with a default export of type `WebModule`. It holds the module's pages, each made with TanStack Router's `createRoute` under `rootRoute` from `@core`, and the icon for its menu entry. Build the pages from the components in `@core`, such as `Page`, `Card` and `Row`, so every module looks the same. `pnpm dev --ui` shows them all, with the code to copy. Put what a page fetches in `Loaded`, which says when it is on its way or failed. [`core/web/ui/README.md`](../core/web/ui/README.md) says how the styles fit together. A module can also bring a card for the start page, its `startCard`.
3. Add the name to `MODULES` in `.env`.
4. If the module asks questions, write them as a form in `modules/<name>/forms/`, as [Forms](forms.md) describes, and name the file as the module's `form`. Whoever changes the questions should not have to change the code, so the code must work with any questions. A route gets the form by asking for `Annotated[Form, module_form("<name>")]`. `FormFields` and `FormAnswers` from `@core` draw it, and `FormMarks` shows [what the form wants noticed](forms.md#marks).
5. Put the module's tests in `modules/<name>/tests/`. The core's tests in `tests/` run without any module.

Both halves are found by their place in the folder, so nothing else needs to know. A group leaves a module out by not naming it in `MODULES`.

## What someone sees

The front-end asks `/api/menu` what to show. The core asks each module's `menu` and leaves out the modules that answer with None. The front-end draws the menu from the answer, as a side menu on a wide screen and a tab bar on a phone. With a single entry a phone shows no tab bar, and the profile page leads back to the entry instead. With more than five, the bar shows four and "Mer", which leads to the rest. A page of a module that is not shown answers as an address that does not exist. This only decides what is shown: each route still decides access for itself.

The start page shows a card from each of those modules that has one, in the order of `MODULES`. With one card or none there is no start page, and the first module opens instead. The start page opens often, so a card leaves out what is recorded each time someone reads it, such as answers about health.

## Decisions

| Decision | Why |
|---|---|
| The core is separate from each group's or event's app, which has its own modules and builds its own image (2026-12-24) | No one version fits every group. One team looks after the core, and another the modules. Modules are copied and changed between apps, not shared |
| Modules in one codebase, not separate apps in iframes | Iframes on the same address would let any add-on read health information as the signed-in leader |
| Roles come from Scoutnet's member list, not from ScoutID's token | The token drops troop roles when it gets too large. A role removed in Scoutnet also takes effect within 15 minutes rather than at the next sign-in |
| The core passes roles on as they are, and each module decides what they allow | Modules need different things: one that tracks attendance may want assisterande ledare, the food and health module must not |
| An app's people come from a member list or from a project, never both (2027-01-01) | An event and a scout group are different apps. One source each keeps every rule about who someone is in one place |
| A role of Scoutnet's own on the project is kept in the session, with the person's name and birth date (2027-01-02) | It is known only from ScoutID at sign-in, and the core keeps no members in the database. So it works until the session ends, also if it is taken away in Scoutnet. That is fine while it only lets someone in. The cookie is signed but not encrypted, so whoever can read the browser's files can read it |
| An event's roles are made by the app's own `people.py`, as texts such as `management:kitchen` (2027-01-01) | No two events have the same roles or the same form. A few lines of Python can say any of it, and need no rule language and no sync to ScoutID. Modules are copied and not shared, so they need not work with both a group's roles and an event's |
| Only the answers that `people.py` names are kept, in memory and in the cache file (2027-01-01) | Scoutnet sends all of them at once, health included. What was dropped cannot be shown by mistake |
| One registration that cannot be read is left out. More than ten, or all of them, and the last reading is kept. So it is if most lack a birth date | One odd answer must not lock everyone out. Many at once have a cause in common, such as a changed form, and the old list is then better |
| The last member list is used for up to 24 hours if Scoutnet is down | Leaders need the information during a hike. Roles may be out of date that long |
| The waiting list is a list of its own in Scoutnet, read only if `SCOUTNET_WAITING_LIST` is on | Not every group wants information from those who have no place yet. They become members like any other here, but with no troop and no roles. If either list cannot be read, the last reading of both is kept |
| Members are not stored in our database | There is no second copy of personal data to keep correct and delete |
| The core offers encryption with a key only the app has (`Encryption`) | Whoever can read the database or its backups cannot read what a module encrypts. Losing the key loses it. A new key is added in front of the old one, and nothing encrypts the old answers again yet, so removing the old key loses them too |
| The session is a signed cookie for 12 hours | Nothing to store or clean up. The cost is that one session cannot be ended from the server. Changing `SESSION_SECRET` ends all of them |
| The app always uses the real ScoutID and the group's real member list, development included | There is no bypass or made-up member to leave switched on, and what a developer sees is what members will see. The one exception is an app with an `example.py` of its own, as the demo has, started with `app-dev --example` (2026-12-25): nobody is on a made-up camp's list, and a volunteer without keys can start it. That file hands the stand-ins to the application, so no setting can turn them on, and an app without the file refuses to start so. The tests use stand-ins in `core/testing/fakes` that speak the same protocols, so they run the same sign-in code |
| Development can keep the member list in a file (`SCOUTNET_CACHE_FILE`) | A restart then does not ask Scoutnet again. The file holds personal data, so git ignores it and only its owner may read it. The app refuses it unless `DEMO` is on |
| In a test version those with a chosen role in the group can become another member (`core/server/auth.py`) | It is the quickest way to see what each person sees. The app refuses to start with it unless `DEMO` is on. Without a role, every scout who signed in could see the names of the whole group. The role is checked on every request, for the person really signed in. The access log records who switched to whom, and what follows is logged as the other member |
| Members can sign in by a link sent to their own address, or a guardian's while under 18 (`core/server/email_login.py`) | ScoutID is hard for guardians, and allows one address per member. [Signing in by email](email-login.md) has the rules and the details |
| Signing in leads back to the page one was on (2026-12-25). `/auth/login?to=` and the mailed link carry its address | A group can publish a link straight to a module. The address is only ever put after the app's own, so a link cannot lead to another site by way of the sign-in |
| Signed in by email, a member has no roles | Seeing others requires ScoutID. Roles are what give access to others, so taking them away keeps every module's rules right without each module checking |
| The access log is on unless a group turns it off (`ACCESS_LOG`) | Each group decides whether it keeps the log. Modules call `access_log.record` either way, and the core drops it when the log is off, so no module needs to know |
| Each module calls `access_log.record` itself, for what its app has decided to record | The core does not know what a module keeps or how sensitive it is. It records only one thing of its own: that someone becomes another member in a test version |
| The access log records how the actor signed in, and for email which address field, never the address | It answers "which guardian read this" without copying addresses into a log that is kept long |
| Mail goes through an SMTP relay, with Python's own `smtplib`, after the page has answered | No new dependency. The answer comes as quickly whether or not anything matched. Nothing is queued, so a lost mail is asked for again |
| While `DEMO` is on, mail goes only to `DEMO_MAIL_TO` | A test version that reads the real member list cannot mail real guardians |
| Plain SQL, in queries and in numbered migration files | There are few tables, and nobody needs to learn an ORM. Each module carries its own files |
| An app's tables are in a PostgreSQL schema of its own where it shares a database (`DATABASE_SCHEMA`, 2026-12-25) | A group can have one database for several apps. The core points every connection at the schema, so no query or migration names it, and a module cannot reach another app's table by leaving something out. A prefix on every table would have to be written into all of them. A schema keeps names apart, not readers: apps that sign in to the database as the same role can read each other's tables |
| The front-end's types are generated from the back-end | A changed route breaks the build instead of the app |
| The front-end routes with TanStack Router | It is what Campfire and the J26 app use, so a volunteer from either feels at home, and it comes from the same makers as TanStack Query. A page's parameters are typed from its route. Links between modules are not checked, because the core finds the modules by their folder |
| The look and the components are adapted from Campfire, in Scouterna's colors | Campfire is a Scouterna app that works well on a phone, and a member who knows one knows the other. The colors and the typefaces follow Scouterna's graphic guide. Plain CSS in layers, with no framework, as in Campfire |
| The fonts, Inter and Season Mix, are loaded from Scouterna's CDN (`cdn.scouterna.net`) | It is there for scout groups' sites and apps, and Season Mix may not be copied. The Content-Security-Policy allows that address and no other. The browser then asks Scouterna's CDN for the fonts, so it sees the member's address |
| A group's logo is `logo.png` or the like, beside the app's `index.html`, served at `/api/logo` | The core belongs to no group. A file with a fixed name needs no setting |
| Forms are YAML files, in a language of our own ([Forms](forms.md)) | A developer adds a question without writing a page, and every form looks and behaves the same. A form builder can write the same files one day. The language has a version and a JSON Schema, and the app checks a form when it starts |
| The form and the logo are files in the app, built into its image (2026-12-24) | Each app has its own repository and image, so the checks test the form that will run. The cost is that a changed question needs a new image |
| The back-end checks every answer against the form. The front-end's checks only help | A request can be made without the page. The back-end also drops answers to questions that are not shown |
| A form file says nothing about who may see what | Access stays in each module's code, beside its other rules, and can be given by section id. The rules then stay the same whatever form a group uses. Once access is given by section, moving a question to another section does change who reads it |
| Each module's back-end decides whether someone sees the module. A module has one menu entry | Someone who cannot use a module should not meet it. One entry each keeps the menu short enough for a phone's tab bar. The decision sits next to the module's access rules, and the front-end knows no rules. One request answers for all modules. `menu` is async because events will need the database to answer. The database is handed to it when that is built |

When one of these changes, change the table in the same commit.

## Not built yet

Offline use, a page for reading the access log, and [what an event's app still lacks](project-brief.md#open-questions).
