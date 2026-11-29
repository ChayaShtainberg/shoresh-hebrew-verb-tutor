"""Tests for reading the student's answer, in the terminal and in the website (shoresh.answers)."""

import pytest

from shoresh.answers import (
    CHOICES,
    LETTERS_ONLY_MESSAGE,
    MISSING_FIELDS_MESSAGE,
    SHORT_ROOT_MESSAGE,
    InputError,
    combination_messages,
    person_only_pairs,
    read_answer,
    read_root,
    read_web_root,
)
from shoresh.grading import Answer, combination_error
from shoresh.models import BINYANIM, PERSONS, PERSONS_BY_TENSE, TENSES

# ---------------------------------------------------------------------------
# The root typed in the terminal
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("text, root", [
    ("שדל", ("ש", "ד", "ל")),
    (" שדל ", ("ש", "ד", "ל")),
    ("גלגל", ("ג", "ל", "ג", "ל")),
])
def test_root_of_three_or_four_letters(text, root):
    """Three or four regular letters are a root. Spaces around them do not matter."""
    assert read_root(text) == root


@pytest.mark.parametrize("text, message", [
    ("רשם", "אות סופית לא נקלטת"),
    ("ש-ד-ל", "אותיות בלבד"),
    ("ש דל", "אותיות בלבד"),
    ("abc", "אותיות בלבד"),
    ("שד", "והוקלדו 2"),
    ("שדלמה", "והוקלדו 5"),
    ("", "והוקלדו 0"),
], ids=["final", "dashes", "space", "latin", "two", "five", "empty"])
def test_root_that_cannot_be_used(text, message):
    """A final letter, anything that is not a letter, or a wrong number of letters gets its own message."""
    with pytest.raises(InputError, match=message):
        read_root(text)


# ---------------------------------------------------------------------------
# The root from the website's field
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("text, root", [
    ("ש-מ-ר", ("ש", "מ", "ר")),
    ("ג-ל-ג-ל", ("ג", "ל", "ג", "ל")),
    ("שמר", ("ש", "מ", "ר")),
])
def test_web_root_without_its_dashes(text, root):
    """The field shows dashes between the letters. They are not part of the root, and a root without them is fine too."""
    assert read_web_root(text) == root


@pytest.mark.parametrize("text, message", [
    ("ש-מ-ם", LETTERS_ONLY_MESSAGE),
    ("ש מ ר", LETTERS_ONLY_MESSAGE),
    ("a-b-c", LETTERS_ONLY_MESSAGE),
    ("שָ-מ-ר", LETTERS_ONLY_MESSAGE),
    ("ש-מ", SHORT_ROOT_MESSAGE),
    ("ש-מ-ר-ב-ג", SHORT_ROOT_MESSAGE),
], ids=["final", "spaces", "latin", "nikud", "two", "five"])
def test_web_root_that_cannot_be_used(text, message):
    """Anything but the 22 regular letters gets the one message about letters; a wrong length gets the other one."""
    with pytest.raises(InputError) as error:
        read_web_root(text)
    assert str(error.value) == message


def test_messages_of_the_question_screen():
    """The texts that the question screen shows, as agreed."""
    assert LETTERS_ONLY_MESSAGE == "יש להקליד אותיות בעברית בלבד, ללא אותיות סופיות."
    assert SHORT_ROOT_MESSAGE == "יש להקליד בשורש 3 או 4 אותיות."
    assert MISSING_FIELDS_MESSAGE == "יש להשלים את כל השדות לפני ההגשה."


# ---------------------------------------------------------------------------
# The whole answer from the website's form
# ---------------------------------------------------------------------------

GOOD = {"root": "ש-מ-ר", "binyan": "קל", "tense": "עבר", "person": "נסתר"}


def test_full_answer():
    """Four valid fields make an answer, with the root as letters."""
    assert read_answer(GOOD) == Answer(("ש", "מ", "ר"), "קל", "עבר", "נסתר")


