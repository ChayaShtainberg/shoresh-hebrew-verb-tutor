"""Take whole exams in the terminal: choose a topic, answer ten questions, and see a card after each one.

Run from the project root:
    python -m shoresh.console            exams, one after another
    python -m shoresh.console --cards    write the cards of every form, with the correct answers, to cards.txt

Most terminals show Hebrew from left to right. Every line is passed through for_terminal before it
is printed, so that it reads from right to left on the screen.

The functions that turn data into text, and the ones that read what was typed, print and read
nothing themselves. run() gets an `ask` function (input) and a `say` function (output), so the
tests can give it typed lines and collect what it says.
"""

import random
import shutil
import sys
import textwrap
import unicodedata
from pathlib import Path

from bidi import get_display

from shoresh.card import Card, build_card
from shoresh.exam import (
    Session,
    can_start_exam,
    current_form_id,
    end_message,
    final_score,
    start_exam,
    submit_answer,
)
from shoresh.grading import Answer, FieldStatus, combination_error, grade, root_text
from shoresh.hebrew import FINAL_TO_REGULAR, HEBREW_LETTERS
from shoresh.loader import BLUEPRINTS_DIR, Content, load_blueprint, load_data
from shoresh.models import BINYANIM, PERSONS, ROOT_LENGTHS, TENSES, Blueprint

# Shown after the last exam of a topic, instead of the option of another exam in it.
LIMIT_MESSAGE = "סיימת את כל המבחנים בנושא הזה. כדי להיבחן בו שוב, יש להפעיל את התוכנה מחדש."

# The options after an exam. The first one is left out when the topic has no exams left.
AFTER_EXAM = ("מבחן נוסף באותו נושא", "נושא אחר", "יציאה")

# Brackets swap sides in a right-to-left line: "(" there looks like ")" does in English.
MIRRORED = str.maketrans("()[]{}<>«»", ")(][}{><»«")

# Where --cards writes the cards.
CARDS_FILE = Path("cards.txt")


class InputError(ValueError):
    """What the student typed cannot be used. The message, in Hebrew, says what to type instead."""


# ---------------------------------------------------------------------------
# Hebrew in the terminal
# ---------------------------------------------------------------------------

def for_terminal(line: str) -> str:
    """The line in the order a left-to-right terminal needs, so that its Hebrew reads from right to left.

    get_display reverses the Hebrew characters, and with them the nikud marks, which then come before
    their letter. Each run of marks is put back after its letter, in its own order. In a line with
    Hebrew, brackets are also swapped, so that they open towards the text that follows them.
    """
    visual = get_display(line)
    if any(unicodedata.bidirectional(char) == "R" for char in line):
        visual = visual.translate(MIRRORED)
    result, marks = [], []
    for char in visual:
        if unicodedata.combining(char):
            marks.append(char)
        else:
            result.append(char)
            result.extend(reversed(marks))
            marks = []
    result.extend(reversed(marks))
    return "".join(result)


def terminal_lines(line: str, width: int) -> list[str]:
    """A line cut into pieces that fit the terminal, each one ready to print.

    The line is cut before it is turned, because a turned line that the terminal wraps by itself
    would show its end on the first row.
    """
    pieces = textwrap.wrap(line, width) or [""]
    return [for_terminal(piece) for piece in pieces]


# ---------------------------------------------------------------------------
# Reading what the student typed
# ---------------------------------------------------------------------------

def read_root(text: str) -> tuple[str, ...]:
    """The root letters from what was typed: only 3 or 4 regular letters, with nothing between them."""
    letters = text.strip()
    if any(char in FINAL_TO_REGULAR for char in letters):
        raise InputError("אות סופית לא נקלטת. יש להקליד אות רגילה (למשל מ במקום ם).")
    if any(char not in HEBREW_LETTERS for char in letters):
        raise InputError("יש להקליד אותיות בלבד, בלי מקפים ובלי רווחים (למשל: שמר).")
    if len(letters) not in ROOT_LENGTHS:
        raise InputError(f"שורש צריך 3 או 4 אותיות, והוקלדו {len(letters)}.")
    return tuple(letters)


def read_choice(text: str, count: int) -> int:
    """The index (from 0) of the option whose number (from 1) was typed."""
    number = text.strip()
    if not (number.isascii() and number.isdigit()) or not 1 <= int(number) <= count:
        raise InputError(f"יש להקליד מספר בין 1 ל-{count}.")
    return int(number) - 1


# ---------------------------------------------------------------------------
# The card as lines of text
# ---------------------------------------------------------------------------

def card_lines(card: Card) -> list[str]:
    """The card as lines of text, in the order of the phone layout: ✓ and ✗ for the colors, ★ for the frame."""
    lines = [card.word, card.gizra_line, f"ציון: {card.score:g} מתוך {card.max_score:g}", ""]
    for tag in card.tags:
        if tag.status is FieldStatus.CORRECT:
            lines.append(f"✓ {tag.label}: {tag.expected}")
        else:
            lines.append(f"✗ {tag.label}: {tag.given} ← {tag.expected}")
    lines.append("")
    for column in card.columns:
        lines.append(f"{column.cell}  ({column.name})")
        lines += [f"{'★' if rule.star else '•'} {rule.text}" for rule in column.rules]
        lines.append("")
    sentence = card.sentence
    if sentence.word:
        lines.append(f"משפט: {sentence.before}«{sentence.word}»{sentence.after}")
    else:
        lines.append(f"משפט: {sentence.before}")
    if card.note:
        lines.append(f"הערה: {card.note}")
    return lines


