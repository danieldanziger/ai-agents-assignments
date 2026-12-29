"""Offline test of the whole step-7 loop with a scripted fake model (no API calls).

The fake model "plays" an agent: it reads the Skill, tries to overwrite the brief (must be
blocked), writes an outline with one planted problem, builds, then fixes only that slide
after the repair message and builds again.

Run from the repo root:
    uv run pytest assignment3/tests -v
"""
import json
import shutil
import sys
from pathlib import Path

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

ASSIGNMENT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ASSIGNMENT_DIR))
import deck_builder  # noqa: E402
import run_agent  # noqa: E402

SAMPLE_OUTLINE = Path(__file__).parent / "sample_outline.json"


class ScriptedModel(BaseChatModel):
    """Returns the next message from a fixed script on every call."""
    script: list
    step: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        message = self.script[self.step]
        self.step += 1
        return ChatResult(generations=[ChatGeneration(message=message)])


def tool_call(name: str, args: dict, number: int) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{number}"}])


@pytest.fixture
def temp_run(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    shutil.copytree(ASSIGNMENT_DIR / "workspace", workspace,
                    ignore=shutil.ignore_patterns("output", "outline.json", "large_tool_results", "conversation_history"))
    monkeypatch.setattr(deck_builder, "WORKSPACE", workspace)
    monkeypatch.setattr(run_agent, "WORKSPACE", workspace)
    monkeypatch.setattr(run_agent, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr(run_agent, "FINAL_DIR", tmp_path / "final")
    return workspace, tmp_path


def test_full_loop_with_one_repair_round(temp_run):
    workspace, tmp_path = temp_run
    good = json.loads(SAMPLE_OUTLINE.read_text(encoding="utf-8"))
    broken = json.loads(json.dumps(good))
    broken["slides"][4]["notes"] = "קוד קצר"  # planted problem: notes too short on s05

    script = [
        tool_call("read_file", {"file_path": "/skills/four-levels-he-deck/SKILL.md"}, 1),
        tool_call("write_file", {"file_path": "/brief.md", "content": "changed"}, 2),
        tool_call("write_file", {"file_path": "/outline.json",
                                 "content": json.dumps(broken, ensure_ascii=False, indent=2)}, 3),
        tool_call("build_deck", {"spec_path": "/outline.json", "output_name": "deck_v1.pptx"}, 4),
        AIMessage(content="Built deck_v1, one check failed."),
        tool_call("update_slide", {"slide_id": "s05", "field": "notes",
                                   "value": good["slides"][4]["notes"]}, 5),
        tool_call("build_deck", {"spec_path": "/outline.json", "output_name": "deck_v2.pptx"}, 6),
        AIMessage(content="Status ok, /output/deck_v2.pptx, 1 repair round, nothing left."),
    ]
    summary = run_agent.run_pipeline(model=ScriptedModel(script=script), use_fallback=False)

    assert summary["final_status"] == "ok"
    assert summary["stop_reason"] == "all checks passed"
    assert [b["status"] for b in summary["builds"]] == ["failed", "ok"]
    assert summary["repair_rounds_used"] == 1
    assert summary["skill_files_read"] == ["/skills/four-levels-he-deck/SKILL.md"]
    assert (tmp_path / "final" / "deck.pptx").exists()

    run_dir = tmp_path / "reports" / summary["run_id"]
    round_1 = json.loads((run_dir / "round_1.json").read_text(encoding="utf-8"))
    assert round_1["changed_slides_since_last_build"] == ["s05"]  # only the failed slide was touched

    trace = (run_dir / "trace.jsonl").read_text(encoding="utf-8")
    assert "permission denied for write on /brief.md" in trace
    assert (workspace / "brief.md").read_text(encoding="utf-8").startswith("# בריף")


def test_build_limit_stops_the_loop(temp_run, monkeypatch):
    monkeypatch.setattr(run_agent, "MAX_BUILDS", 1)
    broken = json.loads(SAMPLE_OUTLINE.read_text(encoding="utf-8"))
    broken["slides"][4]["notes"] = "קצר"
    script = [
        tool_call("write_file", {"file_path": "/outline.json",
                                 "content": json.dumps(broken, ensure_ascii=False)}, 1),
        tool_call("build_deck", {"spec_path": "/outline.json", "output_name": "deck_v1.pptx"}, 2),
        tool_call("build_deck", {"spec_path": "/outline.json", "output_name": "deck_v2.pptx"}, 3),
        AIMessage(content="Could not fix it."),
    ]
    summary = run_agent.run_pipeline(model=ScriptedModel(script=script), use_fallback=False)

    assert summary["final_status"] == "failed"  # never "ok" while a check fails
    assert summary["remaining_problems"]
    assert len(summary["builds"]) == 1  # the second build was refused by the limit


def test_update_slide_keeps_valid_json(temp_run):
    workspace, _ = temp_run
    outline = json.loads(SAMPLE_OUTLINE.read_text(encoding="utf-8"))
    (workspace / "outline.json").write_text(json.dumps(outline, ensure_ascii=False), encoding="utf-8")

    assert run_agent.update_slide.invoke({"slide_id": "s05", "field": "notes", "value": "הערה חדשה"}) == "updated s05.notes"
    assert run_agent.update_slide.invoke({"slide_id": "s02", "field": "bullets", "value": '["א", "ב"]'}) == "updated s02.bullets"
    assert run_agent.update_slide.invoke({"slide_id": "s02", "field": "bullets", "value": "not a list"}).startswith("error")
    assert run_agent.update_slide.invoke({"slide_id": "s99", "field": "notes", "value": "x"}).startswith("error")

    saved = json.loads((workspace / "outline.json").read_text(encoding="utf-8"))
    slides = {slide["id"]: slide for slide in saved["slides"]}
    assert slides["s05"]["notes"] == "הערה חדשה"
    assert slides["s02"]["bullets"] == ["א", "ב"]