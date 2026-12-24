"""Modules stay independent: none knows another, and each uses only what the core offers to all.

This is what lets a group leave a module out, and lets someone build one without reading the others. An app
tests its modules by importing the test below into a test file of its own.
"""

import re
from pathlib import Path

PYTHON_IMPORT = re.compile(r"^\s*(?:from|import)\s+([\w.]+)", re.MULTILINE)
WEB_IMPORT = re.compile(r"""(?:from|import)\s*\(?\s*["']([^"']+)["']""")


def imports(app: Path, folder: str, pattern: str, regex: re.Pattern) -> list[tuple[Path, str]]:
    files = [f for f in (app / folder).rglob(pattern) if "tests" not in f.parts and ".test." not in f.name]
    # A checkout may hold no module at all, but never a core without code.
    assert files or folder == "modules", f"no {pattern} under {folder}"
    return [(f.relative_to(app), name) for f in files for name in regex.findall(f.read_text())]


def test_modules_use_only_the_public_part_of_the_core(pytestconfig):
    app = pytestconfig.rootpath
    wrong = []
    for file, name in imports(app, "modules", "*.py", PYTHON_IMPORT):
        own = ".".join(file.parts[:2])
        in_repo = name.startswith(("core", "modules", "tests"))
        if in_repo and name != "core.server" and not name.startswith(own):
            wrong.append((file, name))
    for file, name in imports(app, "modules", "*.ts*", WEB_IMPORT):
        if name.startswith("@core/") or name.startswith("../.."):
            wrong.append((file, name))
    assert not wrong
