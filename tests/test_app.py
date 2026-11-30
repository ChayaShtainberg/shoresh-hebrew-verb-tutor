"""Tests for the Flask website (app): the settings, the entry screen, the exam's screens, and the card as HTML."""

import json
import re
from pathlib import Path

import pytest
from markupsafe import escape

from flask import render_template

from app import (
    CONFETTI_SCORE,
    MISSING_KEY_MESSAGE,
    OLD_EXAM_MESSAGE,
    create_app,
    limit_message,
    number,
    question_data,
    topic_categories,
)
from shoresh.answers import (
    LETTERS_ONLY_MESSAGE,
    MISSING_FIELDS_MESSAGE,
    SHORT_ROOT_MESSAGE,
    combination_messages,
    person_only_pairs,
)
from shoresh.card import build_card
from shoresh.grading import Answer, grade
from shoresh.hebrew import HEBREW_LETTERS
from shoresh.loader import load_data, load_topics
from shoresh.models import BINYANIM, PERSONS, TENSES, CategoryColor, Topic, TopicList

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def app():
    """The app with a test key, created once for all the tests below."""
    return create_app({"SECRET_KEY": "test-key", "TESTING": True})


@pytest.fixture(scope="module")
def client(app):
    """Asks the app for pages, without a browser."""
    return app.test_client()


@pytest.fixture(scope="module")
def forms():
    """The real forms, by id."""
    return {form.id: form for form in load_data().forms}


def page(client, path: str) -> str:
    """The HTML of a page that loaded without an error."""
    response = client.get(path)
    assert response.status_code == 200, path
    return response.get_data(as_text=True)


def columns(html: str) -> list:
    """Each column of the card's table as (cell, [(rule text, star)]), with the text as it is in the HTML."""
    result = []
    for part in re.findall(r'<section class="part">(.*?)</section>', html, re.S):
        cell = re.search(r'<span class="part-cell">(.*?)</span>', part).group(1)
        rules = [(text, bool(star)) for star, text in
                 re.findall(r'<li class="rule( star)?">(?:<span aria-hidden="true">★ </span>)?(.*?)</li>', part)]
        result.append((cell, rules))
    return result


def correct(form) -> Answer:
    """The correct answer to the form."""
    return Answer(form.root, form.binyan, form.tense, form.person)


def two_mistakes(form) -> Answer:
    """An answer with two mistakes, so that a card has red tags too: the root reversed, and the next binyan."""
    next_binyan = BINYANIM[(BINYANIM.index(form.binyan) + 1) % len(BINYANIM)]
    return Answer(tuple(reversed(form.root)), next_binyan, form.tense, form.person)


def ways_on(html: str) -> list:
    """The ways on at the end of an exam or on the limit page, as (method, address, text), in order."""
    actions = re.search(r'<div class="end-actions">(.*?)</div>', html, re.S).group(1)
    result = []
    for form_action, button, link, text in re.findall(
            r'<form method="post" action="([^"]+)"><button class="button" type="submit">(.*?)</button></form>'
            r'|<a class="button ghost" href="([^"]+)">(.*?)</a>', actions):
        result.append(("post", form_action, button) if form_action else ("get", link, text))
    return result


def card_page(app, form, answer, number: int = 4, finished: bool = False, perfect: bool = False) -> str:
    """The card screen of the form after the answer, as the template writes it: the card of the question answered
    last (question 4 of 10 by default), without "שאלות קודמות"."""
    card = build_card(form, grade(form, answer), app.config["CONTENT"].rules)
    with app.test_request_context():
        return render_template("exam_card.html", card=card, topic=app.config["TOPICS"].topics[0],
                               number=number, total=10, finished=finished, latest=True, next_number=number + 1,
                               back=None, rows=(), exam_no=1, perfect=perfect)


def expected_columns(card) -> list:
    """The columns that the card holds, escaped the way the template writes them."""
    return [(str(escape(column.cell)), [(str(escape(rule.text)), rule.star) for rule in column.rules])
            for column in card.columns]


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


def test_missing_secret_key_stops_the_app(monkeypatch):
    """Without SECRET_KEY the app does not start, and the message says what to do."""
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError) as error:
        create_app()
    assert str(error.value) == MISSING_KEY_MESSAGE
    assert ".env.example" in MISSING_KEY_MESSAGE


def test_secret_key_comes_from_the_environment(monkeypatch):
    """The key is read from the environment, where flask run puts the line of .env."""
    monkeypatch.setenv("SECRET_KEY", "from-env")
    assert create_app().config["SECRET_KEY"] == "from-env"


def test_secure_cookies_only_where_asked(monkeypatch):
    """Where SECURE_COOKIES is "1" (on Render), the session cookie is marked Secure: the browser sends it over
    HTTPS only. Without it (the computer, the tests), or with another value, it is not."""
    monkeypatch.setenv("SECRET_KEY", "from-env")
    monkeypatch.delenv("SECURE_COOKIES", raising=False)
    assert create_app().config["SESSION_COOKIE_SECURE"] is False
    monkeypatch.setenv("SECURE_COOKIES", "0")
    assert create_app().config["SESSION_COOKIE_SECURE"] is False
    monkeypatch.setenv("SECURE_COOKIES", "1")
    site = create_app({"TESTING": True})
    assert site.config["SESSION_COOKIE_SECURE"] is True
    cookie = site.test_client().post("/start/shlemim").headers["Set-Cookie"]
    assert cookie.startswith("session=") and "; Secure" in cookie


def test_files_for_render():
    """What Render reads from the repo: Python 3.14 (.python-version), and the packages of requirements.txt, with
    gunicorn (the server on Render) and without the packages that the code does not use."""
    root = Path(__file__).resolve().parents[1]
    assert (root / ".python-version").read_text().strip() == "3.14"
    packages = {line.split("==")[0] for line in (root / "requirements.txt").read_text(encoding="utf-8-sig").split()}
    assert {"Flask", "gunicorn", "openpyxl", "python-bidi", "python-dotenv"} <= packages
    assert not packages & {"pandas", "numpy", "python-dateutil", "tzdata"}


def test_content_is_loaded_once(app):
    """The content and the topics are read when the app is created, and kept in its settings."""
    assert len(app.config["CONTENT"].forms) == 34
    assert app.config["TOPICS"] == load_topics()


# ---------------------------------------------------------------------------
# Small helpers of the app
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value, text", [(10.0, "10"), (7.5, "7.5"), (0.0, "0"), (5, "5")])
def test_number_has_no_needless_point(value, text):
    """Scores are shown without ".0"."""
    assert number(value) == text


def test_two_mistakes_helper(forms):
    """The helper of these tests: the root reversed and the next binyan are wrong; the tense and the person are right."""
    answer = two_mistakes(forms["V20"])
    assert (answer.root, answer.binyan, answer.tense, answer.person) == (("ל", "ד", "ש"), "הפעיל", "עתיד", "מדבר/ת")
    assert two_mistakes(forms["V28"]).binyan == "קל"   # after the last binyan (הופעל) comes the first
    for form in forms.values():
        statuses = [result.status.value for result in grade(form, two_mistakes(form)).fields]
        assert statuses == ["wrong", "wrong", "correct", "correct"], form.id
    assert all(grade(form, correct(form)).total == 10 for form in forms.values())


# ---------------------------------------------------------------------------
# The pages
# ---------------------------------------------------------------------------


LOGO = ('<span class="logo"><span class="logo-word"><span class="logo-s">S</span>horesh</span>'
        '<span class="logo-boxes" aria-hidden="true"><i></i><i></i><i></i></span></span>')


def test_pages_are_hebrew_from_right_to_left(student, forms):
    """Every page comes from the base template: Hebrew, right to left, sized for phones, with the styles, the icon,
    the logo and the white sheet. The entry screen is narrow and has no top bar (its logo is big, in the sheet);
    the exam's screens are wide, with the logo on the top bar."""
    pages = {"/": page(student, "/")}
    student.post("/start/shlemim")
    pages["question"] = page(student, "/exam/1/question/1")
    answer_current(student, forms)
    pages["card"] = page(student, "/exam/1/card/1")
    for path, html in pages.items():
        assert '<html lang="he" dir="rtl">' in html, path
        assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in html
        assert 'href="/static/style.css"' in html
        assert '<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">' in html
        assert LOGO in html, path
        assert re.search(r'<div class="sheet[^"]*">\s*<div class="column">', html), path
    assert '<span class="brand">' + LOGO + '</span>' in pages["question"]
    assert '<span class="brand">' + LOGO + '</span>' in pages["card"]
    assert 'class="topbar"' not in pages["/"] and '<div class="entry-logo">' + LOGO + '</div>' in pages["/"]
    assert '<body class="narrow">' in pages["/"]
    assert '<body class="wide">' in pages["question"] and '<body class="wide">' in pages["card"]


def test_prototype_pages_are_gone(client):
    """The prototype of task 5.1 (/cards, /card/<id>) was removed in task 5.4."""
    assert client.get("/cards").status_code == 404
    assert client.get("/card/V20").status_code == 404


# ---------------------------------------------------------------------------
# The entry screen
# ---------------------------------------------------------------------------

COLORS = tuple(CategoryColor(f"#00000{number}", f"#11111{number}") for number in range(1, 8))


