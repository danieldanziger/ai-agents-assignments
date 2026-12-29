"""One place for the model settings, used by the examples and by the agent run.

Model: Gemini (free tier), picked with check_models.py.

Why ChatGoogleGenerativeAI and not ChatOpenAI:
Gemini 3 models return a "thought signature" with every tool call, and it has to be
sent back in the next request. Through Gemini's OpenAI-compatible endpoint, ChatOpenAI
drops it, so the second call fails with "Function call is missing a thought_signature".
The native LangChain integration keeps it. Both are LangChain chat models, so the
rest of the code (bind_tools, invoke, create_agent, create_deep_agent) is the same.
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents.middleware import ModelFallbackMiddleware
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv(Path(__file__).parent / ".env")

MAIN_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODELS = ["gemini-3.1-flash-lite", "gemini-3.8-flash"]  # each has its own free quota


def make_model(model_name: str = MAIN_MODEL) -> ChatGoogleGenerativeAI:
    # No temperature here on purpose: Google recommends the default for Gemini 3 models.
    return ChatGoogleGenerativeAI(
        model=model_name,
        api_key=os.getenv("GEMINI_API_KEY"),
        timeout=300,  # writing the whole outline is one long answer
        max_retries=2,  # short automatic retry on 429 / 503
    )


def make_fallback_middleware() -> ModelFallbackMiddleware:
    """For create_agent / create_deep_agent: if the main model fails, try the next one."""
    fallback_models = [make_model(name) for name in FALLBACK_MODELS]
    return ModelFallbackMiddleware(*fallback_models)