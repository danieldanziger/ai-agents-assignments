"""Level 1 - building blocks: a model, messages and a tool.

Source: adapted from Lab 1 (get_share_price tool and the manual tool loop) and
Lecture 5 slide 9 (course_lookup), using our course-assistant scenario.

Run from the repo root:
    uv run python assignment3/examples/level1_building_blocks.py               # no model needed
    uv run python assignment3/examples/level1_building_blocks.py --with-model  # also calls Gemini
"""
import sys
from pathlib import Path

from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool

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


def run_without_model():
    # A tool is a normal function plus a name, description and input schema the model can read.
    print("tool name:", course_lookup.name)
    print("tool args:", course_lookup.args)
    print("AI101:", course_lookup.invoke({"code": "AI101"}))
    print("ZZ999:", course_lookup.invoke({"code": "ZZ999"}))


def run_with_model():
    model_with_tools = make_model().bind_tools([course_lookup])
    conversation = [HumanMessage("What is the prerequisite of AI101?")]

    # The model does not run the tool. It only returns a request to call it.
    ai_message = model_with_tools.invoke(conversation)
    print("tool calls:", [(call["name"], call["args"]) for call in ai_message.tool_calls])
    conversation.append(ai_message)

    # Our code runs the tool and sends the result back as a ToolMessage.
    for call in ai_message.tool_calls:
        result = course_lookup.invoke(call["args"])
        reply = ToolMessage(content=str(result), tool_call_id=call["id"])
        conversation.append(reply)

    final_answer = model_with_tools.invoke(conversation)
    print("final answer:", final_answer.text)  # .text joins the text parts of the reply


if __name__ == "__main__":
    run_without_model()
    if "--with-model" in sys.argv:
        run_with_model()