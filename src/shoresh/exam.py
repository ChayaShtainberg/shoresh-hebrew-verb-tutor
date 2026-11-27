"""Run the exams of one session: start an exam, answer its questions one by one, and finish it.

The state is kept as plain data (ids, strings, numbers, lists and dicts), so that the interface
can save it between requests (Flask's session, Milestone 5). The forms and the rules themselves
are not kept: they are found again by id in the content.

A session remembers two things, for every topic together:
- the ids of every form shown in the session, so that no form comes back in a later exam;
- how many exams were started in each topic, so that a topic stops after exams_per_session exams.
Both are updated when an exam starts, not when it ends: an exam that the student leaves in the
middle still counts, and its forms are not shown again.
A topic that reached its last exam can start again (restart_topic): only that topic is forgotten.
"""

import random
from dataclasses import dataclass, field, replace

from shoresh.grading import POINTS_PER_FIELD, Answer, Grade, grade
from shoresh.loader import to_jsonable
from shoresh.matching import star_form_ids
from shoresh.models import Blueprint, EndMessage, Form, Rule
from shoresh.selection import select_forms


class ExamError(Exception):
    """An exam was used in a way the interface does not allow. A bug, never shown to students."""


class ExamLimitError(ExamError):
    """An exam was started in a topic that already had all its exams in this session."""


@dataclass(frozen=True)
class Session:
    """What one student's session remembers across exams, in every topic."""
    shown: tuple[str, ...] = ()                                    # ids of the forms shown so far
    exams_by_topic: dict[str, int] = field(default_factory=dict)   # topic -> exams started


@dataclass(frozen=True)
class Exam:
    """One exam: its topic, its forms in the order of the questions, and the answers given so far."""
    topic: str
    form_ids: tuple[str, ...]
    answers: tuple[Answer, ...] = ()


# ---------------------------------------------------------------------------
# Starting an exam
# ---------------------------------------------------------------------------

def exams_taken(session: Session, topic: str) -> int:
    """How many exams of the topic were started in this session."""
    return session.exams_by_topic.get(topic, 0)


def can_start_exam(session: Session, blueprint: Blueprint) -> bool:
    """True if the session may start another exam in the blueprint's topic."""
    return exams_taken(session, blueprint.topic) < blueprint.exams_per_session


def start_exam(session: Session, forms: tuple[Form, ...], rules: tuple[Rule, ...],
               blueprint: Blueprint, rng: random.Random) -> tuple[Session, Exam]:
    """Choose the forms of a new exam, and count them as shown and the exam as taken."""
    if not can_start_exam(session, blueprint):
        raise ExamLimitError(f'בנושא "{blueprint.topic}" כבר התחילו {exams_taken(session, blueprint.topic)} '
                             f"מבחנים בסשן, וזה המספר המרבי")
    star_ids = star_form_ids(forms, rules)
    chosen = select_forms(forms, blueprint, session.shown, star_ids, rng)
    form_ids = tuple(form.id for form in chosen)
    new_session = Session(
        shown=session.shown + form_ids,
        exams_by_topic={**session.exams_by_topic, blueprint.topic: exams_taken(session, blueprint.topic) + 1},
    )
    return new_session, Exam(topic=blueprint.topic, form_ids=form_ids)


def restart_topic(session: Session, topic: str, forms: tuple[Form, ...]) -> Session:
    """The session as if the topic had never been studied: its exams are not counted, and its forms may come back.

    The other topics are kept as they were: their exams are still counted, and their forms are still not shown again.
    """
    topic_ids = {form.id for form in forms if form.topic == topic}
    return Session(
        shown=tuple(form_id for form_id in session.shown if form_id not in topic_ids),
        exams_by_topic={name: count for name, count in session.exams_by_topic.items() if name != topic},
    )


# ---------------------------------------------------------------------------
# Answering the questions
# ---------------------------------------------------------------------------

def is_finished(exam: Exam) -> bool:
    """True when every question of the exam was answered."""
    return len(exam.answers) == len(exam.form_ids)


def current_form_id(exam: Exam) -> str:
    """The id of the form of the question to answer now."""
    if is_finished(exam):
        raise ExamError("המבחן הסתיים, ואין שאלה נוכחית")
    return exam.form_ids[len(exam.answers)]


def submit_answer(exam: Exam, answer: Answer) -> Exam:
    """The exam after the answer to its current question."""
    if is_finished(exam):
        raise ExamError("המבחן הסתיים, ואי אפשר להוסיף תשובה")
    return replace(exam, answers=exam.answers + (answer,))


# ---------------------------------------------------------------------------
# Finishing an exam
# ---------------------------------------------------------------------------

def exam_grades(exam: Exam, forms: tuple[Form, ...]) -> tuple[Grade, ...]:
    """The grade of every question answered so far, in order."""
    by_id = {form.id: form for form in forms}
    return tuple(grade(by_id[form_id], answer) for form_id, answer in zip(exam.form_ids, exam.answers))


def final_score(exam: Exam, forms: tuple[Form, ...]) -> float:
    """The score of a finished exam, out of 100: the points of all its questions as a share of their maximum."""
    if not is_finished(exam):
        raise ExamError("אי אפשר לחשב ציון למבחן שלא הסתיים")
    grades = exam_grades(exam, forms)
    points = sum(result.total for result in grades)
    maximum = sum(POINTS_PER_FIELD * len(result.fields) for result in grades)
    return 100 * points / maximum


def end_message(score: float, messages: tuple[EndMessage, ...]) -> EndMessage:
    """The message of the highest range that the score reached (works for any score, like 74.5)."""
    reached = [message for message in messages if message.from_score <= score]
    return max(reached, key=lambda message: message.from_score)


# ---------------------------------------------------------------------------
# Saving the state between requests
# ---------------------------------------------------------------------------

def session_to_dict(session: Session) -> dict:
    """The session as plain lists and dicts, ready for JSON."""
    return to_jsonable(session)


def session_from_dict(data: dict) -> Session:
    """Build a Session from the dict that session_to_dict made."""
    return Session(shown=tuple(data["shown"]), exams_by_topic=dict(data["exams_by_topic"]))


def exam_to_dict(exam: Exam) -> dict:
    """The exam as plain lists and dicts, ready for JSON."""
    return to_jsonable(exam)


def exam_from_dict(data: dict) -> Exam:
    """Build an Exam from the dict that exam_to_dict made."""
    return Exam(
        topic=data["topic"],
        form_ids=tuple(data["form_ids"]),
        answers=tuple(Answer(tuple(item["root"]), item["binyan"], item["tense"], item["person"])
                      for item in data["answers"]),
    )
