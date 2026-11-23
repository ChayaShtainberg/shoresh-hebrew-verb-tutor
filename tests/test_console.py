"""Tests for taking exams in the terminal (shoresh.console)."""

import random
import unicodedata
from dataclasses import replace

import pytest

from shoresh import console
from shoresh.card import build_card
from shoresh.console import (
    LIMIT_MESSAGE,
    InputError,
    all_cards_lines,
    ask_answer,
    ask_choice,
    ask_root,
    available_blueprints,
    card_lines,
    for_terminal,
    read_choice,
    read_root,
    run,
    terminal_lines,
)
from shoresh.grading import Answer, grade
from shoresh.loader import load_data
from shoresh.models import BINYANIM, PERSONS, TENSES, Form

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def clusters(text: str) -> list:
    """The text as letters, each with the nikud marks that follow it."""
    result = []
    for char in text:
        if unicodedata.combining(char) and result:
            result[-1] += char
        else:
            result.append(char)
    return result


def typing(*lines):
    """An `ask` function that returns these lines one after another, like a student typing them."""
    typed = list(lines)
    return lambda prompt: typed.pop(0)


def correct_inputs(form: Form) -> list:
    """What a student types to answer the form correctly, and then Enter after the card."""
    return ["".join(form.root), str(BINYANIM.index(form.binyan) + 1), str(TENSES.index(form.tense) + 1),
            str(PERSONS.index(form.person) + 1), ""]


class FakeStudent:
    """Plays a whole session: answers every question correctly, and types the menu choices it was given."""

    def __init__(self, content, menu_choices):
        """A student for this content, who will type these menu choices in order."""
        self.by_word = {form.voweled: form for form in content.forms}
        self.menu_choices = list(menu_choices)
        self.pending = []      # the answer to the current question, still to be typed
        self.said = []         # every line the console said
        self.words = []        # the word of every question, in order
        self.next_is_word = False

    def say(self, line):
        """Keep the line. The line after "שאלה ..." is the word of the question: prepare its answer."""
        self.said.append(line)
        if self.next_is_word:
            self.words.append(line)
            self.pending += correct_inputs(self.by_word[line])
        self.next_is_word = line.startswith("שאלה ")

    def ask(self, prompt):
        """The next part of the answer, or else the next menu choice."""
        return self.pending.pop(0) if self.pending else self.menu_choices.pop(0)


@pytest.fixture(scope="module")
def real():
    """The real content and the blueprints in config/blueprints, read once for all the tests below."""
    return load_data(), available_blueprints()


def real_card(content, form_id: str, **changes):
    """The card of a real form after an answer that is correct except for the changed fields."""
    form = next(form for form in content.forms if form.id == form_id)
    values = dict(root=form.root, binyan=form.binyan, tense=form.tense, person=form.person)
    values.update(changes)
    return build_card(form, grade(form, Answer(**values)), content.rules)


# ---------------------------------------------------------------------------
# Hebrew in the terminal
# ---------------------------------------------------------------------------


def test_hebrew_word_is_turned_with_its_nikud():
    """The letters come in the opposite order, and every letter keeps its own nikud marks."""
    word = "אֶשְׁתַּדֵּל"
    assert clusters(for_terminal(word)) == list(reversed(clusters(word)))


def test_numbers_keep_their_order():
    """A number inside a Hebrew line is not turned: 7.5 stays 7.5."""
    line = for_terminal("ציון: 7.5 מתוך 10")
    assert line.startswith("10 ")
    assert "7.5" in line


def test_brackets_open_towards_the_text():
    """In a Hebrew line, ( and « are swapped with ) and », so that they still face the text after reversing."""
    assert for_terminal("(תחילית)") == "(תיליחת)"
    assert for_terminal("«דבר»") == "«רבד»"


def test_text_without_hebrew_is_not_changed():
    """A line in English is printed as it is."""
    assert for_terminal("Enter") == "Enter"
    assert for_terminal("[--cards]") == "[--cards]"


def test_long_line_is_cut_before_it_is_turned():
    """A long line is cut into pieces that fit, and each piece is turned on its own, so the start comes first."""
    line = "בעתיד בגופים מדבר/ת, נוכח, נסתר, נסתרת ומדברים/ות תמיד ללא סיומת"
    pieces = terminal_lines(line, 20)
    assert len(pieces) > 1
    assert all(len(piece) <= 20 for piece in pieces)
    assert pieces[0] == for_terminal("בעתיד בגופים מדבר/ת,")


