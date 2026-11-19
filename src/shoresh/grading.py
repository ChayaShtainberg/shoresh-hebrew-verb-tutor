"""Grade a student's answer to an analysis question.

The student answers four fields: root, binyan, tense and person.
Each correct field is worth scoring.points_per_field (2.5 points).

There is one case of partial points: in the future and the imperative the answer
"נוכחים/ות" fits both genders, so "נוכחים" or "נוכחות" alone is partly correct
and gets scoring.partial_person_points (1.5 points).

The answer always comes complete: the root has only regular letters, and binyan,
tense and person come from the drop-down lists. The interface takes care of that.
"""

from dataclasses import dataclass
from enum import Enum

from shoresh.models import Form, Scoring

# The person that is correct in the future and the imperative for both genders,
# and the two persons that get partial points when it is the correct answer.
BOTH_GENDERS_PERSON = "נוכחים/ות"
ONE_GENDER_PERSONS = ("נוכחים", "נוכחות")


class FieldStatus(Enum):
    """How one field of the answer was graded. The card shows it as a color."""
    CORRECT = "correct"   # green
    PARTIAL = "partial"   # orange: one gender instead of "נוכחים/ות"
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


def root_text(root: tuple[str, ...]) -> str:
    """("ש", "מ", "ר") -> "ש-מ-ר": a root as the card shows it."""
    return "-".join(root)


def grade_exact(field: str, given: str, expected: str, scoring: Scoring) -> FieldResult:
    """Full points if the answer is exactly the correct one, and 0 otherwise."""
    if given == expected:
        return FieldResult(field, given, expected, FieldStatus.CORRECT, scoring.points_per_field)
    return FieldResult(field, given, expected, FieldStatus.WRONG, 0.0)


def grade_person(given: str, expected: str, scoring: Scoring) -> FieldResult:
    """Like grade_exact, except that one gender instead of "נוכחים/ות" is partly correct."""
    if expected == BOTH_GENDERS_PERSON and given in ONE_GENDER_PERSONS:
        return FieldResult("person", given, expected, FieldStatus.PARTIAL,
                           scoring.partial_person_points)
    return grade_exact("person", given, expected, scoring)


def grade(form: Form, answer: Answer, scoring: Scoring) -> Grade:
    """Compare the answer with the analysis of the form, field by field."""
    return Grade(fields=(
        # The root is correct only with the same letters, in the same order, and as many of them.
        grade_exact("root", root_text(answer.root), root_text(form.root), scoring),
        grade_exact("binyan", answer.binyan, form.binyan, scoring),
        grade_exact("tense", answer.tense, form.tense, scoring),
        grade_person(answer.person, form.person, scoring),
    ))
