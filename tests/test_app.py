"""Tests for the Flask website (app): the settings, the entry screen, the exam's screens, and the card as HTML."""

import json
import re

import pytest
from markupsafe import escape

from app import (
    LIMIT_MESSAGE,
    MISSING_KEY_MESSAGE,
    correct_answer,
    create_app,
    demo_answer,
    number,
    question_data,
    topic_categories,
)
from shoresh.answers import LETTERS_ONLY_MESSAGE, MISSING_FIELDS_MESSAGE, SHORT_ROOT_MESSAGE, combination_messages
from shoresh.card import build_card
from shoresh.grading import grade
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


def test_demo_answer_has_two_mistakes(forms):
    """The demo answer reverses the root and takes the next binyan; the tense and the person stay correct."""
    answer = demo_answer(forms["V20"])
    assert (answer.root, answer.binyan, answer.tense, answer.person) == (("ל", "ד", "ש"), "הפעיל", "עתיד", "מדבר/ת")
    assert demo_answer(forms["V28"]).binyan == "קל"   # after the last binyan (הופעל) comes the first
    for form in forms.values():
        statuses = [result.status.value for result in grade(form, demo_answer(form)).fields]
        assert statuses == ["wrong", "wrong", "correct", "correct"], form.id


def test_correct_answer_gets_every_point(forms):
    """The correct answer gets 10 points in every form."""
    assert all(grade(form, correct_answer(form)).total == 10 for form in forms.values())


# ---------------------------------------------------------------------------
# The pages
# ---------------------------------------------------------------------------


def test_pages_are_hebrew_from_right_to_left(client):
    """Every page comes from the base template: Hebrew, right to left, sized for phones, with the styles,
    the top bar with the site's name, and the white sheet."""
    for path in ("/", "/cards", "/card/V0"):
        html = page(client, path)
        assert '<html lang="he" dir="rtl">' in html
        assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in html
        assert 'href="/static/style.css"' in html
        assert '<span class="brand">Shoresh</span>' in html
        assert '<div class="sheet">' in html


def test_entry_screen_is_narrower(client):
    """The entry screen is narrow, and the question, the card and the prototype are wide."""
    assert '<body class="narrow">' in page(client, "/")
    assert '<body class="wide">' in page(client, "/card/V0")


def test_cards_list_links_to_every_form(client, forms):
    """The prototype's list (/cards) has one link to the card of every form, with the form itself."""
    html = page(client, "/cards")
    assert re.findall(r'href="/card/(V\d+)"', html) == list(forms)
    assert all(form.voweled in html for form in forms.values())


def test_unknown_form_is_not_found(client):
    """A form id that does not exist gives "404 Not Found"."""
    assert client.get("/card/V99").status_code == 404


def test_links_to_the_other_answer(client):
    """The demo card links to the correct answer, the correct card back to the demo, and both to the list."""
    demo = page(client, "/card/V20")
    correct = page(client, "/card/V20?correct=1")
    assert 'href="/card/V20?correct=1"' in demo
    assert 'href="/card/V20"' in correct and "correct=1" not in correct
    assert 'href="/cards"' in demo and 'href="/cards"' in correct


# ---------------------------------------------------------------------------
# The entry screen
# ---------------------------------------------------------------------------

COLORS = tuple(CategoryColor(f"#00000{number}", f"#11111{number}") for number in range(1, 8))


def topic(category: str, name: str, blueprint: str, in_focus: bool = True) -> Topic:
    """A topic for the tests of the entry screen."""
    return Topic(category=category, name=name, example=f"דוגמה ל{name}", blueprint=blueprint, in_focus=in_focus)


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
    """The title (Shoresh is on the top bar), the paragraph about the exam, and "בחירת נושא". No chip of an exam."""
    html = page(client, "/")
    assert '<h1 class="entry-title">תרגול ניתוח הפועל</h1>' in html
    assert 'class="chip"' not in html
    assert ('<p class="site-intro">במבחן 10 שאלות. בכל שאלה מנתחים פועל: שורש, בניין, זמן וגוף. '
            'אחרי כל תשובה מופיעה כרטיסייה שמסבירה את הכללים.</p>') in html
    assert '<summary>בחירת נושא</summary>' in html


