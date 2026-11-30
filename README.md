# shoresh-hebrew-verb-tutor
Practice tool for Hebrew verb analysis and conjugation (Bagrut level). LangGraph-driven exam flow, deterministic grading, and RAG-grounded hints and feedback.

Shoresh – מאמן הפועל לבגרות בלשון

**האתר החי:** https://shoresh-hebrew.onrender.com

האתר רץ בתוכנית החינמית של Render: אחרי 15 דקות בלי כניסות הוא "נרדם", ומי שנכנס אחר כך מחכה כדקה עד שהוא נפתח.

## מפת דרכים

| # | שלב | תלוי ב- | סטטוס |
|---|---|---|---|
| 0 | סביבת עבודה ותשתית | — | ✅ |
| 1 | תוכן: טבלאות כלליות | — | ✅ |
| 2 | תוכן: נושא שלמים | 1 | ✅ |
| 3 | טעינת התוכן ובדיקות תקינות | 0 | ✅ |
| 4 | ליבת המערכת | 3 | ✅ |
| 5 | ממשק משתמש | 4 | ✅ |
| 6 | פריסה ו-README | 5 | 🔄 |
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
אחר כך היא בודקת את התוכן ומדפיסה את כל השגיאות שמצאה (למשל מזהה כפול, או צירוף של בניין וזמן שלא קיים). קבצי ה-JSON נשמרים גם כשיש שגיאות.

**בדיקת התוכן בלבד** (בלי לשמור JSON):

```bash
python -m shoresh.validate
```

**מבחן במסוף:**

```bash
python -m shoresh.console
```

בחירת נושא, 10 שאלות, כרטיסייה אחרי כל תשובה, ובסוף ציון והודעה. יציאה בכל רגע: Ctrl+C.

**האתר:**

בפעם הראשונה צריך מפתח סודי לאתר. יוצרים את הקובץ `.env` מהדוגמה, ויוצרים מפתח:

```bash
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

את המפתח שהודפס מדביקים בקובץ `.env`, אחרי `SECRET_KEY=`. הקובץ `.env` לא עולה ל-GitHub.

מפעילים את האתר:

```bash
flask --app app run --debug
```

ופותחים בדפדפן את הכתובת `http://127.0.0.1:5000` (מסך הכניסה). בחירת נושא מתחילה מבחן: 10 שאלות, כרטיסייה אחרי כל תשובה, ובסוף ציון והודעה. אפשר לחזור לשאלות קודמות ולכרטיסיות שלהן (בלי לשנות תשובה), ובסוף המבחן לראות את כל הכרטיסיות ברצף. בכל נושא יש שלושה מבחנים, ואחריהם אפשר להתחיל סבב חדש בנושא. עצירה: Ctrl+C בטרמינל.

**הוספת נושא למסך הכניסה:** מוסיפים שורה בקובץ `config/topics.json`, עם שם הנושא, הקטגוריה ומפרט המבחן שלו (ונושא שלא במיקוד: `"in_focus": false`). הקטגוריות מקבלות את הגוונים שבקובץ לפי הסדר שבו הן מופיעות (חמישה גוונים של טורקיז, מהכהה לבהיר).

**כל הכרטיסיות לבדיקת התוכן** (נשמרות בקובץ `cards.txt`, שכדאי לפתוח ב-VS Code):

```bash
python -m shoresh.console --cards
```

**בדיקות:**

```bash
pytest
```

אחת הבדיקות מוודאת שקבצי ה-JSON בתיקייה `data/` תואמים לאקסל. אם היא נכשלת, שכחתם להריץ את `python -m shoresh.loader` אחרי שינוי באקסל.

**לפני שינוי גדול במסכים:** עוברים על רשימת הבדיקה `docs/usability-check.md`.

## פריסה ב-Render

האתר מתעדכן לבד אחרי כל מיזוג ל-`main`. אם הבנייה נכשלת, הגרסה הקודמת ממשיכה לרוץ. ההגדרות של השירות ב-Render:

| הגדרה | ערך |
|---|---|
| Name | `shoresh-hebrew` |
| Language | Python 3 (הגרסה נקבעת בקובץ `.python-version`: 3.14) |
| Branch | `main` |
| Region | Frankfurt |
| Build Command | `pip install -r requirements.txt && pip install -e .` |
| Start Command | `gunicorn "app:create_app()"` |
| Instance Type | Free |
| Auto-Deploy | On Commit |

משתני הסביבה ב-Render:

| משתנה | ערך |
|---|---|
| `SECRET_KEY` | מפתח אקראי שנוצר ב-Render ("Generate"). שונה מהמפתח שבקובץ `.env` |
| `SECURE_COOKIES` | `1`: העוגייה של המבחן נשלחת רק בחיבור מאובטח (HTTPS). במחשב המשתנה לא מוגדר |

`gunicorn` לא רץ ב-Windows, ולכן במחשב ממשיכים להריץ את האתר עם `flask --app app run --debug`.
