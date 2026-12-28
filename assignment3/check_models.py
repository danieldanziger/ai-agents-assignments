"""Quick check that our free model providers work before we run the agent.

For every provider it tries:
  1. a small tool call (the agent needs tool calling)
  2. a big prompt (~9k tokens), because the Deep Agent system prompt + tools + skill is large
     and some free tiers reject big requests.

Run from the repo root:
    uv run python assignment3/check_models.py
The keys are read from assignment3/.env and are never printed.
"""
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

load_dotenv(Path(__file__).parent / ".env")

# provider -> (env var with the key, OpenAI-compatible base url, models to try)
PROVIDERS = {
    "gemini": ("GEMINI_API_KEY",
               "https://generativelanguage.googleapis.com/v1beta/openai/",
               ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]),    "groq": ("GROQ_API_KEY",
             "https://api.groq.com/openai/v1",
             ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]),
    "github": ("GITHUB_TOKEN",
               "https://models.github.ai/inference",
               ["openai/gpt-4.1-mini"]),
}

COURSE_DATA = {"AI101": {"name": "AI Engineering", "prerequisite": "Python"}}


@tool
def course_lookup(code: str) -> dict:
    """Look up a course in the synthetic course catalog."""
    return COURSE_DATA.get(code.upper(), {"error": "Unknown course"})


def short_error(e: Exception) -> str:
    text = f"{type(e).__name__}: {e}".replace("\n", " ")
    return text[:110]


def test_model(api_key: str, base_url: str, model: str) -> tuple[str, str]:
    llm = ChatOpenAI(model=model, api_key=api_key, base_url=base_url,
                     timeout=60, max_retries=0, temperature=0)

    # 1) small tool call
    try:
        t0 = time.time()
        msg = llm.bind_tools([course_lookup]).invoke(
            "What is the prerequisite of course AI101? Use the tool.")
        if msg.tool_calls:
            call = msg.tool_calls[0]
            tool_result = f"OK {call['name']}({call['args']}) {time.time() - t0:.1f}s"
        else:
            tool_result = "NO TOOL CALL (answered in text)"
    except Exception as e:
        tool_result = "FAIL " + short_error(e)

    # 2) big prompt
    try:
        t0 = time.time()
        filler = "course assistant catalog " * 3000  # roughly 9k tokens
        msg = llm.invoke(filler + "\n\nIgnore the text above and reply with the single word OK.")
        big_result = f"OK ({msg.content.strip()[:15]!r}) {time.time() - t0:.1f}s"
    except Exception as e:
        big_result = "FAIL " + short_error(e)

    return tool_result, big_result


def main():
    for provider, (env_var, base_url, models) in PROVIDERS.items():
        key = os.getenv(env_var, "").strip()
        print(f"\n=== {provider} ===")
        if not key:
            print(f"  skipped: {env_var} is empty in assignment3/.env")
            continue
        for model in models:
            tool_result, big_result = test_model(key, base_url, model)
            print(f"  {model}")
            print(f"    tool call : {tool_result}")
            print(f"    big prompt: {big_result}")


if __name__ == "__main__":
    main()