def test_topic_list_starts_closed(client):
    """The list of topics is closed when the page opens: <details> without "open"."""
    html = page(client, "/")
    assert '<details class="topics">' in html
    assert "open" not in re.search(r"<details[^>]*>", html).group(0)


def test_entry_screen_shows_the_real_topics(client):
    """Today: one category, יסודות, in the first (darkest) shade, with גזרת השלמים, its example, and no label."""
    html = page(client, "/")
    assert categories(html) == [("יסודות", "#0E4652", "#0E4652", ["גזרת השלמים"])]
    assert '<span class="topic-example">כָּתַב, נִכְתַּב</span>' in html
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


def answer_of(form, number: int, **change) -> dict:
    """The form fields of the correct answer to question `number`, with the fields in `change` instead."""
    data = {"question": str(number), "root": "-".join(form.root), "binyan": form.binyan,
            "tense": form.tense, "person": form.person}
    return {**data, **change}


def current(client, forms):
    """The form of the current question, and its number."""
    exam = saved(client)["exam"]
    return forms[exam["form_ids"][len(exam["answers"])]], len(exam["answers"]) + 1


def test_start_saves_the_exam_and_goes_to_the_question(student, forms):
    """Choosing a topic starts an exam of 10 forms of the topic, saves it, and sends the browser to the question."""
    response = student.post("/start/shlemim")
    assert response.status_code == 302
    assert response.headers["Location"] == "/exam/question"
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
    """Without an exam, the question, the card and the end send the browser to the entry screen."""
    for path in ("/exam/question", "/exam/card", "/exam/end"):
        response = student.get(path)
        assert (response.status_code, response.headers["Location"]) == (302, "/"), path
    response = student.post("/exam/question", data={"question": "1"})
    assert response.headers["Location"] == "/"


def test_question_screen(student, forms):
    """The chip, ten segments with the first one current, the form, its sentence, and the four empty fields."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    html = page(student, "/exam/question")
    assert '<body class="wide">' in html
    assert '<span class="chip">גזרת השלמים · שאלה 1 מתוך 10</span>' in html
    assert re.findall(r'<li class="(seg[\w ]*)"></li>', html) == ["seg now"] + ["seg"] * 9
    assert f'<div class="q-word">{form.voweled}</div>' in html
    assert f"<b>{form.voweled}</b>" in re.search(r'<p class="q-sentence">(.*?)</p>', html).group(1)
    assert '<input type="hidden" name="question" value="1">' in html
    assert re.search(r'<input class="box root" id="root" name="root" type="text" value=""', html)
    assert '<form class="answer" method="post" action="/exam/question" novalidate>' in html
    boxes = re.search(r'<div class="messages" id="messages" aria-live="polite">(.*?)</div>', html, re.S).group(1)
    assert re.findall(r'<p class="msg" data-kind="(\w+)" hidden><span class="bang" aria-hidden="true">!</span>'
                      r'<span class="msg-text"></span></p>', boxes) == ["letters", "short", "combination", "missing"]
    assert 'data-kind="server"' not in boxes
    assert '<button class="button" type="submit">הגשה</button>' in html
    assert 'src="/static/question.js"' in html


def test_drop_down_lists(student):
    """Each list starts with "בחירה" (chosen, with no value), and then its options in order."""
    student.post("/start/shlemim")
    html = page(student, "/exam/question")
    for name, options in (("binyan", BINYANIM), ("tense", TENSES), ("person", PERSONS)):
        select = re.search(rf'<select class="box" id="{name}" name="{name}">(.*?)</select>', html, re.S).group(1)
        assert re.findall(r"<option([^>]*)>(.*?)</option>", select) == [
            (' value="" selected', "בחירה")] + [("", option) for option in options], name


def test_question_data_for_the_page(student):
    """The page holds, as JSON, the 22 letters, the three messages and the messages of every wrong pair."""
    assert question_data() == {
        "letters": "".join(HEBREW_LETTERS),
        "messages": {"letters": LETTERS_ONLY_MESSAGE, "short": SHORT_ROOT_MESSAGE, "missing": MISSING_FIELDS_MESSAGE},
        "combinations": combination_messages(),
    }
    student.post("/start/shlemim")
    html = page(student, "/exam/question")
    text = re.search(r'<script id="question-data" type="application/json">(.*?)</script>', html, re.S).group(1)
    assert json.loads(text) == question_data()


def test_answer_goes_to_the_card(student, forms):
    """A valid answer is saved, and the browser is sent to the card, which shows it."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    response = student.post("/exam/question", data=answer_of(form, 1, binyan="פיעל" if form.binyan != "פיעל" else "קל"))
    assert (response.status_code, response.headers["Location"]) == (302, "/exam/card")
    assert len(saved(student)["exam"]["answers"]) == 1
    html = page(student, "/exam/card")
    assert '<span class="chip">גזרת השלמים · שאלה 1 מתוך 10</span>' in html
    assert f'<div class="word">{form.voweled}</div>' in html
    assert re.findall(r'<li class="tag (\w+)">', html) == ["correct", "wrong", "correct", "correct"]
    assert '<div class="score" dir="ltr">7.5 / 10</div>' in html
    assert '<a class="button" href="/exam/question">לשאלה הבאה ←</a>' in html
    assert 'class="segments"' not in html


