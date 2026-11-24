"""Data model for Shoresh.

These classes describe the content that comes from the Excel file:
forms (the verbs in the questions), rules, end-of-exam messages,
and the exam blueprint of each topic.

The classes only hold data. The logic that uses them (matching rules,
checking answers, building cards) lives in other modules.
"""

from dataclasses import dataclass
from enum import Enum

from shoresh.hebrew import split_root_cell

# ---------------------------------------------------------------------------
# Fixed vocabularies. Every value in the Excel file must come from these lists.
# ---------------------------------------------------------------------------

# The seven binyanim, in the usual teaching order.
BINYANIM = ("קל", "נפעל", "פיעל", "פועל", "התפעל", "הפעיל", "הופעל")

# The tenses and moods. "שם הפועל" (infinitive) counts as one of them.
TENSES = ("עבר", "הווה", "עתיד", "ציווי", "שם הפועל")

# Past and future use the first group, present uses יחיד/יחידה/רבים/רבות,
# and the infinitive has "אין גוף".
PERSONS = (
    "מדבר/ת", "נוכח", "נוכחת", "נסתר", "נסתרת",
    "מדברים/ות", "נוכחים", "נוכחות", "נוכחים/ות", "נסתרים/ות",
    "יחיד", "יחידה", "רבים", "רבות",
    "אין גוף",
)

# Which persons each tense allows. The person of a form must be one of its tense's persons.
PERSONS_BY_TENSE = {
    "עבר": ("מדבר/ת", "נוכח", "נוכחת", "נסתר", "נסתרת",
            "מדברים/ות", "נוכחים", "נוכחות", "נסתרים/ות"),
    "הווה": ("יחיד", "יחידה", "רבים", "רבות"),
    "עתיד": ("מדבר/ת", "נוכח", "נוכחת", "נסתר", "נסתרת",
             "מדברים/ות", "נוכחים/ות", "נסתרים/ות"),
    "ציווי": ("נוכח", "נוכחת", "נוכחים/ות"),
    "שם הפועל": ("אין גוף",),
}

# How many letters a root can have: three, or four (quadriliteral roots, from Milestone 9).
ROOT_LENGTHS = (3, 4)

# The three root positions, as written in the Excel file and in the rules.
ROOT_POSITIONS = ("פ'", "ע'", "ל'")

# The five parts of a word, in reading order (right to left).
PARTS = ("תחילית", "פ'", "ע'", "ל'", "סופית")


class RuleKind(Enum):
    """Where a rule comes from. Regular rules come first in a cell, then gizra, then phenomena."""
    REGULAR = "regular"        # tab "כללים_רגילים"
    GIZRA = "gizra"            # one tab per gizra (from stage 4)
    PHENOMENON = "phenomenon"  # tab "תופעות"


@dataclass(frozen=True)
class Rule:
    """One rule from the rules tabs."""
    id: str                      # "R12", "T3"
    text: str                    # the sentence shown to the student
    kind: RuleKind
    part: str                    # one of PARTS: where the rule is shown
    binyanim: tuple[str, ...] = ()   # empty = valid for every binyan
    tenses: tuple[str, ...] = ()     # empty = valid for every tense
    persons: tuple[str, ...] = ()    # empty = valid for every person
    replaces: tuple[str, ...] = ()   # ids of rules this rule hides
    star: bool = False               # shown with ★
    # Only for phenomena: extra conditions. A phenomenon has at least one of them:
    # a letter condition, a pattern condition, or a list of specific roots.
    root_position: str | None = None     # one of ROOT_POSITIONS
    letters: tuple[str, ...] = ()        # the letters that trigger the rule
    pattern: str | None = None           # applies only to forms with this pattern, e.g. "פָּעוּל"
    roots: tuple[tuple[str, ...], ...] = ()  # applies only to these roots, e.g. (("י", "כ", "ל"),)
    # Only for gizra rules: the gizra tab the rule came from.
    gizra: str | None = None


@dataclass(frozen=True)
class Analysis:
    """A full grammatical analysis of a verb: the four fields the student answers."""
    root: tuple[str, ...]        # ("ש", "מ", "ר")
    binyan: str
    tense: str
    person: str


