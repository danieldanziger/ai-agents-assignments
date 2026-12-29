# דף עובדות לארבע הרמות

כל התוכן הטכני במצגת מגיע מהקובץ הזה. מה שלא מופיע כאן לא נכנס למצגת.

- כל סעיף מסומן במקורות שלו (מזהים מתוך `/sources.json`).
- הקוד בכל רמה הוא קטע מקובץ דוגמה שהורץ (`assignment3/examples/`). מותר לקצר אותו, אבל לא לשנות שמות או להמציא שורות.
- פלט שמסומן **measured** הודפס בפועל בהרצה של הדוגמה. פלט שמסומן **illustrative** הוא דוגמה בלבד.
- התרחיש בכל הרמות: עוזר קורס עם הקטלוג `COURSE_DATA` והקורסים `AI101` ו־`DB201`.

```python
COURSE_DATA = {
    "AI101": {"name": "AI Engineering", "prerequisite": "Python"},
    "DB201": {"name": "Databases", "prerequisite": "SQL"},
}
```

---

## רמה 1 - אבני בניין: מודל, הודעות, `@tool`

<!-- מקורות: Lab 1 (lab1), LangChain docs - Tools (docs_tools), הרצאה 5 שקף 9 (lecture5) -->
### מנגנון ו־API
מקורות: `lab1`, `docs_tools`, `lecture5`
- מודל צ'אט מקבל רשימת הודעות (מערכת, משתמש, מודל, תוצאת כלי) ומחזיר הודעת `AIMessage`.
- הדקורטור `@tool` הופך פונקציית Python לכלי. השם, ה־docstring וסוגי הפרמטרים הופכים לסכימה שהמודל קורא.
- `bind_tools` מצרף את סכימות הכלים לכל קריאה למודל.
- המודל לא מריץ את הכלי. הוא מחזיר בקשה בשדה `tool_calls`, והקוד שלנו מריץ את הכלי ומחזיר `ToolMessage`.
- בקורס משתמשים ב־`ChatOpenAI`. בדוגמה שלנו `ChatGoogleGenerativeAI` (Gemini). לשתיהן אותו ממשק: `invoke` ו־`bind_tools`.

<!-- מקורות: Lab 1 (lab1), הדוגמה שלנו examples/level1_building_blocks.py (our_examples) -->
### קוד
מקורות: `lab1`, `our_examples`
קובץ: `examples/level1_building_blocks.py`
```python
@tool
def course_lookup(code: str) -> dict:
    """Look up a course in the synthetic course catalog."""
    return COURSE_DATA.get(code.upper(), {"error": "Unknown course"})

model_with_tools = make_model().bind_tools([course_lookup])
ai_message = model_with_tools.invoke(conversation)
for call in ai_message.tool_calls:
    result = course_lookup.invoke(call["args"])
    reply = ToolMessage(content=str(result), tool_call_id=call["id"])
    conversation.append(reply)
final_answer = model_with_tools.invoke(conversation)
```
- קלט: `What is the prerequisite of AI101?`
- תלות: אין (זו הרמה הראשונה).

### תוצאה
מקורות: `our_examples`
- פלט (measured), קריאה ישירה לכלי בלי מודל:
```text
AI101: {'name': 'AI Engineering', 'prerequisite': 'Python'}
ZZ999: {'error': 'Unknown course'}
```
- פלט (measured), עם המודל:
```text
tool calls: [('course_lookup', {'code': 'AI101'})]
final answer: The prerequisite for AI101 is Python.
```

### מגבלה, מתי להשתמש ומה באחריות המפתח
מקורות: `lab1`, `our_examples`
- מגבלה: את כל הלולאה כותבים לבד - להריץ כל בקשת כלי, להחזיר תוצאה עם `tool_call_id` ולשלוח שוב את כל ההיסטוריה. במודלי Gemini 3 גם "חתימת המחשבה" של בקשת הכלי חייבת לחזור, אחרת הקריאה השנייה נכשלת (קרה לנו בהרצה).
- מתי להשתמש: קריאה אחת או שתיים למודל, כשרוצים שליטה מלאה ולהבין מה קורה מתחת לרמות הבאות.
- באחריות המפתח: הרצת הכלים, טיפול בשגיאות וסדר ההודעות.

---

## רמה 2 - תזמור: `StateGraph`

