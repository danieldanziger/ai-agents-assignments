"""The outline format: what a correct outline.json looks like.

Used in two places:
  - The agent reads the generated schema file
    (workspace/skills/four-levels-he-deck/references/outline_schema.json).
  - The notebook calls validate_outline() as the schema check before building.

Run this file once to (re)write the schema file:
    uv run python assignment3/outline_models.py
"""
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

SCHEMA_PATH = (Path(__file__).parent / "workspace" / "skills" / "four-levels-he-deck"
               / "references" / "outline_schema.json")

SlideType = Literal["title", "bullets", "concept", "code", "result", "table", "diagram", "sources"]

# Extra fields each slide type has to fill in (on top of the common ones).
REQUIRED_BY_TYPE = {
    "bullets": ["bullets"],
    "concept": ["bullets"],
    "code": ["code", "input", "expected_output", "output_kind"],
    "result": ["output", "output_kind", "limitation", "use_when"],
    "table": ["headers", "rows"],
    "diagram": ["steps"],
}


class Slide(BaseModel):
    """One slide. Besides the common fields, each type must fill in:
    bullets/concept: bullets | code: code, input, expected_output, output_kind |
    result: output, output_kind, limitation, use_when | table: headers, rows |
    diagram: steps (+ optional diagram_style) | title/sources: nothing extra."""

    model_config = ConfigDict(extra="forbid")  # a typo like "note" instead of "notes" fails

    # common to every slide
    id: str = Field(pattern=r"^s\d{2}$", description="Slide id: s01, s02, ... in order.")
    title: str = Field(min_length=1)
    level: int = Field(ge=0, le=4, description="1-4 for the four levels, 0 for general slides.")
    type: SlideType
    notes: str = Field(description="Speaker notes in Hebrew, 20-60 words (s01 may be shorter).")
    source_ids: list[str] = Field(description="Ids that exist in /sources.json.")

    # bullets / concept
    bullets: list[str] | None = None
    # code
    code: str | None = None
    depends_on: str | None = Field(None, description="Id of an earlier code slide this code builds on.")
    input: str | None = None
    expected_output: str | None = None
    # result
    output: str | None = None
    limitation: str | None = None
    use_when: str | None = None
    # code and result
    output_kind: Literal["measured", "illustrative"] | None = Field(
        None, description="measured = really run; illustrative = example output.")
    # table
    headers: list[str] | None = None
    rows: list[list[str]] | None = None
    # diagram
    steps: list[str] | None = None
    diagram_style: Literal["flow", "layers"] | None = Field(
        None, description="flow = steps with arrows (default); layers = stacked layers, steps[0] at the bottom.")

    @model_validator(mode="after")
    def check_fields_for_type(self):
        required = REQUIRED_BY_TYPE.get(self.type, [])
        missing = [name for name in required if not getattr(self, name)]
        if missing:
            raise ValueError(f"a {self.type} slide must have these fields filled in: {', '.join(missing)} "
                             f"(see the example slides in SKILL.md)")
        return self


class Outline(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deck_title: str = Field(min_length=1)
    language: Literal["he"]
    slides: list[Slide] = Field(min_length=20, max_length=24)


def validate_outline(path: str | Path) -> tuple[Outline | None, list[str]]:
    """Schema check. Returns (outline, []) if valid, otherwise (None, readable errors)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, [f"outline file not found: {path}"]

    try:
        return Outline.model_validate_json(text), []
    except ValidationError as error:
        return None, [readable_error(problem, text) for problem in error.errors()]


def readable_error(problem: dict, raw_text: str) -> str:
    """Turn 'slides.3' into 's04 (concept)' so the agent knows which slide to fix."""
    location = list(problem["loc"])
    where = ".".join(str(part) for part in location) or "outline"
    if len(location) >= 2 and location[0] == "slides" and isinstance(location[1], int):
        try:
            slide = json.loads(raw_text)["slides"][location[1]]
            field = ".".join(str(part) for part in location[2:])
            where = f"slide {slide.get('id', location[1])} ({slide.get('type', '?')})" + (f" field {field}" if field else "")
        except (ValueError, KeyError, IndexError, TypeError):
            pass
    message = problem["msg"].removeprefix("Value error, ")
    return f"{where}: {message}"


def write_schema_file() -> Path:
    schema = Outline.model_json_schema()
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_PATH.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
    return SCHEMA_PATH


if __name__ == "__main__":
    print("schema written to", write_schema_file())