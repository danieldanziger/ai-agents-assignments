"""The three planned failures from step 8, run without any model.

For each case we break something on purpose, build, and record what the checks caught.
Then we apply the fix and build the next version, to show the failure was handled
(build_deck reports "failed" and never claims success while a check fails).

Run from the repo root:
    uv run python assignment3/failure_cases.py
The report is saved to assignment3/reports/failure_cases.json
"""
import copy
import json
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from deck_builder import WORKSPACE, build_deck_in

ASSIGNMENT_DIR = Path(__file__).resolve().parent
SAMPLE_OUTLINE = ASSIGNMENT_DIR / "tests" / "sample_outline.json"
REPORT_PATH = ASSIGNMENT_DIR / "reports" / "failure_cases.json"


def make_workspace(outline: dict) -> Path:
    """A temporary workspace with the real sources list and the given outline."""
    workspace = Path(tempfile.mkdtemp(prefix="failure_case_"))
    shutil.copyfile(WORKSPACE / "sources.json", workspace / "sources.json")
    write_outline(workspace, outline)
    return workspace


def write_outline(workspace: Path, outline: dict):
    (workspace / "outline.json").write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")


def short(result: dict) -> dict:
    return {"status": result["status"], "slide_count": result["slide_count"],
            "failed_checks": result["failed_checks"]}


def case_missing_level(good_outline: dict) -> dict:
    broken = copy.deepcopy(good_outline)
    for slide in broken["slides"]:
        if slide["level"] == 4:
            slide["level"] = 3  # the level-4 slides are now labelled as level 3, so level 4 is missing

    workspace = make_workspace(broken)
    first_build = build_deck_in(workspace, "/outline.json", "deck_v1.pptx")
    write_outline(workspace, good_outline)  # the fix: label the slides as level 4 again
    second_build = build_deck_in(workspace, "/outline.json", "deck_v2.pptx")
    shutil.rmtree(workspace)
    return {
        "case": "missing level",
        "what_we_broke": "slides s13-s15 were labelled level 3 instead of level 4",
        "broken_build": short(first_build),
        "how_it_was_handled": "build_deck returned status 'failed' with a coverage error. "
                              "The slides were fixed in the outline and the next version was built.",
        "after_fix": short(second_build),
    }


def case_output_outside_folder(good_outline: dict) -> dict:
    workspace = make_workspace(good_outline)
    first_build = build_deck_in(workspace, "/outline.json", "../outside.pptx")
    written_outside = (workspace / "outside.pptx").exists() or (workspace.parent / "outside.pptx").exists()
    second_build = build_deck_in(workspace, "/outline.json", "deck_v1.pptx")
    shutil.rmtree(workspace)
    return {
        "case": "output path outside the folder",
        "what_we_broke": "output_name was '../outside.pptx'",
        "broken_build": short(first_build),
        "file_written_outside": written_outside,
        "how_it_was_handled": "build_deck rejected the name before building anything, so no file was written. "
                              "The build was repeated with a plain file name.",
        "after_fix": short(second_build),
    }


def case_layout_violation(good_outline: dict) -> dict:
    broken = copy.deepcopy(good_outline)
    slide = next(s for s in broken["slides"] if s["id"] == "s07")
    slide["bullets"] = slide["bullets"] + [
        "נקודה נוספת שלא הייתה צריכה להיות כאן",
        "ועוד נקודה",
        "ועוד אחת",
        "נקודה ארוכה מאוד שממשיכה וממשיכה הרבה מעבר לאורך שה־Skill מרשה לנקודה אחת בשקופית, כך שהיא לא תיכנס בשורה",
        "ונקודה אחרונה",
    ]

    workspace = make_workspace(broken)
    first_build = build_deck_in(workspace, "/outline.json", "deck_v1.pptx")
    write_outline(workspace, good_outline)  # the fix: cut the slide back to its 3 short bullets
    second_build = build_deck_in(workspace, "/outline.json", "deck_v2.pptx")
    shutil.rmtree(workspace)
    return {
        "case": "layout violation",
        "what_we_broke": "slide s07 got 8 bullets, one of them longer than 90 characters",
        "broken_build": short(first_build),
        "how_it_was_handled": "build_deck returned status 'failed' with density errors for s07. "
                              "The text was cut (not the font size) and the next version was built.",
        "after_fix": short(second_build),
    }


def run_all_cases(save_report: bool = True) -> list[dict]:
    good_outline = json.loads(SAMPLE_OUTLINE.read_text(encoding="utf-8"))
    cases = [case_missing_level(good_outline), case_output_outside_folder(good_outline),
             case_layout_violation(good_outline)]
    if save_report:
        REPORT_PATH.parent.mkdir(exist_ok=True)
        report = {"created": datetime.now().isoformat(timespec="seconds"),
                  "outline_used": "tests/sample_outline.json", "cases": cases}
        REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return cases


if __name__ == "__main__":
    for case in run_all_cases():
        print(f"\n=== {case['case']} ===")
        print("broke:", case["what_we_broke"])
        print("first build:", case["broken_build"]["status"])
        for failure in case["broken_build"]["failed_checks"]:
            print(f"  - [{failure['check']}] {failure['slide'] or ''} {failure['problem']}")
        print("after the fix:", case["after_fix"]["status"], f"({case['after_fix']['slide_count']} slides)")
    print(f"\nreport saved to {REPORT_PATH}")