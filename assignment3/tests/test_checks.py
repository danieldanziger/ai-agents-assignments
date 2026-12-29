"""Offline tests for the acceptance checks (step 8) and the three planned failures.

Each test breaks one thing and makes sure the right check catches it.

Run from the repo root:
    uv run pytest assignment3/tests -v
"""
import copy
import json
import shutil
import sys
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.util import Inches, Pt

ASSIGNMENT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ASSIGNMENT_DIR))
from checks import check_completeness, check_coverage, check_density, check_layout, run_all_checks  # noqa: E402
from deck_builder import build_deck_in  # noqa: E402
from failure_cases import run_all_cases  # noqa: E402

SAMPLE_OUTLINE = Path(__file__).parent / "sample_outline.json"
SOURCES = json.loads((ASSIGNMENT_DIR / "workspace" / "sources.json").read_text(encoding="utf-8"))["sources"]
KNOWN_IDS = {source["id"] for source in SOURCES}


@pytest.fixture
def outline():
    return json.loads(SAMPLE_OUTLINE.read_text(encoding="utf-8"))


@pytest.fixture
def built_deck(tmp_path):
    shutil.copyfile(ASSIGNMENT_DIR / "workspace" / "sources.json", tmp_path / "sources.json")
    shutil.copyfile(SAMPLE_OUTLINE, tmp_path / "outline.json")
    build_deck_in(tmp_path, "/outline.json", "deck_v1.pptx")
    return tmp_path / "output" / "deck_v1.pptx"


def slide(outline, slide_id):
    return next(s for s in outline["slides"] if s["id"] == slide_id)


def problems_text(problems):
    return " | ".join(p["problem"] for p in problems)


# ---------- the good sample passes everything ----------

def test_sample_passes_all_checks(outline, built_deck):
    assert run_all_checks(outline, built_deck, KNOWN_IDS) == []


# ---------- coverage ----------

def test_missing_level_is_caught(outline):
    for s in outline["slides"]:
        if s["level"] == 2:
            s["level"] = 1
    assert "level 2 is missing" in problems_text(check_coverage(outline))


def test_duplicate_ids_are_caught(outline):
    slide(outline, "s05")["id"] = "s04"
    assert "not unique" in problems_text(check_coverage(outline))


def test_ids_out_of_order_are_caught(outline):
    outline["slides"][3], outline["slides"][4] = outline["slides"][4], outline["slides"][3]
    assert "in order" in problems_text(check_coverage(outline))


# ---------- completeness ----------

def test_short_notes_are_caught(outline):
    slide(outline, "s05")["notes"] = "קוד של רמה אחת"
    assert "notes have 4 words" in problems_text(check_completeness(outline, KNOWN_IDS))


def test_long_notes_are_caught(outline):
    slide(outline, "s05")["notes"] = " ".join(["מילה"] * 61)
    assert "notes have 61 words" in problems_text(check_completeness(outline, KNOWN_IDS))


def test_unknown_source_id_is_caught(outline):
    slide(outline, "s05")["source_ids"] = ["lab1", "some_blog"]
    assert "unknown source ids: some_blog" in problems_text(check_completeness(outline, KNOWN_IDS))


def test_invalid_code_is_caught(outline):
    slide(outline, "s05")["code"] = "def broken(:\n    return 1"
    assert "not valid Python" in problems_text(check_completeness(outline, KNOWN_IDS))


@pytest.mark.parametrize("placeholder", ["TODO", "...", "TBD"])
def test_placeholder_text_is_caught(outline, placeholder):
    slide(outline, "s07")["bullets"][0] = f"נקודה {placeholder}"
    assert "placeholder" in problems_text(check_completeness(outline, KNOWN_IDS))


def test_ellipsis_inside_code_is_allowed(outline):
    slide(outline, "s05")["code"] += "\nvalue = ..."
    assert check_completeness(outline, KNOWN_IDS) == []


# ---------- density ----------

def test_too_many_bullets_are_caught(outline):
    slide(outline, "s07")["bullets"] = ["נקודה קצרה"] * 6
    assert "6 bullets, limit 5" in problems_text(check_density(outline))