def topic(category: str, name: str, blueprint: str, in_focus: bool = True) -> Topic:
    """A topic for the tests of the entry screen."""
    return Topic(category=category, name=name, blueprint=blueprint, in_focus=in_focus)


# Three categories, one topic not in focus. The blueprints do not need files: only the real topics are checked.
TEST_TOPICS = TopicList(COLORS, (
    topic("יסודות", "גזרת השלמים", "shlemim"),
    topic("יסודות", "שורשים מרובעים", "merubaim"),
    topic("חסרים", 'פ"נ', "pn"),
    topic("חסרים", 'פי"צ', "pitz", in_focus=False),
    topic("נחים", 'ל"י', "ly"),
))


@pytest.fixture(scope="module")
def test_client():
    """Asks for pages from an app with the test topics."""
    return create_app({"SECRET_KEY": "test-key", "TESTING": True, "TOPICS": TEST_TOPICS}).test_client()


def categories(html: str) -> list:
    """Each category on the entry screen as (name, strip color, text color, [topic names])."""
    result = []
    for strip, text, body in re.findall(r'<section class="category" style="--strip: (#\w+); --category-text: (#\w+)">'
                                        r'(.*?)</section>', html, re.S):
        name = re.search(r'<h2 class="category-name">(.*?)</h2>', body).group(1)
        result.append((name, strip, text, re.findall(r'<span class="topic-name">(.*?)</span>', body)))
    return result


def test_categories_get_the_colors_in_order():
    """The categories come in the order of their topics, and the first one gets the first color."""
    result = topic_categories(TEST_TOPICS)
    assert [category.name for category in result] == ["יסודות", "חסרים", "נחים"]
    assert [category.color for category in result] == list(COLORS[:3])
    assert [[t.name for t in category.topics] for category in result] == [
        ["גזרת השלמים", "שורשים מרובעים"], ['פ"נ', 'פי"צ'], ['ל"י']]


def test_new_category_in_the_middle_moves_the_colors():
    """A category added between two others gets the second color, and the one after it the third."""
    with_middle = TopicList(COLORS, TEST_TOPICS.topics[:2] + (topic("חדשה", "נושא חדש", "new"),)
                            + TEST_TOPICS.topics[2:4])
    result = topic_categories(with_middle)
    assert [(category.name, category.color) for category in result] == [
        ("יסודות", COLORS[0]), ("חדשה", COLORS[1]), ("חסרים", COLORS[2])]


def test_entry_screen_text(client):
    """Under the big logo: the title, the paragraph, the three steps in order, and "בחירת נושא". No chip."""
    html = page(client, "/")
    assert '<h1 class="entry-title">תרגול ניתוח הפועל</h1>' in html
    assert 'class="chip"' not in html
    assert '<p class="site-intro">תרגול קצר וממוקד בנושא הפועל:</p>' in html
    steps = re.findall(r'<li><span class="step-number">(\d)</span><span class="step-text"><b>(.*?)</b>(.*?)</span></li>',
                       html)
    assert steps == [("1", "בוחרים נושא", "מתוך רשימת הנושאים"), ("2", "עונים על 10 שאלות", "שורש, בניין, זמן וגוף"),
                     ("3", "לומדים מכל תשובה", "כרטיסייה שמסבירה את הכללים לאחר כל שאלה")]
    assert html.index('class="entry-logo"') < html.index("entry-title") < html.index("steps") < html.index("<summary>")
    assert '<summary>בחירת נושא</summary>' in html


def test_topic_list_starts_closed(client):
    """The list of topics is closed when the page opens: <details> without "open"."""
    html = page(client, "/")
    assert '<details class="topics">' in html
    assert "open" not in re.search(r"<details[^>]*>", html).group(0)


def test_entry_screen_shows_the_real_topics(client):
    """Today: one category, יסודות, in the first (darkest) shade, with גזרת השלמים alone (no example), and no label."""
    html = page(client, "/")
    assert categories(html) == [("יסודות", "#0E4652", "#0E4652", ["גזרת השלמים"])]
    assert "topic-example" not in html and "כָּתַב" not in html
    assert '<button class="topic" type="submit">\n              <span class="topic-name">גזרת השלמים</span>' in html
    assert "לא במיקוד" not in html


def test_each_topic_is_a_form_that_starts_an_exam(client):
    """Choosing a topic sends a form with POST to the topic's own address."""
    html = page(client, "/")
    assert re.findall(r'<form method="post" action="(.*?)">\s*<button class="topic" type="submit">', html) == [
        "/start/shlemim"]


def test_entry_screen_with_several_categories(test_client):
    """Every category with its colors and its topics in order, each topic with its own form, and one label."""
    html = page(test_client, "/")
    assert categories(html) == [
        ("יסודות", "#000001", "#111111", ["גזרת השלמים", "שורשים מרובעים"]),
        ("חסרים", "#000002", "#111112", ["פ&#34;נ", "פי&#34;צ"]),
        ("נחים", "#000003", "#111113", ["ל&#34;י"]),
    ]
    assert html.count('<span class="off-focus">לא במיקוד</span>') == 1
    assert re.findall(r'<form method="post" action="(.*?)">', html) == [
        "/start/shlemim", "/start/merubaim", "/start/pn", "/start/pitz", "/start/ly"]
    pitz = re.search(r'<span class="topic-name">פי&#34;צ</span>.*?</button>', html, re.S).group(0)
    assert "לא במיקוד" in pitz


# ---------------------------------------------------------------------------
# The exam: starting, the question screen, answering, the card, and the end
# ---------------------------------------------------------------------------


@pytest.fixture()
def student():
    """A new browser: an app with a fixed seed, and a client of its own, so that every test starts without an exam."""
    return create_app({"SECRET_KEY": "test-key", "TESTING": True, "SEED": 7}).test_client()


def saved(client) -> dict:
    """What the cookie of the client holds."""
    with client.session_transaction() as cookie:
        return dict(cookie)


def answer_of(form, **change) -> dict:
    """The form fields of the correct answer to the form, with the fields in `change` instead."""
    data = {"root": "-".join(form.root), "binyan": form.binyan, "tense": form.tense, "person": form.person}
    return {**data, **change}


def send(client, form, number: int, **change):
    """Send the answer (correct, but with the fields in `change`) to question `number` of the exam in progress,
    at its own address."""
    return client.post(f"/exam/{saved(client)['number']}/question/{number}", data=answer_of(form, **change))


def current(client, forms):
    """The form of the current question, and its number."""
    exam = saved(client)["exam"]
    return forms[exam["form_ids"][len(exam["answers"])]], len(exam["answers"]) + 1


def answer_current(client, forms, **change):
    """Answer the current question (correct, but with the fields in `change`), and return its form and number."""
    form, number = current(client, forms)
    send(client, form, number, **change)
    return form, number


def other_binyan(form) -> str:
    """A binyan that is not the form's, for a wrong answer (7.5)."""
    return "קל" if form.binyan != "קל" else "פיעל"


def test_start_saves_the_exam_and_goes_to_the_question(student, forms):
    """Choosing a topic starts an exam of 10 forms of the topic, saves it, and sends the browser to question 1."""
    response = student.post("/start/shlemim")
    assert response.status_code == 302
    assert response.headers["Location"] == "/exam/1/question/1"
    cookie = saved(student)
    assert cookie["blueprint"] == "shlemim"
    assert cookie["exam"]["topic"] == "שלמים" and cookie["exam"]["answers"] == []
    assert len(cookie["exam"]["form_ids"]) == 10
    assert all(forms[form_id].topic == "שלמים" for form_id in cookie["exam"]["form_ids"])
    assert cookie["session"] == {"shown": cookie["exam"]["form_ids"], "exams_by_topic": {"שלמים": 1}}


def test_start_needs_a_post_and_a_known_topic(student):
    """Opening the address without the form is not allowed (405), and an unknown topic is not found (404)."""
    assert student.get("/start/shlemim").status_code == 405
    assert student.post("/start/abc").status_code == 404


def test_topic_without_a_blueprint_file_is_not_found():
    """A topic of the list whose blueprint file does not exist (only possible in tests) is not found."""
    client = create_app({"SECRET_KEY": "test-key", "TESTING": True, "TOPICS": TEST_TOPICS}).test_client()
    assert client.post("/start/pn").status_code == 404


def test_screens_of_the_exam_need_an_exam(student):
    """Without an exam, every screen of the exam sends the browser to the entry screen."""
    for path in ("/exam/question", "/exam/1/question/1", "/exam/card", "/exam/1/card/1", "/exam/1/cards", "/exam/1/end"):
        response = student.get(path)
        assert (response.status_code, response.headers["Location"]) == (302, "/"), path
    response = student.post("/exam/1/question/1", data={})
    assert response.headers["Location"] == "/"


def test_short_addresses_lead_to_the_current_page(student, forms):
    """/exam/question leads to the current question, and /exam/card to the card of the question answered last
    (to the question while none was answered)."""
    student.post("/start/shlemim")
    assert student.get("/exam/question").headers["Location"] == "/exam/1/question/1"
    assert student.get("/exam/card").headers["Location"] == "/exam/question"
    answer_current(student, forms)
    answer_current(student, forms)
    assert student.get("/exam/question").headers["Location"] == "/exam/1/question/3"
    assert student.get("/exam/card").headers["Location"] == "/exam/1/card/2"


