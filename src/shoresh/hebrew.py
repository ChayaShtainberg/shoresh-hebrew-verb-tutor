"""Small helpers for Hebrew text with nikud.

In Unicode, every nikud mark and dagesh is a separate character that sits after
its letter. So "שָׁ" is three characters: ש, the shin dot, and kamatz.
"""

import unicodedata

# Final letters and their regular forms: ם and מ are the same root letter.
FINAL_TO_REGULAR = {"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"}

# The 22 regular letters. A root is written with these only: no final forms, no nikud.
HEBREW_LETTERS = tuple("אבגדהוזחטיכלמנסעפצקרשת")


def is_mark(char: str) -> bool:
    """True for nikud marks, dagesh and the shin/sin dots."""
    return unicodedata.combining(char) != 0


def strip_nikud(text: str) -> str:
    """"שָׁמַרְתִּי" -> "שמרתי". Removes every nikud mark and dagesh."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not is_mark(char))


def base_letter(text: str) -> str:
    """The first letter of a text, without nikud and in its regular form: "ם" -> "מ", "שָׁ" -> "ש"."""
    letters = strip_nikud(text)
    if not letters:
        return ""
    return FINAL_TO_REGULAR.get(letters[0], letters[0])


def same_letter(first: str, second: str) -> bool:
    """True if two letters are the same root letter, ignoring nikud, dots and final forms."""
    return base_letter(first) == base_letter(second)


def split_root_cell(cell: str) -> tuple[str, str]:
    """Split a breakdown cell of a root letter into the root letter and the letters attached to it.

    The root letter is the first letter together with its nikud marks.
    Everything after it was attached to it (a mater lectionis, or the ת of shikkul).

        "שָׁ"   -> ("שָׁ", "")
        "כּוֹ"   -> ("כּ", "וֹ")
        "סְתַּ"  -> ("סְ", "תַּ")
        ""     -> ("", "")      (a missing root letter)
    """
    text = unicodedata.normalize("NFC", cell)
    if not text:
        return "", ""
    end = 1
    while end < len(text) and is_mark(text[end]):
        end += 1
    return text[:end], text[end:]
