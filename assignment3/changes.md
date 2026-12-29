# Changes and manual steps

The rule we followed (§9): we never edited a slide by hand. Every problem was fixed in the builder,
the checks, the Skill or the facts sheet, and then the deck was built again by the agent.

## The runs (all in `reports/`)

| Run | Result | What happened | What we changed |
|---|---|---|---|
| `run_20261229_190216` | failed | 504 DEADLINE_EXCEEDED. Writing the whole outline took more than the 90 s timeout | `model_setup.py`: timeout 90 -> 300 |
| `run_20261229_191005` | failed | Schema errors: the agent left out required fields (bullets, input, expected_output, output_kind). Then a 503 | Skill: example slides for concept / code / result. `outline_models.py`: readable errors that name the slide id. `deck_builder.py`: keep the outline copy even when the schema fails, so we can see what changed. `run_agent.py`: retry on 429 / 503 / 504 |
| `run_20261229_191916` | ok after 2 repairs | v1: short notes, a leftover `...`, a long diagram step. v2: one problem left. v3: ok. But our visual review found 7 problems the checks missed (next table) | See next table |
| `run_20261229_201711` | failed | Almost all notes were ~15 words (minimum is 20). The agent added 1-2 words per note, so they failed again. s15 kept a `...` that came from **our own** facts sheet. Ended with a 503 | Facts sheet: removed the shortened line. Skill: notes 30-45 words with a full example note. `checks.py`: the error says how long to write. `run_agent.py`: 3 retries with longer waits |
| `run_20261229_211524` | failed | Notes still 2 short sentences. In repair the agent broke the JSON once and skipped 5 slides. Build limit reached | Skill: notes are exactly 3 sentences (what is on the slide / how it works / limitation or link), fixed s03 step names, fix every slide in the report. `run_agent.py`: `build_deck` also returns `slides_to_fix` |
| `run_20261229_213845` | ok | Passed on the first build. 5 model calls, 0.8 minutes, 0 repair rounds. But the visual review found 3 Hebrew typos the checks can't catch (s03 notes "בזזו", s09 "מתכוננים", s12 "למעצי") and s20 described the notes check wrong ("3 sentences, 30-45 words" - the real check is 20-60 words) | Skill: the s20 row lists the real checks, and a new rule to reread the Hebrew spelling before building |
| `run_20261229_215625` | ok | Passed on the first build, s20 now correct. But s04 had an Arabic letter inside a Hebrew word ("המقד"), plus 2 typos (s13 "העצלת", s15) | `checks.py`: new check, letters from another script (Arabic / Cyrillic) fail the build. New test |
| `run_20261229_220202` | ok after 1 repair | Review against the facts sheet found: s05 showed the level 2 output, s08 code had 2 lines removed from the middle (route points to missing nodes), s15 changed a measured line, s20 claimed the checks guarantee a correct deck | `checks.py`: code must be one unbroken piece of that level's code, measured output must match that level's results line by line. Skill: same 2 rules, s20 must not over-promise. New test |
| `run_20261229_220850` | failed | The new facts checks caught real errors in v1 (s05 code changed, s08 lines removed from the middle, s15 measured line changed, s18 "Checks"). But while repairing, the agent broke the JSON with edit_file (extra `]}` at the end) and could not fix it in 2 rounds | `run_agent.py`: new tool `update_slide(slide_id, field, value)` - repairs change one field and always save valid JSON. Skill: repair only with `update_slide`. New test |
| `run_20261229_220850` | failed | The new facts checks caught real errors in v1 (s05 code changed, s08 lines removed from the middle, s15 measured line changed, s18 "Checks"). But while repairing, the agent broke the JSON with edit_file (extra `]}` at the end) and could not fix it in 2 rounds | `run_agent.py`: new tool `update_slide(slide_id, field, value)` - repairs change one field and always save valid JSON. Skill: repair only with `update_slide`. New test |
| `run_20261229_221633` | **ok** | Passed on the first build, 5 model calls. All checks pass, all code and measured outputs match the facts sheet. Our review found only wording issues no check can catch: s04 reads as if bind_tools returns tool_calls, s19 "מכשולי", s07 "שעבר" / notes "לנותב", s20 notes "מושלמת". Not fixed by hand (§9) | This is the final deck |

## Problems found in the visual review of run `191916`

| Slide | Problem | Fixed in |
|---|---|---|
| 5, 8, 11, 14 | Text in the small input / output boxes ran past the box | `deck_builder.py`: those boxes wrap lines (code itself still doesn't) |
| 5, 8, 11, 14 | The checks didn't notice long lines | `checks.py`: new layout check, a code line wider than its box fails |
| 22 | The footer with source ids ran below the slide | `deck_builder.py`: no footer on the sources slide |
| 22 | Parentheses flipped in WPS | `deck_builder.py`: the sources list is written as plain English text |
| 1 | Title shown twice | `deck_builder.py` skips a subtitle that equals the title. Skill: the s01 title is a subtitle |
| 10 | Typo `checkporter` | `checks.py`: new check, every English term must exist in `levels_reference.md`. Skill rule about API names |
| 17 | "long task with files -> `create_agent`" (should be `create_deep_agent`) | Skill: the s17 row lists the 3 mappings |

## Manual steps

- **PDF export:** `final/deck.pdf` was exported by hand in WPS Presentation (File -> Export -> PDF) from `final/deck.pptx`. A first export showed `@tool` as `@loot` on slides 4 and 16; the second export was checked page by page and matches the PPTX. Nothing in the deck was changed.
- **`final/`:** `run_agent.py` copies the last deck and outline there automatically.
- Hebrew spelling is not checked automatically. We read every slide ourselves after each run.