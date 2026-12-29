"""Offline tests for build_deck (no model calls).

They build a deck from a hand-made sample outline (tests/sample_outline.json) in a
temporary workspace, reopen the file and try paths that must be rejected.

Run from the repo root:
    uv run pytest assignment3/tests -v
"""
import json
import shutil
import sys
from pathlib import Path

import pytest
from pptx import Presentation

ASSIGNMENT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ASSIGNMENT_DIR))
from deck_builder import CODE_FONT, LTR_MARK, build_deck, build_deck_in  # noqa: E402

SAMPLE_OUTLINE = Path(__file__).parent / "sample_outline.json"


@pytest.fixture
def workspace(tmp_path):
    """A temporary workspace with the real sources list and the sample outline."""
    shutil.copyfile(ASSIGNMENT_DIR / "workspace" / "sources.json", tmp_path / "sources.json")
    shutil.copyfile(SAMPLE_OUTLINE, tmp_path / "outline.json")
    return tmp_path


@pytest.fixture
def built(workspace):
    result = build_deck_in(workspace, "/outline.json", "deck_v1.pptx")
    deck = Presentation(str(workspace / "output" / "deck_v1.pptx"))
    outline = json.loads(SAMPLE_OUTLINE.read_text(encoding="utf-8"))
    return result, deck, outline, workspace


def test_tool_has_the_agreed_interface():
    assert build_deck.name == "build_deck"
    assert set(build_deck.args) == {"spec_path", "output_name"}


def test_build_returns_ok_with_path_and_count(built):
    result, deck, outline, workspace = built
    assert result == {"status": "ok", "path": "/output/deck_v1.pptx",
                      "slide_count": len(outline["slides"]), "failed_checks": []}


def test_one_file_per_build_and_the_outline_is_kept(built):
    result, deck, outline, workspace = built
    files = sorted(path.name for path in (workspace / "output").iterdir())
    assert files == ["deck_v1.pptx", "deck_v1_outline.json"]
    kept = json.loads((workspace / "output" / "deck_v1_outline.json").read_text(encoding="utf-8"))
    assert kept == outline


def test_reopened_file_has_every_slide_title_and_notes(built):
    result, deck, outline, workspace = built
    assert len(deck.slides) == len(outline["slides"])
    for slide, slide_spec in zip(deck.slides, outline["slides"]):
        texts = [shape.text_frame.text.replace(LTR_MARK, "") for shape in slide.shapes if shape.has_text_frame]
        if slide_spec["type"] != "title":
            assert slide_spec["title"] in texts, slide_spec["id"]
        assert slide.notes_slide.notes_text_frame.text == slide_spec["notes"], slide_spec["id"]


def test_hebrew_is_right_to_left_and_code_is_left_to_right_monospace(built):
    result, deck, outline, workspace = built
    code_slide_index = next(i for i, s in enumerate(outline["slides"]) if s["type"] == "code")
    shapes = {shape.name: shape for shape in deck.slides[code_slide_index].shapes}

    title_paragraph = shapes["title"].text_frame.paragraphs[0]
    assert title_paragraph._p.pPr.get("rtl") == "1"

    for paragraph in shapes["code"].text_frame.paragraphs:
        assert paragraph._p.pPr.get("rtl") == "0"
        assert paragraph.runs[0].font.name == CODE_FONT


def test_building_again_with_a_new_name_keeps_the_old_file(built):
    result, deck, outline, workspace = built
    second = build_deck_in(workspace, "/outline.json", "deck_v2.pptx")
    assert second["status"] == "ok"
    assert (workspace / "output" / "deck_v1.pptx").exists()
    assert (workspace / "output" / "deck_v2.pptx").exists()


# ---------- paths that must be rejected ----------

@pytest.mark.parametrize("bad_name", [
    "../deck.pptx",            # leaves the output folder
    "/tmp/deck.pptx",          # absolute path
    "C:\\Users\\deck.pptx",    # absolute Windows path
    "sub/deck.pptx",           # a folder inside the name
    "deck.txt",                # wrong file type
    "",                        # empty
])
def test_bad_output_names_are_rejected(workspace, bad_name):
    result = build_deck_in(workspace, "/outline.json", bad_name)
    assert result["status"] == "failed"
    assert result["failed_checks"][0]["check"] == "paths"
    assert not (workspace / "output").exists()  # nothing was written


def test_existing_file_is_not_overwritten(built):
    result, deck, outline, workspace = built
    again = build_deck_in(workspace, "/outline.json", "deck_v1.pptx")
    assert again["status"] == "failed"
    assert "already exists" in again["failed_checks"][0]["problem"]


def test_spec_path_outside_the_workspace_is_rejected(workspace):
    result = build_deck_in(workspace, "/../outline.json", "deck_v1.pptx")
    assert result["status"] == "failed"
    assert result["failed_checks"][0]["check"] == "paths"


def test_broken_outline_is_rejected_before_building(workspace):
    outline = json.loads(SAMPLE_OUTLINE.read_text(encoding="utf-8"))
    outline["slides"] = outline["slides"][:5]  # too few slides
    (workspace / "outline.json").write_text(json.dumps(outline, ensure_ascii=False), encoding="utf-8")

    result = build_deck_in(workspace, "/outline.json", "deck_v1.pptx")
    assert result["status"] == "failed"
    assert result["failed_checks"][0]["check"] == "schema"
    assert not (workspace / "output" / "deck_v1.pptx").exists()