def all_cards_lines(content: Content) -> list[str]:
    """The cards of every form, with the correct answers, one after another (for checking the content)."""
    lines = []
    for form in content.forms:
        correct = Answer(form.root, form.binyan, form.tense, form.person)
        lines.append(f"── {form.id} " + "─" * 40)
        lines += card_lines(build_card(form, grade(form, correct), content.rules))
        lines.append("")
    return lines


# ---------------------------------------------------------------------------
# Asking the student
# ---------------------------------------------------------------------------

def ask_choice(title: str, options: tuple[str, ...], ask, say) -> int:
    """Show numbered options and ask until a valid number is typed. Returns the index of the option."""
    say(title)
    for number, option in enumerate(options, start=1):
        say(f"{number}. {option}")
    while True:
        try:
            return read_choice(ask("> "), len(options))
        except InputError as error:
            say(str(error))


def ask_root(ask, say) -> tuple[str, ...]:
    """Ask for the root until 3 or 4 regular letters are typed, and show it with dashes."""
    say("שורש (אותיות בלבד):")
    while True:
        try:
            root = read_root(ask("> "))
        except InputError as error:
            say(str(error))
            continue
        say(f"שורש: {root_text(root)}")
        return root


def ask_answer(ask, say) -> Answer:
    """Ask for the four fields of an answer. A tense and a person that do not go together are asked again."""
    root = ask_root(ask, say)
    binyan = BINYANIM[ask_choice("בניין:", BINYANIM, ask, say)]
    while True:
        tense = TENSES[ask_choice("זמן:", TENSES, ask, say)]
        person = PERSONS[ask_choice("גוף:", PERSONS, ask, say)]
        error = combination_error(tense, person)
        if error is None:
            return Answer(root, binyan, tense, person)
        say(error)


# ---------------------------------------------------------------------------
# Exams
# ---------------------------------------------------------------------------

def available_blueprints(folder: Path = BLUEPRINTS_DIR) -> tuple[Blueprint, ...]:
    """The blueprint of every topic in config/blueprints, in the order of their file names."""
    return tuple(load_blueprint(path.stem, folder) for path in sorted(folder.glob("*.json")))


def run_exam(session: Session, content: Content, blueprint: Blueprint, ask, say,
             rng: random.Random) -> Session:
    """One whole exam: the questions, a card after each answer, then the score and the end message."""
    session, exam = start_exam(session, content.forms, content.rules, blueprint, rng)
    by_id = {form.id: form for form in content.forms}
    for number in range(1, len(exam.form_ids) + 1):
        form = by_id[current_form_id(exam)]
        say("")
        say(f"שאלה {number} מתוך {len(exam.form_ids)}")
        say(form.voweled)
        say(form.context)
        answer = ask_answer(ask, say)
        exam = submit_answer(exam, answer)
        say("")
        for line in card_lines(build_card(form, grade(form, answer), content.rules)):
            say(line)
        say("Enter להמשך")
        ask("")
    score = final_score(exam, content.forms)
    say("")
    say(f"הציון שלך: {score:g}")
    say(end_message(score, content.messages).text)
    return session


def run(content: Content, blueprints: tuple[Blueprint, ...], ask, say, rng: random.Random) -> None:
    """Exams until the student chooses to leave: a topic, an exam, and then another exam, another topic or leaving."""
    session = Session()
    say("Shoresh – תרגול ניתוח הפועל")
    while True:
        blueprint = blueprints[ask_choice("בחירת נושא:", tuple(b.topic for b in blueprints), ask, say)]
        while True:
            if can_start_exam(session, blueprint):
                session = run_exam(session, content, blueprint, ask, say, rng)
            if can_start_exam(session, blueprint):
                options = AFTER_EXAM
            else:
                say(LIMIT_MESSAGE)
                options = AFTER_EXAM[1:]
            choice = options[ask_choice("מה עכשיו?", options, ask, say)]
            if choice == AFTER_EXAM[2]:     # leaving
                say("להתראות")
                return
            if choice == AFTER_EXAM[1]:     # another topic
                break


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def terminal_say(line: str) -> None:
    """Print a line so that it reads from right to left in the terminal, cut to the terminal's width."""
    width = max(shutil.get_terminal_size().columns - 2, 20)
    for piece in terminal_lines(line, width):
        print(piece)


def main(arguments: list[str] | None = None) -> None:
    """What runs in `python -m shoresh.console`: exams, or the cards of every form with --cards."""
    arguments = sys.argv[1:] if arguments is None else arguments
    content = load_data()
    if arguments == ["--cards"]:
        CARDS_FILE.write_text("\n".join(all_cards_lines(content)) + "\n", encoding="utf-8")
        terminal_say(f"הכרטיסיות של {len(content.forms)} הצורות נשמרו בקובץ {CARDS_FILE.name}")
        return
    if arguments:
        print("Usage: python -m shoresh.console [--cards]")
        return
    try:
        run(content, available_blueprints(), input, terminal_say, random.Random())
    except (KeyboardInterrupt, EOFError):
        print()
        terminal_say("להתראות")


if __name__ == "__main__":
    main()