<!-- מקורות: Lab 2 (lab2), LangGraph docs - Graph API (docs_graph_api), הרצאה 5 שקפים 15-20 (lecture5) -->
### מנגנון ו־API
מקורות: `lab2`, `docs_graph_api`, `lecture5`
- `StateGraph` הוא הבונה של הגרף, והוא מקבל את סכימת ה־State.
- State הוא מילון משותף (`TypedDict`) שכל הצמתים קוראים וכותבים.
- צומת הוא פונקציית Python רגילה: מקבל את ה־State ומחזיר רק את השדות שהוא משנה.
- קשת קובעת מה רץ אחר כך. קשת מותנית מפעילה פונקציית ניתוב שבוחרת את הצומת הבא לפי ה־State.
- `compile` בודק את מבנה הגרף, ו־`invoke` מקבל State התחלתי ומחזיר State סופי.
- בשדה של הודעות משתמשים ב־reducer כמו `add_messages`, שמוסיף הודעות במקום לדרוס אותן.

<!-- מקורות: Lab 2 (lab2), הרצאה 5 שקפים 17-20 (lecture5), הדוגמה שלנו examples/level2_stategraph.py (our_examples) -->
### קוד
מקורות: `lab2`, `lecture5`, `our_examples`
קובץ: `examples/level2_stategraph.py`
```python
def lookup(state: LookupState) -> dict:
    facts = COURSE_DATA.get(state["course_code"], {})
    return {"facts": facts}

def route(state: LookupState) -> str:
    return "answer" if state["facts"] else "unknown"

builder = StateGraph(LookupState)
builder.add_node("lookup", lookup)
builder.add_node("answer", format_answer)
builder.add_node("unknown", unknown)
builder.add_edge(START, "lookup")
builder.add_conditional_edges("lookup", route)
graph = builder.compile()
```
- קלט: `graph.invoke({"course_code": "AI101", "facts": {}, "answer": ""})` ואותו דבר עם `ZZ999`.
- תלות: אותו `COURSE_DATA` כמו ברמה 1, בלי מודל ובלי כלי.

### תוצאה
מקורות: `our_examples`
- פלט (measured):
```text
AI101 -> AI Engineering: Python
ZZ999 -> Unknown course code
```

### מגבלה, מתי להשתמש ומה באחריות המפתח
מקורות: `lab2`, `lecture5`
- מגבלה: כל מסלול צריך לתכנן מראש. כשיש לולאה (למשל מודל וכלים) צריך גם להגביל את מספר הצעדים עם `recursion_limit`.
- מתי להשתמש: כשסדר הצעדים ידוע וצריך להיות צפוי. אפשר לבדוק את הגרף בלי מודל בכלל, כמו בדוגמה.
- באחריות המפתח: מבנה הגרף, תנאי הניתוב והטיפול בכל מקרה קצה.

---

## רמה 3 - סוכן: `create_agent`

<!-- מקורות: Lab 3 (lab3), LangChain docs - Agents (docs_agents), LangChain docs - Built-in middleware (docs_middleware), הרצאה 5 שקף 35 (lecture5) -->
### מנגנון ו־API
מקורות: `lab3`, `docs_agents`, `docs_middleware`, `lecture5`
- `create_agent` בונה סוכן שמבוסס על גרף LangGraph: המודל קורא לכלים בלולאה עד שהוא מחליט לענות.
- מקבלים מוכן את אותה לולאה שכתבנו לבד ברמה 1. מעבירים רק מודל, כלים ו־`system_prompt`.
- זיכרון: `checkpointer` עם `thread_id` שומר את השיחה. אותו `thread_id` ממשיך את אותה שיחה.
- Middleware: קוד שרץ סביב כל קריאה למודל או לכלי. למשל `@wrap_tool_call` לרישום, או `ModelFallbackMiddleware` למעבר למודל גיבוי.
- `response_format` מחזיר תשובה מובנית לפי מחלקת Pydantic.

