# Assignment 3 - Hebrew deck generator (Deep Agent + Skill)

A Deep Agent reads a brief and a Skill, writes `outline.json`, and calls a `build_deck` tool that
turns the outline into a 22-slide Hebrew PowerPoint about the four LangChain abstraction levels.
After every build, automatic checks run. If something fails, the agent gets the report and has at most
2 repair rounds.

## What is where

| Path | What it is |
|---|---|
| `assignment_03.ipynb` | Runs everything in order and shows the results (start here) |
| `run_agent.py` | The full run: agent, limits, trace, round reports, final status |
| `deck_builder.py` | `build_deck(spec_path, output_name)` - outline -> pptx, saved once, reopened and checked |
| `outline_models.py` | Pydantic schema of the outline, writes `outline_schema.json` |
| `checks.py` | Coverage, completeness, known terms, density and layout checks |
| `failure_cases.py` | 3 planned failures (missing level, bad output path, too many bullets) |
| `model_setup.py` | The model (Gemini) and the fallback models |
| `examples/` | The 4 tested level examples. Code and outputs on the slides come from here |
| `workspace/` | The agent's folder (`root_dir`): `brief.md`, `sources.json`, the Skill, `outline.json`, `output/` |
| `workspace/skills/four-levels-he-deck/` | `SKILL.md` + `references/levels_reference.md` (facts sheet) + `outline_schema.json` |
| `reports/` | One folder per run: `trace.jsonl`, `round_N.json`, `run_summary.json`, plus `failure_cases.json` |
| `final/` | The final `deck.pptx`, `deck.pdf` and `outline.json` |
| `tests/` | 66 pytest tests, no model needed |
| `changes.md` | What we changed between runs and why, and the manual steps |


## Where the code comes from

| Kind | Files |
|---|---|
| Adapted from the course (commit `f940128`) | `examples/level1-4_*.py` (from Labs 1-4, each file says which lab), colors and slide size in `deck_builder.py` (from `slide_kit.py`), the Skill format (from `fleet-slide/SKILL.md`) |
| New, written for this assignment | `deck_builder.py` (all templates and checks), `checks.py`, `outline_models.py`, `run_agent.py`, `failure_cases.py`, `model_setup.py`, the tests, `SKILL.md` and `levels_reference.md` |

The level 1 slides say "chat model": the course uses `ChatOpenAI`, we ran the same interface with `ChatGoogleGenerativeAI` (Gemini) because it is free. Both have `invoke` and `bind_tools`.


## Install

Python 3.12 and [uv](https://docs.astral.sh/uv/). From the repo root:

```
uv sync
```

The versions are pinned in `pyproject.toml` and `uv.lock` (deepagents 0.6.8, langchain 1.3.4,
langgraph 1.2.4, langchain-google-genai 4.2.4, python-pptx 1.0.2), the same ones the course uses.

## Environment variables

Copy `assignment3/.env.example` to `assignment3/.env` and fill in the keys. `.env` is in `.gitignore`.

| Variable | Needed for |
|---|---|
| `GEMINI_API_KEY` | The agent run (free tier from Google AI Studio) |
| `GROQ_API_KEY`, `GITHUB_TOKEN` | Only `check_models.py`, which compares free providers. We did not use them in the end |

## Two ways to run

**1. Without a model (no key, no cost)**

```
uv run pytest assignment3/tests -q                                  # 66 tests
uv run python assignment3/failure_cases.py                          # the 3 planned failures
uv run python assignment3/deck_builder.py /outline.json deck_local_v1.pptx   # rebuild from the saved outline
```

The last command rebuilds the deck from `workspace/outline.json` (the one the agent wrote) into
`workspace/output/`. It runs the same checks. The output name must be new every time.

**2. With the model (the full agent run)**

```
uv run python assignment3/run_agent.py
```

Or open `assignment_03.ipynb` (from the `assignment3` folder) and Run All. The run cleans
`outline.json` and `output/`, runs the agent, writes a new `reports/run_<time>/`, and copies the last
deck to `final/`.

Limits: 3 builds (first build + 2 repair rounds), 40 model calls per round, 100 per run, 25 minutes.
The final status is `ok` only if every check passed.

## Model

`gemini-3.5-flash-lite` through `ChatGoogleGenerativeAI`, with `gemini-3.1-flash-lite` and
`gemini-3.8-flash` as fallbacks (`ModelFallbackMiddleware`). We first tried the OpenAI-compatible
endpoint, but it drops Gemini's thought signature and tool calls broke. Groq and GitHub Models
rejected the big Deep Agent prompt. Timeout is 300 seconds, because the whole outline is one long answer.

## Limitations

- The free tier is sometimes overloaded (503). The run waits and retries 3 times, but it can still
  stop with `failed`. Then just run it again later.
- The model is not deterministic. The same Skill can pass on the first build or need repairs
  (see the runs in `reports/`).
- The checks can't judge if the content is correct. They check structure, length, sources, layout,
  and that every English term exists in the facts sheet. We also looked at every slide ourselves.
- WPS Office shows mixed Hebrew/English a bit differently than PowerPoint. We tested in both.
- The PDF was exported by hand in WPS Presentation (see `changes.md`). WPS sometimes breaks a long Hebrew line in the middle of a word in the result cards.