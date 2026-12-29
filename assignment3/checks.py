"""Acceptance checks for the deck (step 8). Plain code, no model.

Four groups, as in the assignment:
  coverage      - slide count, unique ids, all four levels with concept + code + result
  completeness  - notes, sources, valid code, no TODO / placeholders
  density       - the limits from SKILL.md (bullets, code lines, table size...)
  layout        - in the saved .pptx: inside the slide, Hebrew RTL, code LTR + monospace, font sizes

build_deck() runs run_all_checks() after saving, and returns every failure to the agent.
A model saying "looks good" is never used as a check.
"""
import ast
import re
from pathlib import Path

from pptx import Presentation
from pptx.util import Pt

# Same numbers as in SKILL.md, "כללי תצוגה".
LIMITS = {
    "title_chars": 60,
    "bullets_per_slide": 5,
    "bullet_chars": 90,
    "code_lines": 14,
    "code_line_chars": 70,
    "table_rows": 5,
    "table_columns": 4,
    "table_cell_chars": 35,
    "diagram_steps": (3, 5),
    "diagram_step_chars": 25,
    "notes_words": (20, 60),
}
MIN_FONT_PT = 12
MONOSPACE_FONTS = {"Consolas", "Courier New", "DejaVu Sans Mono"}
CODE_SHAPE_NAMES = {"code", "input", "output"}
LEVEL_SLIDE_TYPES = {"concept", "code", "result"}
PLACEHOLDER = re.compile(r"\bTODO\b|\bTBD\b|\.\.\.|…|lorem ipsum", re.IGNORECASE)
HEBREW = re.compile(r"[\u0590-\u05FF]")
LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z_.]{3,}")
CODE_CHAR_WIDTH = 0.55  # a Consolas character is about 0.55 of the font size wide


def problem(check: str, slide_id, text: str) -> dict:
    return {"check": check, "slide": slide_id, "problem": text}


# ---------- coverage ----------

def check_coverage(outline: dict) -> list[dict]:
    problems = []
    slides = outline["slides"]
    if not 20 <= len(slides) <= 24:
        problems.append(problem("coverage", None, f"{len(slides)} slides, must be 20-24"))

    ids = [slide["id"] for slide in slides]
    expected_ids = [f"s{number:02d}" for number in range(1, len(slides) + 1)]
    if len(set(ids)) != len(ids):
        problems.append(problem("coverage", None, "slide ids are not unique"))
    elif ids != expected_ids:
        problems.append(problem("coverage", None, "slide ids must be s01, s02, ... in order"))

    for level in range(1, 5):
        types_in_level = {slide["type"] for slide in slides if slide["level"] == level}
        missing = LEVEL_SLIDE_TYPES - types_in_level
        if missing:
            problems.append(problem("coverage", None, f"level {level} is missing a {', '.join(sorted(missing))} slide"))
    return problems


# ---------- completeness ----------

def text_fields(slide: dict) -> list[str]:
    """Every piece of text on a slide except the code itself."""
    texts = [slide["title"], slide["notes"]]
    for field in ("input", "expected_output", "output", "limitation", "use_when"):
        texts.append(slide.get(field) or "")
    texts += slide.get("bullets") or []
    texts += slide.get("steps") or []
    texts += slide.get("headers") or []
    texts += [cell for row in slide.get("rows") or [] for cell in row]
    return texts


# letters from other scripts (Arabic, Cyrillic) that the model sometimes mixes into Hebrew words
FOREIGN_LETTER = re.compile(r"[\u0600-\u06FF\u0400-\u04FF]")


def check_foreign_letters(outline: dict) -> list[dict]:
    """Hebrew text must not contain letters from another script, like 'המقד' instead of 'המודל'."""
    problems = []
    for slide in outline["slides"]:
        found = sorted({letter for text in text_fields(slide) for letter in FOREIGN_LETTER.findall(text)})
        if found:
            problems.append(problem("completeness", slide["id"],
                                    f"letters from another language in the text: {' '.join(found)}"))
    return problems


def level_section(reference_text: str, level: int) -> str:
    """The part of levels_reference.md about one level: from '## רמה N' to the next '## ' heading."""
    start = reference_text.find(f"\n## רמה {level} ")
    if start == -1:
        return ""
    end = reference_text.find("\n## ", start + 1)
    return reference_text[start:end if end != -1 else None]


