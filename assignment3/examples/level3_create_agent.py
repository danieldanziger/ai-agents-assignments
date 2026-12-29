"""Level 3 - agent: create_agent builds the model + tools loop for us.

Source: adapted from Lab 3 (create_agent, MemorySaver, wrap_tool_call middleware) and
Lecture 5 slide 35 (create_agent with course_lookup and a thread_id), same scenario.

Run from the repo root:
    uv run python assignment3/examples/level3_create_agent.py               # no model call
    uv run python assignment3/examples/level3_create_agent.py --with-model  # also calls Gemini
"""
import sys
from pathlib import Path

from langchain.agents import create_agent
from langchain.agents.middleware import wrap_tool_call
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so we can import model_setup
from model_setup import make_model

COURSE_DATA = {
    "AI101": {"name": "AI Engineering", "prerequisite": "Python"},
    "DB201": {"name": "Databases", "prerequisite": "SQL"},
}


@tool
def course_lookup(code: str) -> dict:
    """Look up a course in the synthetic course catalog."""
    return COURSE_DATA.get(code.upper(), {"error": "Unknown course"})


# Middleware: runs around every tool call. Here it only prints what the agent asked for.
@wrap_tool_call
def log_tool_calls(request, handler):
    call = request.tool_call
    print(f"  [middleware] {call['name']}({call['args']})")
    return handler(request)


SYSTEM_PROMPT = ("You are a course assistant. Use course_lookup for course facts. "
                 "Answer in one short sentence.")


def user_message(text: str) -> dict:
    return {"messages": [{"role": "user", "content": text}]}


agent = create_agent(
    model=make_model(),
    tools=[course_lookup],
    system_prompt=SYSTEM_PROMPT,
    # memory: keeps the conversation per thread_id
    checkpointer=InMemorySaver(),
    middleware=[log_tool_calls],
)


def run_without_model():
    # create_agent returns a ready graph: the same model -> tools -> model loop we built by hand.
    print("agent graph nodes:", list(agent.get_graph().nodes))


def run_with_model():
    config = {"configurable": {"thread_id": "student-1"}}

    question = user_message("What is the prerequisite of AI101?")
    first = agent.invoke(question, config)
    print("answer 1:", first["messages"][-1].text)

    # Same thread_id, so the agent remembers the previous question.
    follow_up = user_message("Which course were we talking about?")
    second = agent.invoke(follow_up, config)
    print("answer 2:", second["messages"][-1].text)


if __name__ == "__main__":
    run_without_model()
    if "--with-model" in sys.argv:
        run_with_model()