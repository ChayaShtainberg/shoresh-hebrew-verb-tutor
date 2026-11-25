"""Build the feedback card of an analysis question, as data that any interface can show.

The card shows, from top to bottom:
- the word, the gizra line under it, and the score;
- four tags, one per answer field, with the student's answer on the wrong ones;
- the breakdown table: five columns, each with its part of the word and its rules;
- the context sentence, split around the word so that the interface can bold it;
- the special note of the form, if it has one.

How the card looks (colors, fonts, the layout on a phone) is decided by the interface.
"""

from dataclasses import dataclass

from shoresh.grading import POINTS_PER_FIELD, FieldStatus, Grade
from shoresh.matching import match_rules
from shoresh.models import PARTS, Form, Rule

# How each answer field is named on its tag.
FIELD_LABELS = {"root": "שורש", "binyan": "בניין", "tense": "זמן", "person": "גוף"}

# The name of each part of the word, shown under the part at the top of its column.
PART_NAMES = {
    "תחילית": "תחילית",
    "פ'": "פ' הפועל",
    "ע'": "ע' הפועל",
    "ל'": "ל' הפועל",
    "סופית": "סופית",
}

# What an empty cell of the breakdown table shows.
EMPTY_CELL = "—"

# The marks of an abbreviated gizra name (פ״נ, ל"י), which takes no ה after "גזרת".
ABBREVIATION_MARKS = ("״", '"', "׳", "'")


@dataclass(frozen=True)
class Tag:
    """One answer field on the card: green when correct, red with the student's answer when wrong."""
    label: str                   # "שורש", "בניין", "זמן" or "גוף"
    given: str                   # what the student answered, e.g. "ש-ת-ד"
    expected: str                # the correct answer, e.g. "ש-ד-ל"
    status: FieldStatus


@dataclass(frozen=True)
class Column:
    """One column of the breakdown table: a part of the word, its name, and its rules in order."""
    cell: str                    # the part of the word, e.g. "שְׁתַּ", or EMPTY_CELL
    name: str                    # e.g. "פ' הפועל"
    rules: tuple[Rule, ...]


@dataclass(frozen=True)
class Sentence:
    """The context sentence in three pieces, so that the interface can bold the word."""
    before: str
    word: str                    # empty when the word is not in the sentence: nothing is bolded
    after: str


@dataclass(frozen=True)
class Card:
    """Everything the feedback card shows after one analysis question."""
    form_id: str                 # not shown to the student
    word: str                    # the form with nikud
    gizra_line: str              # e.g. "גזרת השלמים"
    score: float
    max_score: float
    tags: tuple[Tag, ...]        # root, binyan, tense, person
    columns: tuple[Column, ...]  # in reading order: תחילית, פ', ע', ל', סופית
    sentence: Sentence
    note: str | None             # the special note of the form


def gizra_name(gizra: str) -> str:
    """A gizra as it follows "גזרת": a word gets ה (השלמים), and an abbreviation does not (פ״נ)."""
    if any(mark in gizra for mark in ABBREVIATION_MARKS):
        return gizra
    return f"ה{gizra}"


def gizra_line(gizrot: tuple[str, ...]) -> str:
    """("שלמים",) -> "גזרת השלמים", and ("פ״נ", "ל״י") -> "גזרות פ״נ, ל״י"."""
    names = [gizra_name(gizra) for gizra in gizrot]
    if len(names) == 1:
        return f"גזרת {names[0]}"
    return f"גזרות {', '.join(names)}"


def split_sentence(context: str, word: str) -> Sentence:
    """Split the sentence around the first appearance of the word. Without the word, nothing is bolded."""
    if not word or word not in context:
        return Sentence(context, "", "")
    before, _word, after = context.partition(word)
    return Sentence(before, word, after)


def build_tags(grade: Grade) -> tuple[Tag, ...]:
    """One tag per answer field, in the order of the grade: root, binyan, tense, person."""
    return tuple(Tag(FIELD_LABELS[result.field], result.given, result.expected, result.status)
                 for result in grade.fields)


def build_columns(form: Form, rules: tuple[Rule, ...]) -> tuple[Column, ...]:
    """The five columns of the breakdown table, in reading order, each with the rules that fit the form."""
    table = match_rules(form, rules)
    return tuple(Column(form.parts[part] or EMPTY_CELL, PART_NAMES[part], table[part]) for part in PARTS)


def build_card(form: Form, grade: Grade, rules: tuple[Rule, ...]) -> Card:
    """The feedback card of a form, after the student's answer to it was graded."""
    return Card(
        form_id=form.id,
        word=form.voweled,
        gizra_line=gizra_line(form.gizrot),
        score=grade.total,
        max_score=POINTS_PER_FIELD * len(grade.fields),
        tags=build_tags(grade),
        columns=build_columns(form, rules),
        sentence=split_sentence(form.context, form.voweled),
        note=form.special_note,
    )