def test_card_is_the_same_after_a_refresh(student, forms):
    """Opening the card again shows the same card, and does not answer again."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    student.post("/exam/question", data=answer_of(form, number))
    assert page(student, "/exam/card") == page(student, "/exam/card")
    assert len(saved(student)["exam"]["answers"]) == 1


def test_card_shows_the_last_answer(student, forms):
    """After two answers, the card is of the second form, with the second answer (here with a wrong binyan)."""
    student.post("/start/shlemim")
    first, number = current(student, forms)
    student.post("/exam/question", data=answer_of(first, number))
    second, number = current(student, forms)
    wrong = "קל" if second.binyan != "קל" else "פיעל"
    student.post("/exam/question", data=answer_of(second, number, binyan=wrong))
    html = page(student, "/exam/card")
    assert f'<div class="word">{second.voweled}</div>' in html
    assert f'<li class="tag correct">שורש {"-".join(second.root)} ✓</li>' in html
    assert f'<li class="tag wrong">בניין <s>{wrong}</s> ← {second.binyan}</li>' in html
    assert "שאלה 2 מתוך 10" in html


def test_answer_sent_twice_is_taken_once(student, forms):
    """After "back", the same question sent again is not taken: the browser is sent to the card of the answer given."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    student.post("/exam/question", data=answer_of(form, number))
    response = student.post("/exam/question", data=answer_of(form, number, binyan="קל", root="א-ב-ג"))
    assert response.headers["Location"] == "/exam/card"
    exam = saved(student)["exam"]
    assert len(exam["answers"]) == 1 and exam["answers"][0]["root"] == list(form.root)


def test_answer_with_a_wrong_number_is_not_taken(student, forms):
    """An answer marked with another question (or with none) is not taken, before any answer too."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    for data in (answer_of(form, 2), {key: value for key, value in answer_of(form, 1).items() if key != "question"}):
        response = student.post("/exam/question", data=data)
        assert response.headers["Location"] == "/exam/question"
    assert saved(student)["exam"]["answers"] == []


@pytest.mark.parametrize("change, message", [
    ({"root": "ש-מ"}, MISSING_FIELDS_MESSAGE),
    ({"root": "ש-מ-ר-ב-ג"}, SHORT_ROOT_MESSAGE),
    ({"root": "ש-מ-ם"}, LETTERS_ONLY_MESSAGE),
    ({"person": ""}, MISSING_FIELDS_MESSAGE),
    ({"tense": "עתיד", "person": "נוכחים"}, 'בעתיד אין גוף "נוכחים", יש לבדוק שוב את הזמן או את הגוף.'),
], ids=["short", "five", "final", "missing", "combination"])
def test_answer_that_cannot_be_used(student, forms, change, message):
    """An answer that the page would not send is checked again: the question comes back with the message,
    with what was sent still in the fields, and nothing is saved."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    data = answer_of(form, number, **change)
    response = student.post("/exam/question", data=data)
    assert response.status_code == 400
    html = response.get_data(as_text=True)
    assert (f'<p class="msg" data-kind="server"><span class="bang" aria-hidden="true">!</span>'
            f'<span class="msg-text">{escape(message)}</span></p>') in html
    assert f'value="{data["root"]}"' in html
    if data["binyan"]:
        assert f"<option selected>{data['binyan']}</option>" in html
    assert saved(student)["exam"]["answers"] == []


