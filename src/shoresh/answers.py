"""Read what the student answered, in the terminal or in the website, and check that it can be graded.

The terminal reads the root as typed letters (read_root). The website sends a form with four fields
(read_answer). Both raise InputError, with a message in Hebrew, when the answer cannot be used.

In the website the page's JavaScript already stops such answers, with the messages below.
The server checks again, because a request can be sent without the page. It answers with one message:
the page itself may show more than one (see question.js).
"""

from collections.abc import Mapping

from shoresh.grading import Answer, combination_error, is_merged_plural
from shoresh.hebrew import FINAL_TO_REGULAR, HEBREW_LETTERS
from shoresh.models import BINYANIM, PERSONS, PERSONS_BY_TENSE, ROOT_LENGTHS, TENSES

# The messages of the question screen. The page shows them in small boxes under the fields, and its
# JavaScript gets them from here, so the same text is shown by the page and by the server.
LETTERS_ONLY_MESSAGE = "יש להקליד אותיות בעברית בלבד, ללא אותיות סופיות."
SHORT_ROOT_MESSAGE = "יש להקליד בשורש 3 או 4 אותיות."
MISSING_FIELDS_MESSAGE = "יש להשלים את כל השדות לפני ההגשה."

# The fields of the question form, and the options of each drop-down list.
CHOICES = {"binyan": BINYANIM, "tense": TENSES, "person": PERSONS}

# The dash that the root field shows between the letters (ש-מ-ר). It is not part of the root.
ROOT_DASH = "-"


class InputError(ValueError):
    """What the student typed or sent cannot be used. The message, in Hebrew, says what to do instead."""


def read_root(text: str) -> tuple[str, ...]:
    """The root letters from what was typed in the terminal: only 3 or 4 regular letters, with nothing between them."""
    letters = text.strip()
    if any(char in FINAL_TO_REGULAR for char in letters):
        raise InputError("אות סופית לא נקלטת. יש להקליד אות רגילה (למשל מ במקום ם).")
    if any(char not in HEBREW_LETTERS for char in letters):
        raise InputError("יש להקליד אותיות בלבד, בלי מקפים ובלי רווחים (למשל: שמר).")
    if len(letters) not in ROOT_LENGTHS:
        raise InputError(f"שורש צריך 3 או 4 אותיות, והוקלדו {len(letters)}.")
    return tuple(letters)


def read_web_root(text: str) -> tuple[str, ...]:
    """The root letters from the website's root field, which shows them with dashes: "ש-מ-ר" -> ("ש", "מ", "ר")."""
    letters = text.replace(ROOT_DASH, "")
    if any(char not in HEBREW_LETTERS for char in letters):
        raise InputError(LETTERS_ONLY_MESSAGE)
    if len(letters) not in ROOT_LENGTHS:
        raise InputError(SHORT_ROOT_MESSAGE)
    return tuple(letters)


def read_answer(form: Mapping[str, str]) -> Answer:
    """The answer from the question form: every field complete, the root valid, and a person that the tense has.

    A root of one or two letters is a field that is not complete yet, like an empty one.
    """
    values = {name: form.get(name, "") for name in ("root", *CHOICES)}
    root_letters = values["root"].replace(ROOT_DASH, "")
    if not all(values.values()) or len(root_letters) < min(ROOT_LENGTHS):
        raise InputError(MISSING_FIELDS_MESSAGE)
    root = read_web_root(values["root"])
    for name, options in CHOICES.items():
        if values[name] not in options:
            raise InputError(MISSING_FIELDS_MESSAGE)
    error = combination_error(values["tense"], values["person"])
    if error:
        raise InputError(error)
    return Answer(root, values["binyan"], values["tense"], values["person"])


def combination_messages() -> dict[str, dict[str, str]]:
    """For every tense, the message of every person that it does not have. The page's JavaScript shows them."""
    return {tense: {person: combination_error(tense, person)
                    for person in PERSONS if person not in PERSONS_BY_TENSE[tense]}
            for tense in TENSES}


def person_only_pairs() -> dict[str, list[str]]:
    """For every tense, the persons it does not have whose message marks only the person field (is_merged_plural).

    Only the tenses that have such persons are listed: {"עתיד": ["נוכחים", "נוכחות"], "ציווי": [...]}.
    """
    pairs = {tense: [person for person in PERSONS if is_merged_plural(tense, person)] for tense in TENSES}
    return {tense: persons for tense, persons in pairs.items() if persons}
