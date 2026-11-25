# shoresh-hebrew-verb-tutor
Practice tool for Hebrew verb analysis and conjugation (Bagrut level). LangGraph-driven exam flow, deterministic grading, and RAG-grounded hints and feedback.

Shoresh – מאמן הפועל לבגרות בלשון

## מפת דרכים

| # | שלב | תלוי ב- | סטטוס |
|---|---|---|---|
| 0 | סביבת עבודה ותשתית | — | ✅ |
| 1 | תוכן: טבלאות כלליות | — | ✅ |
| 2 | תוכן: נושא שלמים | 1 | ✅ |
| 3 | טעינת התוכן ובדיקות תקינות | 0 | ✅ |
| 4 | ליבת המערכת | 3 | ✅ |
| 5 | ממשק משתמש | 4 | 🔄 |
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

ופותחים בדפדפן את הכתובת `http://127.0.0.1:5000` (מסך הכניסה). בחירת נושא מתחילה מבחן: 10 שאלות, וכרטיסייה אחרי כל תשובה. בכל נושא אפשר שלושה מבחנים, עד שסוגרים את הדפדפן. אב-טיפוס של כרטיסיית המשוב, לכל הצורות: `http://127.0.0.1:5000/cards`. עצירה: Ctrl+C בטרמינל.

**הוספת נושא למסך הכניסה:** מוסיפים שורה בקובץ `config/topics.json`, עם שם הנושא, הקטגוריה, דוגמה ומפרט המבחן שלו (ונושא שלא במיקוד: `"in_focus": false`). הקטגוריות מקבלות את הגוונים שבקובץ לפי הסדר שבו הן מופיעות (חמישה גוונים של טורקיז, מהכהה לבהיר).

**כל הכרטיסיות לבדיקת התוכן** (נשמרות בקובץ `cards.txt`, שכדאי לפתוח ב-VS Code):

```bash
python -m shoresh.console --cards
```

**בדיקות:**

```bash
pytest
```

אחת הבדיקות מוודאת שקבצי ה-JSON בתיקייה `data/` תואמים לאקסל. אם היא נכשלת, שכחתם להריץ את `python -m shoresh.loader` אחרי שינוי באקסל.
