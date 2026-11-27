"""Tests for running the exams of a session (shoresh.exam)."""

import json
import random
from dataclasses import replace

import pytest

from shoresh.exam import (
    Exam,
    ExamError,
    ExamLimitError,
    Session,
    can_start_exam,
    current_form_id,
    end_message,
    exam_from_dict,
    exam_to_dict,
    final_score,
    is_finished,
    restart_topic,
    session_from_dict,
    session_to_dict,
    start_exam,
    submit_answer,
)
from shoresh.grading import Answer
from shoresh.loader import load_blueprint, load_data
from shoresh.models import Analysis, Blueprint, EndMessage, Form, Rule, RuleKind

# ---------------------------------------------------------------------------
# Small pools built in memory. Only the fields that choosing and grading read matter.
# ---------------------------------------------------------------------------


def make_form(number: int, root: str = "", topic: str = "שלמים") -> Form:
    """The form V<number>, with its own root unless one is passed in."""
    return Form(id=f"V{number}", topic=topic, voweled="",
                analysis=Analysis(tuple(root or f"אב{number}"), "קל", "עבר", "נסתר"),
                context="", prefix="", pe="", ayin="", lamed="", suffix="",
                gizrot=(topic,), spellings=("",))


FORMS = tuple(make_form(number) for number in range(10))

# Three questions an exam, two exams a session, and no binyan coverage, for the small pools.
SMALL = Blueprint(topic="שלמים", analysis_questions=3, min_per_binyan=0, max_per_binyan=10,
                  max_per_root=1, min_star_forms=0, max_star_forms=3, exams_per_session=2,
                  mixed_exam_forms=0)

MESSAGES = tuple(EndMessage(score, f"מ-{score:g}") for score in (0.0, 40.0, 60.0, 75.0, 90.0))


def correct(form: Form, **changes) -> Answer:
    """The correct answer to the form, with some fields changed."""
    values = dict(root=form.root, binyan=form.binyan, tense=form.tense, person=form.person)
    values.update(changes)
    return Answer(**values)


def start(session: Session = Session(), forms: tuple = FORMS, rules: tuple = (),
          blueprint: Blueprint = SMALL, seed: int = 1) -> tuple:
    """start_exam with the small pool and a fixed seed."""
    return start_exam(session, forms, rules, blueprint, random.Random(seed))


def answer_all(exam: Exam, forms: tuple, **changes) -> Exam:
    """The exam after an answer to every question: correct, except for the changed fields."""
    by_id = {form.id: form for form in forms}
    for _ in exam.form_ids:   # one answer per question, so that a bug cannot make it loop forever
        exam = submit_answer(exam, correct(by_id[current_form_id(exam)], **changes))
    return exam


# ---------------------------------------------------------------------------
# Starting exams, and the limit of a topic
# ---------------------------------------------------------------------------


def test_new_session_is_empty():
    """A new session has shown no form and started no exam."""
    session = Session()
    assert session.shown == ()
    assert session.exams_by_topic == {}


def test_start_exam_counts_forms_and_exam_at_once():
    """Starting an exam already counts its forms as shown and the exam as taken, before any answer."""
    session, exam = start()
    assert len(exam.form_ids) == 3
    assert exam.topic == "שלמים"
    assert exam.answers == ()
    assert session.shown == exam.form_ids
    assert session.exams_by_topic == {"שלמים": 1}


def test_start_exam_keeps_the_old_session():
    """start_exam returns a new session and leaves the one it got as it was."""
    old = Session()
    start(old)
    assert old == Session()


def test_second_exam_has_other_forms():
    """The forms of the first exam are not chosen again in the second one."""
    session, first = start()
    session, second = start(session)
    assert not set(first.form_ids) & set(second.form_ids)
    assert session.shown == first.form_ids + second.form_ids
    assert session.exams_by_topic == {"שלמים": 2}


def test_topic_stops_after_its_exams():
    """After exams_per_session exams, no more exams can start in the topic."""
    session, _exam = start()
    assert can_start_exam(session, SMALL)
    session, _exam = start(session)
    assert not can_start_exam(session, SMALL)
    with pytest.raises(ExamLimitError, match='בנושא "שלמים" כבר התחילו 2 מבחנים'):
        start(session)


def test_topics_are_counted_apart_with_one_list_of_shown_forms():
    """Each topic has its own count of exams, and the forms shown in every topic are in one list."""
    other_forms = tuple(make_form(number, topic="פ״נ") for number in range(10, 20))
    other = replace(SMALL, topic="פ״נ")
    session, first = start()
    session, second = start(session, FORMS + other_forms, blueprint=other)
    assert session.exams_by_topic == {"שלמים": 1, "פ״נ": 1}
    assert session.shown == first.form_ids + second.form_ids
    assert can_start_exam(session, SMALL)


def test_restart_topic_lets_the_topic_start_again():
    """After the last exam of a topic, restart_topic lets it start again, and its forms may come back."""
    session, first = start()
    session, _second = start(session)
    session = restart_topic(session, "שלמים", FORMS)
    assert session == Session()
    assert can_start_exam(session, SMALL)
    session, again = start(session)
    assert session.exams_by_topic == {"שלמים": 1}
    assert again.form_ids == first.form_ids   # the same seed and the same pool: the same forms again


def test_restart_topic_keeps_the_other_topics():
    """restart_topic forgets only its own topic: the other topic keeps its count and its shown forms."""
    other_forms = tuple(make_form(number, topic="פ״נ") for number in range(10, 20))
    other = replace(SMALL, topic="פ״נ")
    session, first = start()
    session, second = start(session, FORMS + other_forms, blueprint=other)
    session = restart_topic(session, "שלמים", FORMS + other_forms)
    assert session.exams_by_topic == {"פ״נ": 1}
    assert session.shown == second.form_ids
    assert not set(first.form_ids) & set(session.shown)