# ---------------------------------------------------------------------------
# Reading what the student typed
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("text, root", [
    ("שדל", ("ש", "ד", "ל")),
    (" שדל ", ("ש", "ד", "ל")),
    ("גלגל", ("ג", "ל", "ג", "ל")),
])
def test_root_of_three_or_four_letters(text, root):
    """Three or four regular letters are a root. Spaces around them do not matter."""
    assert read_root(text) == root


@pytest.mark.parametrize("text, message", [
    ("רשם", "אות סופית לא נקלטת"),
    ("ש-ד-ל", "אותיות בלבד"),
    ("ש דל", "אותיות בלבד"),
    ("abc", "אותיות בלבד"),
    ("שד", "והוקלדו 2"),
    ("שדלמה", "והוקלדו 5"),
    ("", "והוקלדו 0"),
], ids=["final", "dashes", "space", "latin", "two", "five", "empty"])
def test_root_that_cannot_be_used(text, message):
    """A final letter, anything that is not a letter, or a wrong number of letters gets its own message."""
    with pytest.raises(InputError, match=message):
        read_root(text)


def test_choice_by_number():
    """The number of an option (from 1) gives its index (from 0)."""
    assert read_choice("2", 3) == 1
    assert read_choice(" 3 ", 3) == 2


@pytest.mark.parametrize("text", ["0", "4", "x", "", "٣"])
def test_choice_that_cannot_be_used(text):
    """A number outside the options, or anything that is not a number, is not a choice."""
    with pytest.raises(InputError, match="יש להקליד מספר בין 1 ל-3"):
        read_choice(text, 3)


# ---------------------------------------------------------------------------
# Asking the student
# ---------------------------------------------------------------------------


def test_ask_choice_asks_again_until_valid():
    """The options are shown with numbers, and a wrong choice is answered with a message and asked again."""
    said = []
    assert ask_choice("בניין:", ("קל", "נפעל"), typing("9", "x", "2"), said.append) == 1
    assert said == ["בניין:", "1. קל", "2. נפעל", "יש להקליד מספר בין 1 ל-2.", "יש להקליד מספר בין 1 ל-2."]


def test_ask_root_shows_the_root_with_dashes():
    """A wrong root is asked again, and the root that was taken is shown with dashes."""
    said = []
    assert ask_root(typing("שדם", "שדל"), said.append) == ("ש", "ד", "ל")
    assert said[-1] == "שורש: ש-ד-ל"


def test_tense_and_person_that_do_not_go_together_are_asked_again():
    """נוכחים in the future gets the message of combination_error, and the tense and the person are asked again."""
    said = []
    future = str(TENSES.index("עתיד") + 1)
    answer = ask_answer(typing("כתב", "1", future, str(PERSONS.index("נוכחים") + 1),
                               future, str(PERSONS.index("נוכחים/ות") + 1)), said.append)
    assert answer == Answer(("כ", "ת", "ב"), "קל", "עתיד", "נוכחים/ות")
    assert 'בעתיד אין גוף "נוכחים", כדאי לבדוק שוב את הזמן או את הגוף.' in said


# ---------------------------------------------------------------------------
# The card as lines of text
# ---------------------------------------------------------------------------


def test_card_lines_top_and_tags(real):
    """The word, the gizra line and the score, then ✓ for a correct field and ✗ with both answers for a wrong one."""
    content, _blueprints = real
    lines = card_lines(real_card(content, "V20", root=("ש", "ת", "ד")))
    assert lines[:3] == ["אֶשְׁתַּדֵּל", "גזרת שלמים", "ציון: 7.5 מתוך 10"]
    assert "✗ שורש: ש-ת-ד ← ש-ד-ל" in lines
    assert "✓ בניין: התפעל" in lines


def test_card_lines_columns(real):
    """Each part with its name, its rules with • or ★, and "—" for an empty part."""
    content, _blueprints = real
    lines = card_lines(real_card(content, "V20"))
    pe = lines.index("שְׁתַּ  (פ' הפועל)")
    assert lines[pe + 1].startswith("• ")
    assert lines[pe + 2].startswith("★ ")
    assert "—  (סופית)" in lines


