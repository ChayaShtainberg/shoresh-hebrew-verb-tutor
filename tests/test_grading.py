"""Tests for grading an answer to an analysis question (shoresh.grading)."""

import pytest

from shoresh.grading import Answer, FieldResult, FieldStatus, grade
from shoresh.models import Analysis, Form, Scoring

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

SCORING = Scoring(points_per_field=2.5, partial_person_points=1.5)


def answer(form: Form, **changes) -> Answer:
    """The correct answer to the form, with some fields changed."""
    values = dict(root=form.root, binyan=form.binyan, tense=form.tense, person=form.person)
    values.update(changes)
    return Answer(**values)


def statuses(result) -> list:
    """The status of each field, in the order root, binyan, tense, person."""
    return [field.status for field in result.fields]


CORRECT, PARTIAL, WRONG = FieldStatus.CORRECT, FieldStatus.PARTIAL, FieldStatus.WRONG

# ---------------------------------------------------------------------------
# Correct and wrong fields
# ---------------------------------------------------------------------------


def test_correct_answer():
    """Every field is correct: 2.5 points each, 10 in all, and the fields come in a fixed order."""
    result = grade(NIVCHANTEM, answer(NIVCHANTEM), SCORING)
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
    result = grade(NIVCHANTEM, answer(NIVCHANTEM, **changes), SCORING)
    expected = [CORRECT] * 4
    expected[position] = WRONG
    assert statuses(result) == expected
    assert result.fields[position].points == 0
    assert result.total == 7.5


def test_several_wrong_fields():
    """Each wrong field takes off its own points."""
    result = grade(NIVCHANTEM, answer(NIVCHANTEM, binyan="פיעל", tense="הווה"), SCORING)
    assert statuses(result) == [CORRECT, WRONG, WRONG, CORRECT]
    assert result.total == 5


def test_every_field_wrong():
    """Nothing is correct: 0 points."""
    wrong = answer(NIVCHANTEM, root=("ב", "ח", "ר"), binyan="פיעל", tense="הווה", person="רבים")
    result = grade(NIVCHANTEM, wrong, SCORING)
    assert statuses(result) == [WRONG] * 4
    assert result.total == 0


def test_root_needs_the_same_number_of_letters():
    """A root with a letter too many or too few is wrong, even if the other letters are right."""
    longer = grade(NIVCHANTEM, answer(NIVCHANTEM, root=("ב", "ח", "נ", "נ")), SCORING)
    shorter = grade(NIVCHANTEM, answer(NIVCHANTEM, root=("ב", "ח")), SCORING)
    assert longer.fields[0].status is WRONG
    assert shorter.fields[0].status is WRONG


def test_wrong_root_is_shown_with_dashes():
    """The card gets both roots as text with dashes: what the student typed and the correct one."""
    result = grade(NIVCHANTEM, answer(NIVCHANTEM, root=("ב", "נ", "ח")), SCORING)
    assert result.fields[0] == FieldResult("root", "ב-נ-ח", "ב-ח-נ", WRONG, 0)


# ---------------------------------------------------------------------------
# נוכחים, נוכחות and נוכחים/ות
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("person", ["נוכחים/ות", "נוכחות"])
def test_past_needs_the_exact_person(person):
    """In the past the two genders have different forms, so only the exact person is correct."""
    result = grade(NIVCHANTEM, answer(NIVCHANTEM, person=person), SCORING)
    assert result.fields[3].status is WRONG
    assert result.total == 7.5


@pytest.mark.parametrize("form", [TIKANSU, HAFRIDU])
def test_both_genders_is_correct_in_future_and_imperative(form):
    """In the future and the imperative "נוכחים/ות" is the full answer."""
    result = grade(form, answer(form), SCORING)
    assert result.fields[3].status is CORRECT
    assert result.total == 10


@pytest.mark.parametrize("form", [TIKANSU, HAFRIDU])
@pytest.mark.parametrize("person", ["נוכחים", "נוכחות"])
def test_one_gender_is_partial(form, person):
    """One gender instead of "נוכחים/ות" gets 1.5 points, and the card shows the correction."""
    result = grade(form, answer(form, person=person), SCORING)
    assert result.fields[3] == FieldResult("person", person, "נוכחים/ות", PARTIAL, 1.5)
    assert result.total == 9


def test_another_person_is_wrong_in_the_future():
    """Only "נוכחים" and "נוכחות" get partial points; any other person is wrong."""
    result = grade(TIKANSU, answer(TIKANSU, person="נסתרים/ות"), SCORING)
    assert result.fields[3].status is WRONG
    assert result.total == 7.5


def test_points_come_from_the_scoring():
    """The points are read from the Scoring object, not written in the code."""
    scoring = Scoring(points_per_field=1.0, partial_person_points=0.5)
    assert grade(TIKANSU, answer(TIKANSU), scoring).total == 4
    assert grade(TIKANSU, answer(TIKANSU, person="נוכחים"), scoring).total == 3.5