def test_numbers_outside_the_exam_are_not_found(student):
    """Question 0 or 11 of an exam of 10 is not found, as a question and as a card, with GET and with POST."""
    student.post("/start/shlemim")
    for path in ("/exam/1/question/0", "/exam/1/question/11", "/exam/1/card/0", "/exam/1/card/11"):
        assert student.get(path).status_code == 404, path
    assert student.post("/exam/1/question/11", data={}).status_code == 404


def test_question_screen(student, forms):
    """The chip with the number of the question, the form, its sentence, and the four empty fields. Question 1 has
    no "שאלות קודמות", no score row and no progress bar."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    html = page(student, "/exam/1/question/1")
    assert '<body class="wide">' in html
    assert '<div class="sheet question-sheet">' in html
    assert '<span class="chip">גזרת השלמים · שאלה <span class="chip-number">1</span> מתוך 10</span>' in html
    assert "segments" not in html and 'class="seg' not in html and "score-row" not in html
    assert f'<div class="q-word">{form.voweled}</div>' in html
    assert f"<b>{form.voweled}</b>" in re.search(r'<p class="q-sentence">(.*?)</p>', html).group(1)
    assert 'name="question"' not in html and "data-form" not in html
    assert re.search(r'<input class="box root" id="root" name="root" type="text" value=""', html)
    assert '<form class="answer" method="post" action="/exam/1/question/1" novalidate>' in html
    boxes = re.search(r'<div class="messages" id="messages" aria-live="polite">(.*?)</div>', html, re.S).group(1)
    assert re.findall(r'<p class="msg" data-kind="(\w+)" hidden><span class="bang" aria-hidden="true">!</span>'
                      r'<span class="msg-text"></span></p>', boxes) == ["letters", "short", "combination", "missing"]
    assert 'data-kind="server"' not in boxes
    assert '<button class="button" type="submit">הגשה</button>' in html
    assert "locked" not in html and " disabled" not in html
    assert 'class="gizra"' not in html and 'class="score-box' not in html
    assert 'class="corner"' not in html and 'class="prev"' not in html
    assert 'src="/static/question.js"' in html and 'src="/static/nav.js"' in html


def test_drop_down_lists(student):
    """Each list starts with "בחירה" (chosen, with no value), and then its options in order."""
    student.post("/start/shlemim")
    html = page(student, "/exam/1/question/1")
    for name, options in (("binyan", BINYANIM), ("tense", TENSES), ("person", PERSONS)):
        select = re.search(rf'<select class="box" id="{name}" name="{name}">(.*?)</select>', html, re.S).group(1)
        assert re.findall(r"<option([^>]*)>(.*?)</option>", select) == [
            (' value="" selected', "בחירה")] + [("", option) for option in options], name


def test_question_data_for_the_page(student):
    """The page holds, as JSON, the 22 letters, the three messages, the messages of every wrong pair, and the
    pairs that mark only the person."""
    assert question_data() == {
        "letters": "".join(HEBREW_LETTERS),
        "messages": {"letters": LETTERS_ONLY_MESSAGE, "short": SHORT_ROOT_MESSAGE, "missing": MISSING_FIELDS_MESSAGE},
        "combinations": combination_messages(),
        "personOnly": person_only_pairs(),
    }
    student.post("/start/shlemim")
    html = page(student, "/exam/1/question/1")
    text = re.search(r'<script id="question-data" type="application/json">(.*?)</script>', html, re.S).group(1)
    assert json.loads(text) == question_data()


def test_answer_goes_to_the_card(student, forms):
    """A valid answer is saved, and the browser is sent to the card of that question, which shows it."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    response = send(student, form, 1, binyan=other_binyan(form))
    assert (response.status_code, response.headers["Location"]) == (302, "/exam/1/card/1")
    assert len(saved(student)["exam"]["answers"]) == 1
    html = page(student, "/exam/1/card/1")
    assert '<div class="sheet">' in html
    assert '<span class="chip">גזרת השלמים · שאלה <span class="chip-number">1</span> מתוך 10</span>' in html
    assert f'<div class="q-word">{form.voweled}</div>' in html
    assert re.findall(r'<li class="tag (\w+)">', html) == ["correct", "wrong", "correct", "correct"]
    assert '<div class="score" dir="ltr">7.5 / 10</div>' in html
    assert re.search(r'<div class="card-actions">\s*<a class="button" href="/exam/1/question/2">לשאלה הבאה ←</a>', html)
    assert 'class="seg' not in html and 'class="past-note"' not in html
    assert '<div class="score-box">' in html   # 7.5: no confetti
    assert 'src="/static/card.js"' in html and 'src="/static/confetti.js"' in html and 'src="/static/nav.js"' in html


def test_card_is_the_same_after_a_refresh(student, forms):
    """Opening the card again shows the same card (without the confetti, after the first time), and does not
    answer again."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    first = page(student, "/exam/1/card/1")
    assert page(student, "/exam/1/card/1") == first.replace(' data-confetti="small"', "")
    assert page(student, "/exam/1/card/1") == page(student, "/exam/1/card/1")
    assert len(saved(student)["exam"]["answers"]) == 1


def test_card_shows_its_own_answer(student, forms):
    """After two answers, card 2 is of the second form, with the second answer (here with a wrong binyan)."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    second, number = current(student, forms)
    send(student, second, number, binyan=other_binyan(second))
    html = page(student, "/exam/1/card/2")
    assert f'<div class="q-word">{second.voweled}</div>' in html
    assert f'<li class="tag correct">שורש {"-".join(second.root)} ✓</li>' in html
    assert f'<li class="tag wrong">בניין <s>{other_binyan(second)}</s> ← {second.binyan}</li>' in html
    assert 'שאלה <span class="chip-number">2</span> מתוך 10' in html


def test_answer_sent_twice_is_taken_once(student, forms):
    """After "back", the same question sent again is not taken: the browser is sent to the card of the answer given."""
    student.post("/start/shlemim")
    form, number = answer_current(student, forms)
    response = send(student, form, number, binyan="קל", root="א-ב-ג")
    assert response.headers["Location"] == "/exam/1/card/1"
    exam = saved(student)["exam"]
    assert len(exam["answers"]) == 1 and exam["answers"][0]["root"] == list(form.root)


def test_answer_to_a_question_not_reached_is_not_taken(student, forms):
    """An answer sent to a later question than the current one is not taken: back to the current question."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    response = send(student, form, 2)
    assert response.headers["Location"] == "/exam/1/question/1"
    assert saved(student)["exam"]["answers"] == []


def test_pages_not_reached_lead_to_the_current_place(student, forms):
    """A later question, or the card of a question not answered yet, leads to the current place, without a
    message: the card of question 1 right after its answer, and question 2 once it was opened."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    for path in ("/exam/1/question/3", "/exam/1/question/10", "/exam/1/card/2", "/exam/1/card/10"):
        assert student.get(path).headers["Location"] == "/exam/1/card/1", path
    page(student, "/exam/1/question/2")
    for path in ("/exam/1/question/3", "/exam/1/card/2"):
        assert student.get(path).headers["Location"] == "/exam/1/question/2", path
    assert "flash" not in page(student, "/exam/1/question/2")