<!-- מקורות: Lab 3 (lab3), הרצאה 5 שקף 35 (lecture5), הדוגמה שלנו examples/level3_create_agent.py (our_examples) -->
### קוד
מקורות: `lab3`, `lecture5`, `our_examples`
קובץ: `examples/level3_create_agent.py`
```python
agent = create_agent(
    model=make_model(),
    tools=[course_lookup],
    system_prompt=SYSTEM_PROMPT,
    checkpointer=InMemorySaver(),
    middleware=[log_tool_calls],
)

config = {"configurable": {"thread_id": "student-1"}}
question = user_message("What is the prerequisite of AI101?")
first = agent.invoke(question, config)
follow_up = user_message("Which course were we talking about?")
second = agent.invoke(follow_up, config)
```
- קלט: שתי שאלות באותו `thread_id`.
- תלות: אותו כלי `course_lookup` כמו ברמה 1.

### תוצאה
מקורות: `our_examples`
- פלט (measured), בלי קריאה למודל - הצמתים של הגרף שנבנה:
```text
agent graph nodes: ['__start__', 'model', 'tools', '__end__']
```
- פלט (measured), עם המודל:
```text
  [middleware] course_lookup({'code': 'AI101'})
answer 1: The prerequisite for AI101 is Python.
answer 2: We were talking about AI101 (AI Engineering).
```

### מגבלה, מתי להשתמש ומה באחריות המפתח
מקורות: `lab3`, `docs_middleware`, `our_examples`
- מגבלה: המודל מחליט מתי לקרוא לכלי ומתי לעצור. `InMemorySaver` שומר בזיכרון בלבד, והשיחה נמחקת כשהתוכנית נסגרת.
- מתי להשתמש: שאלות ותשובות עם כלים, כשסדר הצעדים לא ידוע מראש.
- באחריות המפתח: מגבלות על מספר קריאות, הרשאות של כלים, בדיקת התשובה ומה קורה כשהמודל לא זמין (אצלנו `ModelFallbackMiddleware`).

---

## רמה 4 - מסגרת עבודה לסוכן: `create_deep_agent`

<!-- מקורות: Lab 4 (lab4), Deep Agents docs - overview (docs_deepagents), Backends (docs_backends), Skills (docs_skills), fleet-slide SKILL.md (fleet_skill), הרצאה 5 שקפים 58-62 (lecture5) -->
### מנגנון ו־API
מקורות: `lab4`, `docs_deepagents`, `docs_backends`, `docs_skills`, `lecture5`
- `create_deep_agent` בנוי מעל LangChain ו־LangGraph ומוסיף כלים מובנים לעבודה ארוכה.
- תכנון: הכלי `write_todos` מפרק משימה לצעדים ועוקב אחרי ההתקדמות.
- קבצים: `ls`, `read_file`, `write_file`, `edit_file`, `glob`, `grep`. ה־backend קובע איפה הקבצים נשמרים.
- `FilesystemBackend` עם `root_dir` ו־`virtual_mode=True` מגביל את הסוכן לתיקייה אחת, שהוא רואה כ־`/`.
- האצלה: הכלי `task` מפעיל סוכן משנה עם הקשר נפרד.
- Skills: תיקייה עם `SKILL.md`. הסוכן רואה רק שם ותיאור, וקורא את הקובץ המלא כשהוא רלוונטי.

<!-- מקורות: Lab 4 (lab4), הדוגמה שלנו examples/level4_deep_agent.py (our_examples) -->
### קוד
מקורות: `lab4`, `our_examples`
קובץ: `examples/level4_deep_agent.py`
```python
backend = FilesystemBackend(
    root_dir=str(GUIDE_FOLDER), virtual_mode=True)

study_agent = create_deep_agent(
    model=make_model(),
    tools=[course_lookup],
    system_prompt=SYSTEM_PROMPT,
    backend=backend,
    middleware=[make_fallback_middleware()],
)
result = study_agent.invoke(user_message(TASK))
```
- קלט: `Write a short study guide for course AI101 (5 bullet points at most) to /study_guide_AI101.md.`
- תלות: אותו כלי `course_lookup` כמו ברמות 1 ו־3. מודל הגיבוי מגיע מה־middleware של רמה 3.

### תוצאה
מקורות: `our_examples`
- פלט (measured), בלי קריאה למודל - הכלים שהסוכן מקבל (נתנו לו רק `course_lookup`):
```text
['course_lookup', 'edit_file', 'execute', 'glob', 'grep', 'ls',
 'read_file', 'task', 'write_file', 'write_todos']
```
- פלט (measured), עם המודל:
```text
tools used, in order: ['course_lookup', 'write_file', 'read_file']
file written: True
# Study Guide: AI101 - AI Engineering
- Master Python programming fundamentals as the core prerequisite...
```