def non_empty_lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def check_level_facts(outline: dict, reference_text: str | None) -> list[dict]:
    """Code and measured outputs must be copied from the same level in the facts sheet.

    Code: the lines must be one unbroken piece of that level's code (you may cut the end, not the middle).
    Measured output: every line must appear in that level's section.
    """
    if not reference_text:
        return []
    problems = []
    for slide in outline["slides"]:
        section = level_section(reference_text, slide["level"])
        if not section:
            continue
        if slide.get("code"):
            code_lines = non_empty_lines(slide["code"])
            section_lines = non_empty_lines(section)
            size = len(code_lines)
            if not any(section_lines[i:i + size] == code_lines for i in range(len(section_lines))):
                problems.append(problem("completeness", slide["id"],
                                        f"code is not one unbroken piece of the level {slide['level']} code in levels_reference.md"))
        if slide.get("output_kind") == "measured":
            for field in ("expected_output", "output"):
                missing = [line for line in non_empty_lines(slide.get(field) or "") if line.strip() not in section]
                if missing:
                    problems.append(problem("completeness", slide["id"],
                                            f"measured {field} is not in the level {slide['level']} results: {missing[0]!r}"))
    return problems


def check_known_terms(outline: dict, reference_text: str | None) -> list[dict]:
    """Every English word on a slide must appear in the facts sheet (catches typos like 'checkporter')."""
    if not reference_text:
        return []
    reference = reference_text.lower()
    problems = []
    for slide in outline["slides"]:
        texts = [slide["title"], slide.get("limitation") or "", slide.get("use_when") or ""]
        texts += (slide.get("bullets") or []) + (slide.get("steps") or [])
        texts += [cell for row in [slide.get("headers") or []] + (slide.get("rows") or []) for cell in row]
        unknown = sorted({word.strip(".") for text in texts for word in LATIN_WORD.findall(text)
                          if word.strip(".").lower() not in reference})
        if unknown:
            problems.append(problem("completeness", slide["id"],
                                    f"terms not found in levels_reference.md (typo or invented?): {', '.join(unknown)}"))
    return problems


def check_completeness(outline: dict, known_source_ids: set[str]) -> list[dict]:
    problems = []
    low, high = LIMITS["notes_words"]
    for slide in outline["slides"]:
        slide_id = slide["id"]
        word_count = len(slide["notes"].split())
        if slide["type"] != "title" and not low <= word_count <= high:
            problems.append(problem("completeness", slide_id, f"notes have {word_count} words, must be {low}-{high} (write 3 full sentences, 30-45 words)"))
        if slide["type"] != "title" and not slide["source_ids"]:
            problems.append(problem("completeness", slide_id, "no source_ids"))
        unknown = [i for i in slide["source_ids"] if i not in known_source_ids]
        if unknown:
            problems.append(problem("completeness", slide_id, f"unknown source ids: {', '.join(unknown)}"))
        if slide.get("code"):
            try:
                ast.parse(slide["code"])
            except SyntaxError as error:
                problems.append(problem("completeness", slide_id, f"code is not valid Python: {error.msg} (line {error.lineno})"))
        # "..." is fine inside Python code, so code is only checked for TODO
        found = [PLACEHOLDER.search(text) for text in text_fields(slide)]
        found.append(re.search(r"\bTODO\b", slide.get("code") or ""))
        first = next((match for match in found if match), None)
        if first:
            problems.append(problem("completeness", slide_id, f"placeholder text left: {first.group(0)!r}"))
    return problems


# ---------- density (limits from SKILL.md) ----------

