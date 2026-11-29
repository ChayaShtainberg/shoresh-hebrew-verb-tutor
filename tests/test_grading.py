"""Tests for grading an answer to an analysis question (shoresh.grading)."""

import pytest

from shoresh.grading import Answer, FieldResult, FieldStatus, combination_error, grade, is_merged_plural
from shoresh.models import PERSONS, PERSONS_BY_TENSE, TENSES, Analysis, Form

# ---------------------------------------------------------------------------
# Forms to answer. Only the analysis matters for grading, so the other fields are left empty.
# ---------------------------------------------------------------------------


def make_form(root: tuple, binyan: str, tense: str, person: str) -> Form:
    """A form with this analysis. Its other fields do not matter for grading."""
    return Form(id="V0", topic="שלמים", voweled="", analysis=Analysis(root, binyan, tense, person),
                context="", prefix="", pe="", ayin="", lamed="", suffix="",
                gizrot=("שלמים",), spellings=("",))


NIVCHANTEM = make_form(("ב", "ח", "נ"), "נפעל", "עבר", "נוכחים")       # נִבְחַנְתֶּם: past
TIKANSU = make_form(("כ", "נ", "ס"), "נפעל", "עתיד", "נוכחים/ות")      # תִּכָּנְסוּ: future
HAFRIDU = make_form(("פ", "ר", "ד"), "הפעיל", "ציווי", "נוכחים/ות")    # הַפְרִידוּ: imperative


def answer(form: Form, **changes) -> Answer:
    """The correct answer to the form, with some fields changed."""
    values = dict(root=form.root, binyan=form.binyan, tense=form.tense, person=form.person)
    values.update(changes)
    return Answer(**values)


def statuses(result) -> list:
    """The status of each field, in the order root, binyan, tense, person."""
    return [field.status for field in result.fields]


CORRECT, WRONG = FieldStatus.CORRECT, FieldStatus.WRONG

# ---------------------------------------------------------------------------
# Correct and wrong fields
# ---------------------------------------------------------------------------


def test_correct_answer():
    """Every field is correct: 2.5 points each, 10 in all, and the fields come in a fixed order."""
    result = grade(NIVCHANTEM, answer(NIVCHANTEM))
    assert [field.field for field in result.fields] == ["root", "binyan", "tense", "person"]
    assert statuses(result) == [CORRECT] * 4
    assert result.total == 10


@pytest.mark.parametrize("position, changes", [
    (0, {"root": ("ב", "נ", "ח")}),     # the right letters in the wrong order
    (1, {"binyan": "פיעל"}),
    (2, {"tense": "הווה"}),
    (3, {"person": "נוכחות"}),
])
def test_one_wrong_field(position, changes):
    """A mistake in one field takes off its 2.5 points, and the other fields stay correct."""
    result = grade(NIVCHANTEM, answer(NIVCHANTEM, **changes))
    expected = [CORRECT] * 4
    expected[position] = WRONG
    assert statuses(result) == expected
    assert result.fields[position].points == 0
    assert result.total == 7.5


def test_several_wrong_fields():
    """Each wrong field takes off its own points."""
    result = grade(NIVCHANTEM, answer(NIVCHANTEM, binyan="פיעל", tense="הווה"))
    assert statuses(result) == [CORRECT, WRONG, WRONG, CORRECT]
    assert result.total == 5


def test_every_field_wrong():
    """Nothing is correct: 0 points."""
    wrong = answer(NIVCHANTEM, root=("ב", "ח", "ר"), binyan="פיעל", tense="הווה", person="רבים")
    result = grade(NIVCHANTEM, wrong)
    assert statuses(result) == [WRONG] * 4
    assert result.total == 0


def test_root_needs_the_same_number_of_letters():
    """A root with a letter too many or too few is wrong, even if the other letters are right."""
    longer = grade(NIVCHANTEM, answer(NIVCHANTEM, root=("ב", "ח", "נ", "נ")))
    shorter = grade(NIVCHANTEM, answer(NIVCHANTEM, root=("ב", "ח")))
    assert longer.fields[0].status is WRONG
    assert shorter.fields[0].status is WRONG


def test_wrong_root_is_shown_with_dashes():
    """The card gets both roots as text with dashes: what the student typed and the correct one."""
    result = grade(NIVCHANTEM, answer(NIVCHANTEM, root=("ב", "נ", "ח")))
    assert result.fields[0] == FieldResult("root", "ב-נ-ח", "ב-ח-נ", WRONG, 0)