@dataclass(frozen=True)
class Form:
    """One verb form from the tab "צורות"."""
    id: str                      # "V12"
    topic: str                   # the exam topic, e.g. "שלמים"
    voweled: str                 # the form with nikud, e.g. "שָׁמַרְתִּי"
    analysis: Analysis           # root, binyan, tense, person
    context: str                 # the context sentence
    # The five breakdown columns. An empty string means "—" in the Excel file.
    prefix: str
    pe: str
    ayin: str
    lamed: str
    suffix: str
    gizrot: tuple[str, ...]              # never empty: defaults to the topic
    spellings: tuple[str, ...]           # never empty: defaults to the form without nikud
    alt_nikud: tuple[str, ...] = ()            # other correct nikud (not used as distractors)
    distractors: tuple[str, ...] = ()          # wrong nikud options for generation questions
    special_note: str | None = None            # shown under the breakdown table
    pattern: str | None = None                 # a special pattern, e.g. "פָּעוּל" or "פָּעֵל"; usually empty

    @property
    def root(self) -> tuple[str, ...]:
        """The root letters, e.g. ("ש", "מ", "ר")."""
        return self.analysis.root

    @property
    def binyan(self) -> str:
        """The binyan of the form, e.g. "קל"."""
        return self.analysis.binyan

    @property
    def tense(self) -> str:
        """The tense of the form, e.g. "עבר"."""
        return self.analysis.tense

    @property
    def person(self) -> str:
        """The person of the form, e.g. "מדבר/ת"."""
        return self.analysis.person

    @property
    def parts(self) -> dict[str, str]:
        """The five breakdown columns, keyed by part name, in reading order."""
        return {
            "תחילית": self.prefix,
            "פ'": self.pe,
            "ע'": self.ayin,
            "ל'": self.lamed,
            "סופית": self.suffix,
        }

    @property
    def root_cells(self) -> dict[str, tuple[str, str]]:
        """For each root position: the root letter (with nikud) and the letters attached to it."""
        return {"פ'": split_root_cell(self.pe),
                "ע'": split_root_cell(self.ayin),
                "ל'": split_root_cell(self.lamed)}

    @property
    def can_be_generation_question(self) -> bool:
        """A form can appear as a generation question only if it has three distractors."""
        return len(self.distractors) == 3


@dataclass(frozen=True)
class EndMessage:
    """One end-of-exam message. It applies from `from_score` up to the next message."""
    from_score: float
    text: str


@dataclass(frozen=True)
class Blueprint:
    """How to build an exam for one topic (a JSON file in config/)."""
    topic: str
    analysis_questions: int = 10
    generation_questions: int = 0
    min_per_binyan: int = 1
    max_per_binyan: int = 2
    max_per_root: int = 1
    min_star_forms: int = 0
    max_star_forms: int = 2
    exams_per_session: int = 3   # how many exams of this topic a student can take in one session
    mixed_exam_forms: int = 3    # extra forms of this topic for the mixed exam of all topics

    @property
    def total_questions(self) -> int:
        """How many questions an exam of this topic has."""
        return self.analysis_questions + self.generation_questions

    @property
    def min_forms(self) -> int:
        """How many forms the topic needs: every exam of a session, plus its share of the mixed exam."""
        return self.exams_per_session * self.total_questions + self.mixed_exam_forms


@dataclass(frozen=True)
class CategoryColor:
    """The colors of one category in the topic list of the entry screen."""
    strip: str                   # the strip beside the category's topics, e.g. "#236473"
    text: str                    # the category's name (darker when the strip is too light to read)


@dataclass(frozen=True)
class Topic:
    """One topic that students can choose on the entry screen (config/topics.json)."""
    category: str                # e.g. "יסודות"
    name: str                    # e.g. "גזרת השלמים"
    example: str                 # shown under the name, e.g. "כָּתַב, נִכְתַּב"
    blueprint: str               # the topic's blueprint file in config/blueprints, e.g. "shlemim"
    in_focus: bool = True        # False shows the label "לא במיקוד"


@dataclass(frozen=True)
class TopicList:
    """The topics of the entry screen, in their order, and the category colors in their order."""
    colors: tuple[CategoryColor, ...]
    topics: tuple[Topic, ...]
