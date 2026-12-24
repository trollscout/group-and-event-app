"""Modules stay independent: the core knows no module, and no module knows another.

This is what lets a group leave a module out, and lets someone build one without reading the others.
"""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]
PYTHON_IMPORT = re.compile(r"^\s*(?:from|import)\s+([\w.]+)", re.MULTILINE)
WEB_IMPORT = re.compile(r"""(?:from|import)\s*\(?\s*["']([^"']+)["']""")


def imports(folder: str, pattern: str, regex: re.Pattern) -> list[tuple[Path, str]]:
    files = [f for f in (ROOT / folder).rglob(pattern) if "tests" not in f.parts and ".test." not in f.name]
    # A checkout may hold no module at all, but never a core without code.
    assert files or folder == "modules", f"no {pattern} under {folder}"
    return [(f.relative_to(ROOT), name) for f in files for name in regex.findall(f.read_text())]


def test_core_imports_no_module():
    wrong = [found for found in imports("core", "*.py", PYTHON_IMPORT) if found[1].startswith("modules")]
    wrong += [found for found in imports("core", "*.ts*", WEB_IMPORT) if "modules/" in found[1]]
    assert not wrong


def test_modules_use_only_the_public_part_of_the_core():
    wrong = []
    for file, name in imports("modules", "*.py", PYTHON_IMPORT):
        own = ".".join(file.parts[:2])
        in_repo = name.startswith(("core", "modules", "tests"))
        if in_repo and name != "core.server" and not name.startswith(own):
            wrong.append((file, name))
    for file, name in imports("modules", "*.ts*", WEB_IMPORT):
        if name.startswith("@core/") or name.startswith("../.."):
            wrong.append((file, name))
    assert not wrong


async def test_the_core_runs_without_any_module(browser):
    """Every test under tests/ runs so. This one says it out loud."""
    client = await browser(9001)
    assert (await client.get("/api/installation")).json()["modules"] == []
    assert (await client.get("/api/me")).status_code == 200
    assert (await client.get("/api/menu")).json() == []


def test_both_halves_of_the_core_have_the_same_version():
    python = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert json.loads((ROOT / "package.json").read_text())["version"] == python
