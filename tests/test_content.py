"""The group's own forms, in the folder CONTENT_DIR names."""

import pytest
from fastapi import APIRouter
from pydantic import ValidationError

from core.server import Module
from core.server.app import read_forms
from core.server.config import Settings

FORM = """
format: 1
id: {id}
title: Fika
sections:
  - id: only
    title: Allt
    items: [{{ type: text, id: bun, label: Bulle }}]
"""


@pytest.fixture
def module(tmp_path) -> Module:
    async def menu(viewer, members):
        return None

    (tmp_path / "example.yaml").write_text(FORM.format(id="example"))
    return Module(name="fika", router=APIRouter(), menu=menu, form=tmp_path / "example.yaml")


@pytest.fixture
def content(tmp_path):
    folder = tmp_path / "content"
    folder.mkdir()
    return folder


def test_the_groups_form_replaces_the_modules(module, content):
    (content / "fika.yaml").write_text(FORM.format(id="own"))
    (content / "logo.png").write_bytes(b"not a form")
    assert read_forms([module], content)["fika"].id == "own"


def test_without_the_groups_form_the_modules_is_used(module, content, caplog):
    assert read_forms([module], None)["fika"].id == "example"
    assert not caplog.records
    assert read_forms([module], content)["fika"].id == "example"
    assert "fika.yaml" in caplog.text


@pytest.mark.parametrize("name", ["fikka.yaml", "fika.yml"])
def test_a_form_that_no_module_reads_stops_the_app(module, content, name):
    (content / name).write_text(FORM.format(id="own"))
    with pytest.raises(ValueError, match=name):
        read_forms([module], content)


def test_an_empty_setting_means_no_folder(settings):
    assert Settings(_env_file=None, **settings.model_dump() | {"CONTENT_DIR": ""}).CONTENT_DIR is None


def test_a_folder_that_is_not_there_stops_the_app(settings, tmp_path):
    with pytest.raises(ValidationError, match="CONTENT_DIR"):
        Settings(_env_file=None, **settings.model_dump() | {"CONTENT_DIR": tmp_path / "missing"})
