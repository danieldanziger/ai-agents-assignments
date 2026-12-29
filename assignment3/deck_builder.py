"""build_deck: turns a validated outline.json into one complete PowerPoint deck.

Source: the colors and slide size are reused from the course's slide_kit.py (Lab 4).
What changed from the lab: build_slide() made a new Presentation on every call and
saved over the same file. Here one call builds the whole deck: one Presentation,
all slides, saved once, then reopened and checked.

The agent calls the tool with paths it sees inside its workspace, for example:
    build_deck(spec_path="/outline.json", output_name="deck_v1.pptx")
"""
import json
import re
import shutil
from pathlib import Path

from langchain_core.tools import tool
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from checks import run_all_checks
from outline_models import validate_outline

WORKSPACE = Path(__file__).resolve().parent / "workspace"
OUTPUT_FOLDER = "output"

# Colors from slide_kit.py, plus a darker panel for code boxes.
NAVY = RGBColor(0x0A, 0x25, 0x40)
TEAL = RGBColor(0x00, 0xC2, 0xA8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MIST = RGBColor(0xB9, 0xC4, 0xD0)
PANEL = RGBColor(0x06, 0x18, 0x2A)
DIM = RGBColor(0x1E, 0x3A, 0x5A)

# One accent color per level, so you always know which level a slide belongs to.
LEVEL_COLORS = {
    0: TEAL,                              # general slides
    1: TEAL,                              # building blocks
    2: RGBColor(0xF5, 0xA6, 0x23),        # orchestration - amber
    3: RGBColor(0xFF, 0x7A, 0x6B),        # agent - coral
    4: RGBColor(0xA7, 0x8B, 0xFA),        # agent harness - violet
}

TEXT_FONT = "Arial"     # has Hebrew letters on Windows, Mac and LibreOffice
CODE_FONT = "Consolas"  # monospace

# Font sizes (pt). The layout checks in step 8 use the same minimums.
TITLE_SIZE = 30
BODY_SIZE = 20
CODE_SIZE = 14
SMALL_SIZE = 12

LEVEL_NAMES = {1: "רמה 1 · אבני בניין", 2: "רמה 2 · תזמור",
               3: "רמה 3 · סוכן", 4: "רמה 4 · מסגרת עבודה לסוכן"}

SAFE_FILE_NAME = re.compile(r"^[A-Za-z0-9_\-]+\.pptx$")
LATIN_WORD = re.compile(r"[@A-Za-z][\w@./\-]*")
LTR_MARK = "\u200e"  # invisible mark that keeps "@tool" from turning into "tool@" in Hebrew lines


# ---------- paths ----------

def resolve_spec_path(spec_path: str, workspace: Path) -> Path:
    """Map the agent's path (like /outline.json) to a real file inside the workspace."""
    if ".." in Path(spec_path).parts:
        raise ValueError(f"spec_path may not contain '..': {spec_path}")
    real_path = (workspace / spec_path.lstrip("/\\")).resolve()
    if not real_path.is_relative_to(workspace.resolve()):
        raise ValueError(f"spec_path is outside the workspace: {spec_path}")
    return real_path


def resolve_output_path(output_name: str, workspace: Path) -> Path:
    """output_name must be a plain file name like deck_v1.pptx, nothing else."""
    if not SAFE_FILE_NAME.match(output_name or ""):
        raise ValueError(f"output_name must be a file name like deck_v1.pptx, got: {output_name!r}")
    output_dir = (workspace / OUTPUT_FOLDER).resolve()
    real_path = (output_dir / output_name).resolve()
    # check again after resolving, in case something slipped through
    if not real_path.is_relative_to(output_dir):
        raise ValueError(f"output path is outside {OUTPUT_FOLDER}/: {output_name}")
    if real_path.exists():
        raise ValueError(f"{output_name} already exists, use the next version name")
    return real_path


# ---------- text helpers ----------

def style_run(run, size: int, color: RGBColor, bold: bool = False, code: bool = False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = CODE_FONT if code else TEXT_FONT
    if not code:
        # Hebrew is a "complex script", so it needs its own font entry (a:cs) and language.
        latin = run._r.get_or_add_rPr().find(qn("a:latin"))
        complex_font = latin.makeelement(qn("a:cs"), {"typeface": TEXT_FONT})
        latin.addnext(complex_font)
        run._r.get_or_add_rPr().set("lang", "he-IL")


def mark_latin_words(text: str) -> str:
    """Put an invisible left-to-right mark around English words inside Hebrew text."""
    return LATIN_WORD.sub(lambda match: LTR_MARK + match.group(0) + LTR_MARK, text)


def fill_english_lines(frame, lines: list[str], size: int, color: RGBColor):
    """Plain left-to-right English text (the sources list). No Hebrew settings at all."""
    frame.word_wrap = True
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        set_direction(paragraph, right_to_left=False)
        paragraph.space_after = Pt(4)
        run = paragraph.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.color.rgb = color
        run.font.name = TEXT_FONT
        run._r.get_or_add_rPr().set("lang", "en-US")


def set_direction(paragraph, right_to_left: bool):
    paragraph._p.get_or_add_pPr().set("rtl", "1" if right_to_left else "0")
    paragraph.alignment = PP_ALIGN.RIGHT if right_to_left else PP_ALIGN.LEFT


def fill_text_frame(frame, lines: list[str], size: int, color: RGBColor,
                    bold: bool = False, code: bool = False, space_after: int = 0, center: bool = False):
    frame.word_wrap = not code  # code lines must not wrap
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        set_direction(paragraph, right_to_left=not code)
        if center:
            paragraph.alignment = PP_ALIGN.CENTER
        paragraph.space_after = Pt(space_after)
        run = paragraph.add_run()
        run.text = line if code else mark_latin_words(line)
        style_run(run, size, color, bold, code)


def add_text(slide, left, top, width, height, lines, size, color=WHITE, **options):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    box.name = options.pop("name", "text")
    fill_text_frame(box.text_frame, lines if isinstance(lines, list) else [lines], size, color, **options)
    return box


def add_panel(slide, left, top, width, height, color, name, rounded=False):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    panel = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
    panel.name = name
    panel.fill.solid()
    panel.fill.fore_color.rgb = color
    panel.line.fill.background()
    return panel


def add_code_box(slide, left, top, width, height, text, name="code", size=CODE_SIZE, wrap=False):
    box = add_panel(slide, left, top, width, height, PANEL, name)
    frame = box.text_frame
    frame.vertical_anchor = MSO_ANCHOR.TOP
    frame.margin_left = frame.margin_right = Inches(0.2)
    frame.margin_top = Inches(0.15)
    fill_text_frame(frame, text.rstrip("\n").split("\n"), size, WHITE, code=True)
    frame.word_wrap = wrap  # real code never wraps; the small input/output boxes may
    return box


# ---------- slide templates ----------

def add_frame(slide, slide_spec: dict, slide_number: int):
    """Background, level tag, title, rule, source ids and slide number - same on every content slide."""
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = NAVY
    level = slide_spec["level"]
    accent = LEVEL_COLORS[level]
    if level in LEVEL_NAMES:
        add_text(slide, 7.8, 0.3, 5.0, 0.4, LEVEL_NAMES[level], SMALL_SIZE, accent, bold=True, name="level")
        add_progress_bar(slide, level)
    add_text(slide, 0.5, 0.65, 12.33, 0.9, slide_spec["title"], TITLE_SIZE, WHITE, bold=True, name="title")
    add_panel(slide, 10.63, 1.55, 2.2, 0.05, accent, "rule")
    if slide_spec["source_ids"] and slide_spec["type"] != "sources":
        # Hebrew label and English ids in separate boxes: mixing them in one line
        # made some viewers (WPS) shuffle the ids around.
        add_text(slide, 11.9, 6.95, 0.93, 0.35, "מקורות:", SMALL_SIZE, MIST, name="sources_label")
        ids_box = add_text(slide, 4.5, 6.95, 7.4, 0.35, " · ".join(slide_spec["source_ids"]),
                           SMALL_SIZE, MIST, name="sources")
        ids_paragraph = ids_box.text_frame.paragraphs[0]
        set_direction(ids_paragraph, right_to_left=False)
        ids_paragraph.alignment = PP_ALIGN.RIGHT  # sits right next to the label
    add_text(slide, 0.5, 6.95, 1.0, 0.35, str(slide_number), SMALL_SIZE, MIST, code=True, name="number")


def add_progress_bar(slide, level: int):
    """4 small segments, filled up to the current level. Level 1 is on the right (RTL)."""
    for segment in range(1, 5):
        left = 0.5 + (4 - segment) * 0.62
        color = LEVEL_COLORS[segment] if segment <= level else DIM
        add_panel(slide, left, 0.42, 0.54, 0.09, color, f"progress_{segment}")


def draw_title(slide, slide_spec, outline):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = NAVY
    add_text(slide, 0.5, 2.3, 12.33, 1.4, outline["deck_title"], 40, WHITE, bold=True, name="title")
    add_panel(slide, 10.63, 3.75, 2.2, 0.06, TEAL, "rule")
    if slide_spec["title"] != outline["deck_title"]:  # don't repeat the same line twice
        add_text(slide, 0.5, 4.0, 12.33, 1.0, slide_spec["title"], 22, MIST, name="subtitle")


def draw_bullets(slide, slide_spec, outline):
    for index, point in enumerate(slide_spec["bullets"]):
        top = 1.95 + index * 0.92
        add_panel(slide, 12.6, top + 0.16, 0.16, 0.16, LEVEL_COLORS[slide_spec["level"]], f"marker_{index + 1}")
        add_text(slide, 0.5, top, 11.9, 0.85, point, BODY_SIZE, name=f"bullet_{index + 1}")


def draw_code(slide, slide_spec, outline):
    accent = LEVEL_COLORS[slide_spec["level"]]
    add_code_box(slide, 0.5, 1.9, 8.2, 4.85, slide_spec["code"], name="code")
    add_text(slide, 8.95, 1.85, 3.88, 0.4, "קלט", SMALL_SIZE + 2, accent, bold=True, name="input_label")
    add_code_box(slide, 8.95, 2.3, 3.88, 1.3, slide_spec["input"], name="input", size=SMALL_SIZE, wrap=True)
    label = "פלט צפוי (נמדד)" if slide_spec["output_kind"] == "measured" else "פלט צפוי (להמחשה)"
    add_text(slide, 8.95, 3.75, 3.88, 0.4, label, SMALL_SIZE + 2, accent, bold=True, name="output_label")
    add_code_box(slide, 8.95, 4.2, 3.88, 1.75, slide_spec["expected_output"], name="output", size=SMALL_SIZE, wrap=True)
    if slide_spec.get("depends_on"):
        add_text(slide, 8.95, 6.05, 3.88, 0.4, f"ממשיך את שקופית {slide_spec['depends_on']}",
                 SMALL_SIZE, MIST, name="depends_on")


def draw_result(slide, slide_spec, outline):
    accent = LEVEL_COLORS[slide_spec["level"]]
    label = "פלט (נמדד)" if slide_spec["output_kind"] == "measured" else "פלט (להמחשה)"
    add_text(slide, 0.5, 1.8, 12.33, 0.4, label, SMALL_SIZE + 2, accent, bold=True, name="output_label")
    add_code_box(slide, 0.5, 2.25, 12.33, 1.9, slide_spec["output"], name="output")
    cards = [("מגבלה", slide_spec["limitation"], 6.73), ("מתי להשתמש", slide_spec["use_when"], 0.5)]
    for heading, text, left in cards:
        add_panel(slide, left, 4.4, 6.1, 2.35, PANEL, f"card_{heading}", rounded=True)
        add_text(slide, left + 0.2, 4.5, 5.7, 0.45, heading, BODY_SIZE, accent, bold=True, name=f"card_title_{heading}")
        add_text(slide, left + 0.2, 5.0, 5.7, 1.65, text, BODY_SIZE - 2, name=f"card_text_{heading}")


def draw_table(slide, slide_spec, outline):
    # python-pptx has no right-to-left tables that every viewer respects, so we
    # reverse the columns ourselves: the first column ends up on the right.
    rows = [list(reversed(row)) for row in [slide_spec["headers"]] + slide_spec["rows"]]
    height = 0.6 * len(rows)
    shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(0.5), Inches(1.9), Inches(12.33), Inches(height))
    shape.name = "table"
    table = shape.table
    for row_index, row in enumerate(rows):
        for column_index, cell_text in enumerate(row):
            cell = table.cell(row_index, column_index)
            cell.fill.solid()
            cell.fill.fore_color.rgb = TEAL if row_index == 0 else PANEL
            color = NAVY if row_index == 0 else WHITE
            fill_text_frame(cell.text_frame, [cell_text], SMALL_SIZE + 3, color, bold=row_index == 0)


def draw_diagram(slide, slide_spec, outline):
    if slide_spec.get("diagram_style") == "layers":
        draw_layers(slide, slide_spec["steps"])
    else:
        draw_flow(slide, slide_spec["steps"])


def draw_layers(slide, steps: list[str]):
    """Stacked layers: steps[0] is the bottom layer. Upper layers are narrower, like a pyramid."""
    layer_height, gap = 0.85, 0.12
    bottom = 6.55
    for index, step in enumerate(steps):
        width = 11.0 - index * 1.0
        left = 0.5 + (12.33 - width) / 2
        top = bottom - (index + 1) * layer_height - index * gap
        color = LEVEL_COLORS[index + 1] if len(steps) == 4 else TEAL
        layer = add_panel(slide, left, top, width, layer_height, color, f"layer_{index + 1}", rounded=True)
        layer.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        fill_text_frame(layer.text_frame, [step], BODY_SIZE, NAVY, bold=True, center=True)


def draw_flow(slide, steps: list[str]):
    gap = 0.45
    box_width = (12.33 - gap * (len(steps) - 1)) / len(steps)
    for index, step in enumerate(steps):
        left = 12.83 - (index + 1) * box_width - index * gap  # first step on the right (RTL)
        box = add_panel(slide, left, 3.2, box_width, 1.3, TEAL, f"step_{index + 1}", rounded=True)
        box.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        fill_text_frame(box.text_frame, [step], SMALL_SIZE + 4, NAVY, bold=True, center=True)
        if index < len(steps) - 1:
            arrow = slide.shapes.add_shape(MSO_SHAPE.LEFT_ARROW, Inches(left - gap + 0.07), Inches(3.7),
                                           Inches(gap - 0.14), Inches(0.3))
            arrow.name = f"arrow_{index + 1}"
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = MIST
            arrow.line.fill.background()


def draw_sources(slide, slide_spec, outline):
    # every source cited anywhere in the deck, in order of first use
    cited_ids = list(dict.fromkeys(i for s in outline["slides"] for i in s["source_ids"]))
    known = {source["id"]: source for source in outline["_sources"]}
    lines = [f"{known[i]['title']} - {known[i]['url']}" for i in cited_ids if i in known]
    middle = (len(lines) + 1) // 2
    for column, (left, part) in enumerate([(6.75, lines[:middle]), (0.5, lines[middle:])]):
        box = slide.shapes.add_textbox(Inches(left), Inches(1.85), Inches(6.0), Inches(4.9))
        box.name = f"sources_list_{column + 1}"
        fill_english_lines(box.text_frame, part, SMALL_SIZE, WHITE)  # titles and URLs are English


TEMPLATES = {"title": draw_title, "bullets": draw_bullets, "concept": draw_bullets, "code": draw_code,
             "result": draw_result, "table": draw_table, "diagram": draw_diagram, "sources": draw_sources}


def add_slide(presentation, slide_spec: dict, outline: dict, slide_number: int):
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])  # blank layout
    if slide_spec["type"] != "title":
        add_frame(slide, slide_spec, slide_number)
    TEMPLATES[slide_spec["type"]](slide, slide_spec, outline)
    slide.notes_slide.notes_text_frame.text = slide_spec["notes"]


