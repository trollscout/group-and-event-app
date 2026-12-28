# Working in this repository

For people and AI agents. [`README.md`](README.md) says how to run it, [`docs/architecture.md`](docs/architecture.md) how it is built, and [`docs/project-brief.md`](docs/project-brief.md) what it is for.

## Never

- **Never put real personal data** in the repository, a test, a log, an issue or a prompt. Tests use the made-up people in `core/testing/fakes/people.py`; add to them when you need a new case. A running app uses the real member list, so never read the member list cache (`SCOUTNET_CACHE_FILE`), the development database or what the app shows into a prompt.
- **Never log what someone answered**, or an error message that may quote it.
- **Never leave out `access_log.record` where the app's project brief says that a module records**, on the same database connection as the read or the change. Call it even though a group can turn the log off with `ACCESS_LOG`.
- **Never decide what a module records, or change it,** without a person agreeing to it and the app's project brief saying so.
- **Never decide access in the front-end.** It may hide a menu entry, but the back-end decides.
- **Never change who can sign in, or what the core says about someone's roles,** without a person agreeing to it and the project brief changing with it. Every app's access rules rest on that. Who may see what a module keeps is decided in the app that has the module.
- **Never let the core know a group, an event or a module.** Their names, words and rules belong in their app.

## Always

- Run `pnpm check` before you hand something over, and say so if any of it failed.
- Run `./scripts/generate-api` after changing a route, and include the files it changes.
- Cover an access rule with a test through the API, both for someone who is let in and someone who is not.
- Tell apps what a release changes for them: what `core/server/__init__.py`, `core/web/index.ts`, the form language and the shared CSS classes offer is what their modules are built on.
- Keep a migration file as it is once it has reached `main`. Add a new one instead, numbered after the last.
- Ask before adding a dependency.

## Style

- Code, comments and documents are in English. Everything a user reads is in Swedish.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/), in English, such as `feat(scope): what it does now`. Mark what breaks an app with `!` or a `BREAKING CHANGE:` footer.
- `pnpm check` settles formatting. `uv run ruff format .` and `pnpm run format` fix it.
- A comment says why, when the code cannot. It does not repeat what the code does.
- Prefer the simple solution that the next volunteer understands. Build for what is needed now.

## Agents

An agent proposes and a person decides. An agent does not commit, push or open a pull request unless a person asks for it.

Agents live in `.agents/agents/`. Claude Code finds them through the link `.claude/agents`.

- **`reviewer`** reviews a change. Use a fresh session, so that it does not approve its own work.
