# group-and-event-app

A web app where a scout group collects health information about its members, and where the leaders who need it can read it.

**Status:** under development, and not ready for real health information. You can sign in with ScoutID or a link sent by email. The first module, food and health, has a form that members fill in, and leaders can read the answers from the troops they lead. Lägeransvarig and Lägerkommitté can read about a camp's participants. Access for every leader at a camp is not built yet. [The project brief](docs/project-brief.md) says what the app will become and who may see what.

## Run it

You need [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org/) 24, [pnpm](https://pnpm.io/installation), and [Podman](https://podman.io/) or Docker. You also need your scout group's own keys, since the app always uses the real ScoutID and your group's real member list, also when you develop it:

- a ScoutID client in the dev realm, from Scouterna, and
- the group's id and the API key for the detailed member list, from Webbkoppling in Scoutnet.

Then:

```sh
pnpm dev
```

The first time, it creates `.env` and asks you to fill in the keys. Then open <http://localhost:5173> and sign in with your own ScoutID.

The app shows only the modules named in `MODULES` in `.env`. Set it to `food_health,camps` for food and health information and the camps.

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

## Install it for a scout group

The core of this app is being separated from the modules, so that each group or event builds an app of its own, as [How it is built](docs/architecture.md#the-core-as-a-package) describes. Until then, one image fits every group. GitHub builds it for each push to `main` and publishes it as `ghcr.io/trollscout/food-and-health-app`, with the first seven characters of the commit as its tag. `pnpm build:image` builds it on your own computer. [`.env.example`](.env.example) lists the settings. The modules come with example forms, and a group writes its own as [Forms](docs/forms.md#a-groups-own-form) describes. The database tables are created and updated when the app starts.

## License

[MIT](LICENSE)