def test_restart_topic_keeps_the_old_session():
    """restart_topic returns a new session and leaves the one it got as it was."""
    old, _exam = start()
    copy = Session(shown=old.shown, exams_by_topic=dict(old.exams_by_topic))
    restart_topic(old, "שלמים", FORMS)
    assert old == copy


def test_star_forms_are_found_from_the_rules():
    """start_exam finds the ★ forms itself: a blueprint that needs 3 ★ forms gets the forms with ★ rules."""
    stars = tuple(make_form(number, root=f"ס{number}ר") for number in range(10, 13))
    star_rule = Rule(id="T0", text="שיכול", kind=RuleKind.PHENOMENON, part="פ'",
                     root_position="פ'", letters=("ס",), star=True)
    needs_stars = replace(SMALL, min_star_forms=3)
    _session, exam = start(forms=FORMS + stars, rules=(star_rule,), blueprint=needs_stars)
    assert set(exam.form_ids) == {"V10", "V11", "V12"}


# ---------------------------------------------------------------------------
# Answering the questions
# ---------------------------------------------------------------------------


def test_questions_come_in_order():
    """The current question is the first one not answered yet."""
    _session, exam = start()
    assert current_form_id(exam) == exam.form_ids[0]
    exam = submit_answer(exam, correct(FORMS[0]))
    assert current_form_id(exam) == exam.form_ids[1]


def test_submit_answer_keeps_the_old_exam():
    """submit_answer returns a new exam and leaves the one it got as it was."""
    _session, exam = start()
    submit_answer(exam, correct(FORMS[0]))
    assert exam.answers == ()


def test_exam_is_finished_after_the_last_answer():
    """An exam is finished only when every question was answered."""
    _session, exam = start()
    assert not is_finished(exam)
    exam = answer_all(exam, FORMS)
    assert is_finished(exam)
    assert len(exam.answers) == 3


def test_finished_exam_takes_no_more_answers():
    """A finished exam has no current question, and another answer is an error."""
    _session, exam = start()
    exam = answer_all(exam, FORMS)
    with pytest.raises(ExamError, match="המבחן הסתיים"):
        current_form_id(exam)
    with pytest.raises(ExamError, match="המבחן הסתיים"):
        submit_answer(exam, correct(FORMS[0]))


# ---------------------------------------------------------------------------
# The final score and the end message
# ---------------------------------------------------------------------------


def test_every_answer_correct_scores_100():
    """Every field of every question correct: 100."""
    _session, exam = start()
    assert final_score(answer_all(exam, FORMS), FORMS) == 100


def test_score_is_a_share_of_the_maximum():
    """One wrong field in each of 3 questions: 22.5 points out of 30, which is 75."""
    _session, exam = start()
    assert final_score(answer_all(exam, FORMS, binyan="פיעל"), FORMS) == 75


def test_score_of_an_unfinished_exam_is_an_error():
    """An exam that is not finished has no final score."""
    _session, exam = start()
    with pytest.raises(ExamError, match="לא הסתיים"):
        final_score(exam, FORMS)


@pytest.mark.parametrize("score, from_score", [
    (0, 0), (37.5, 0), (40, 40), (74.5, 60), (75, 75), (100, 90),
])
def test_end_message_is_the_highest_range_reached(score, from_score):
    """The message of the highest range whose starting score the score reached, also for 74.5."""
    assert end_message(score, MESSAGES).from_score == from_score


def test_end_message_does_not_need_sorted_messages():
    """The messages may come in any order."""
    assert end_message(65, tuple(reversed(MESSAGES))).from_score == 60


# ---------------------------------------------------------------------------
# Saving the state between requests
# ---------------------------------------------------------------------------


def test_session_survives_json():
    """A session turned into JSON and back is the same session."""
    session, _exam = start()
    text = json.dumps(session_to_dict(session), ensure_ascii=False)
    assert session_from_dict(json.loads(text)) == session


def test_exam_survives_json():
    """An exam with answers, turned into JSON and back, is the same exam."""
    _session, exam = start()
    exam = submit_answer(exam, correct(FORMS[0], root=("א", "ב", "ג", "ד")))
    text = json.dumps(exam_to_dict(exam), ensure_ascii=False)
    assert exam_from_dict(json.loads(text)) == exam


# ---------------------------------------------------------------------------
# The real content of "שלמים"
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def real():
    """The real content and the blueprint of "שלמים", read once for all the tests below."""
    return load_data(), load_blueprint("shlemim")


def test_real_sessions(real):
    """For 20 seeds, a whole session of real exams: 3 exams of 10 forms, no form twice, then no fourth exam."""
    content, blueprint = real
    for seed in range(20):
        session, rng = Session(), random.Random(seed)
        for _ in range(blueprint.exams_per_session):
            session, exam = start_exam(session, content.forms, content.rules, blueprint, rng)
            assert len(exam.form_ids) == blueprint.total_questions
        assert len(set(session.shown)) == len(session.shown) == 30
        assert not can_start_exam(session, blueprint)
        with pytest.raises(ExamLimitError):
            start_exam(session, content.forms, content.rules, blueprint, rng)


def test_real_exam_from_start_to_end(real):
    """A real exam answered with one wrong field in every question: 75, and the message from 75."""
    content, blueprint = real
    _session, exam = start_exam(Session(), content.forms, content.rules, blueprint, random.Random(1))
    exam = answer_all(exam, content.forms, root=("א", "ב", "ג"))
    score = final_score(exam, content.forms)
    assert score == 75
    assert end_message(score, content.messages).from_score == 75