def check_density(outline: dict) -> list[dict]:
    problems = []
    for slide in outline["slides"]:
        slide_id = slide["id"]

        def too_long(what: str, text: str, limit: int):
            if len(text) > limit:
                problems.append(problem("density", slide_id, f"{what} has {len(text)} characters, limit {limit}"))

        too_long("title", slide["title"], LIMITS["title_chars"])

        bullets = slide.get("bullets") or []
        if len(bullets) > LIMITS["bullets_per_slide"]:
            problems.append(problem("density", slide_id, f"{len(bullets)} bullets, limit {LIMITS['bullets_per_slide']}"))
        for bullet in bullets:
            too_long("a bullet", bullet, LIMITS["bullet_chars"])

        if slide.get("code"):
            code_lines = slide["code"].rstrip("\n").split("\n")
            if len(code_lines) > LIMITS["code_lines"]:
                problems.append(problem("density", slide_id, f"code has {len(code_lines)} lines, limit {LIMITS['code_lines']}"))
            for line in code_lines:
                too_long("a code line", line, LIMITS["code_line_chars"])

        if slide.get("rows") is not None:
            if len(slide["rows"]) > LIMITS["table_rows"]:
                problems.append(problem("density", slide_id, f"table has {len(slide['rows'])} rows, limit {LIMITS['table_rows']}"))
            all_rows = [slide["headers"]] + slide["rows"]
            if any(len(row) != len(slide["headers"]) for row in all_rows):
                problems.append(problem("density", slide_id, "table rows have different numbers of cells"))
            if len(slide["headers"]) > LIMITS["table_columns"]:
                problems.append(problem("density", slide_id, f"table has {len(slide['headers'])} columns, limit {LIMITS['table_columns']}"))
            for cell in [cell for row in all_rows for cell in row]:
                too_long("a table cell", cell, LIMITS["table_cell_chars"])

        if slide.get("steps") is not None:
            low, high = LIMITS["diagram_steps"]
            if not low <= len(slide["steps"]) <= high:
                problems.append(problem("density", slide_id, f"diagram has {len(slide['steps'])} steps, must be {low}-{high}"))
            for step in slide["steps"]:
                too_long("a diagram step", step, LIMITS["diagram_step_chars"])
    return problems


# ---------- layout (in the saved file) ----------

def check_layout(pptx_path: Path, outline: dict) -> list[dict]:
    problems = []
    deck = Presentation(str(pptx_path))
    width, height = deck.slide_width, deck.slide_height

    for slide, slide_spec in zip(deck.slides, outline["slides"]):
        slide_id = slide_spec["id"]
        for shape in slide.shapes:
            inside = (shape.left >= 0 and shape.top >= 0
                      and shape.left + shape.width <= width and shape.top + shape.height <= height)
            if not inside:
                problems.append(problem("layout", slide_id, f"shape '{shape.name}' is outside the slide"))
            if not shape.has_text_frame:
                continue

            is_code = shape.name in CODE_SHAPE_NAMES
            if is_code and not shape.text_frame.word_wrap:
                # code does not wrap, so a long line would run out of its box
                usable_width = shape.width - shape.text_frame.margin_left - shape.text_frame.margin_right
                for paragraph in shape.text_frame.paragraphs:
                    if paragraph.runs and paragraph.runs[0].font.size:
                        line_width = len(paragraph.text) * CODE_CHAR_WIDTH * paragraph.runs[0].font.size
                        if line_width > usable_width:
                            problems.append(problem("layout", slide_id, f"a line in '{shape.name}' is wider than its box"))
                            break
            for paragraph in shape.text_frame.paragraphs:
                if not paragraph.text.strip():
                    continue
                direction = paragraph._p.pPr.get("rtl") if paragraph._p.pPr is not None else None
                if is_code:
                    if direction == "1":
                        problems.append(problem("layout", slide_id, f"code in '{shape.name}' is not left-to-right"))
                    if any(run.font.name not in MONOSPACE_FONTS for run in paragraph.runs):
                        problems.append(problem("layout", slide_id, f"code in '{shape.name}' is not in a monospace font"))
                elif HEBREW.search(paragraph.text) and direction != "1":
                    problems.append(problem("layout", slide_id, f"Hebrew text in '{shape.name}' is not right-to-left"))
                for run in paragraph.runs:
                    if run.font.size is not None and run.font.size < Pt(MIN_FONT_PT):
                        problems.append(problem("layout", slide_id,
                                                f"font {run.font.size.pt:.0f}pt in '{shape.name}' is below {MIN_FONT_PT}pt"))
                        break
    return problems


def run_all_checks(outline: dict, pptx_path: Path, known_source_ids: set[str],
                   reference_text: str | None = None) -> list[dict]:
    return (check_coverage(outline) + check_completeness(outline, known_source_ids)
            + check_known_terms(outline, reference_text) + check_foreign_letters(outline)
            + check_level_facts(outline, reference_text)
            + check_density(outline) + check_layout(pptx_path, outline))