### מגבלה, מתי להשתמש ומה באחריות המפתח
מקורות: `docs_deepagents`, `docs_backends`, `our_examples`
- מגבלה: הכלים המובנים זמינים, אבל המודל מחליט אם להשתמש בהם. בהרצות שלנו הוא לא השתמש ב־`write_todos`, ורצף הכלים השתנה בין הרצות (פעם אחת הוא גם קרא את הקובץ שכתב כדי לבדוק אותו).
- מגבלה: רוב מדריך הלימוד נכתב מהידע של המודל, לא מהקטלוג (בקטלוג יש רק שם ודרישת קדם).
- מתי להשתמש: משימות עם כמה צעדים שמייצרות קבצים. לשאלה פשוטה מספיק `create_agent`.
- באחריות המפתח: לבחור backend ותיקייה מוגבלת, לבדוק את מה שנכתב לקבצים, ולשים לב לכלי `execute` שמופיע כברירת מחדל. עם `FilesystemBackend` הוא מחזיר שגיאה ולא מריץ פקודות.

---

## חומר לשקופיות הכלליות

<!-- מקורות: הרצאה 5 שקף 3 (lecture5), LangChain docs - Agents (docs_agents), Deep Agents docs (docs_deepagents) -->
### ארכיטקטורה: הרמות בנויות זו על זו
מקורות: `lecture5`, `docs_agents`, `docs_deepagents`
- רמה 4 (`create_deep_agent`) בנויה מעל רמה 3 (`create_agent`).
- רמה 3 בונה גרף LangGraph, כלומר רמה 2.
- כל הרמות משתמשות באותן אבני בניין של רמה 1: מודל, הודעות וכלים.
- שלבים לתרשים, מלמטה למעלה: אבני בניין, תזמור, סוכן, מסגרת עבודה (עם `"diagram_style": "layers"`).

### טבלת השוואה
מקורות: `lecture5`, `our_examples`

| רמה | מה כותבים בעצמנו | מה הספרייה נותנת | מתאים ל |
|---|---|---|---|
| 1. אבני בניין | את כל הלולאה | מודל, הודעות, `@tool` | קריאה פשוטה ושליטה מלאה |
| 2. `StateGraph` | צמתים, קשתות, ניתוב | הרצה לפי הגרף | תהליך קבוע וצפוי |
| 3. `create_agent` | כלים ו־prompt | לולאה, זיכרון, middleware | שאלות עם כלים |
| 4. `create_deep_agent` | כלים, prompt, backend | תכנון, קבצים, סוכני משנה, Skills | משימה ארוכה עם קבצים |

### איך בוחרים רמה
מקורות: `docs_deepagents`, `docs_agents`, `lecture5`
- מתחילים מהרמה הנמוכה שמספיקה למשימה. רמה גבוהה יותר לא אומרת תוצאה טובה יותר.
- סדר צעדים קבוע וידוע: `StateGraph`.
- שאלות עם כלים וסדר לא ידוע: `create_agent`.
- משימה ארוכה עם תכנון וקבצים: `create_deep_agent`.
- בכל רמה נשארים באחריות המפתח: הרשאות, בדיקות ומגבלות.

<!-- מקורות: הפרויקט עצמו (this_project), Lab 4 (lab4), slide_kit.py (slide_kit) -->
### איך נוצרה המצגת
מקורות: `this_project`, `lab4`, `slide_kit`
- שלבים לתרשים: brief, Skill, outline, build_deck, בדיקות.
- הסוכן הוא Deep Agent (רמה 4) שקורא את ה־brief, את ה־Skill ואת דף העובדות הזה, וכותב `outline.json`.
- `build_deck` הוא `@tool` (רמה 1) שבונה את כל המצגת בקובץ אחד, ושומר גרסה חדשה בכל בנייה.
- הבדיקות הן קוד Python רגיל: כיסוי, שלמות, פתיחה מחדש של הקובץ ופריסה.
- אם בדיקה נכשלת, הסוכן מקבל דוח ומתקן. מותרים לכל היותר שני סבבי תיקון.
- הבסיס הוא המעבדה של רמה 4, שבה Skill אחד יצר שקופית אחת. כאן Skill חדש יוצר מצגת שלמה.