def test_progress_after_answers(student, forms):
    """At question 4: three segments answered, the fourth current, and the chip says so."""
    student.post("/start/shlemim")
    for _ in range(3):
        form, number = current(student, forms)
        student.post("/exam/question", data=answer_of(form, number))
    html = page(student, "/exam/question")
    assert re.findall(r'<li class="(seg[\w ]*)"></li>', html) == ["seg done"] * 3 + ["seg now"] + ["seg"] * 6
    assert "שאלה 4 מתוך 10" in html
    assert '<input type="hidden" name="question" value="4">' in html


def test_whole_exam_to_the_end(student, forms):
    """After the tenth answer the card leads to the end, the question leads there too, and no answer is taken."""
    student.post("/start/shlemim")
    assert student.get("/exam/card").headers["Location"] == "/exam/question"
    assert student.get("/exam/end").headers["Location"] == "/exam/question"
    for _ in range(10):
        form, number = current(student, forms)
        assert student.post("/exam/question", data=answer_of(form, number)).headers["Location"] == "/exam/card"
    html = page(student, "/exam/card")
    assert "שאלה 10 מתוך 10" in html
    assert '<a class="button" href="/exam/end">לסיום המבחן ←</a>' in html
    assert student.get("/exam/question").headers["Location"] == "/exam/end"
    assert student.post("/exam/question", data=answer_of(form, 11)).headers["Location"] == "/exam/card"
    end = page(student, "/exam/end")
    assert '<h1 class="page-title">המבחן הסתיים</h1>' in end
    assert "מסך הסיום ייבנה במשימה 5.5." in end
    assert len(saved(student)["exam"]["answers"]) == 10


def test_card_before_any_answer_goes_to_the_question(student):
    """Right after the start there is no card yet, and no end."""
    student.post("/start/shlemim")
    assert student.get("/exam/card").headers["Location"] == "/exam/question"
    assert student.get("/exam/end").headers["Location"] == "/exam/question"


def test_three_exams_and_then_the_message(student):
    """Three exams in a topic, each with new forms; the fourth start shows the message instead, and keeps the exam."""
    shown = []
    for _ in range(3):
        assert student.post("/start/shlemim").status_code == 302
        shown += saved(student)["exam"]["form_ids"]
    assert len(set(shown)) == 30
    before = saved(student)
    response = student.post("/start/shlemim")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert f'<p class="page-intro">{LIMIT_MESSAGE}</p>' in html
    assert '<h1 class="page-title">גזרת השלמים</h1>' in html
    assert 'href="/"' in html
    assert saved(student) == before
    assert LIMIT_MESSAGE == "סיימת את כל המבחנים בנושא הזה. כדי להיבחן בו שוב, יש לסגור את הדפדפן ולפתוח את האתר מחדש."


def test_new_exam_replaces_the_one_in_progress(student, forms):
    """Choosing a topic again in the middle of an exam starts a new exam from question 1."""
    student.post("/start/shlemim")
    form, number = current(student, forms)
    student.post("/exam/question", data=answer_of(form, number))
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


def test_every_card_shows_the_table_of_its_form(client, forms):
    """For every form, after both answers, the five columns hold exactly the card's cells and rules, in order."""
    rules = load_data().rules
    for form in forms.values():
        for query, answer in (("", demo_answer(form)), ("?correct=1", correct_answer(form))):
            html = page(client, f"/card/{form.id}{query}")
            assert columns(html) == expected_columns(build_card(form, grade(form, answer), rules)), form.id