# ---------- file checks (the content and layout checks are in step 8) ----------

def check_saved_file(pptx_path: Path, outline: dict) -> list[dict]:
    """Reopen the saved file and compare it with the outline."""
    problems = []
    try:
        reopened = Presentation(str(pptx_path))
    except Exception as error:
        return [{"check": "file_opens", "slide": None, "problem": f"cannot reopen the file: {error}"}]

    if len(reopened.slides) != len(outline["slides"]):
        problems.append({"check": "slide_count", "slide": None,
                         "problem": f"{len(reopened.slides)} slides in the file, {len(outline['slides'])} in the outline"})

    for slide, slide_spec in zip(reopened.slides, outline["slides"]):
        texts = [shape.text_frame.text.replace(LTR_MARK, "") for shape in slide.shapes if shape.has_text_frame]
        expected_title = outline["deck_title"] if slide_spec["type"] == "title" else slide_spec["title"]
        if expected_title not in texts:
            problems.append({"check": "title_written", "slide": slide_spec["id"], "problem": "title not found in the file"})
        if slide.notes_slide.notes_text_frame.text != slide_spec["notes"]:
            problems.append({"check": "notes_written", "slide": slide_spec["id"], "problem": "notes not written to the file"})
    return problems


# ---------- the tool ----------

