"""Which PostgreSQL container an app's development and tests use, from the app's own `pyproject.toml`:

    [tool.group-and-event-app.database]
    container = "trollapp-db"
    port = 5434

An app that names none shares the core's. `python -m core.testing.database` tells it to scripts/common.sh.
"""

import tomllib
from pathlib import Path


def development_database(app: Path) -> tuple[str, int]:
    """The container's name, and the port it answers on at localhost."""
    settings = tomllib.loads((app / "pyproject.toml").read_text())
    own = settings.get("tool", {}).get("group-and-event-app", {}).get("database")
    if own is None:
        return "food-and-health-app-db", 5433
    # Both or none: two containers cannot share a port, and one container cannot answer on two.
    if not isinstance(own, dict) or set(own) != {"container", "port"}:
        raise ValueError("[tool.group-and-event-app.database] in pyproject.toml needs a container and a port")
    return str(own["container"]), int(own["port"])


if __name__ == "__main__":
    print(*development_database(Path.cwd()))
