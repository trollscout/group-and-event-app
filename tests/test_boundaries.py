"""The core knows no module. What a module may use is in core/testing/boundaries.py, for apps to test too."""

import json
import tomllib

from core.testing.boundaries import (
    PYTHON_IMPORT,
    WEB_IMPORT,
    imports,
    test_modules_use_only_the_public_part_of_the_core,  # noqa: F401
)


def test_core_imports_no_module(pytestconfig):
    root = pytestconfig.rootpath
    wrong = [found for found in imports(root, "core", "*.py", PYTHON_IMPORT) if found[1].startswith("modules")]
    wrong += [found for found in imports(root, "core", "*.ts*", WEB_IMPORT) if "modules/" in found[1]]
    assert not wrong


async def test_the_core_runs_without_any_module(browser):
    """Every test under tests/ runs so. This one says it out loud."""
    client = await browser(9001)
    assert (await client.get("/api/installation")).json()["modules"] == []
    assert (await client.get("/api/me")).status_code == 200
    assert (await client.get("/api/menu")).json() == []


def test_both_halves_of_the_core_have_the_same_version(pytestconfig):
    root = pytestconfig.rootpath
    python = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    assert json.loads((root / "package.json").read_text())["version"] == python