def build_deck_in(workspace: Path, spec_path: str, output_name: str) -> dict:
    """The real work. Kept separate from the @tool so tests can use a temporary workspace."""
    result = {"status": "failed", "path": None, "slide_count": 0, "failed_checks": []}
    try:
        spec_file = resolve_spec_path(spec_path, workspace)
        output_file = resolve_output_path(output_name, workspace)
    except ValueError as error:
        result["failed_checks"].append({"check": "paths", "slide": None, "problem": str(error)})
        return result

    # keep the outline this build was made from, also when it fails (for the round reports)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    if spec_file.exists():
        shutil.copyfile(spec_file, output_file.with_name(output_file.stem + "_outline.json"))

    parsed, schema_errors = validate_outline(spec_file)
    if schema_errors:
        result["failed_checks"] += [{"check": "schema", "slide": None, "problem": e} for e in schema_errors]
        return result

    outline = parsed.model_dump()
    outline["_sources"] = json.loads((workspace / "sources.json").read_text(encoding="utf-8"))["sources"]

    presentation = Presentation()
    presentation.slide_width = Inches(13.333)
    presentation.slide_height = Inches(7.5)
    for number, slide_spec in enumerate(outline["slides"], start=1):
        add_slide(presentation, slide_spec, outline, number)

    presentation.save(str(output_file))  # saved once, after all slides were added

    result["path"] = f"/{OUTPUT_FOLDER}/{output_file.name}"
    known_source_ids = {source["id"] for source in outline["_sources"]}
    reference_path = workspace / "skills" / "four-levels-he-deck" / "references" / "levels_reference.md"
    reference_text = reference_path.read_text(encoding="utf-8") if reference_path.exists() else None
    result["failed_checks"] = (check_saved_file(output_file, outline)
                               + run_all_checks(outline, output_file, known_source_ids, reference_text))
    result["slide_count"] = len(Presentation(str(output_file)).slides)
    result["status"] = "ok" if not result["failed_checks"] else "failed"
    return result