def test_choices_are_the_lists_of_the_models():
    """The drop-down lists offer the binyanim, the tenses and the persons, in their order."""
    assert CHOICES == {"binyan": BINYANIM, "tense": TENSES, "person": PERSONS}


@pytest.mark.parametrize("name", ["root", "binyan", "tense", "person"])
def test_missing_field(name):
    """A field that is empty, or not sent at all, gets the message about missing fields."""
    for form in ({**GOOD, name: ""}, {key: value for key, value in GOOD.items() if key != name}):
        with pytest.raises(InputError) as error:
            read_answer(form)
        assert str(error.value) == MISSING_FIELDS_MESSAGE


@pytest.mark.parametrize("name, value", [("binyan", "פעל"), ("tense", "עתידי"), ("person", "נסתרות")])
def test_value_that_is_not_an_option(name, value):
    """A value that is not in its drop-down list is not taken (it can only come without the page)."""
    with pytest.raises(InputError) as error:
        read_answer({**GOOD, name: value})
    assert str(error.value) == MISSING_FIELDS_MESSAGE


@pytest.mark.parametrize("root", ["ש", "ש-מ", "ש-ם"])
def test_short_root_is_a_field_not_complete(root):
    """A root of one or two characters is not complete yet, like an empty field: the message about missing fields."""
    with pytest.raises(InputError) as error:
        read_answer({**GOOD, "root": root})
    assert str(error.value) == MISSING_FIELDS_MESSAGE


@pytest.mark.parametrize("root, message", [
    ("ש-מ-ר-ב-ג", SHORT_ROOT_MESSAGE),
    ("ש-מ-ם", LETTERS_ONLY_MESSAGE),
])
def test_root_is_checked_after_the_fields_are_complete(root, message):
    """With every field complete, a root of five letters, or with a final letter, gets the message about the root."""
    with pytest.raises(InputError) as error:
        read_answer({**GOOD, "root": root})
    assert str(error.value) == message


def test_tense_without_the_person():
    """נוכחים in the future is not taken, with the message of combination_error: choose נוכחים/ות."""
    with pytest.raises(InputError) as error:
        read_answer({**GOOD, "tense": "עתיד", "person": "נוכחים"})
    assert str(error.value) == 'בעתיד הצורה זהה לנוכחים ולנוכחות, ולכן יש לבחור "נוכחים/ות".'


def test_every_person_of_every_tense_is_taken():
    """Every person that a tense has makes a valid answer with it."""
    for tense, persons in PERSONS_BY_TENSE.items():
        for person in persons:
            assert read_answer({**GOOD, "tense": tense, "person": person}).person == person


# ---------------------------------------------------------------------------
# The messages that the page's JavaScript shows
# ---------------------------------------------------------------------------


def test_combination_messages_cover_every_wrong_pair():
    """Every tense lists exactly the persons it does not have, each with the message of combination_error."""
    messages = combination_messages()
    assert list(messages) == list(TENSES)
    for tense in TENSES:
        assert list(messages[tense]) == [person for person in PERSONS if person not in PERSONS_BY_TENSE[tense]]
        for person, message in messages[tense].items():
            assert message == combination_error(tense, person)
    assert messages["שם הפועל"]["נסתר"] == 'בשם הפועל אין גוף "נסתר", יש לבדוק שוב את הזמן או את הגוף.'
    assert messages["עבר"]["אין גוף"] == "בעבר אין פועל ללא גוף, יש לבדוק שוב את הזמן או את הגוף."


def test_person_only_pairs():
    """Only נוכחים and נוכחות, and only in the future and the imperative (which have נוכחים/ות), mark the person alone."""
    assert person_only_pairs() == {"עתיד": ["נוכחים", "נוכחות"], "ציווי": ["נוכחים", "נוכחות"]}
    for tense, persons in person_only_pairs().items():
        for person in persons:
            assert person in combination_messages()[tense]
