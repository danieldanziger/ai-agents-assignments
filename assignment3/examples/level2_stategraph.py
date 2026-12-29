"""Level 2 - orchestration: the same course lookup, built as a StateGraph.

Source: adapted from Lab 2 (StateGraph, nodes, edges, conditional edges) and
Lecture 5 slides 15-20 (lookup / format_answer / route / unknown), same scenario.
No model is needed: every node here is plain Python, so all outputs are measured.

Run from the repo root:
    uv run python assignment3/examples/level2_stategraph.py
"""
from typing_extensions import TypedDict

from langgraph.graph import END, START, StateGraph

COURSE_DATA = {
    "AI101": {"name": "AI Engineering", "prerequisite": "Python"},
    "DB201": {"name": "Databases", "prerequisite": "SQL"},
}


class LookupState(TypedDict):
    course_code: str
    facts: dict
    answer: str


# Each node gets the state and returns only the fields it changes.
def lookup(state: LookupState) -> dict:
    facts = COURSE_DATA.get(state["course_code"], {})
    return {"facts": facts}


def format_answer(state: LookupState) -> dict:
    facts = state["facts"]
    return {"answer": f'{facts["name"]}: {facts["prerequisite"]}'}


def unknown(state: LookupState) -> dict:
    return {"answer": "Unknown course code"}


# The routing function picks the next node from the current state.
def route(state: LookupState) -> str:
    return "answer" if state["facts"] else "unknown"


builder = StateGraph(LookupState)
builder.add_node("lookup", lookup)
builder.add_node("answer", format_answer)
builder.add_node("unknown", unknown)
builder.add_edge(START, "lookup")
builder.add_conditional_edges("lookup", route, {"answer": "answer", "unknown": "unknown"})
builder.add_edge("answer", END)
builder.add_edge("unknown", END)
graph = builder.compile()


if __name__ == "__main__":
    for code in ["AI101", "ZZ999"]:
        result = graph.invoke({"course_code": code, "facts": {}, "answer": ""})
        print(f"{code} -> {result['answer']}")