"""Offline tests for step 5: the outline schema, the examples and the facts sheet (no model calls).

Run from the repo root:
    uv run pytest assignment3/tests -v
"""
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ASSIGNMENT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ASSIGNMENT_DIR))
from outline_models import SCHEMA_PATH, Outline, validate_outline  # noqa: E402

EXAMPLES_DIR = ASSIGNMENT_DIR / "examples"
EXAMPLE_FILES = sorted(EXAMPLES_DIR.glob("level*.py"))
REFERENCE_PATH = SCHEMA_PATH.parent / "levels_reference.md"
SOURCES_PATH = ASSIGNMENT_DIR / "workspace" / "sources.json"

MAX_CODE_LINES = 14  # same limits as in SKILL.md
MAX_LINE_LENGTH = 70


# ---------- the schema ----------

def make_slide(number: int, slide_type: str = "bullets", **fields) -> dict:
    slide = {"id": f"s{number:02d}", "title": "כותרת", "level": 0, "type": slide_type,
             "notes": "הערה", "source_ids": ["lab1"]}
    slide.update(fields)
    return slide


def make_outline(slide_count: int = 22) -> dict:
    slides = [make_slide(n, bullets=["נקודה"]) for n in range(1, slide_count + 1)]
    return {"deck_title": "ארבע רמות", "language": "he", "slides": slides}


def check(outline: dict, tmp_path: Path):
    path = tmp_path / "outline.json"
    path.write_text(json.dumps(outline, ensure_ascii=False), encoding="utf-8")
    return validate_outline(path)


def test_schema_file_is_up_to_date():
    saved = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert saved == Outline.model_json_schema(), "run: uv run python assignment3/outline_models.py"


def test_good_outline_passes(tmp_path):
    outline, errors = check(make_outline(), tmp_path)
    assert outline is not None and errors == []


def test_code_slide_without_code_fails(tmp_path):
    data = make_outline()
    data["slides"][4] = make_slide(5, "code", input="AI101")
    outline, errors = check(data, tmp_path)
    assert outline is None
    assert any("code" in error for error in errors)


def test_unknown_field_fails(tmp_path):
    data = make_outline()
    data["slides"][0]["note"] = "typo instead of notes"
    outline, errors = check(data, tmp_path)
    assert outline is None
    assert any("note" in error for error in errors)


@pytest.mark.parametrize("slide_count", [19, 25])
def test_wrong_slide_count_fails(tmp_path, slide_count):
    outline, errors = check(make_outline(slide_count), tmp_path)
    assert outline is None


def test_missing_file_gives_clear_error(tmp_path):
    outline, errors = validate_outline(tmp_path / "nothing_here.json")
    assert outline is None and "not found" in errors[0]


# ---------- the examples ----------

def test_four_example_files_exist():
    assert len(EXAMPLE_FILES) == 4


@pytest.mark.parametrize("example_file", EXAMPLE_FILES, ids=lambda path: path.name)
def test_example_has_valid_syntax(example_file):
    ast.parse(example_file.read_text(encoding="utf-8"))


@pytest.mark.parametrize("example_file", EXAMPLE_FILES, ids=lambda path: path.name)
def test_offline_output_is_written_in_reference(example_file):
    # Runs only the part without a model. Levels 3-4 build the model object at import,
    # so they need some key value, but no request is sent.
    env = {**os.environ, "GEMINI_API_KEY": os.environ.get("GEMINI_API_KEY") or "offline-test"}
    run = subprocess.run([sys.executable, str(example_file)], capture_output=True,
                         text=True, encoding="utf-8", env=env, timeout=120)
    assert run.returncode == 0, run.stderr

    reference = REFERENCE_PATH.read_text(encoding="utf-8")
    for line in run.stdout.strip().splitlines():
        if line.startswith(("tool name:", "tool args:", "tools the agent gets:")):
            continue  # printed for the reader, written in the reference in a shorter form
        assert line in reference, f"output line not in levels_reference.md: {line}"


# ---------- the facts sheet ----------

def reference_code_blocks() -> list[tuple[str, str]]:
    reference = REFERENCE_PATH.read_text(encoding="utf-8")
    return re.findall(r"קובץ: `examples/(\S+)`\n```python\n(.*?)```", reference, re.S)


def test_reference_has_code_for_every_level():
    assert len(reference_code_blocks()) == 4


@pytest.mark.parametrize("file_name, code", reference_code_blocks(), ids=lambda value: value[:20])
def test_reference_code_is_real_and_fits_a_slide(file_name, code):
    ast.parse(code)
    lines = code.rstrip("\n").split("\n")
    assert len(lines) <= MAX_CODE_LINES
    assert max(len(line) for line in lines) <= MAX_LINE_LENGTH

    # every line on the slide must exist in the example file that was really run
    example_lines = {line.strip() for line in (EXAMPLES_DIR / file_name).read_text(encoding="utf-8").splitlines()}
    for line in lines:
        assert not line.strip() or line.strip() in example_lines, f"not in {file_name}: {line}"


def test_reference_cites_only_known_sources():
    known_ids = {source["id"] for source in json.loads(SOURCES_PATH.read_text(encoding="utf-8"))["sources"]}
    reference = REFERENCE_PATH.read_text(encoding="utf-8")
    source_lines = [line for line in reference.splitlines() if line.startswith("מקורות:")]
    cited_ids = set(re.findall(r"`([a-z0-9_]+)`", " ".join(source_lines)))
    assert cited_ids, "no source lines found"
    assert cited_ids <= known_ids, f"unknown ids: {cited_ids - known_ids}"