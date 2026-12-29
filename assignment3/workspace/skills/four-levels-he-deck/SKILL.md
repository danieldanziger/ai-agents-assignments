---
name: four-levels-he-deck
description: Create a technical Hebrew presentation explaining the four LangChain abstraction levels, with code, sources and validation. Use it when asked to build the course deck from /brief.md. Covers the outline format, the build_deck tool and how to fix failed checks.
---

# מצגת ארבע רמות

## מתי להשתמש
כאשר נדרשת מצגת לימודית מלאה על ארבע רמות ההפשטה.
לא שקופית בודדת ולא מצגת בנושא אחר, אלא המצגת הספציפית על הנושא הזה

## קבצים
- `/brief.md` - הבקשה: קהל יעד, מטרות, שפה ומספר שקופיות.
- `/sources.json` - המקורות המותרים. מצטטים רק `id` שמופיע בקובץ הזה.
- `/skills/four-levels-he-deck/references/levels_reference.md` - העובדות והקוד לכל רמה. כל התוכן הטכני מגיע מכאן.
- `/skills/four-levels-he-deck/references/outline_schema.json` - המבנה המדויק של `outline.json`.

## תהליך
1. קרא את ה־brief ואת המקורות שסופקו. אחר כך קרא את `levels_reference.md` ואת `outline_schema.json`.
2. בניית outline ואימות שלו:
   - כתבו את `/outline.json` לפי הסכימה ולפי תוכנית השקופיות שבהמשך.
   - לפני הבנייה עברו על הרשימה:
     - 22 שקופיות, מזהים `s01` עד `s22` לפי הסדר, בלי כפילויות.
     - לכל רמה (1 עד 4) יש בדיוק שקופית `concept`, שקופית `code` ושקופית `result`.
     - לכל שקופית יש הערות למציג (notes) של 20 עד 60 מילים.
     - כל `source_ids` קיימים ב־`/sources.json`.
     - אף שקופית לא חורגת ממגבלות הצפיפות.
3. חוזה הקלט לכלי `build_deck`:
   - קוראים לכלי כך: `build_deck(spec_path="/outline.json", output_name="deck_v1.pptx")`.
   - `output_name` הוא שם קובץ בלבד שמסתיים ב־`.pptx`, בלי תיקיות ובלי `..`.
   - כל בנייה מקבלת שם חדש: `deck_v1.pptx`, אחר כך `deck_v2.pptx` ו־`deck_v3.pptx`.
   - הכלי מחזיר `status`, `path`, `slide_count` ו־`failed_checks`. המצגת מוכנה רק אם `status` הוא `"ok"`. לא מכריזים על הצלחה לפי התחושה שלכם.
4. בדיקות ותיקון מוגבל:
   - אם חזרו בדיקות שנכשלו, מתקנים רק את השקופיות שמופיעות בדוח, בתוך `/outline.json`. לא כותבים את כל הקובץ מחדש.
   - אחרי התיקון בונים שוב עם שם הגרסה הבא.
   - מותרים לכל היותר שני סבבי תיקון אחרי הבנייה הראשונה. אם עדיין יש כשלים, עוצרים.
   - לא משנים את הבדיקות, את הסכימה או את נתיב הפלט כדי "לעבור".
   - התשובה הסופית כוללת: סטטוס, נתיב הקובץ, מספר סבבי התיקון ורשימת הבעיות שנשארו (או "אין").

## תוכנית השקופיות (22)
| id | level | type | תוכן |
|---|---|---|---|
| s01 | 0 | title | כותרת המצגת ושם הקורס |
| s02 | 0 | bullets | מטרות למידה |
| s03 | 0 | diagram | ארבע הרמות כשכבות: `"diagram_style": "layers"`, והשלב הראשון ב־`steps` הוא השכבה התחתונה (אבני בניין) |
| s04-s06 | 1 | concept, code, result | אבני בניין: מודל, הודעות, `@tool` |
| s07-s09 | 2 | concept, code, result | תזמור: `StateGraph` |
| s10-s12 | 3 | concept, code, result | סוכן: `create_agent` |
| s13-s15 | 4 | concept, code, result | מסגרת עבודה לסוכן: `create_deep_agent` |
| s16 | 0 | table | טבלת השוואה בין ארבע הרמות |
| s17 | 0 | bullets | איך בוחרים רמה |
| s18 | 0 | diagram | איך נוצרה המצגת: brief, Skill, outline, build_deck, בדיקות |
| s19 | 0 | bullets | ה־Skill ומה הוא קובע |
| s20 | 0 | bullets | הבדיקות וסבבי התיקון |
| s21 | 0 | bullets | סיכום |
| s22 | 0 | sources | רשימת המקורות |