def test_card_lines_sentence_and_note(real):
    """The sentence with the word between « », and the note under it."""
    content, _blueprints = real
    lines = card_lines(real_card(content, "V21"))
    assert lines[-2:] == ["משפט: מהר, «הִתְלַבֵּשׁ» וצא החוצה אל ההסעה.",
                          "הערה: צורה זו מתאימה גם לעבר נסתר. משפט ההקשר מכריע."]


def test_card_lines_sentence_without_the_word(real):
    """When the word is not in the sentence, the sentence is shown without « »."""
    content, _blueprints = real
    form = replace(next(form for form in content.forms if form.id == "V0"), context="משפט אחר.")
    card = build_card(form, grade(form, Answer(form.root, form.binyan, form.tense, form.person)), content.rules)
    assert card_lines(card)[-1] == "משפט: משפט אחר."


def test_all_cards(real):
    """--cards has one card for every form, each with its id."""
    content, _blueprints = real
    lines = all_cards_lines(content)
    assert sum(line.startswith("── V") for line in lines) == len(content.forms) == 34


# ---------------------------------------------------------------------------
# Whole exams
# ---------------------------------------------------------------------------


def test_available_blueprints(real):
    """Every blueprint in config/blueprints is a topic to choose. Today there is one: שלמים."""
    _content, blueprints = real
    assert [blueprint.topic for blueprint in blueprints] == ["שלמים"]


def test_one_whole_exam(real):
    """Choose the topic, answer ten questions correctly, see a card after each one, then 100 and its message."""
    content, blueprints = real
    student = FakeStudent(content, ["1", "3"])   # the topic, then leaving
    run(content, blueprints, student.ask, student.say, random.Random(1))
    assert len(student.words) == 10
    assert "שאלה 10 מתוך 10" in student.said
    assert student.said.count("ציון: 10 מתוך 10") == 10
    assert "הציון שלך: 100" in student.said
    assert content.messages[-1].text in student.said
    assert student.said[-1] == "להתראות"


def test_three_exams_then_the_limit(real):
    """Three exams in a row with no form twice, and then the limit message instead of another exam."""
    content, blueprints = real
    student = FakeStudent(content, ["1", "1", "1", "2"])   # topic, another exam twice, then leaving
    run(content, blueprints, student.ask, student.say, random.Random(1))
    assert len(student.words) == len(set(student.words)) == 30
    assert student.said.count(LIMIT_MESSAGE) == 1
    assert student.said[-3:] == ["1. נושא אחר", "2. יציאה", "להתראות"]


def test_topic_at_its_limit_cannot_start_again(real):
    """After the limit, choosing the same topic again shows the limit message without starting an exam."""
    content, blueprints = real
    student = FakeStudent(content, ["1", "1", "1", "1", "1", "2"])   # ... another topic, the same topic, leaving
    run(content, blueprints, student.ask, student.say, random.Random(1))
    assert len(student.words) == 30
    assert student.said.count(LIMIT_MESSAGE) == 2


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


def test_cards_option_writes_the_file(tmp_path, monkeypatch, capsys):
    """--cards writes every card to cards.txt, in UTF-8, and says so."""
    path = tmp_path / "cards.txt"
    monkeypatch.setattr(console, "CARDS_FILE", path)
    console.main(["--cards"])
    assert path.read_text(encoding="utf-8").count("── V") == 34
    assert for_terminal("הכרטיסיות של 34 הצורות נשמרו בקובץ cards.txt") in capsys.readouterr().out


def test_unknown_option_shows_how_to_run(capsys):
    """Any other argument prints how to run the console."""
    console.main(["--help"])
    assert "Usage: python -m shoresh.console [--cards]" in capsys.readouterr().out


def test_ctrl_c_says_goodbye(monkeypatch, capsys):
    """Ctrl+C in the middle ends the console with "להתראות" and no error."""
    def stop(prompt):
        """Act like a student who pressed Ctrl+C."""
        raise KeyboardInterrupt
    monkeypatch.setattr("builtins.input", stop)
    console.main([])
    assert for_terminal("להתראות") in capsys.readouterr().out