# ---------------------------------------------------------------------------
# נוכחים, נוכחות and נוכחים/ות: no partial points
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("person", ["נוכחים/ות", "נוכחות"])
def test_past_needs_the_exact_person(person):
    """In the past the two genders have different forms, so only the exact person is correct."""
    result = grade(NIVCHANTEM, answer(NIVCHANTEM, person=person))
    assert result.fields[3].status is WRONG
    assert result.total == 7.5


@pytest.mark.parametrize("form", [TIKANSU, HAFRIDU])
def test_both_genders_is_correct_in_future_and_imperative(form):
    """In the future and the imperative "נוכחים/ות" is the answer."""
    result = grade(form, answer(form))
    assert result.fields[3].status is CORRECT
    assert result.total == 10


@pytest.mark.parametrize("form", [TIKANSU, HAFRIDU])
@pytest.mark.parametrize("person", ["נוכחים", "נוכחות"])
def test_one_gender_is_wrong_in_future_and_imperative(form, person):
    """One gender instead of "נוכחים/ות" is a wrong answer like any other: no partial points."""
    result = grade(form, answer(form, person=person))
    assert result.fields[3] == FieldResult("person", person, "נוכחים/ות", WRONG, 0)
    assert result.total == 7.5


# ---------------------------------------------------------------------------
# A tense and a person that do not go together
# ---------------------------------------------------------------------------


def test_every_person_of_a_tense_is_allowed():
    """A tense and one of its own persons go together: no message."""
    for tense, persons in PERSONS_BY_TENSE.items():
        for person in persons:
            assert combination_error(tense, person) is None, (tense, person)


def test_every_other_person_gets_a_message():
    """Every person that a tense does not have gets a message."""
    for tense in TENSES:
        for person in PERSONS:
            if person not in PERSONS_BY_TENSE[tense]:
                assert combination_error(tense, person), (tense, person)


@pytest.mark.parametrize("tense, person, message", [
    ("עתיד", "נוכחים", 'בעתיד הצורה זהה לנוכחים ולנוכחות, ולכן יש לבחור "נוכחים/ות".'),
    ("ציווי", "נוכחות", 'בציווי הצורה זהה לנוכחים ולנוכחות, ולכן יש לבחור "נוכחים/ות".'),
    ("עבר", "נוכחים/ות", 'בעבר אין גוף "נוכחים/ות", יש לבדוק שוב את הזמן או את הגוף.'),
    ("הווה", "מדבר/ת", 'בהווה אין גוף "מדבר/ת", יש לבדוק שוב את הזמן או את הגוף.'),
    ("שם הפועל", "נוכח", 'בשם הפועל אין גוף "נוכח", יש לבדוק שוב את הזמן או את הגוף.'),
])
def test_message_names_the_tense_and_the_person(tense, person, message):
    """The message names the chosen tense and person. Only for נוכחים and נוכחות in the future and the imperative,
    which have one person for both, does it say which person to choose."""
    assert combination_error(tense, person) == message


@pytest.mark.parametrize("tense, sentence_form", [
    ("עבר", "בעבר"), ("הווה", "בהווה"), ("עתיד", "בעתיד"), ("ציווי", "בציווי"),
])
def test_no_person_has_its_own_message(tense, sentence_form):
    """"אין גוף" with any tense but the infinitive: "בעבר אין פועל ללא גוף"."""
    assert combination_error(tense, "אין גוף") == (
        f"{sentence_form} אין פועל ללא גוף, יש לבדוק שוב את הזמן או את הגוף.")


@pytest.mark.parametrize("tense, person, merged", [
    ("עתיד", "נוכחים", True), ("עתיד", "נוכחות", True), ("ציווי", "נוכחים", True), ("ציווי", "נוכחות", True),
    ("עבר", "נוכחים", False), ("עתיד", "נוכחים/ות", False), ("עתיד", "נסתרות", False), ("הווה", "נוכחים", False),
    ("שם הפועל", "נוכחות", False),
])
def test_merged_plural(tense, person, merged):
    """Only נוכחים and נוכחות, in a tense that has נוכחים/ות instead (the future and the imperative), are merged."""
    assert is_merged_plural(tense, person) == merged
