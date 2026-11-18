# shoresh-hebrew-verb-tutor
Practice tool for Hebrew verb analysis and conjugation (Bagrut level). LangGraph-driven exam flow, deterministic grading, and RAG-grounded hints and feedback.

Shoresh – מאמן הפועל לבגרות בלשון

## מפת דרכים

| # | שלב | תלוי ב- | סטטוס |
|---|---|---|---|
| 0 | סביבת עבודה ותשתית | — | 🔄 |
| 1 | תוכן: טבלאות כלליות | — | 🔄 |
| 2 | תוכן: נושא שלמים | 1 | 🔄 |
| 3 | טעינת התוכן ובדיקות תקינות | 0 | ⏳ |
| 4 | ליבת המערכת | 3 | ⏳ |
| 5 | ממשק משתמש | 4 | ⏳ |
| 6 | פריסה ו-README | 5 | ⏳ |
| 7 | שאלות יצירה | 6 | ⏳ |
| 8 | סיכום AI | 6 | ⏳ |
| 9 | הרחבת נושאים | 6 | ⏳ |

✅ הושלם · 🔄 בעבודה · ⏳ בהמשך

## הרצה מקומית

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

**עדכון התוכן:** אחרי שינוי בקובץ `content/shoresh-content.xlsx`, מריצים:

```bash
python -m shoresh.loader
```

הפקודה קוראת את האקסל ויוצרת מחדש את קבצי ה-JSON בתיקייה `data/`.

**בדיקות:**

```bash
pytest
```

אחת הבדיקות מוודאת שקבצי ה-JSON בתיקייה `data/` תואמים לאקסל. אם היא נכשלת, שכחתם להריץ את `python -m shoresh.loader` אחרי שינוי באקסל.
