"""Tests for building the feedback card (shoresh.card)."""

from dataclasses import replace

import pytest

from shoresh.card import EMPTY_CELL, Sentence, build_card, gizra_line, split_sentence
from shoresh.grading import Answer, FieldStatus, grade
from shoresh.loader import load_data
from shoresh.matching import match_rules
from shoresh.models import PARTS, Analysis, Form, Rule, RuleKind

# ---------------------------------------------------------------------------
# A small form and rules built in memory
# ---------------------------------------------------------------------------

MITSTALEMET = Form(
    id="V1",
    topic="שלמים",
    voweled="מִצְטַלֶּמֶת",
    analysis=Analysis(("צ", "ל", "מ"), "התפעל", "הווה", "יחידה"),
    context="הילדה מִצְטַלֶּמֶת ליד הפרחים.",
    prefix="מִ",
    pe="צְטַ",    # the root letter צ, and the ט attached to it
    ayin="לֶּ",
    lamed="מֶ",
    suffix="ת",
    gizrot=("שלמים",),
    spellings=("מצטלמת",),
)

RULES = (
    Rule(id="R0", text="כלל לתחילית בהווה", kind=RuleKind.REGULAR, part="תחילית", tenses=("הווה",)),
    Rule(id="R1", text="כלל לפ' בהתפעל", kind=RuleKind.REGULAR, part="פ'", binyanim=("התפעל",)),
    Rule(id="R2", text="כלל לע'", kind=RuleKind.REGULAR, part="ע'"),
    Rule(id="R3", text="כלל לל'", kind=RuleKind.REGULAR, part="ל'"),
    Rule(id="R4", text="כלל לסופית בעבר", kind=RuleKind.REGULAR, part="סופית", tenses=("עבר",)),
    Rule(id="T0", text="שיכול והידמות", kind=RuleKind.PHENOMENON, part="פ'",
         root_position="פ'", letters=("צ",), star=True),
)


def answer(form: Form, **changes) -> Answer:
    """The correct answer to the form, with some fields changed."""
    values = dict(root=form.root, binyan=form.binyan, tense=form.tense, person=form.person)
    values.update(changes)
    return Answer(**values)


def card_for(form: Form = MITSTALEMET, rules: tuple = RULES, **changes):
    """The card of the form after an answer that is correct except for the changed fields."""
    return build_card(form, grade(form, answer(form, **changes)), rules)


def ids(rules) -> list:
    """The ids of the rules, in their order."""
    return [rule.id for rule in rules]


CORRECT, WRONG = FieldStatus.CORRECT, FieldStatus.WRONG

# ---------------------------------------------------------------------------
# The top of the card: the word, the score and the tags
# ---------------------------------------------------------------------------


def test_card_has_the_word_and_the_form_id():
    """The card shows the form with nikud, and keeps its id."""
    card = card_for()
    assert card.word == "מִצְטַלֶּמֶת"
    assert card.form_id == "V1"


def test_correct_answer():
    """Every tag is correct and shows the correct answer twice, and the score is 10 out of 10."""
    card = card_for()
    assert [tag.status for tag in card.tags] == [CORRECT] * 4
    assert all(tag.given == tag.expected for tag in card.tags)
    assert (card.score, card.max_score) == (10, 10)


def test_tags_have_hebrew_labels_in_order():
    """The tags come in the order root, binyan, tense, person, with Hebrew labels."""
    assert [tag.label for tag in card_for().tags] == ["שורש", "בניין", "זמן", "גוף"]


def test_wrong_root_keeps_the_student_answer():
    """A wrong field is red and keeps what the student answered next to the correct answer."""
    card = card_for(root=("ט", "ל", "מ"))
    root = card.tags[0]
    assert (root.given, root.expected, root.status) == ("ט-ל-מ", "צ-ל-מ", WRONG)
    assert [tag.status for tag in card.tags[1:]] == [CORRECT] * 3
    assert card.score == 7.5


def test_every_field_wrong():
    """Every tag is wrong, and the score is 0 out of 10."""
    card = card_for(root=("ט", "ל", "מ"), binyan="פיעל", tense="עבר", person="נסתרת")
    assert [tag.status for tag in card.tags] == [WRONG] * 4
    assert [tag.given for tag in card.tags] == ["ט-ל-מ", "פיעל", "עבר", "נסתרת"]
    assert (card.score, card.max_score) == (0, 10)


@pytest.mark.parametrize("gizrot, line", [
    (("שלמים",), "גזרת השלמים"),
    (("פ״נ",), "גזרת פ״נ"),
    (('ל"י',), 'גזרת ל"י'),
    (("פ״נ", "ל״י"), "גזרות פ״נ, ל״י"),
    (("שלמים", "ל׳"), "גזרות השלמים, ל׳"),
])
def test_gizra_line(gizrot, line):
    """One gizra: "גזרת ...". Two gizrot: "גזרות ..." with a comma. A word gets ה, and an abbreviation does not."""
    assert gizra_line(gizrot) == line
    assert card_for(replace(MITSTALEMET, gizrot=gizrot)).gizra_line == line