@pytest.mark.parametrize("change, message", [
    ({"root": "ש-מ"}, MISSING_FIELDS_MESSAGE),
    ({"root": "ש-מ-ר-ב-ג"}, SHORT_ROOT_MESSAGE),
    ({"root": "ש-מ-ם"}, LETTERS_ONLY_MESSAGE),
    ({"person": ""}, MISSING_FIELDS_MESSAGE),
    ({"tense": "עתיד", "person": "נוכחים"}, 'בעתיד הצורה זהה לנוכחים ולנוכחות, ולכן יש לבחור "נוכחים/ות".'),
    ({"tense": "הווה", "person": "נוכח"}, 'בהווה אין גוף "נוכח", יש לבדוק שוב את הזמן או את הגוף.'),
], ids=["short", "five", "final", "missing", "merged", "combination"])
def test_answer_that_cannot_be_used(student, forms, change, message):
    """An answer that the page would not send is checked again: the question comes back with the message,
    with what was sent still in the fields, and nothing is saved."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    response = send(student, form, number, **change)
    data = answer_of(form, **change)
    assert response.status_code == 400
    html = response.get_data(as_text=True)
    assert (f'<p class="msg" data-kind="server"><span class="bang" aria-hidden="true">!</span>'
            f'<span class="msg-text">{escape(message)}</span></p>') in html
    assert f'value="{data["root"]}"' in html
    if data["binyan"]:
        assert f"<option selected>{data['binyan']}</option>" in html
    assert saved(student)["exam"]["answers"] == []


def test_progress_after_answers(student, forms):
    """At question 4 the chip says so, and the form sends to the address of question 4."""
    student.post("/start/shlemim")
    for _ in range(3):
        answer_current(student, forms)
    html = page(student, "/exam/1/question/4")
    assert '<span class="chip">גזרת השלמים · שאלה <span class="chip-number">4</span> מתוך 10</span>' in html
    assert 'action="/exam/1/question/4"' in html


def test_whole_exam_to_the_end(student, forms):
    """After the tenth answer the card leads to the end, the question leads there too, and no answer is taken."""
    student.post("/start/shlemim")
    assert student.get("/exam/1/end").headers["Location"] == "/exam/1/question/1"
    for expected in range(1, 11):
        form, number = current(student, forms)
        assert send(student, form, number).headers["Location"] == f"/exam/1/card/{expected}"
    html = page(student, "/exam/1/card/10")
    assert 'שאלה <span class="chip-number">10</span> מתוך 10' in html
    assert '<a class="button" href="/exam/1/end">לסיום המבחן ←</a>' in html
    assert student.get("/exam/question").headers["Location"] == "/exam/1/end"
    assert send(student, form, 10).headers["Location"] == "/exam/1/card/10"
    end = page(student, "/exam/1/end")
    assert '<h1 class="end-title">סיום המבחן</h1>' in end
    assert len(saved(student)["exam"]["answers"]) == 10


def test_end_before_any_answer_goes_to_the_question(student):
    """Right after the start there is no end yet, and no page of all the cards."""
    student.post("/start/shlemim")
    assert student.get("/exam/1/end").headers["Location"] == "/exam/1/question/1"
    assert student.get("/exam/1/cards").headers["Location"] == "/exam/1/question/1"


# ---------------------------------------------------------------------------
# Going back: answered questions, "שאלות קודמות", and earlier cards
# ---------------------------------------------------------------------------


def test_answered_question_is_locked(student, forms):
    """An answered question shows the answer given, in fields that cannot be changed: above the form (and above the
    word, as on an earlier card) the note, and instead of "הגשה" the way to its card. No messages and no
    question.js. An open question has no note."""
    student.post("/start/shlemim")
    form, number = answer_current(student, forms, binyan="פיעל", tense="עתיד", person="נוכחים/ות", root="ש-מ-ר")
    html = page(student, "/exam/1/question/1")
    assert '<form class="answer locked" method="post" action="/exam/1/question/1" novalidate>' in html
    assert re.search(r'<input class="box root" id="root" name="root" type="text" value="ש-מ-ר"[^>]* disabled>', html)
    for name, value in (("binyan", "פיעל"), ("tense", "עתיד"), ("person", "נוכחים/ות")):
        select = re.search(rf'<select class="box" id="{name}" name="{name}" disabled>(.*?)</select>', html, re.S)
        assert f"<option selected>{value}</option>" in select.group(1), name
    note = '<p class="past-note">שאלה זו כבר נענתה.</p>'
    assert note in html and html.index(note) < html.index('<div class="q-head">')
    assert '<div class="locked-link"><a href="/exam/1/card/1">הצגת הכרטיסייה ←</a></div>' in html
    assert "past-note" not in page(student, "/exam/1/question/2")
    assert "הגשה" not in html and 'class="messages"' not in html and "question-data" not in html
    assert "question.js" not in html and 'src="/static/nav.js"' in html
    assert '<span class="chip">גזרת השלמים · שאלה <span class="chip-number">1</span> מתוך 10</span>' in html


def previous(html: str) -> list:
    """The rows of "שאלות קודמות" as (address, number, form, score), in order."""
    menu = re.search(r'<details class="prev">(.*?)</details>', html, re.S).group(1)
    return re.findall(r'<li><a href="([^"]+)"><span class="num">שאלה (\d+)</span><span class="w">(.*?)</span>'
                      r'<span class="sc">(.*?)</span></a></li>', menu)


def test_previous_questions_grow_with_the_exam(student, forms):
    """"שאלות קודמות" starts on the card of question 1, with question 1 alone. Each question is added once it is
    opened (without a score until it is answered), and every row leads to its question."""
    student.post("/start/shlemim")
    first, _ = current(student, forms)
    assert '<details class="prev">' not in page(student, "/exam/1/question/1")
    answer_current(student, forms)
    assert previous(page(student, "/exam/1/card/1")) == [("/exam/1/question/1", "1", first.voweled, "10/10")]
    second, _ = current(student, forms)
    question_2 = page(student, "/exam/1/question/2")
    assert previous(question_2) == [("/exam/1/question/1", "1", first.voweled, "10/10"),
                                    ("/exam/1/question/2", "2", second.voweled, "")]
    answer_current(student, forms, binyan=other_binyan(second))
    assert previous(page(student, "/exam/1/card/2")) == [("/exam/1/question/1", "1", first.voweled, "10/10"),
                                                       ("/exam/1/question/2", "2", second.voweled, "7.5/10")]
    assert '<summary>שאלות קודמות<span class="tri" aria-hidden="true">▼</span></summary>' in question_2
    assert '<div class="corner">' in question_2
    assert "open" not in re.search(r'<details class="prev"[^>]*>', question_2).group(0)


def test_question_opened_stays_in_the_list(student, forms):
    """A question that was opened and not answered stays in the list on the earlier pages too (decision 2א)."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    page(student, "/exam/1/question/2")
    for path in ("/exam/1/card/1", "/exam/1/question/1"):
        assert [row[1] for row in previous(page(student, path))] == ["1", "2"], path


def test_page_not_shown_adds_nothing(student, forms):
    """A later question that redirects, and the address of the current question that is not opened, add nothing."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    student.get("/exam/1/question/5")          # leads to the current question, without showing it
    assert [row[1] for row in previous(page(student, "/exam/1/card/1"))] == ["1"]


def test_new_exam_starts_the_list_again(student, forms):
    """A new exam forgets the questions opened in the one before."""
    student.post("/start/shlemim")
    for _ in range(3):
        answer_current(student, forms)
    page(student, "/exam/1/question/4")
    student.post("/start/shlemim")
    assert saved(student)["reached"] == 1
    answer_current(student, forms)
    assert [row[:2] for row in previous(page(student, "/exam/2/card/1"))] == [("/exam/2/question/1", "1")]


def test_previous_questions_on_every_page_of_the_exam(student, forms):
    """At question 3 the list is the same on the question, on an answered question and on the cards."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    answer_current(student, forms)
    html = page(student, "/exam/1/question/3")
    assert [row[1] for row in previous(html)] == ["1", "2", "3"]
    assert previous(page(student, "/exam/1/question/1")) == previous(html)
    assert previous(page(student, "/exam/1/card/2")) == previous(html)


def test_corner_of_the_card(student, forms):
    """On the card, the corner holds the score, and under it "שאלות קודמות"."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    html = page(student, "/exam/1/card/1")
    corner = re.search(r'<div class="corner">(.*?)</details>', html, re.S).group(1)
    assert corner.index('class="score-box') < corner.index('<details class="prev">')
    assert '<span class="score-label">ניקוד בשאלה</span>' in corner


def test_earlier_card(student, forms):
    """An earlier card says whose card it is and where the exam goes on, and leads back to the current place:
    question 6 once it was opened. The chip has the number of the card's question."""
    student.post("/start/shlemim")
    first, _ = answer_current(student, forms)
    for _ in range(4):
        answer_current(student, forms)
    page(student, "/exam/1/question/6")
    html = page(student, "/exam/1/card/1")
    assert '<p class="past-note">זו הכרטיסייה של שאלה 1. המבחן ממשיך בשאלה 6.</p>' in html
    assert re.search(r'<div class="card-actions">\s*<a class="button" href="/exam/1/question/6">חזרה לשאלה 6 ←</a>', html)
    assert '<span class="chip">גזרת השלמים · שאלה <span class="chip-number">1</span> מתוך 10</span>' in html
    assert f'<div class="q-word">{first.voweled}</div>' in html
    assert "לשאלה הבאה" not in html


def test_earlier_card_after_the_end(student, forms):
    """After the last question, an earlier card says whose card it is, and leads to the end."""
    student.post("/start/shlemim")
    answer_every_question(student, forms)
    html = page(student, "/exam/1/card/3")
    assert '<p class="past-note">זו הכרטיסייה של שאלה 3.</p>' in html
    assert re.search(r'<div class="card-actions">\s*<a class="button" href="/exam/1/end">לסיום המבחן ←</a>', html)
    assert "past-note" not in page(student, "/exam/1/card/10")


def test_earlier_card_while_the_card_is_the_current_place(student, forms):
    """Right after the answer to question 5 (question 6 not opened yet), the exam goes on at question 5: an earlier
    card says so, and its button leads back to the card of question 5."""
    student.post("/start/shlemim")
    for _ in range(5):
        answer_current(student, forms)
    html = page(student, "/exam/1/card/3")
    assert '<p class="past-note">זו הכרטיסייה של שאלה 3. המבחן ממשיך בשאלה 5.</p>' in html
    assert re.search(r'<div class="card-actions">\s*<a class="button" href="/exam/1/card/5">חזרה לשאלה 5 ←</a>', html)
    assert re.search(r'<a class="button" href="/exam/1/question/6">לשאלה הבאה ←</a>', page(student, "/exam/1/card/5"))


def back_strip(html: str) -> str | None:
    """The strip at the bottom of a locked question, as (address, text), or None."""
    found = re.search(r'<div class="card-actions back-strip"><a class="button" href="([^"]+)">(.*?)</a></div>', html)
    return found and found.groups()