def test_top_of_the_card(client):
    """The word, its sentence under it with the word bold, the gizra line, and the score with its label and no ".0"."""
    html = page(client, "/card/V20")
    top = re.search(r'<header class="card-top">(.*?)</header>', html, re.S).group(1)
    assert re.findall(r'class="([\w-]+)"', top) == ["word", "card-sentence", "gizra", "score-box", "score-label", "score"]
    assert '<div class="word">אֶשְׁתַּדֵּל</div>' in top
    assert '<p class="card-sentence"><b>אֶשְׁתַּדֵּל</b> להגיע בזמן.</p>' in top
    assert '<div class="gizra">גזרת השלמים</div>' in top
    assert '<span class="score-label">ניקוד בשאלה</span>' in top
    assert '<div class="score" dir="ltr">5 / 10</div>' in top


def test_demo_card_has_two_red_tags(client):
    """The root and the binyan are red, with the student's answer struck out; the tense and the person are green."""
    html = page(client, "/card/V20")
    tags = re.findall(r'<li class="tag (\w+)">(.*?)</li>', html)
    assert tags == [
        ("wrong", "שורש <s>ל-ד-ש</s> ← ש-ד-ל"),
        ("wrong", "בניין <s>הפעיל</s> ← התפעל"),
        ("correct", "זמן עתיד ✓"),
        ("correct", "גוף מדבר/ת ✓"),
    ]


def test_correct_card_is_all_green(client):
    """After the correct answer: four green tags and 10 / 10."""
    html = page(client, "/card/V20?correct=1")
    assert re.findall(r'<li class="tag (\w+)">', html) == ["correct"] * 4
    assert '<li class="tag correct">שורש ש-ד-ל ✓</li>' in html
    assert '<div class="score" dir="ltr">10 / 10</div>' in html


def test_star_rule_has_its_frame(client):
    """The ★ rule of שיכול (T6) is in the column of פ', with the star, and it is the card's only ★ rule."""
    html = page(client, "/card/V20")
    pe_cell, pe_rules = columns(html)[1]
    assert pe_cell == "שְׁתַּ"
    assert [star for _text, star in pe_rules] == [False, True, False]
    assert html.count('class="rule star"') == 1


def test_rule_text_is_escaped(client):
    """Quotes in a rule are written as HTML entities, and the text reads the same in the browser."""
    html = page(client, "/card/V20")
    assert "<li class=\"rule\">בעתיד יש תמיד תחילית (מוספיות אית&#34;נ)</li>" in html


def test_empty_cell_shows_a_dash(client):
    """The suffix of אֶשְׁתַּדֵּל is empty, so its column shows "—"."""
    assert columns(page(client, "/card/V20"))[4][0] == "—"


def test_sentence_bolds_the_form(client):
    """The sentence is under the word, with the form bold inside it, and no box or label under the table."""
    html = page(client, "/card/V21")
    assert '<p class="card-sentence">מהר, <b>הִתְלַבֵּשׁ</b> וצא החוצה אל ההסעה.</p>' in html
    assert 'class="sentence"' not in html and "משפט:" not in html


def test_note_only_when_the_form_has_one(client):
    """הִתְלַבֵּשׁ (V21) has a special note at the bottom of the card; אֶשְׁתַּדֵּל (V20) has none."""
    note = '<p class="note"><span class="label">הערה:</span> צורה זו מתאימה גם לעבר נסתר. משפט ההקשר מכריע.</p>'
    html = page(client, "/card/V21")
    assert note in html
    assert html.index('class="breakdown"') < html.index(note) < html.index("</article>")
    assert 'class="note"' not in page(client, "/card/V20")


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
    assert client.get("/static/question.js").status_code == 200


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


def test_design_of_the_card(client):
    """The agreed design: equal columns, a thin black line under each column's head, black tags, pale columns."""
    css = page(client, "/static/style.css")
    assert "align-items: stretch" in css_rule(css, ".breakdown")
    assert "border-bottom: 1px solid var(--ink)" in css_rule(css, ".part-head")
    assert "border-top: 0" in css_rule(css, ".rule:first-child")
    assert "color: var(--ink)" in css_rule(css, ".tag")
    assert "background: var(--teal-pale)" in css_rule(css, ".part")
    assert "--page-bg: #E2EDEE" in css_rule(css, ":root")
