"""The Shoresh website, built with Flask: the entry screen, the exam's questions and cards, and its end.

Run from the project root:
    flask --app app run --debug

The content and the topics are read once, when the app is created. SECRET_KEY comes from the environment:
`flask run` reads it from the .env file (with python-dotenv), and on Render it is set in the settings.

The exam is kept in Flask's session (a signed cookie), as the plain dicts of shoresh.exam:
- "session": the forms shown so far and the exams started in each topic, for every topic together;
- "exam": the exam in progress, with the answers given so far;
- "blueprint": the topic of that exam, as the name of its blueprint file (e.g. "shlemim").
"""

import os
import random
from dataclasses import dataclass

from flask import Flask, abort, redirect, render_template, request, url_for
from flask import session as cookie

from shoresh.answers import (
    CHOICES,
    LETTERS_ONLY_MESSAGE,
    MISSING_FIELDS_MESSAGE,
    SHORT_ROOT_MESSAGE,
    InputError,
    combination_messages,
    read_answer,
)
from shoresh.card import build_card, split_sentence
from shoresh.exam import (
    Exam,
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
from shoresh.grading import grade
from shoresh.hebrew import HEBREW_LETTERS
from shoresh.loader import BLUEPRINTS_DIR, load_blueprint, load_data, load_topics
from shoresh.models import Blueprint, CategoryColor, Form, Topic, TopicList

# Shown when SECRET_KEY is missing: the app does not start without it.
MISSING_KEY_MESSAGE = ("חסר המפתח SECRET_KEY. יש ליצור בתיקיית הפרויקט קובץ .env לפי הקובץ .env.example, "
                       "ולהפעיל את האתר מחדש.")

# From this score up, the end screen shows the big confetti.
CONFETTI_SCORE = 60


def limit_message(exams: int) -> str:
    """The message after the last exam of a topic in the session, with the number of its exams."""
    return (f"סיימת את {exams} המבחנים שיש כרגע בנושא הזה. אפשר להתחיל בו סבב חדש, "
            "אבל ייתכן שיחזרו שאלות מהמבחנים הקודמים. השאלות בשאר הנושאים לא ישתנו.")


@dataclass(frozen=True)
class Category:
    """One category of the topic list on the entry screen: its name, its colors and its topics."""
    name: str
    color: CategoryColor
    topics: tuple[Topic, ...]


def topic_categories(topic_list: TopicList) -> tuple[Category, ...]:
    """The topics grouped by category, in their order. The first category gets the first color, and so on."""
    names = []
    for topic in topic_list.topics:
        if topic.category not in names:
            names.append(topic.category)
    return tuple(Category(name, topic_list.colors[number],
                          tuple(topic for topic in topic_list.topics if topic.category == name))
                 for number, name in enumerate(names))


def number(value: float) -> str:
    """A score without a needless ".0": 10.0 -> "10", 7.5 -> "7.5"."""
    return f"{value:g}"


def question_data() -> dict:
    """What the question screen's JavaScript needs: the letters of the root, the messages and the combinations."""
    return {
        "letters": "".join(HEBREW_LETTERS),
        "messages": {"letters": LETTERS_ONLY_MESSAGE, "short": SHORT_ROOT_MESSAGE, "missing": MISSING_FIELDS_MESSAGE},
        "combinations": combination_messages(),
    }


def create_app(test_config: dict | None = None) -> Flask:
    """Create the app: its settings, the content, the topics, and its pages. Tests pass their own settings."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
    app.config["BLUEPRINTS_DIR"] = BLUEPRINTS_DIR
    app.config["SEED"] = None           # None: a different exam every time. Tests set a number.
    if test_config:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError(MISSING_KEY_MESSAGE)
    app.config["CONTENT"] = load_data()
    if "TOPICS" not in app.config:      # tests may pass topics of their own
        app.config["TOPICS"] = load_topics()
    app.add_template_filter(number)

    def find_topic(blueprint: str) -> Topic | None:
        """The topic whose blueprint file has this name, or None."""
        return next((topic for topic in app.config["TOPICS"].topics if topic.blueprint == blueprint), None)

    def find_form(form_id: str) -> Form | None:
        """The form with this id, or None."""
        return next((form for form in app.config["CONTENT"].forms if form.id == form_id), None)

    def saved_session() -> Session:
        """The student's session from the cookie, or a new one."""
        return session_from_dict(cookie["session"]) if "session" in cookie else Session()

    def saved_exam() -> Exam | None:
        """The exam in progress from the cookie, or None when no exam was started."""
        return exam_from_dict(cookie["exam"]) if "exam" in cookie else None

    def exam_topic() -> Topic | None:
        """The topic of the exam in progress, as the entry screen names it."""
        return find_topic(cookie.get("blueprint", ""))

    @app.route("/")
    def index():
        """The entry screen: a short explanation, and the list of topics that opens."""
        return render_template("index.html", categories=topic_categories(app.config["TOPICS"]))

    def find_plan(blueprint: str) -> tuple[Topic, Blueprint]:
        """The topic and the blueprint of this blueprint file. A name that is not a topic's is a 404."""
        topic = find_topic(blueprint)
        if topic is None or not (app.config["BLUEPRINTS_DIR"] / f"{blueprint}.json").exists():
            abort(404)
        return topic, load_blueprint(blueprint, app.config["BLUEPRINTS_DIR"])

    def begin_exam(blueprint: str, plan: Blueprint, student: Session):
        """Start an exam in the topic, save it in the cookie, and go to its first question."""
        content = app.config["CONTENT"]
        student, exam = start_exam(student, content.forms, content.rules, plan, random.Random(app.config["SEED"]))
        cookie["session"] = session_to_dict(student)
        cookie["exam"] = exam_to_dict(exam)
        cookie["blueprint"] = blueprint
        return redirect(url_for("question"))

    @app.route("/start/<blueprint>", methods=["POST"])
    def start(blueprint: str):
        """Start an exam in a topic, or explain that the topic has no exams left and offer a new round."""
        topic, plan = find_plan(blueprint)
        student = saved_session()
        if not can_start_exam(student, plan):
            return render_template("limit.html", topic=topic, message=limit_message(plan.exams_per_session))
        return begin_exam(blueprint, plan, student)

    @app.route("/restart/<blueprint>", methods=["POST"])
    def restart(blueprint: str):
        """A new round in a topic: forget its exams and its forms (only this topic's), and start an exam."""
        _topic, plan = find_plan(blueprint)
        student = restart_topic(saved_session(), plan.topic, app.config["CONTENT"].forms)
        return begin_exam(blueprint, plan, student)

    def show_question(exam: Exam, error: str | None = None, values=None, status: int = 200):
        """The question screen of the exam's current question, with a message and the values sent, if any."""
        form = find_form(current_form_id(exam))
        page = render_template(
            "question.html", topic=exam_topic(), form=form, sentence=split_sentence(form.context, form.voweled),
            number=len(exam.answers) + 1, total=len(exam.form_ids), choices=CHOICES,
            data=question_data(), error=error, values=values or {})
        return page, status

    @app.route("/exam/question", methods=["GET", "POST"])
    def question():
        """Show the current question (GET), or take its answer and go to the card (POST)."""
        exam = saved_exam()
        if exam is None:
            return redirect(url_for("index"))
        if request.method == "GET":
            if is_finished(exam):
                return redirect(url_for("exam_end"))
            return show_question(exam)
        # An answer to a question that was already answered (after "back", or sent twice) is not taken.
        if is_finished(exam) or request.form.get("question") != str(len(exam.answers) + 1):
            return redirect(url_for("exam_card") if exam.answers else url_for("question"))
        try:
            answer = read_answer(request.form)
        except InputError as error:
            return show_question(exam, str(error), request.form, status=400)
        cookie["exam"] = exam_to_dict(submit_answer(exam, answer))
        return redirect(url_for("exam_card"))

    @app.route("/exam/card")
    def exam_card():
        """The card of the question answered last, with the way to the next question or to the end."""
        exam = saved_exam()
        if exam is None:
            return redirect(url_for("index"))
        if not exam.answers:
            return redirect(url_for("question"))
        content = app.config["CONTENT"]
        form = find_form(exam.form_ids[len(exam.answers) - 1])
        card = build_card(form, grade(form, exam.answers[-1]), content.rules)
        return render_template("exam_card.html", card=card, topic=exam_topic(), number=len(exam.answers),
                               total=len(exam.form_ids), finished=is_finished(exam),
                               perfect=card.score == card.max_score)

    @app.route("/exam/end")
    def exam_end():
        """The end screen: the score out of 100, its message, and the ways on. After the topic's last exam
        it also offers a new round in the topic."""
        exam = saved_exam()
        if exam is None:
            return redirect(url_for("index"))
        if not is_finished(exam):
            return redirect(url_for("question"))
        content = app.config["CONTENT"]
        score = round(final_score(exam, content.forms), 1)
        blueprint = cookie.get("blueprint", "")
        topic, plan = find_plan(blueprint)
        last = not can_start_exam(saved_session(), plan)
        return render_template("end.html", topic=topic, blueprint=blueprint, score=score,
                               message=end_message(score, content.messages).text,
                               confetti=score >= CONFETTI_SCORE,
                               limit=limit_message(plan.exams_per_session) if last else None)

    @app.route("/thanks")
    def thanks():
        """The page after "סיום": thanks, and the way back to the entry screen."""
        return render_template("thanks.html")

    return app
