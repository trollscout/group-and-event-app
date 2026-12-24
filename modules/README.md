# The example

`stations` is a module for Distriktslägret, a made-up camp with people from three scout groups. They live in three villages that move between four stations during a Saturday. It shows what a module is made of: pages, a table in the database, access rules, the access log and tests. A group's or event's own modules live in that app's own repository.

Try it with `pnpm dev --example`, which needs no keys, and choose who to be. [How it is built](../docs/architecture.md#adding-a-module) says how to add a module.

## Who may see what

| Who | Sees | May change |
|---|---|---|
| Anyone signed in | The stations, where they are and when they start. No names | Nothing |
| Participant | The same, and where their own village goes | Nothing |
| Station leader, signed in with ScoutID | Name and group of those who come to their own station, and who has come | Who has come to their own station |
| Camp management, signed in with ScoutID | The same for every station | Who has come, at every station |

The rules are in `stations/server.py` and tested in `stations/tests/`. Who has which role is in `stations/camp.py`, because the core cannot say yet: see the open questions in the [project brief](../docs/project-brief.md#open-questions).
