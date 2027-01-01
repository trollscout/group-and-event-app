# group-and-event-app

The core of an app for a scout group or an event. It signs people in with ScoutID or a link sent by email, knows the members and their roles from Scoutnet, for a scout group or an event, draws the page, and keeps forms, encryption and an access log ready for the modules to use.

What the app is for comes from its modules, and they live in a repository of their own together with the group's or event's settings. Trollbäckens Scoutkår's is the first. [The demo](https://github.com/trollscout/group-and-event-app-demo) is a small one for a made-up camp. `modules/smoke` here is only for the core's own checks.

**Status:** under development, and not ready for real health information. [The project brief](docs/project-brief.md) says what it is meant to be.

## Run it

You need [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org/) 24, [pnpm](https://pnpm.io/installation), and [Podman](https://podman.io/) or Docker.

### With made-up people

This is the quickest way to see an app, and needs no keys. Get [the demo](https://github.com/trollscout/group-and-event-app-demo) and put it beside this folder. Then run it on the core you have here:

```sh
cd ../group-and-event-app-demo
pnpm install
../group-and-event-app/scripts/dev --example
```

Open <http://localhost:5173>, sign in with ScoutID, and choose who to be. A stand-in answers instead of ScoutID and Scoutnet. Sign-in mails show up at <http://localhost:5173/fake-inbox>.

### With real members

Every other app always uses the real ScoutID and your group's real member list, also when you develop it. So you need your scout group's own keys:

- a ScoutID client in the dev realm, from Scouterna, and
- the group's id and the API key for the detailed member list, from Webbkoppling in Scoutnet. An event's app instead needs its project's id, its API keys for participants and for questions, and [a file that says what the registration means](docs/architecture.md#an-events-people).

Then:

```sh
pnpm install
pnpm dev
```

The first time, it creates `.env` and asks you to fill in the keys. Then open <http://localhost:5173> and sign in with your own ScoutID.

The app shows only the modules named in `MODULES` in `.env`.

To see just what the pages are built from, run `pnpm dev --ui`. It needs no keys, and shows every component with the code to copy.

The member list is read once and kept in `.cache/`, which git ignores. Delete the file to read a fresh list. It holds your members' personal data: keep it on your own computer, and never let it into the repository, a test or an AI prompt.

**Logga in med e-post** sends a link through the mail relay in `.env`. Without a relay of your own, point `SMTP_PORT` at 8125: `pnpm dev` runs a mail catcher there that passes nothing on and shows what it got at <http://localhost:5173/fake-inbox>. While `DEMO` is on, only the addresses in `DEMO_MAIL_TO` get mail, so put your own there and no guardian is mailed by mistake.

**Visa som någon annan** lets you see the app as another member without signing out. It exists only where `ALLOW_IMPERSONATION` is on, which production must never have, and only for those with one of the `IMPERSONATOR_ROLES`, such as IT-ansvarig.

In VSCode you can instead press F5, which starts the same things with the debugger attached to both the back-end and the browser. Stop `pnpm dev` first, since they use the same ports. If VSCode asks for a Python interpreter, choose the one `uv sync` created.

The tests need no keys: they use made-up members in [`core/testing/fakes/people.py`](core/testing/fakes/people.py).

## Change it

```sh
pnpm check              # everything a change must pass
./scripts/generate-api  # after changing a route, so the front-end's types follow
```

- [How it is built](docs/architecture.md), and why. Read this first.
- [`AGENTS.md`](AGENTS.md) has the rules for working in the code, for people and AI agents alike. You do not need an AI agent to contribute.

## Build an app on it

An app is a repository with its own modules, which installs the core from a Git tag here. [The core as a package](docs/architecture.md#the-core-as-a-package) says how, and what a new version may change. [The demo](https://github.com/trollscout/group-and-event-app-demo) shows the files an app has. [`.env.example`](.env.example) lists the settings. The database tables are created and updated when the app starts.

## License

[MIT](LICENSE)