def test_earlier_locked_question_leads_back(student, forms):
    """A locked question that is not the current place says where the exam goes on, and its strip leads back
    there; "הצגת הכרטיסייה" stays. The locked question of the current place has neither."""
    student.post("/start/shlemim")
    for _ in range(5):
        answer_current(student, forms)
    html = page(student, "/exam/1/question/2")
    assert '<p class="past-note">שאלה זו כבר נענתה. המבחן ממשיך בשאלה 5.</p>' in html
    assert back_strip(html) == ("/exam/1/card/5", "חזרה לשאלה 5 ←")
    assert '<div class="locked-link"><a href="/exam/1/card/2">הצגת הכרטיסייה ←</a></div>' in html
    current_place = page(student, "/exam/1/question/5")
    assert '<p class="past-note">שאלה זו כבר נענתה.</p>' in current_place and back_strip(current_place) is None
    page(student, "/exam/1/question/6")
    assert back_strip(page(student, "/exam/1/question/5")) == ("/exam/1/question/6", "חזרה לשאלה 6 ←")
    assert back_strip(page(student, "/exam/1/question/6")) is None   # open, not locked


def test_locked_question_after_the_end_leads_to_the_end(student, forms):
    """After the last answer, every locked question leads to the end, without "המבחן ממשיך"."""
    student.post("/start/shlemim")
    answer_every_question(student, forms)
    for number in (3, 10):
        html = page(student, f"/exam/1/question/{number}")
        assert '<p class="past-note">שאלה זו כבר נענתה.</p>' in html, number
        assert back_strip(html) == ("/exam/1/end", "לסיום המבחן ←"), number


def test_the_number_of_the_exam_is_in_the_addresses(student, forms):
    """Every new exam of the session gets the next number, also in another topic's round: 1, 2, 3."""
    assert student.post("/start/shlemim").headers["Location"] == "/exam/1/question/1"
    assert student.post("/start/shlemim").headers["Location"] == "/exam/2/question/1"
    assert saved(student)["number"] == 2
    answer_current(student, forms)
    assert student.get("/exam/question").headers["Location"] == "/exam/2/question/2"
    assert student.get("/exam/card").headers["Location"] == "/exam/2/card/1"
    assert '<a class="button" href="/exam/2/question/2">לשאלה הבאה ←</a>' in page(student, "/exam/2/card/1")
    assert 'action="/exam/2/question/2"' in page(student, "/exam/2/question/2")
    assert student.post("/start/shlemim").headers["Location"] == "/exam/3/question/1"


def test_pages_of_an_earlier_exam_lead_to_the_current_place(student, forms):
    """After "back" to any page of an earlier exam, the browser is sent to the current place, which says once that
    the earlier exam is over. A number that no exam had yet is not found."""
    student.post("/start/shlemim")
    answer_every_question(student, forms)
    student.post("/start/shlemim")
    answer_current(student, forms)
    note = f'<p class="past-note flash">{OLD_EXAM_MESSAGE}</p>'
    for path in ("/exam/1/question/3", "/exam/1/card/10", "/exam/1/end", "/exam/1/cards"):
        assert student.get(path).headers["Location"] == "/exam/2/card/1", path
        html = page(student, "/exam/2/card/1")
        assert note in html, path
        assert html.index(note) < html.index('class="q-head"')
        assert "flash" not in page(student, "/exam/2/card/1"), path   # once, until the page is left
    page(student, "/exam/2/question/2")
    student.post("/exam/1/question/2", data={})
    assert note in page(student, "/exam/2/question/2")
    assert saved(student)["exam"]["answers"][1:] == []               # the answer to the old exam was not taken
    for path in ("/exam/3/question/1", "/exam/3/card/1", "/exam/3/end", "/exam/3/cards"):
        assert student.get(path).status_code == 404, path
    assert OLD_EXAM_MESSAGE == "המבחן הקודם הסתיים. המבחן הנוכחי ממשיך כאן."


def test_earlier_exam_after_the_current_one_is_finished(student, forms):
    """When the current exam is finished too, the current place is its end, and the message is shown there."""
    student.post("/start/shlemim")
    answer_every_question(student, forms)
    student.post("/start/shlemim")
    answer_every_question(student, forms)
    assert student.get("/exam/1/card/2").headers["Location"] == "/exam/2/end"
    end = page(student, "/exam/2/end")
    assert f'<p class="past-note flash">{OLD_EXAM_MESSAGE}</p>' in end
    assert '<a href="/exam/2/cards">' in end
    assert '<a class="button" href="/exam/2/end">חזרה לסיום המבחן ←</a>' in page(student, "/exam/2/cards")
    assert '<a class="button" href="/exam/2/end">לסיום המבחן ←</a>' in page(student, "/exam/2/card/10")


def test_pages_of_the_exam_are_not_kept_by_the_browser(student, forms):
    """Every page and address of the exam says "no-store", so that "back" always asks the server; other pages do
    not."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    for path in ("/exam/1/question/1", "/exam/1/question/2", "/exam/1/card/1", "/exam/1/end", "/exam/question"):
        assert student.get(path).headers["Cache-Control"] == "no-store", path
    assert "Cache-Control" not in student.get("/").headers


def test_link_to_all_the_cards_counts_the_questions(app):
    """The link at the end says how many questions the exam had."""
    with app.test_request_context():
        html = render_template("end.html", topic=app.config["TOPICS"].topics[0], blueprint="shlemim", score=80,
                               exam_no=1, total=8, message="", confetti=False, limit=None)
    assert '<a href="/exam/1/cards">לצפייה בכרטיסיות של כל 8 השאלות ←</a>' in html


def test_big_confetti_only_the_first_time(student, forms):
    """The end screen marks the big confetti only the first time it is shown: not after a refresh or "back". The
    next exam has it again."""
    student.post("/start/shlemim")
    answer_every_question(student, forms)
    assert 'data-confetti="big"' in page(student, "/exam/1/end")
    assert saved(student)["ended"] is True
    html = page(student, "/exam/1/end")
    assert "data-confetti" not in html and '<span class="ring-score">100</span>' in html
    student.post("/start/shlemim")
    assert "ended" not in saved(student)
    answer_every_question(student, forms)
    assert 'data-confetti="big"' in page(student, "/exam/2/end")


def test_confetti_only_right_after_the_answer(student, forms):
    """The small confetti is marked once, on the card shown right after a full score: not after a refresh, not on
    an earlier card, and not on the card of another question."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    assert 'data-confetti="small"' in page(student, "/exam/1/card/1")
    assert "data-confetti" not in page(student, "/exam/1/card/1")
    answer_current(student, forms)
    assert "data-confetti" not in page(student, "/exam/1/card/1")   # the answer of question 2 was not shown yet
    assert "data-confetti" not in page(student, "/exam/1/card/2")   # and now it is gone


