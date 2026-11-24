"""Tests for the Flask website (app): the settings, the pages, and the card as HTML."""

import re

import pytest
from markupsafe import escape

from app import MISSING_KEY_MESSAGE, correct_answer, create_app, demo_answer, number
from shoresh.card import build_card
from shoresh.grading import grade
from shoresh.loader import load_data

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
    """The content is read when the app is created, and kept in its settings."""
    assert len(app.config["CONTENT"].forms) == 34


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
    """Every page comes from the base template: Hebrew, right to left, sized for phones, with the styles."""
    for path in ("/", "/card/V0"):
        html = page(client, path)
        assert '<html lang="he" dir="rtl">' in html
        assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in html
        assert 'href="/static/style.css"' in html


def test_index_links_to_every_form(client, forms):
    """The home page has one link to the card of every form, with the form itself."""
    html = page(client, "/")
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
    assert 'href="/"' in demo and 'href="/"' in correct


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
    """The word, the gizra line under it, and the score, with no ".0"."""
    html = page(client, "/card/V20")
    assert '<div class="word">אֶשְׁתַּדֵּל</div>' in html
    assert '<div class="gizra">גזרת שלמים</div>' in html
    assert '<div class="score" dir="ltr">5 / 10</div>' in html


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
    """The sentence box starts with "משפט:", and the form is bold inside the sentence."""
    html = page(client, "/card/V21")
    assert ('<p class="sentence"><span class="label">משפט:</span> מהר, <b>הִתְלַבֵּשׁ</b> '
            'וצא החוצה אל ההסעה.</p>') in html


def test_note_only_when_the_form_has_one(client):
    """הִתְלַבֵּשׁ (V21) has a special note under the sentence; אֶשְׁתַּדֵּל (V20) has none."""
    note = '<p class="note"><span class="label">הערה:</span> צורה זו מתאימה גם לעבר נסתר. משפט ההקשר מכריע.</p>'
    assert note in page(client, "/card/V21")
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
