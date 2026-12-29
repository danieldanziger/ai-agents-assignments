"""Offline tests for the Skill and the sources file (no model calls).

Run from the repo root:
    uv run pytest assignment3/tests -v
"""
import json
from pathlib import Path

import yaml
from deepagents.backends import FilesystemBackend
from deepagents.middleware.skills import _list_skills_with_errors

WORKSPACE = Path(__file__).resolve().parents[1] / "workspace"
SKILL_DIR = WORKSPACE / "skills" / "four-levels-he-deck"


def read_skill_header() -> dict:
    text = SKILL_DIR.joinpath("SKILL.md").read_text(encoding="utf-8")
    header = text.split("---")[1]
    return yaml.safe_load(header)


def test_skill_header_is_valid():
    header = read_skill_header()
    assert header["name"] == SKILL_DIR.name  # name must match the folder
    assert 0 < len(header["description"]) <= 1024


def test_deepagents_finds_the_skill():
    # same backend setup the agent will use
    backend = FilesystemBackend(root_dir=str(WORKSPACE), virtual_mode=True)
    skills, error = _list_skills_with_errors(backend, "/skills/")
    assert error is None
    found_paths = [skill["path"] for skill in skills]
    assert "/skills/four-levels-he-deck/SKILL.md" in found_paths


def test_sources_have_unique_ids_and_required_fields():
    data = json.loads(WORKSPACE.joinpath("sources.json").read_text(encoding="utf-8"))
    sources = data["sources"]
    ids = [source["id"] for source in sources]
    assert len(ids) == len(set(ids))
    for source in sources:
        for field in ("id", "title", "url", "type", "checked"):
            assert source.get(field), f"{source.get('id')} is missing {field}"