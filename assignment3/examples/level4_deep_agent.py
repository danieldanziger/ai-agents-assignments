"""Level 4 - agent harness: create_deep_agent adds planning and files on top of the agent loop.

Source: adapted from Lab 4 (create_deep_agent with FilesystemBackend and virtual_mode)
and Lecture 5 slides 58-62, same scenario. The course assistant now does a bigger job:
it writes a short study guide for a course into a file.

Run from the repo root:
    uv run python assignment3/examples/level4_deep_agent.py               # no model call
    uv run python assignment3/examples/level4_deep_agent.py --with-model  # also calls Gemini
"""
import sys
from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from langchain_core.tools import tool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so we can import model_setup
from model_setup import make_fallback_middleware, make_model

COURSE_DATA = {
    "AI101": {"name": "AI Engineering", "prerequisite": "Python"},
    "DB201": {"name": "Databases", "prerequisite": "SQL"},
}

# The agent can only see this folder. Inside the agent it is called "/".
GUIDE_FOLDER = Path(__file__).resolve().parent / "level4_output"
GUIDE_FOLDER.mkdir(exist_ok=True)


@tool
def course_lookup(code: str) -> dict:
    """Look up a course in the synthetic course catalog."""
    return COURSE_DATA.get(code.upper(), {"error": "Unknown course"})


SYSTEM_PROMPT = ("You are a course assistant. Plan the work with your todo tool, "
                 "use course_lookup for course facts, and write the result to a file.")
TASK = ("Write a short study guide for course AI101 (5 bullet points at most) "
        "to /study_guide_AI101.md.")


def user_message(text: str) -> dict:
    return {"messages": [{"role": "user", "content": text}]}


backend = FilesystemBackend(
    root_dir=str(GUIDE_FOLDER), virtual_mode=True)

study_agent = create_deep_agent(
    model=make_model(),
    tools=[course_lookup],
    system_prompt=SYSTEM_PROMPT,
    backend=backend,
    # if Gemini is busy (503), try the next model
    middleware=[make_fallback_middleware()],
)


def run_without_model():
    # The harness adds its own tools (todos, files, sub-agents) next to ours.
    tool_node = study_agent.get_graph().nodes["tools"].data
    print("tools the agent gets:", sorted(tool_node.tools_by_name))


def run_with_model():
    result = study_agent.invoke(user_message(TASK))

    used_tools = [call["name"] for message in result["messages"] for call in getattr(message, "tool_calls", [])]
    print("tools used, in order:", used_tools)
    print("final answer:", result["messages"][-1].text)

    guide_file = GUIDE_FOLDER / "study_guide_AI101.md"
    print("file written:", guide_file.exists())
    if guide_file.exists():
        print(guide_file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    run_without_model()
    if "--with-model" in sys.argv:
        run_with_model()