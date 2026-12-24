# How it is built

One Python back-end (FastAPI, PostgreSQL) and one JavaScript front-end (React, TypeScript), shipped together as one container image. Each scout group runs its own copy with its own database.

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
web/         starts the core's front-end, and holds the types of the whole back-end
index.html   the page itself, with the app's title
scripts/     pnpm dev, pnpm check and generate-api
config/      the settings of Vite, TypeScript, Biome and the container image, and the logo for development (group/)
```

The core's back-end is a few files, each about one thing:

| File | What it holds |
|---|---|
| `core/server/__init__.py` | What a module may use, and what a module is (`Module`, `MenuEntry`) |
| `core/server/app.py` | Puts the core and the modules together: loading modules, the core's own routes, headers, serving the front-end |
| `core/server/config.py` | The settings, read from the environment |
| `core/server/members.py` | Scoutnet's member list, and who holds which role |
| `core/server/camps.py` | The group's camps, and reading who takes part from a Google sheet or a project in Scoutnet |
| `core/server/auth.py` | Who is signed in: the session, ScoutID, the access log and impersonation |
| `core/server/email_login.py` | Signing in by a link sent by email, and sending mail |
| `core/server/storage.py` | The database, its migrations, and encryption |
| `core/server/forms.py` | The form definition language: reading a module's form, and checking answers against it |

A module's back-end is one file, `modules/<name>/server.py`, with its migrations, if it keeps anything in the database, in `modules/<name>/migrations/`.

A **module** is one feature, back-end and front-end together. The core knows no module, and no module knows another. A module uses only what `core/server/__init__.py` and `core/web/index.ts` offer. `tests/test_boundaries.py` fails when that is broken.

The first module is food and health information, `modules/food_health`. Its decisions are at the end of this document. The second, `modules/camps`, is where Lägeransvarig says which camps there are and where to read who takes part. The camps themselves are kept by the core, because any module may need them.

The core holds no module's rules either. It says who someone is and which roles Scoutnet gives them, as Scoutnet gives them. What a role lets someone see is for each module to decide. The tests under `tests/` run the core with no module at all, so the core cannot come to depend on one.

## The core as a package

The core can be installed from a Git tag of this repository by an app in a repository of its own, which holds that app's modules. This repository is itself such an app until its modules have moved out.

- **Two halves, one version.** `pyproject.toml` makes `core.server` and `core.testing` a Python package. `package.json` offers `core/web` as source, with the settings and commands in `config/` and `scripts/`. An app names the same tag for both.
- **One dependency.** An app gets React, FastAPI, Vite, pytest and the rest through the core, in the versions the core is tested with.
- **Two settings an app must have.** `publicHoistPattern: ["*"]` in its `pnpm-workspace.yaml`, or the commands and the modules cannot find the tools and libraries that come through the core. The `[tool.ruff]` and `[tool.pytest.ini_options]` parts of the core's `pyproject.toml`, since those tools read only the app's own.
- **The current folder is the app.** The core looks there for `modules/`, `dist/`, `index.html` and `web/`, and so do the commands `app-dev`, `app-check` and `app-generate-api`.
- **Two API descriptions.** `core/web/backend/` describes the core's own routes. `web/` describes them with the modules' routes, and `web/api.d.ts` gives those types to `api` from `@core`.

A module may depend on what `core/server/__init__.py` and `core/web/index.ts` offer, the form language, and the CSS classes the modules use. A version that breaks one of them says so, and what a module must do.

To change the core and an app's module together, run the core's own script from the app's folder: `../group-and-event-app/scripts/dev`. It uses that checkout instead of the installed core. The type check still uses the installed one, so release the core before the app's change.

## Adding a module

1. Create `modules/<name>/server.py` with a `module`, and its tables, if it has any, in `modules/<name>/migrations/001_tables.sql`. Its routes answer under `/api/<name>`. Its `menu` gives the module's one menu entry, or None to hide it from the signed-in member. A module with more pages leads to them from its own page. If someone's roles let them reach others' information in the module, its `reaches_others` says so, and someone signed in by email is then told that ScoutID shows more.
2. Create `modules/<name>/web/index.tsx` with a default export of type `WebModule`. It holds the module's pages, each made with TanStack Router's `createRoute` under `rootRoute` from `@core`, and the icon for its menu entry. Build the pages from the components in `@core`, such as `Page`, `Card` and `Row`, so every module looks the same. [`core/web/ui/README.md`](../core/web/ui/README.md) says how the styles fit together.
3. Add the name to `MODULES` in `.env`.
4. If the module asks questions, write them as a form in `modules/<name>/forms/`, as [Forms](forms.md) describes, and name the file as the module's `form`. It is an example: a group can replace it with its own, so the module's code must work with any questions. A route gets the form in use by asking for `Annotated[Form, module_form("<name>")]`. `FormFields` and `FormAnswers` from `@core` draw it.
5. Put the module's tests in `modules/<name>/tests/`. The core's tests in `tests/` run without any module.

Both halves are found by their place in the folder, so nothing else needs to know. A group leaves a module out by not naming it in `MODULES`.

## What someone sees

The front-end asks `/api/menu` what to show. The core asks each module's `menu` and leaves out the modules that answer with None. The front-end draws the menu from the answer, as a side menu on a wide screen and a tab bar on a phone. With a single entry a phone shows no tab bar, and the profile page leads back to the entry instead. A page of a module that is not shown answers as an address that does not exist. This only decides what is shown: each route still decides access for itself.

## What happens when a leader opens their troop

This is how the food and health module works.

1. The session cookie says which member number signed in, and how. ScoutID, or a link sent to an address in Scoutnet, vouched for it.
2. The core looks the member up in Scoutnet's member list, which it keeps in memory for 15 minutes, and finds their roles. Someone signed in by email gets no roles, so they reach only their own.
3. The food and health module's access rules decide, from those roles, whose answers the leader may read.
4. The answers are read and decrypted, and the read is recorded in the same transaction.

## Decisions

### In the core

| Decision | Why |
|---|---|
| The core is separate from each group's or event's app, which has its own modules and builds its own image (2026-12-24) | No one version fits every group. One team looks after the core, and another the modules. Modules are copied and changed between apps, not shared |
| Modules in one codebase, not separate apps in iframes | Iframes on the same address would let any add-on read health information as the signed-in leader |
| Roles come from Scoutnet's member list, not from ScoutID's token | The token drops troop roles when it gets too large. A role removed in Scoutnet also takes effect within 15 minutes rather than at the next sign-in |
| The core passes roles on as they are, and each module decides what they allow | Modules need different things: one that tracks attendance may want assisterande ledare, the food and health module must not |
| The last member list is used for up to 24 hours if Scoutnet is down | Leaders need the information during a hike. Roles may be out of date that long |
| The waiting list is a list of its own in Scoutnet, read only if `SCOUTNET_WAITING_LIST` is on | Not every group wants information from those who have no place yet. They become members like any other here, but with no troop and no roles. If either list cannot be read, the last reading of both is kept |
| Who takes part in a camp is read from the sign-up, a Google sheet or a project in Scoutnet, and cannot be edited here. Each camp says which (`core/server/camps.py`) | There is one list to look after, and the app follows it within 15 minutes, cancellations too. Many groups start with a form and a sheet. A project lets Scouterna handle the invoices. The participants are not stored in our database. The last reading is used for up to 24 hours if the source is down |
| From a sheet the app reads the headings and the one column with numbers, by a Google service account that can only read | A sign-up holds much that the app has no use for. Rows that match nobody are told by row, since the number can be a personal number |
| A project's API key is kept encrypted, and never shown again | It opens every participant's details in Scoutnet |
| Members are not stored in our database | There is no second copy of personal data to keep correct and delete |
| The core offers encryption with a key only the app has (`Encryption`) | Whoever can read the database or its backups cannot read what a module encrypts. Losing the key loses it. A new key is added in front of the old one, and nothing encrypts the old answers again yet, so removing the old key loses them too |
| The session is a signed cookie for 12 hours | Nothing to store or clean up. The cost is that one session cannot be ended from the server. Changing `SESSION_SECRET` ends all of them |
| The app always uses the real ScoutID and the group's real member list, development included | There is no bypass or made-up member to leave switched on, and what a developer sees is what members will see. The tests use stand-ins in `core/testing/fakes` that speak the same protocols, so they run the same sign-in code |
| Development can keep the member list in a file (`SCOUTNET_CACHE_FILE`) | A restart then does not ask Scoutnet again. The file holds personal data, so git ignores it and only its owner may read it. The app refuses it unless `DEMO` is on |
| In a test version those with a chosen role in the group can become another member (`core/server/auth.py`) | It is the quickest way to see what each person sees. The app refuses to start with it unless `DEMO` is on. Without a role, every scout who signed in could see the names of the whole group. The role is checked on every request, for the person really signed in. The access log records who switched to whom, and what follows is logged as the other member |
| Members can sign in by a link sent to their own address, or a guardian's while under 18 (`core/server/email_login.py`) | ScoutID is hard for guardians, and allows one address per member. [Signing in by email](email-login.md) has the rules and the details |
| Signed in by email, a member has no roles | Seeing others requires ScoutID. Roles are what give access to others, so taking them away keeps every module's rules right without each module checking |
| The access log is on unless a group turns it off (`ACCESS_LOG`) | Each group decides whether it keeps the log. Modules record every access anyway, and the core drops it when the log is off, so no module needs to know |
| The access log records how the actor signed in, and for email which address field, never the address | It answers "which guardian read this" without copying addresses into a log that is kept long |
| Mail goes through an SMTP relay, with Python's own `smtplib`, after the page has answered | No new dependency. The answer comes as quickly whether or not anything matched. Nothing is queued, so a lost mail is asked for again |
| While `DEMO` is on, mail goes only to `DEMO_MAIL_TO` | A test version that reads the real member list cannot mail real guardians |
| Plain SQL, in queries and in numbered migration files | There are few tables, and nobody needs to learn an ORM. Each module carries its own files |
| The front-end's types are generated from the back-end | A changed route breaks the build instead of the app |
| The front-end routes with TanStack Router | It is what Campfire and the J26 app use, so a volunteer from either feels at home, and it comes from the same makers as TanStack Query. A page's parameters are typed from its route. Links between modules are not checked, because the core finds the modules by their folder |
| The look and the components are adapted from Campfire, in Scouterna's colors | Campfire is a Scouterna app that works well on a phone, and a member who knows one knows the other. The colors and the typefaces follow Scouterna's graphic guide. Plain CSS in layers, with no framework, as in Campfire |
| The fonts, Inter and Season Mix, are loaded from Scouterna's CDN (`cdn.scouterna.net`) | It is there for scout groups' sites and apps, and Season Mix may not be copied. The Content-Security-Policy allows that address and no other. The browser then asks Scouterna's CDN for the fonts, so it sees the member's address |
| A group's logo is a file the setting `LOGO_FILE` names, served at `/api/logo` | One image serves every group, as with `GROUP_NAME`. In Kubernetes the file is mounted, for example from a ConfigMap |
| Forms are YAML files, in a language of our own ([Forms](forms.md)) | A developer adds a question without writing a page, and every form looks and behaves the same. A form builder can write the same files one day. The language has a version and a JSON Schema, and the app checks a form when it starts |
| Each group has its own forms, in a folder outside the image that `CONTENT_DIR` names. A module brings only an example | No two groups ask the same questions, while saving, encryption, access and logging are the same for all. A group then changes its questions without changing the code, and one image serves every group |
| The app refuses to start when `CONTENT_DIR` holds a form that no module in `MODULES` reads | A misspelt file name would otherwise give the example form unnoticed, and a save drops the answers to questions that are not in the form |
| The back-end checks every answer against the form. The front-end's checks only help | A request can be made without the page. The back-end also drops answers to questions that are not shown |
| A form file says nothing about who may see what | Access stays in each module's code, beside its other rules, and can be given by section id. The rules then stay the same whatever form a group uses. Once access is given by section, moving a question to another section does change who reads it |
| Each module's back-end decides whether someone sees the module. A module has one menu entry | Someone who cannot use a module should not meet it. One entry each keeps the menu short enough for a phone's tab bar. The decision sits next to the module's access rules, and the front-end knows no rules. One request answers for all modules. `menu` is async because events will need the database to answer. The database is handed to it when that is built |

### In the food and health module

| Decision | Why |
|---|---|
| Only the roles avdelningsledare, vice avdelningsledare and ledare give access (`READER_ROLES`) | Troops have other roles too, such as medlemsregistrerare. Assisterande ledare are often under 18 and should not read about other children |
| Lägeransvarig and Lägerkommitté read about those on a camp's list of participants, and only until 7 days after the camp | The roles are the group's, not a camp's, so without a list they would open everyone's answers, also those left from earlier camps. In the camps module, a camp that is over cannot be changed, since a later end would open it again |
| Lägerkommitté gets the answers in the form's section with the id `food`, picked out by the back-end | Whoever plans the food does not need to know about illnesses. A group's form must use that id, or they see no answers |
| Every answer is encrypted | Health information is the most sensitive thing the group holds |
| A member's answers are kept as one encrypted JSON object, keyed by question id | The form can change without a migration. The database cannot search the answers, which it could not anyway once they are encrypted |
| Whoever may not see a person gets "not found" | "Not allowed" would reveal who is a member |
| A save over an answer that changed after the form was opened is refused (409) | Two guardians can change the same answer, and one must not silently undo the other |
| Food and health are one module and one form. The health questions show only after the member consents to the group handling the answers | Every member answers the food questions, all year. The health questions matter for camps, and many members never go to one. Leaders read both, so one form keeps them together |
| The member or a guardian can empty a section that may be left unanswered, which takes effect when saved, or remove all answers at once. Removing is refused like a save when the answer changed meanwhile, and the log records it as a change | The answers are the member's to control. They stay until removed, or until 3 months after the member leaves, and are not cleared after a camp |

When one of these changes, change the table in the same commit.

## Not built yet

Access for every leader at a camp, showing the board who has answered, deleting answers automatically 3 months after the member leaves the group, offline use, and a page for reading the access log.