def test_long_code_line_is_caught(outline):
    slide(outline, "s05")["code"] += "\nx = '" + "a" * 80 + "'"
    assert "a code line has" in problems_text(check_density(outline))


def test_too_many_code_lines_are_caught(outline):
    slide(outline, "s05")["code"] += "\npass" * 5
    assert "code has 17 lines, limit 14" in problems_text(check_density(outline))


def test_big_table_is_caught(outline):
    table = slide(outline, "s16")
    table["rows"] = table["rows"] + [table["rows"][0], table["rows"][1]]
    assert "table has 6 rows" in problems_text(check_density(outline))


# ---------- layout (in the saved .pptx) ----------

def edit_and_save(pptx_path, slide_number, change):
    deck = Presentation(str(pptx_path))
    change({shape.name: shape for shape in deck.slides[slide_number - 1].shapes})
    edited = pptx_path.with_name("edited.pptx")
    deck.save(str(edited))
    return edited


def test_shape_outside_the_slide_is_caught(outline, built_deck):
    def move_title(shapes):
        shapes["title"].left = Inches(12)
    edited = edit_and_save(built_deck, 4, move_title)
    assert "outside the slide" in problems_text(check_layout(edited, outline))


def test_hebrew_not_right_to_left_is_caught(outline, built_deck):
    def make_ltr(shapes):
        shapes["title"].text_frame.paragraphs[0]._p.pPr.set("rtl", "0")
    edited = edit_and_save(built_deck, 4, make_ltr)
    assert "not right-to-left" in problems_text(check_layout(edited, outline))


def test_code_not_monospace_is_caught(outline, built_deck):
    def change_font(shapes):
        shapes["code"].text_frame.paragraphs[0].runs[0].font.name = "Arial"
    edited = edit_and_save(built_deck, 5, change_font)
    assert "not in a monospace font" in problems_text(check_layout(edited, outline))


def test_small_font_is_caught(outline, built_deck):
    def shrink(shapes):
        shapes["bullet_1"].text_frame.paragraphs[0].runs[0].font.size = Pt(9)
    edited = edit_and_save(built_deck, 4, shrink)
    assert "below 12pt" in problems_text(check_layout(edited, outline))


# ---------- the three planned failures ----------

def test_three_planned_failures_are_caught_and_handled():
    cases = run_all_cases(save_report=False)
    assert [case["case"] for case in cases] == ["missing level", "output path outside the folder", "layout violation"]
    for case in cases:
        assert case["broken_build"]["status"] == "failed", case["case"]
        assert case["broken_build"]["failed_checks"], case["case"]
        assert case["after_fix"]["status"] == "ok", case["case"]
    assert cases[1]["file_written_outside"] is False


def test_foreign_letters_are_caught(outline):
    import checks
    outline["slides"][3]["bullets"][0] = "המقד מחזיר tool_calls"
    problems = checks.check_foreign_letters(outline)
    assert [p["slide"] for p in problems] == ["s04"]
    assert checks.check_foreign_letters(json.loads(SAMPLE_OUTLINE.read_text(encoding="utf-8"))) == []


def test_level_facts_catch_wrong_output_and_broken_code(outline):
    from checks import check_level_facts
    reference = (ASSIGNMENT_DIR / "workspace" / "skills" / "four-levels-he-deck" / "references"
                 / "levels_reference.md").read_text(encoding="utf-8")
    assert check_level_facts(outline, reference) == []
    slides = {slide["id"]: slide for slide in outline["slides"]}
    # the level 2 output on a level 1 slide
    slides["s05"]["expected_output"] = "AI101 -> AI Engineering: Python"
    # a line taken out of the middle of the level 2 code
    code_lines = slides["s08"]["code"].splitlines()
    slides["s08"]["code"] = "\n".join(code_lines[:2] + code_lines[3:])
    problems = check_level_facts(outline, reference)
    assert sorted(p["slide"] for p in problems) == ["s05", "s08"]