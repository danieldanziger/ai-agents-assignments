"""Step 7: the full run - brief -> outline -> build_deck -> checks -> at most 2 repair rounds.

The Deep Agent gets a short prompt. Everything about how to build the deck comes from the Skill.
Python only controls the limits and the repair loop:
  - at most 3 builds in total (the first build + 2 repair rounds), enforced inside the tool
  - a model call limit per round and for the whole run, plus a time limit
  - after every build: a round report (what failed, which slides changed, the result)
  - a trace of every model call and tool call (this is our evidence that SKILL.md was read)
  - an explicit final status, never "ok" while a check fails

Run from the notebook, or from the repo root:
    uv run python assignment3/run_agent.py
"""
import json
import shutil
import time
from datetime import datetime
from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from deepagents.middleware.filesystem import FilesystemPermission
from langchain.agents.middleware import ModelCallLimitMiddleware, wrap_model_call, wrap_tool_call
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

import deck_builder
from model_setup import FALLBACK_MODELS, MAIN_MODEL, make_fallback_middleware, make_model

ASSIGNMENT_DIR = Path(__file__).resolve().parent
WORKSPACE = deck_builder.WORKSPACE
REPORTS_DIR = ASSIGNMENT_DIR / "reports"
FINAL_DIR = ASSIGNMENT_DIR / "final"