# ---------------------------------------------------------------------------
# The breakdown table
# ---------------------------------------------------------------------------


def test_columns_in_reading_order():
    """Five columns in reading order, each with its part of the word and the name of the part."""
    card = card_for()
    assert [column.cell for column in card.columns] == ["מִ", "צְטַ", "לֶּ", "מֶ", "ת"]
    assert [column.name for column in card.columns] == ["תחילית", "פ' הפועל", "ע' הפועל", "ל' הפועל", "סופית"]


def test_empty_cell_shows_a_dash():
    """A part that is not in the word shows "—"."""
    card = card_for(replace(MITSTALEMET, prefix="", suffix=""))
    assert card.columns[0].cell == EMPTY_CELL == "—"
    assert card.columns[4].cell == EMPTY_CELL


def test_columns_hold_the_rules_that_fit():
    """Each column holds the rules that fit the form, from match_rules. A column can be empty."""
    card = card_for()
    assert [ids(column.rules) for column in card.columns] == [["R0"], ["R1", "T0"], ["R2"], ["R3"], []]


def test_star_rule_is_shown_in_its_column():
    """A ★ rule is in its column with its ★, after the regular rule."""
    pe = card_for().columns[1]
    assert [rule.star for rule in pe.rules] == [False, True]


# ---------------------------------------------------------------------------
# The context sentence and the note
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("context, expected", [
    ("שָׁמַרְתִּי את הקובץ.", Sentence("", "שָׁמַרְתִּי", " את הקובץ.")),
    ("אתמול שָׁמַרְתִּי את הקובץ.", Sentence("אתמול ", "שָׁמַרְתִּי", " את הקובץ.")),
    ("את הקובץ שָׁמַרְתִּי", Sentence("את הקובץ ", "שָׁמַרְתִּי", "")),
], ids=["start", "middle", "end"])
def test_sentence_is_split_around_the_word(context, expected):
    """The sentence is split into what comes before the word, the word, and what comes after it."""
    assert split_sentence(context, "שָׁמַרְתִּי") == expected


def test_word_missing_from_the_sentence_is_not_bolded():
    """If the word is not in the sentence, the whole sentence comes first and nothing is bolded."""
    assert split_sentence("משפט בלי הצורה.", "שָׁמַרְתִּי") == Sentence("משפט בלי הצורה.", "", "")


def test_card_splits_its_own_sentence():
    """The card splits the form's own context sentence around the form."""
    assert card_for().sentence == Sentence("הילדה ", "מִצְטַלֶּמֶת", " ליד הפרחים.")


def test_special_note():
    """The special note of the form is shown under the table."""
    note = "צורה זו מתאימה גם לעבר נסתר. משפט ההקשר מכריע."
    assert card_for(replace(MITSTALEMET, special_note=note)).note == note


def test_no_note():
    """A form without a special note has no note."""
    assert card_for().note is None


# ---------------------------------------------------------------------------
# The real content
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def real():
    """The forms and the rules of the real content, read once for all the tests below."""
    content = load_data()
    return {form.id: form for form in content.forms}, content.rules


def test_every_real_form_gets_a_card(real):
    """Every real form gets a card: its columns are its rule table, and its word is bolded in its sentence."""
    forms, rules = real
    for form in forms.values():
        card = card_for(form, rules)
        table = match_rules(form, rules)
        assert [column.rules for column in card.columns] == [table[part] for part in PARTS], form.id
        assert card.sentence.word == form.voweled, form.id
        assert card.score == card.max_score == 10, form.id


def test_real_form_with_a_star_rule(real):
    """אֶשְׁתַּדֵּל (V20) with a wrong root: a red root tag, and the ★ rule of שיכול in the column of פ'."""
    forms, rules = real
    card = card_for(forms["V20"], rules, root=("ש", "ת", "ד"))
    assert (card.tags[0].given, card.tags[0].expected, card.tags[0].status) == ("ש-ת-ד", "ש-ד-ל", WRONG)
    assert card.columns[1].cell == "שְׁתַּ"
    assert [rule.id for rule in card.columns[1].rules if rule.star] == ["T6"]
    assert card.columns[4].cell == EMPTY_CELL
    assert card.note is None


def test_real_form_with_a_note(real):
    """הִתְלַבֵּשׁ (V21), answered as past נסתר: two red tags, 5 points, and the special note."""
    forms, rules = real
    card = card_for(forms["V21"], rules, tense="עבר", person="נסתר")
    assert [tag.status for tag in card.tags] == [CORRECT, CORRECT, WRONG, WRONG]
    assert card.score == 5
    assert card.note == "צורה זו מתאימה גם לעבר נסתר. משפט ההקשר מכריע."
    assert card.sentence == Sentence("מהר, ", "הִתְלַבֵּשׁ", " וצא החוצה אל ההסעה.")