def test_new_exam_forgets_the_confetti(student, forms):
    """A full score answered just before a new exam starts gives no confetti on the new exam's first card."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    student.post("/start/shlemim")
    assert "fresh" not in saved(student)
    answer_current(student, forms, binyan=other_binyan(current(student, forms)[0]))
    assert "data-confetti" not in page(student, "/exam/2/card/1")


# ---------------------------------------------------------------------------
# The end, and all the cards
# ---------------------------------------------------------------------------


def test_three_exams_and_then_the_message(student):
    """Three exams in a topic, each with new forms; the fourth start shows the limit page instead, and keeps the
    exam: its title, the message with the number of exams, and the three ways on, the first a new round."""
    shown = []
    for _ in range(3):
        assert student.post("/start/shlemim").status_code == 302
        shown += saved(student)["exam"]["form_ids"]
    assert len(set(shown)) == 30
    before = saved(student)
    response = student.post("/start/shlemim")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '<span class="chip">גזרת השלמים</span>' in html
    assert '<h1 class="end-title">נגמרו המבחנים בנושא</h1>' in html
    assert f'<p class="limit-text">{limit_message(3)}</p>' in html
    assert ways_on(html) == [("post", "/restart/shlemim", "סבב חדש בנושא זה"), ("get", "/", "נושא אחר"),
                             ("get", "/thanks", "סיום")]
    assert saved(student) == before


def answer_every_question(client, forms, wrong: int = 0):
    """Answer the ten questions: correct, but with a wrong binyan in the first `wrong` of them (7.5 each)."""
    for index in range(10):
        form, _number = current(client, forms)
        answer_current(client, forms, **({"binyan": other_binyan(form)} if index < wrong else {}))


def ring_length(html: str) -> float:
    """How long the teal arc of the score is, out of the whole ring (326.73)."""
    return float(re.search(r'<circle class="ring-fill" cx="60" cy="60" r="52" stroke-dasharray="([\d.]+) 326.73"/>',
                           html).group(1))


def test_end_screen(student, forms):
    """The end screen: the chip, the title, the score in the ring, the message of its range, the three ways on,
    and the link to all the cards. Every answer correct: 100, the top message, and the big confetti."""
    student.post("/start/shlemim")
    answer_every_question(student, forms)
    html = page(student, "/exam/1/end")
    messages = load_data().messages
    assert '<body class="narrow">' in html
    assert '<span class="chip">גזרת השלמים · סיום המבחן</span>' in html
    assert '<h1 class="end-title">סיום המבחן</h1>' in html
    assert '<span class="ring-score">100</span><span class="ring-of">מתוך 100</span>' in html
    assert ring_length(html) == 326.7
    assert f'<p class="end-message">{max(messages, key=lambda m: m.from_score).text}</p>' in html
    assert '<div class="end" data-confetti="big">' in html and 'src="/static/confetti.js"' in html
    assert ways_on(html) == [("post", "/start/shlemim", "מבחן נוסף בנושא זה"), ("get", "/", "נושא אחר"),
                             ("get", "/thanks", "סיום")]
    assert '<p class="end-link"><a href="/exam/1/cards">לצפייה בכרטיסיות של כל 10 השאלות ←</a></p>' in html
    assert html.index('class="end-actions"') < html.index('class="end-link"')
    assert "limit-box" not in html


@pytest.mark.parametrize("wrong, score", [(1, "97.5"), (10, "75"), (0, "100")])
def test_end_screen_score_and_ring(student, forms, wrong, score):
    """The score out of 100 is the share of all the points, and the arc is as long as the score."""
    student.post("/start/shlemim")
    answer_every_question(student, forms, wrong)
    html = page(student, "/exam/1/end")
    assert f'<span class="ring-score">{score}</span>' in html
    assert ring_length(html) == round(326.73 * float(score) / 100, 1)


@pytest.mark.parametrize("two_wrong, score, confetti", [(7, "57.5", False), (6, "60", True)])
def test_confetti_only_from_60(forms, two_wrong, score, confetti):
    """The big confetti comes from CONFETTI_SCORE (60) up. Every question has a wrong binyan (7.5), and the first
    `two_wrong` of them a wrong root too (5): 7 of them give 57.5, without confetti; 6 give exactly 60, with it."""
    assert CONFETTI_SCORE == 60
    client = create_app({"SECRET_KEY": "test-key", "TESTING": True, "SEED": 7}).test_client()
    client.post("/start/shlemim")
    for index in range(10):
        form, _number = current(client, forms)
        change = {"binyan": other_binyan(form)}
        if index < two_wrong:
            change["root"] = "-".join(reversed(form.root))
        answer_current(client, forms, **change)
    html = page(client, "/exam/1/end")
    assert f'<span class="ring-score">{score}</span>' in html
    assert ('data-confetti="big"' in html) == confetti


def test_card_with_full_score_has_the_small_confetti(app, forms):
    """Only a card with every field correct, shown right after the answer, marks its score for the small confetti."""
    assert '<div class="score-box" data-confetti="small">' in card_page(app, forms["V20"], correct(forms["V20"]), perfect=True)
    assert "data-confetti" not in card_page(app, forms["V20"], two_mistakes(forms["V20"]))


def test_card_marks_the_confetti_only_after_a_full_score(student, forms):
    """Through the app: 10/10 gets the small confetti, 7.5 does not."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    assert 'data-confetti="small"' in page(student, "/exam/1/card/1")
    form, _number = current(student, forms)
    answer_current(student, forms, binyan=other_binyan(form))
    assert "data-confetti" not in page(student, "/exam/1/card/2")


def test_all_the_cards(student, forms):
    """After the end, the page of all the cards: the title and "מעבר לשאלה" with the ten questions, then each card
    on its own sheet with its number and its score, and the way back to the end. No confetti, no "שאלות קודמות"."""
    student.post("/start/shlemim")
    answer_every_question(student, forms, wrong=2)
    ids = saved(student)["exam"]["form_ids"]
    html = page(student, "/exam/1/cards")
    assert '<span class="chip">גזרת השלמים · כל הכרטיסיות</span>' in html
    assert '<h1 class="review-title">כל הכרטיסיות של המבחן</h1>' in html
    menu = re.search(r'<details class="prev review-menu">(.*?)</details>', html, re.S).group(1)
    assert "<summary>מעבר לשאלה" in menu
    rows = re.findall(r'<li><a href="#card-(\d+)"><span class="num">שאלה (\d+)</span><span class="w">(.*?)</span>'
                      r'<span class="sc">(.*?)</span></a></li>', menu)
    assert rows == [(str(n), str(n), forms[ids[n - 1]].voweled, "7.5/10" if n <= 2 else "10/10") for n in range(1, 11)]
    sheets = re.findall(r'<section class="sheet review-sheet" id="card-(\d+)">\s*<div class="column">\s*'
                        r'<span class="review-number">שאלה (\d+)</span>', html)
    assert sheets == [(str(n), str(n)) for n in range(1, 11)]
    assert html.count('<article class="card">') == 10 and html.count('class="score-box"') == 10
    assert html.count('<div class="score" dir="ltr">7.5 / 10</div>') == 2
    assert '<div class="review-foot"><a class="button" href="/exam/1/end">חזרה לסיום המבחן ←</a></div>' in html
    assert "data-confetti" not in html and '<details class="prev">' not in html
    assert 'src="/static/nav.js"' in html


def test_all_the_cards_before_the_end(student, forms):
    """Before the last answer, the page of all the cards leads to the current place (here the card of question 1)."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    assert student.get("/exam/1/cards").headers["Location"] == "/exam/1/card/1"


def test_end_screen_after_the_last_exam_offers_a_new_round(student, forms):
    """At the end of the topic's third exam, the ways on come in a box with the limit message, and the first is
    a new round."""
    for _ in range(3):
        student.post("/start/shlemim")
        answer_every_question(student, forms)
    html = page(student, "/exam/3/end")
    assert f'<div class="limit-box">\n    <p class="limit-text">{limit_message(3)}</p>' in html
    assert ways_on(html)[0] == ("post", "/restart/shlemim", "סבב חדש בנושא זה")
    assert ways_on(html)[1:] == [("get", "/", "נושא אחר"), ("get", "/thanks", "סיום")]


def test_limit_message():
    """The agreed text (version א3), with the number of exams of the topic."""
    assert limit_message(3) == ("סיימת את 3 המבחנים שיש כרגע בנושא הזה. אפשר להתחיל בו סבב חדש, "
                                "אבל ייתכן שיחזרו שאלות מהמבחנים הקודמים. השאלות בשאר הנושאים לא ישתנו.")
    assert limit_message(5).startswith("סיימת את 5 המבחנים")


def test_new_round_forgets_only_the_topic(student, forms):
    """A new round starts an exam in the topic as the first of the session: its forms may come back, its count
    starts again. Forms of other topics stay shown (here: an id that is not of this topic stays)."""
    for _ in range(3):
        student.post("/start/shlemim")
    with student.session_transaction() as cookie:
        cookie["session"] = {**cookie["session"], "shown": cookie["session"]["shown"] + ["X1"]}
    response = student.post("/restart/shlemim")
    assert (response.status_code, response.headers["Location"]) == (302, "/exam/4/question/1")
    cookie = saved(student)
    assert cookie["session"]["exams_by_topic"] == {"שלמים": 1}
    assert cookie["session"]["shown"] == ["X1"] + cookie["exam"]["form_ids"]
    assert cookie["exam"]["answers"] == []


def test_new_round_needs_a_post_and_a_known_topic(student):
    """Like the start: no plain GET (405), and an unknown topic is not found (404)."""
    assert student.get("/restart/shlemim").status_code == 405
    assert student.post("/restart/abc").status_code == 404


def test_thanks_page(client):
    """After "סיום": no top bar, the logo, thanks, and the way back to the entry screen."""
    html = page(client, "/thanks")
    assert 'class="topbar"' not in html
    assert '<div class="thanks-logo">' + LOGO + '</div>' in html
    assert '<h1 class="end-title">תודה שתרגלת!</h1>' in html
    assert '<p class="end-message">אפשר לסגור את החלון. כדי לתרגל שוב ניתן לחזור לאתר.</p>' in html
    assert '<a class="button ghost" href="/">חזרה למסך הכניסה</a>' in html


def test_confetti_script_respects_less_motion(client):
    """confetti.js draws nothing when the system asks for less motion, and reads the place from data-confetti."""
    script = page(client, "/static/confetti.js")
    assert 'matchMedia("(prefers-reduced-motion: reduce)")' in script
    assert 'document.querySelector("[data-confetti]")' in script


def test_new_exam_replaces_the_one_in_progress(student, forms):
    """Choosing a topic again in the middle of an exam starts a new exam from question 1."""
    student.post("/start/shlemim")
    answer_current(student, forms)
    first = saved(student)["exam"]["form_ids"]
    student.post("/start/shlemim")
    exam = saved(student)["exam"]
    assert exam["answers"] == [] and not set(exam["form_ids"]) & set(first)


def test_same_seed_same_exam():
    """With the same seed, two new browsers get the same exam (tests rely on it); without a seed, the app picks."""
    def first_exam(config):
        client = create_app({"SECRET_KEY": "test-key", "TESTING": True, **config}).test_client()
        client.post("/start/shlemim")
        return saved(client)["exam"]["form_ids"]
    assert first_exam({"SEED": 3}) == first_exam({"SEED": 3})
    assert create_app({"SECRET_KEY": "test-key"}).config["SEED"] is None


# ---------------------------------------------------------------------------
# The card as HTML
# ---------------------------------------------------------------------------


def test_every_card_shows_the_table_of_its_form(app, forms):
    """For every form, after both answers, the five columns hold exactly the card's cells and rules, in order."""
    rules = load_data().rules
    for form in forms.values():
        for answer in (two_mistakes(form), correct(form)):
            html = card_page(app, form, answer)
            assert columns(html) == expected_columns(build_card(form, grade(form, answer), rules)), form.id