## דוגמה לשקופיות לפי סוג
כל שדה שמופיע כאן חובה לסוג הזה. שדות אחרים לא מוסיפים (הסכימה דוחה שדות לא מוכרים).
```json
{"id": "s07", "title": "רמה 2: גרף של צעדים", "level": 2, "type": "concept",
 "bullets": ["הבונה StateGraph מקבל את סכימת ה־State", "צומת מחזיר רק את השדות שהוא משנה"],
 "notes": "20 עד 60 מילים שמסבירות את השקופית ...", "source_ids": ["lab2", "docs_graph_api"]}

{"id": "s08", "title": "רמה 2: אותה שאלה כגרף", "level": 2, "type": "code",
 "code": "builder = StateGraph(LookupState)\nbuilder.add_node(\"lookup\", lookup)",
 "depends_on": "s05", "input": "{\"course_code\": \"AI101\"}",
 "expected_output": "AI101 -> AI Engineering: Python", "output_kind": "measured",
 "notes": "...", "source_ids": ["lab2", "our_examples"]}

{"id": "s09", "title": "רמה 2: התוצאה והמגבלה", "level": 2, "type": "result",
 "output": "AI101 -> AI Engineering: Python", "output_kind": "measured",
 "limitation": "כל מסלול צריך לתכנן מראש", "use_when": "כשסדר הצעדים ידוע מראש",
 "notes": "...", "source_ids": ["our_examples"]}
```
בטבלה: `headers` ו־`rows` (רשימה של שורות, כל שורה רשימה של תאים). בתרשים: `steps`.
ה־`...` בדוגמה רק מקצר אותה. בתוצר אסור להשאיר `...`.


## כללי תוכן
- תרחיש אחד לכל המצגת: עוזר קורס עם הקטלוג `COURSE_DATA` (הקורסים `AI101` ו־`DB201`). אותם שמות בכל הרמות.
- בכל רמה: `concept` מסביר את המנגנון וה־API, `code` מציג דוגמה עם קלט, ו־`result` מציג את הפלט, מגבלה אחת ומתי להשתמש.
- את הקוד לוקחים מ־`levels_reference.md`. לא ממציאים פונקציות או פרמטרים. מה שלא מופיע שם לא נכנס למצגת.
- `output_kind` הוא `"measured"` רק אם הפלט מסומן כנמדד ב־`levels_reference.md`. אחרת `"illustrative"`.
- בכל רמה כותבים מה היא חוסכת ומה נשאר באחריות המפתח (הרשאות, בדיקות, מגבלות). לא מציגים רמה גבוהה כ"טובה יותר" או כנדרשת תמיד.
- הערות מרצה בעברית, 20 עד 60 מילים. הן מסבירות את הקוד, את המגבלה או את הקשר לרמה הקודמת. רשימת קישורים אינה הערה.
- לכל שקופית חוץ מ־`s01` יש לפחות מקור אחד ב־`source_ids`.
- בתוצר הסופי אין `TODO`, `...` או טקסט שממתין להשלמה.

## כללי תצוגה
- עברית מימין לשמאל; Python משמאל לימין.
- התבניות: `title`, `bullets`, `concept`, `code`, `result`, `table`, `diagram`, `sources`. הכלי קובע גופנים, יישור וכיוון. אתם קובעים רק את התוכן.
- מגבלות צפיפות:
  - כותרת: עד 60 תווים.
  - נקודות: עד 5 בשקופית, עד 90 תווים לנקודה.
  - קוד: עד 14 שורות, עד 70 תווים בשורה.
  - טבלה: עד 5 שורות מלבד הכותרת, עד 4 עמודות, עד 35 תווים בתא.
  - תרשים: 3 עד 5 שלבים, עד 25 תווים לשלב.
- אם התוכן ארוך מדי, מקצרים את הטקסט. לא מבקשים גופן קטן יותר.
- עברית מעורבת באנגלית: כל נקודה מתחילה ומסתיימת במילה בעברית, והמונח האנגלי באמצע. לא שמים מונח אנגלי לבד בתוך סוגריים.
- כל נקודה היא רעיון אחד. אין שקופיות שהן פסקה ארוכה.