MAX_REPAIR_ROUNDS = 2
MAX_BUILDS = 1 + MAX_REPAIR_ROUNDS
MODEL_CALLS_PER_ROUND = 40
MODEL_CALLS_PER_RUN = 100
MAX_MINUTES = 25
PROVIDER_RETRIES = 3          # a busy / slow provider (429, 503, 504) gets the round retried after a pause
RETRY_WAIT_SECONDS = 60
TRANSIENT_ERRORS = ("429", "503", "504", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE_EXCEEDED")

# Kept short on purpose: the rules are in the Skill, not here.
SYSTEM_PROMPT = "You create teaching presentations. Check your skills before you start."
FIRST_MESSAGE = "Create the deck described in /brief.md. Write the outline to /outline.json and build it with build_deck."

# The agent may only write the outline. Skills, brief, sources and outputs are read-only for it.
PERMISSIONS = [
    FilesystemPermission(operations=["write"], paths=["/outline.json"], mode="allow"),
    FilesystemPermission(operations=["write"], paths=["/**"], mode="deny"),
]


def shorten(value, limit: int = 300) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + f"... ({len(text)} chars)"


class RunRecorder:
    """Writes the trace and the round reports for one run."""

    def __init__(self, run_dir: Path):
        self.run_dir = run_dir
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.trace_path = run_dir / "trace.jsonl"
        self.started = time.time()
        self.model_calls = 0
        self.builds: list[dict] = []

    def log(self, event: dict):
        event = {"seconds": round(time.time() - self.started, 1), **event}
        with self.trace_path.open("a", encoding="utf-8") as trace:
            trace.write(json.dumps(event, ensure_ascii=False) + "\n")

    def minutes(self) -> float:
        return (time.time() - self.started) / 60

    def record_build(self, output_name: str, result: dict):
        changed = self.changed_slides(output_name)
        report = {
            "round": len(self.builds),  # 0 = first build, 1-2 = repair rounds
            "kind": "first build" if not self.builds else "repair",
            "output_name": output_name,
            "status": result["status"],
            "slide_count": result["slide_count"],
            "failed_checks": result["failed_checks"],
            "changed_slides_since_last_build": changed,
        }
        self.builds.append({**report, "path": result["path"]})
        (self.run_dir / f"round_{report['round']}.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    def changed_slides(self, output_name: str) -> list[str]:
        """Compare this build's outline with the previous build's outline, slide by slide."""
        current = load_kept_outline(output_name)
        previous = load_kept_outline(self.builds[-1]["output_name"]) if self.builds else None
        if current is None or previous is None:
            return []
        old_slides = {s.get("id"): s for s in previous.get("slides", [])}
        return [s.get("id") for s in current.get("slides", []) if old_slides.get(s.get("id")) != s]


def load_kept_outline(output_name: str) -> dict | None:
    kept = WORKSPACE / deck_builder.OUTPUT_FOLDER / (Path(output_name).stem + "_outline.json")
    try:
        return json.loads(kept.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None


def make_trace_middleware(recorder: RunRecorder) -> list:
    @wrap_model_call
    def count_model_calls(request, handler):
        recorder.model_calls += 1
        recorder.log({"event": "model_call", "number": recorder.model_calls})
        return handler(request)

    @wrap_tool_call
    def trace_tool_calls(request, handler):
        call = request.tool_call
        recorder.log({"event": "tool_call", "tool": call["name"], "args": shorten(call["args"])})
        result = handler(request)
        recorder.log({"event": "tool_result", "tool": call["name"], "result": shorten(getattr(result, "content", result))})
        return result

    return [count_model_calls, trace_tool_calls]


def make_limited_build_tool(recorder: RunRecorder):
    """build_deck from deck_builder.py, plus the hard limit on builds and the round reports."""

    @tool
    def build_deck(spec_path: str, output_name: str) -> dict:
        """Build one complete PowerPoint deck from a validated outline JSON file.

        spec_path: the outline inside your workspace, for example "/outline.json".
        output_name: a plain file name like "deck_v1.pptx". Use a new name for every build.
        Returns status ("ok" or "failed"), path, slide_count and failed_checks.
        """
        if len(recorder.builds) >= MAX_BUILDS:
            return {"status": "failed", "path": None, "slide_count": 0, "failed_checks": [
                {"check": "limit", "slide": None,
                 "problem": f"build limit reached ({MAX_BUILDS} builds). Stop and report the remaining problems."}]}
        result = deck_builder.build_deck_in(WORKSPACE, spec_path, output_name)
        recorder.record_build(output_name, result)
        # a short to-do list, so the agent does not skip slides while repairing
        slide_ids = {failure["slide"] for failure in result["failed_checks"] if failure["slide"]}
        return result | {"slides_to_fix": sorted(slide_ids)}

    return build_deck


# fields that hold a list; the agent sends them as a JSON list in a string
LIST_FIELDS = {"bullets", "steps", "headers", "rows", "source_ids"}


@tool
def update_slide(slide_id: str, field: str, value: str) -> str:
    """Change one field of one slide in /outline.json. Use this for every repair.

    slide_id: for example "s05".
    field: for example "notes", "code", "expected_output", "title".
    value: the new text. For bullets, steps, headers, rows or source_ids send a JSON list,
           for example '["first bullet", "second bullet"]'.
    """
    # Editing the raw JSON text with edit_file broke the file twice (runs 211524, 220850),
    # so repairs go through this tool, which always writes valid JSON.
    outline_path = WORKSPACE / "outline.json"
    try:
        outline = json.loads(outline_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return f"error: cannot read /outline.json ({error})"
    slides = {slide["id"]: slide for slide in outline.get("slides", [])}
    if slide_id not in slides:
        return f"error: no slide {slide_id!r}"
    if field in LIST_FIELDS:
        try:
            new_value = json.loads(value)
        except json.JSONDecodeError:
            return f"error: {field} must be a JSON list"
        if not isinstance(new_value, list):
            return f"error: {field} must be a JSON list"
    else:
        new_value = value
    slides[slide_id][field] = new_value
    outline_path.write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"updated {slide_id}.{field}"


def build_agent(recorder: RunRecorder, model=None, use_fallback: bool = True):
    middleware = make_trace_middleware(recorder)
    middleware.append(ModelCallLimitMiddleware(run_limit=MODEL_CALLS_PER_ROUND,
                                               thread_limit=MODEL_CALLS_PER_RUN, exit_behavior="end"))
    if use_fallback:
        middleware.append(make_fallback_middleware())
    return create_deep_agent(
        model=model or make_model(),
        tools=[make_limited_build_tool(recorder), update_slide],
        system_prompt=SYSTEM_PROMPT,
        backend=FilesystemBackend(root_dir=str(WORKSPACE), virtual_mode=True),
        skills=["/skills/"],
        permissions=PERMISSIONS,
        middleware=middleware,
        checkpointer=InMemorySaver(),  # the repair rounds continue the same conversation
    )


def repair_message(last_build: dict, next_name: str) -> str:
    problems = "\n".join(f"- [{p['check']}] {p['slide'] or 'deck'}: {p['problem']}" for p in last_build["failed_checks"])
    return (f"build_deck reported these problems in {last_build['output_name']}:\n{problems}\n"
            f"Fix only these problems in /outline.json, then build it as {next_name}.")


def clean_workspace():
    """Remove what a previous run left, so this run starts from the brief only."""
    for leftover in ["outline.json"]:
        (WORKSPACE / leftover).unlink(missing_ok=True)
    for folder in [deck_builder.OUTPUT_FOLDER, "large_tool_results", "conversation_history"]:
        shutil.rmtree(WORKSPACE / folder, ignore_errors=True)


def skill_files_read(trace_path: Path) -> list[str]:
    paths = []
    for line in trace_path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event.get("tool") == "read_file" and event["event"] == "tool_call" and "/skills/" in event["args"]:
            paths.append(json.loads(event["args"]).get("file_path", event["args"]) if event["args"].startswith("{") else event["args"])
    return paths


def invoke_with_retries(agent, message: str, config: dict, recorder: RunRecorder):
    """Run one round. If the provider is only busy or slow, wait and continue the same conversation."""
    for attempt in range(PROVIDER_RETRIES + 1):
        try:
            if attempt == 0:
                return agent.invoke({"messages": [{"role": "user", "content": message}]}, config), None
            # continue from the saved state of this thread instead of starting the round again
            return agent.invoke(None, config), None
        except Exception as error:
            error_text = f"{type(error).__name__}: {shorten(str(error), 200)}"
            recorder.log({"event": "error", "attempt": attempt, "detail": error_text})
            if attempt == PROVIDER_RETRIES or not any(code in str(error) for code in TRANSIENT_ERRORS):
                return None, error_text
            time.sleep(RETRY_WAIT_SECONDS * (attempt + 1))
    return None, "no attempts left"


def run_pipeline(model=None, use_fallback: bool = True, max_minutes: float = MAX_MINUTES) -> dict:
    run_id = datetime.now().strftime("run_%Y%m%d_%H%M%S")
    recorder = RunRecorder(REPORTS_DIR / run_id)
    clean_workspace()
    agent = build_agent(recorder, model, use_fallback)
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": 200}

    message, stop_reason, last_answer = FIRST_MESSAGE, None, ""
    for round_number in range(MAX_REPAIR_ROUNDS + 1):
        if recorder.minutes() > max_minutes:
            stop_reason = f"time limit ({max_minutes} minutes)"
            break
        recorder.log({"event": "agent_round", "round": round_number, "message": shorten(message, 500)})
        result, error_text = invoke_with_retries(agent, message, config, recorder)
        if result is None:  # a crash is a result too: we report it, we don't hide it
            stop_reason = f"error: {error_text}"
            break
        last_answer = result["messages"][-1].text

        last_build = recorder.builds[-1] if recorder.builds else None
        if last_build and last_build["status"] == "ok":
            stop_reason = "all checks passed"
            break
        if len(recorder.builds) >= MAX_BUILDS:
            stop_reason = f"build limit reached ({MAX_BUILDS} builds)"
            break
        if recorder.model_calls >= MODEL_CALLS_PER_RUN:
            stop_reason = f"model call limit ({MODEL_CALLS_PER_RUN})"
            break
        next_name = f"deck_v{len(recorder.builds) + 1}.pptx"
        message = (repair_message(last_build, next_name) if last_build else
                   f"No deck was built yet. Write /outline.json if needed and call build_deck with output_name {next_name}.")
    else:
        stop_reason = stop_reason or "no rounds left"

    final_build = recorder.builds[-1] if recorder.builds else None
    final_status = "ok" if final_build and final_build["status"] == "ok" else "failed"
    final_files = copy_final_files(final_build) if final_build and final_build["path"] else {}

    summary = {
        "run_id": run_id,
        "model": MAIN_MODEL if model is None else type(model).__name__,
        "fallback_models": FALLBACK_MODELS if use_fallback else [],
        "limits": {"repair_rounds": MAX_REPAIR_ROUNDS, "builds": MAX_BUILDS,
                   "model_calls_per_round": MODEL_CALLS_PER_ROUND, "model_calls_per_run": MODEL_CALLS_PER_RUN,
                   "minutes": max_minutes},
        "final_status": final_status,
        "stop_reason": stop_reason,
        "builds": [{k: b[k] for k in ("round", "output_name", "status")} | {"failed": len(b["failed_checks"])}
                   for b in recorder.builds],
        "repair_rounds_used": max(len(recorder.builds) - 1, 0),
        "remaining_problems": final_build["failed_checks"] if final_build else ["no deck was built"],
        "model_calls": recorder.model_calls,
        "minutes": round(recorder.minutes(), 1),
        "skill_files_read": skill_files_read(recorder.trace_path),
        "final_files": final_files,
        "agent_final_answer": shorten(last_answer, 800),
    }
    (recorder.run_dir / "run_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def copy_final_files(final_build: dict) -> dict:
    """Copy the last built deck and its outline to final/ (the files we submit)."""
    FINAL_DIR.mkdir(exist_ok=True)
    output_dir = WORKSPACE / deck_builder.OUTPUT_FOLDER
    stem = Path(final_build["output_name"]).stem
    shutil.copyfile(output_dir / final_build["output_name"], FINAL_DIR / "deck.pptx")
    shutil.copyfile(output_dir / f"{stem}_outline.json", FINAL_DIR / "outline.json")
    return {"deck": "final/deck.pptx", "outline": "final/outline.json", "built_as": final_build["output_name"]}


if __name__ == "__main__":
    print(json.dumps(run_pipeline(), ensure_ascii=False, indent=2))