def test_top_of_the_card(app, forms, student):
    """The card starts with the question's own top (_head.html): the word and its sentence, with the gizra line
    under them, and in the corner the score. The question has the same top, without the gizra and the corner."""
    html = card_page(app, forms["V20"], two_mistakes(forms["V20"]))
    head = re.search(r'<div class="q-head">(.*?)</div>\s*<article class="card">', html, re.S).group(1)
    assert re.findall(r'class="([\w-]+)"', head) == ["q-main", "q-word", "q-sentence", "gizra", "corner", "score-box",
                                                     "score-label", "score"]
    assert '<div class="q-word">אֶשְׁתַּדֵּל</div>' in head
    assert '<p class="q-sentence"><b>אֶשְׁתַּדֵּל</b> להגיע בזמן.</p>' in head
    assert '<div class="gizra">גזרת השלמים</div>' in head
    assert '<span class="score-label">ניקוד בשאלה</span>' in head
    assert '<div class="score" dir="ltr">5 / 10</div>' in head
    student.post("/start/shlemim")
    question = page(student, "/exam/1/question/1")
    question_head = re.search(r'<div class="q-head">(.*?)</div>\s*<form', question, re.S).group(1)
    assert re.findall(r'class="([\w-]+)"', question_head) == ["q-main", "q-word", "q-sentence"]


def test_card_has_no_top_of_its_own(app, forms):
    """The card's body starts with the tags: the old top (card-top, word, card-sentence) is gone."""
    html = card_page(app, forms["V20"], correct(forms["V20"]))
    article = re.search(r'<article class="card">(.*?)</article>', html, re.S).group(1)
    assert article.lstrip().startswith('<ul class="tags">')
    for old in ("card-top", 'class="word"', "card-sentence"):
        assert old not in html, old


def test_card_with_two_mistakes_has_two_red_tags(app, forms):
    """The root and the binyan are red, with the student's answer struck out; the tense and the person are green."""
    html = card_page(app, forms["V20"], two_mistakes(forms["V20"]))
    tags = re.findall(r'<li class="tag (\w+)">(.*?)</li>', html)
    assert tags == [
        ("wrong", "שורש <s>ל-ד-ש</s> ← ש-ד-ל"),
        ("wrong", "בניין <s>הפעיל</s> ← התפעל"),
        ("correct", "זמן עתיד ✓"),
        ("correct", "גוף מדבר/ת ✓"),
    ]


def test_correct_card_is_all_green(app, forms):
    """After the correct answer: four green tags and 10 / 10."""
    html = card_page(app, forms["V20"], correct(forms["V20"]))
    assert re.findall(r'<li class="tag (\w+)">', html) == ["correct"] * 4
    assert '<li class="tag correct">שורש ש-ד-ל ✓</li>' in html
    assert '<div class="score" dir="ltr">10 / 10</div>' in html


def test_star_rule_has_its_frame(app, forms):
    """The ★ rule of שיכול (T6) is in the column of פ', with the star, and it is the card's only ★ rule."""
    html = card_page(app, forms["V20"], two_mistakes(forms["V20"]))
    pe_cell, pe_rules = columns(html)[1]
    assert pe_cell == "שְׁתַּ"
    assert [star for _text, star in pe_rules] == [False, True, False]
    assert html.count('class="rule star"') == 1


def test_rule_text_is_escaped(app, forms):
    """Quotes in a rule are written as HTML entities, and the text reads the same in the browser."""
    html = card_page(app, forms["V20"], two_mistakes(forms["V20"]))
    assert "<li class=\"rule\">בעתיד יש תמיד תחילית (מוספיות אית&#34;נ)</li>" in html


def test_empty_cell_shows_a_dash(app, forms):
    """The suffix of אֶשְׁתַּדֵּל is empty, so its column shows "—"."""
    assert columns(card_page(app, forms["V20"], correct(forms["V20"])))[4][0] == "—"


def test_sentence_bolds_the_form(app, forms):
    """The sentence is under the word, with the form bold inside it, and no box or label under the table."""
    html = card_page(app, forms["V21"], correct(forms["V21"]))
    assert '<p class="q-sentence">מהר, <b>הִתְלַבֵּשׁ</b> וצא החוצה אל ההסעה.</p>' in html
    assert 'class="sentence"' not in html and "משפט:" not in html


def test_note_only_when_the_form_has_one(app, forms):
    """הִתְלַבֵּשׁ (V21) has a special note at the bottom of the card; אֶשְׁתַּדֵּל (V20) has none."""
    note = '<p class="note"><span class="label">הערה:</span> צורה זו מתאימה גם לעבר נסתר. משפט ההקשר מכריע.</p>'
    html = card_page(app, forms["V21"], correct(forms["V21"]))
    assert note in html
    assert html.index('class="breakdown"') < html.index(note) < html.index("</article>")
    assert 'class="note"' not in card_page(app, forms["V20"], correct(forms["V20"]))


def test_button_under_the_card(app, forms):
    """"לשאלה הבאה" (or "לסיום המבחן" after the last question) is in its strip, after the card and outside the
    column, so that the strip is as wide as the sheet. With card.js."""
    html = card_page(app, forms["V20"], correct(forms["V20"]))
    assert re.search(r'</article>\s*</div>\s*<div class="card-actions">\s*'
                     r'<a class="button" href="/exam/1/question/5">לשאלה הבאה ←</a>', html)
    last = card_page(app, forms["V20"], correct(forms["V20"]), number=10, finished=True)
    assert '<a class="button" href="/exam/1/end">לסיום המבחן ←</a>' in last
    assert 'שאלה <span class="chip-number">10</span> מתוך 10' in last
    assert 'src="/static/card.js"' in html


# ---------------------------------------------------------------------------
# The styles and the font
# ---------------------------------------------------------------------------


def test_every_file_the_styles_use_is_served(client):
    """style.css loads, and every file it points to (the two font files) loads too."""
    css = page(client, "/static/style.css")
    files = re.findall(r'url\("([^"]+)"\)', css)
    assert files == ["fonts/noto-sans-hebrew-hebrew.woff2", "fonts/noto-sans-hebrew-latin.woff2"]
    for name in files:
        response = client.get(f"/static/{name}")
        assert response.status_code == 200, name
        assert response.data[:4] == b"wOF2", name   # every woff2 file starts with these four bytes
    assert client.get("/static/fonts/OFL.txt").status_code == 200
    for name in ("question.js", "card.js", "confetti.js", "nav.js", "favicon.svg"):
        assert client.get(f"/static/{name}").status_code == 200, name


def css_rule(css: str, selector: str) -> str:
    """The body of the first rule in the styles with exactly this selector."""
    return re.search(r"(?:^|\n)" + re.escape(selector) + r" \{([^}]*)\}", css).group(1)


def test_design_of_the_messages(client):
    """The agreed messages: small white boxes as wide as their text, red text, a thin red frame, square corners;
    and a red frame on a field to fix."""
    css = page(client, "/static/style.css")
    assert "align-items: flex-start" in css_rule(css, ".messages")
    box = css_rule(css, ".msg")
    for part in ("display: inline-flex", "background: #FFFFFF", "color: var(--red)",
                 "border: 1px solid var(--red)", "border-radius: 0"):
        assert part in box, part
    assert "border-color: var(--red)" in css_rule(css, ".box.err, .box.err:focus")
    assert "--red: #9B2226" in css_rule(css, ":root")


def test_design_of_the_fields(client):
    """The field the student is in: a very light teal background and no thicker frame. A field to fix keeps its
    red frame of 2 pixels (1 + 1 inside) also while the student is in it."""
    css = page(client, "/static/style.css")
    focus = css_rule(css, ".box:focus")
    assert "background: var(--teal-focus)" in focus and "outline: none" in focus and "border" not in focus
    assert "--teal-focus: #F1F8F9" in css_rule(css, ":root")
    assert "box-shadow: inset 0 0 0 1px var(--red)" in css_rule(css, ".box.err, .box.err:focus")


def test_design_of_the_button_strip(client):
    """The strip of "לשאלה הבאה" sticks to the bottom of the screen, white, with a shadow only while it floats."""
    css = page(client, "/static/style.css")
    strip = css_rule(css, ".card-actions")
    for part in ("position: sticky", "bottom: 0", "background: #FFFFFF"):
        assert part in strip, part
    assert "box-shadow" not in strip and "border-top" not in strip
    assert "box-shadow" in css_rule(css, ".card-actions.floating")


def test_design_of_the_card(client):
    """The agreed design: equal columns, a thin teal line under each column's head, teal tags, light teal columns."""
    css = page(client, "/static/style.css")
    assert "align-items: stretch" in css_rule(css, ".breakdown")
    assert "border-bottom: 1px solid var(--ink)" in css_rule(css, ".part-head")
    assert "border-top: 0" in css_rule(css, ".rule:first-child")
    assert "color: var(--ink)" in css_rule(css, ".tag")
    assert "background: var(--teal-light)" in css_rule(css, ".part")