@tool
def build_deck(spec_path: str, output_name: str) -> dict:
    """Build one complete PowerPoint deck from a validated outline JSON file.

    spec_path: the outline inside your workspace, for example "/outline.json".
    output_name: a plain file name like "deck_v1.pptx". Use a new name for every build.
    Returns status ("ok" or "failed"), path, slide_count and failed_checks.
    """
    return build_deck_in(WORKSPACE, spec_path, output_name)


if __name__ == "__main__":
    # Local build without any model (also the "rebuild from the outline" command in the README):
    #   uv run python assignment3/deck_builder.py /outline.json deck_local_v1.pptx
    # Or build the hand-made test outline into the ignored scratch folder, just to look at it:
    #   uv run python assignment3/deck_builder.py --sample
    import sys

    if sys.argv[1:] == ["--sample"]:
        from datetime import datetime

        sample_workspace = WORKSPACE.parent / "scratch" / "sample_workspace"
        sample_workspace.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(WORKSPACE / "sources.json", sample_workspace / "sources.json")
        shutil.copyfile(WORKSPACE.parent / "tests" / "sample_outline.json", sample_workspace / "outline.json")
        # a new name every time, so an older sample that is still open in PowerPoint is not a problem
        sample_name = f"deck_sample_{datetime.now():%H%M%S}.pptx"
        print(build_deck_in(sample_workspace, "/outline.json", sample_name))
        print("open:", sample_workspace / OUTPUT_FOLDER / sample_name)
    else:
        print(build_deck_in(WORKSPACE, sys.argv[1], sys.argv[2]))