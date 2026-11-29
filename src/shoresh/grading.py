"""Grade a student's answer to an analysis question.

The student answers four fields: root, binyan, tense and person.
Each correct field is worth POINTS_PER_FIELD (2.5 points), and a wrong field is worth 0.
There are no partial points.

The answer always comes complete: the root has only regular letters, and binyan,
tense and person come from the drop-down lists. The interface takes care of that.
It also does not let the student send a person that the chosen tense does not have
(for example "נוכחים" in the future, where only "נוכחים/ות" exists): it shows the
message of combination_error under the drop-down lists until the student changes one of them.
For נוכחים and נוכחות in the future and the imperative, the message says to choose "נוכחים/ות",
and only the person field is marked (is_merged_plural).
"""

from dataclasses import dataclass
from enum import Enum

from shoresh.models import PERSONS_BY_TENSE, Form

# Points for each correct field of an analysis question: 4 fields x 2.5 = 10.
POINTS_PER_FIELD = 2.5

# How each tense is named inside a sentence: "בעבר", "בשם הפועל".
TENSE_IN_SENTENCE = {
    "עבר": "בעבר",
    "הווה": "בהווה",
    "עתיד": "בעתיד",
    "ציווי": "בציווי",
    "שם הפועל": "בשם הפועל",
}

# The person of the infinitive, which no other tense has.
NO_PERSON = "אין גוף"

# The person that the future and the imperative have instead of נוכחים and נוכחות: one form for both.
MERGED_PLURAL = "נוכחים/ות"

# The two persons that MERGED_PLURAL stands for.
MERGED_PERSONS = ("נוכחים", "נוכחות")


class FieldStatus(Enum):
    """How one field of the answer was graded. The card shows it as a color."""
    CORRECT = "correct"   # green
    WRONG = "wrong"       # red


@dataclass(frozen=True)
class Answer:
    """What the student answered: the root letters, and three values from the drop-down lists."""
    root: tuple[str, ...]        # ("ש", "מ", "ר")
    binyan: str
    tense: str
    person: str


@dataclass(frozen=True)
class FieldResult:
    """The grade of one field: what the student answered, what is correct, and the points."""
    field: str                   # "root", "binyan", "tense" or "person"
    given: str                   # the student's answer as the card shows it, e.g. "ש-ת-ד"
    expected: str                # the correct answer as the card shows it, e.g. "ש-ד-ל"
    status: FieldStatus
    points: float


@dataclass(frozen=True)
class Grade:
    """The grade of a whole answer: one result per field, in the order root, binyan, tense, person."""
    fields: tuple[FieldResult, ...]

    @property
    def total(self) -> float:
        """The points of the question: the sum of its fields (10 when every field is correct)."""
        return sum(result.points for result in self.fields)


def is_merged_plural(tense: str, person: str) -> bool:
    """True for נוכחים or נוכחות in a tense that has one person for both (נוכחים/ות): the future and the imperative.

    Then only the person is wrong, not the tense, so only the person field gets the red frame.
    """
    return person in MERGED_PERSONS and MERGED_PLURAL in PERSONS_BY_TENSE[tense]


def combination_error(tense: str, person: str) -> str | None:
    """The message shown when the chosen tense has no such person, or None when the two go together."""
    if person in PERSONS_BY_TENSE[tense]:
        return None
    if is_merged_plural(tense, person):
        return f'{TENSE_IN_SENTENCE[tense]} הצורה זהה לנוכחים ולנוכחות, ולכן יש לבחור "{MERGED_PLURAL}".'
    if person == NO_PERSON:
        problem = f"{TENSE_IN_SENTENCE[tense]} אין פועל ללא גוף"
    else:
        problem = f'{TENSE_IN_SENTENCE[tense]} אין גוף "{person}"'
    return f"{problem}, יש לבדוק שוב את הזמן או את הגוף."


def root_text(root: tuple[str, ...]) -> str:
    """("ש", "מ", "ר") -> "ש-מ-ר": a root as the card shows it."""
    return "-".join(root)


def grade_exact(field: str, given: str, expected: str) -> FieldResult:
    """Full points if the answer is exactly the correct one, and 0 otherwise."""
    if given == expected:
        return FieldResult(field, given, expected, FieldStatus.CORRECT, POINTS_PER_FIELD)
    return FieldResult(field, given, expected, FieldStatus.WRONG, 0.0)


def grade(form: Form, answer: Answer) -> Grade:
    """Compare the answer with the analysis of the form, field by field."""
    return Grade(fields=(
        # The root is correct only with the same letters, in the same order, and as many of them.
        grade_exact("root", root_text(answer.root), root_text(form.root)),
        grade_exact("binyan", answer.binyan, form.binyan),
        grade_exact("tense", answer.tense, form.tense),
        grade_exact("person", answer.person, form.person),
    ))