def test_one_look_for_every_screen(client):
    """All the text in the teal of the logo and the buttons, and one light teal for the page, the chip, the
    columns of the card and the list of topics. The chip has the shape of the tags."""
    css = page(client, "/static/style.css")
    root = css_rule(css, ":root")
    for part in ("--teal: #236473", "--teal-light: #EEF5F6", "--ink: var(--teal)", "--field-line: var(--teal)",
                 "--placeholder: #6E9DA7"):
        assert part in root, part
    assert "background: var(--teal-light)" in css_rule(css, "body")
    chip = css_rule(css, ".chip")
    assert "background: var(--teal-light)" in chip and "border-radius: 8px" in chip
    assert "color: var(--placeholder)" in css_rule(css, ".select select.empty")
    assert "--muted" not in css and "--page-bg" not in css and "segments" not in css


def test_design_of_the_logo(client):
    """The logo: a big S, and three boxes with rounded corners, two filled and the last one white. In em, so that
    it grows with its place: 21px on the top bar, 58px on the entry screen."""
    css = page(client, "/static/style.css")
    assert "font-size: 1.7em" in css_rule(css, ".logo-s")
    boxes = css_rule(css, ".logo-boxes i")
    for part in ("height: 0.42em", "border-radius: 0.11em", "background: var(--teal)", "border: 0.075em solid var(--teal)"):
        assert part in boxes, part
    assert "background: #FFFFFF" in css_rule(css, ".logo-boxes i:last-child")
    assert "direction: ltr" in css_rule(css, ".logo")
    assert "font-size: 21px" in css_rule(css, ".brand")
    assert ".brand { font-size: 16px; }" in css.split("@media (max-width: 700px)")[1]   # smaller on a phone
    assert "font-size: 58px" in css_rule(css, ".entry-logo")


def test_icon_of_the_site(client):
    """The icon: a white square with rounded corners and a teal frame, and the S in teal."""
    svg = page(client, "/static/favicon.svg")
    assert '<rect x="3.25" y="3.25" width="57.5" height="57.5" rx="8.9" fill="#FFFFFF" stroke="#236473" stroke-width="4.5"/>' in svg
    assert svg.count('<path fill="#236473"') == 1


def test_ways_on_are_all_of_one_size(client):
    """The three buttons at the end share one row equally, up to 200px each; on a phone they stand one under another."""
    css = page(client, "/static/style.css")
    assert "flex: 1 1 0" in css_rule(css, ".end-actions > *") and "max-width: 200px" in css_rule(css, ".end-actions > *")
    assert "width: 100%" in css_rule(css, ".end-actions .button")
    assert "flex-direction: column" in css.split("@media (max-width: 700px)")[1]


def test_design_of_the_frame(client):
    """The top bar stays at the top while scrolling, as wide as the screen; the white sheet fills the page with
    24 pixels around it, and the content is a column in its middle: up to 1000 pixels, or 640 on the entry screen
    and the end, where it is in the middle of the height too."""
    css = page(client, "/static/style.css")
    topbar = css_rule(css, ".topbar")
    assert "position: sticky" in topbar and "top: 0" in topbar
    assert "max-width" not in css_rule(css, ".topbar-inner") and "padding: 12px 44px" in css_rule(css, ".topbar-inner")
    assert "padding: 20px 24px 24px" in css_rule(css, ".page") and "flex: 1" in css_rule(css, ".page")
    assert "flex: 1" in css_rule(css, ".sheet") and "position: relative" in css_rule(css, ".sheet")
    assert "max-width: var(--column)" in css_rule(css, ".column") and "margin: 0 auto" in css_rule(css, ".column")
    assert "--column: 1000px" in css_rule(css, ".wide") and "--column: 640px" in css_rule(css, ".narrow")
    assert "justify-content: center" in css_rule(css, ".narrow .sheet")


def test_design_of_the_question_place(client):
    """The question is centered a little above the middle (45% of the screen), and once question.js pins it, it
    stays where it is."""
    css = page(client, "/static/style.css")
    sheet = css_rule(css, ".question-sheet")
    assert "justify-content: center" in sheet and "padding-bottom: calc(98px + 10vh)" in sheet
    assert "justify-content: flex-start" in css_rule(css, ".question-sheet.pinned")
    script = page(client, "/static/question.js")
    assert 'sheet.classList.add("pinned")' in script and "sessionStorage" not in script


def test_design_of_the_corner(client):
    """The corner: 30 pixels from the top-left corner of the card's sheet, 50 on the question; the score above
    "שאלות קודמות", as wide as each other, 22 pixels apart; the score bold and big. Below 900px, on the card next to
    the word; on the question still in the corner (30 pixels, on a phone 18 and 16), with room kept above the
    question for it."""
    css = page(client, "/static/style.css")
    corner = css_rule(css, ".corner")
    for part in ("position: absolute", "top: 30px", "left: 30px", "align-items: stretch", "gap: 22px"):
        assert part in corner, part
    assert "top: 50px; left: 50px" in css_rule(css, ".question-sheet .corner")
    assert "font-size: 16px; font-weight: 700" in css_rule(css, ".score-label")
    assert "font-size: 30px; font-weight: 700" in css_rule(css, ".score")
    between = css.split("@media (max-width: 900px)")[1].split("\n}")[0]
    assert ".corner { position: static; }" in between
    assert ".question-sheet .corner { position: absolute; top: 30px; left: 30px; }" in between
    assert ".question-sheet { padding-top: 92px; }" in between
    phone = css.split("@media (max-width: 700px)")[1]
    assert ".question-sheet { padding-top: 74px; padding-bottom: calc(70px + 10vh); }" in phone
    assert ".question-sheet .corner { top: 18px; left: 16px; }" in phone


def test_design_of_the_previous_questions(client):
    """"שאלות קודמות": a light teal box without a frame, with the corners of the fields (10) on the question and of the
    tags (8) on the card; a thin teal line between the rows of its list, and the row under the mouse in teal."""
    css = page(client, "/static/style.css")
    summary = css_rule(css, ".prev summary")
    assert "background: var(--teal-light)" in summary and "border-radius: 10px" in summary
    assert "border:" not in summary and "font-size: 17px" in summary
    assert "border-radius: 8px" in css_rule(css, ".sheet:not(.question-sheet) .prev summary")
    assert "border-top: 1px solid #BCD6DB" in css_rule(css, ".prev li + li")
    hover = css_rule(css, ".prev a:hover")
    assert "background: var(--teal)" in hover and "color: #FFFFFF" in hover


def test_design_of_the_chip_and_the_lists(client):
    """The chip at 19 pixels; the drop-down lists in teal where the browser allows it, opening downwards first."""
    css = page(client, "/static/style.css")
    assert "font-size: 19px" in css_rule(css, ".chip")
    lists = css.split("@supports (appearance: base-select)")[1]
    assert "appearance: base-select" in lists and "position-try-order: normal" in lists
    assert "background: var(--teal); color: #FFFFFF" in lists


def test_design_of_the_wide_strip(client):
    """The strip of the card's button is as wide as the sheet, and its button stands at the edge of the column; the
    strips stay above the corner."""
    css = page(client, "/static/style.css")
    strip = css_rule(css, ".card-actions")
    assert "margin: 24px -30px -32px" in strip
    assert "padding: 14px calc(30px + max(0px, (100% - var(--column)) / 2)) 18px" in strip
    assert "z-index: 6" in strip and "z-index: 6" in css_rule(css, ".review-foot")


def test_design_of_the_number_in_the_chip(client):
    """The number of the question in the chip: white, in a full teal circle."""
    css = page(client, "/static/style.css")
    circle = css_rule(css, ".chip-number")
    for part in ("border-radius: 50%", "background: var(--teal)", "color: #FFFFFF", "min-width: 1.6em",
                 "height: 1.6em", "font-weight: 700"):
        assert part in circle, part


def test_design_of_the_strip_of_a_locked_question(client):
    """On a locked question, the strip that leads back stands at the bottom of the sheet, inside its padding, with
    its button at the edge of the column (as on the card); on a phone inside the phone's padding."""
    css = page(client, "/static/style.css")
    strip = css_rule(css, ".question-sheet .back-strip")
    for part in ("position: absolute", "left: 30px", "right: 30px", "bottom: 0", "margin: 0",
                 "padding: 14px max(0px, (100% - 60px - var(--column)) / 2) 18px"):
        assert part in strip, part
    phone = css.split("@media (max-width: 700px)")[1]
    assert ".question-sheet .back-strip { left: 16px; right: 16px; padding: 12px 0 14px; }" in phone


def test_messages_disappear_when_a_field_is_entered(client):
    """question.js: pressing a field enters it (a list opened with the mouse gets no focus until the choice), and
    the focus that a list gets back right after a choice does not hide the message that the choice showed."""
    script = page(client, "/static/question.js")
    assert 'field.addEventListener("pointerdown"' in script
    assert "chosen = select;" in script and "if (field === chosen) {" in script
    assert 'hide("combination")' in script and 'hide("missing")' in script


def test_lists_close_with_the_script(client):
    """nav.js closes the lists on a click outside, on a row, and on Escape."""
    script = page(client, "/static/nav.js")
    assert 'document.querySelectorAll("details.prev")' in script
    assert 'event.key === "Escape"' in script and "list.open = false" in script
