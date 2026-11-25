"""The Shoresh website, built with Flask: the entry screen, the exam's questions and cards, and a prototype of the card.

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
    exam_from_dict,
    exam_to_dict,
    is_finished,
    session_from_dict,
    session_to_dict,
    start_exam,
    submit_answer,
)
from shoresh.grading import Answer, grade
from shoresh.hebrew import HEBREW_LETTERS
from shoresh.loader import BLUEPRINTS_DIR, load_blueprint, load_data, load_topics
from shoresh.models import BINYANIM, CategoryColor, Form, Topic, TopicList

# Shown when SECRET_KEY is missing: the app does not start without it.
MISSING_KEY_MESSAGE = ("חסר המפתח SECRET_KEY. יש ליצור בתיקיית הפרויקט קובץ .env לפי הקובץ .env.example, "
                       "ולהפעיל את האתר מחדש.")

# Shown instead of a new exam, after the last exam of a topic in the session.
LIMIT_MESSAGE = "סיימת את כל המבחנים בנושא הזה. כדי להיבחן בו שוב, יש לסגור את הדפדפן ולפתוח את האתר מחדש."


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


def correct_answer(form: Form) -> Answer:
    """The correct answer to the form."""
    return Answer(form.root, form.binyan, form.tense, form.person)


def demo_answer(form: Form) -> Answer:
    """An answer with two mistakes, so that the prototype shows red tags too: the root reversed, and the next binyan."""
    next_binyan = BINYANIM[(BINYANIM.index(form.binyan) + 1) % len(BINYANIM)]
    return Answer(tuple(reversed(form.root)), next_binyan, form.tense, form.person)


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

    @app.route("/start/<blueprint>", methods=["POST"])
    def start(blueprint: str):
        """Start an exam in a topic and go to its first question, or explain that the topic has no exams left."""
        topic = find_topic(blueprint)
        if topic is None or not (app.config["BLUEPRINTS_DIR"] / f"{blueprint}.json").exists():
            abort(404)
        plan = load_blueprint(blueprint, app.config["BLUEPRINTS_DIR"])
        student = saved_session()
        if not can_start_exam(student, plan):
            return render_template("limit.html", topic=topic, message=LIMIT_MESSAGE)
        content = app.config["CONTENT"]
        student, exam = start_exam(student, content.forms, content.rules, plan, random.Random(app.config["SEED"]))
        cookie["session"] = session_to_dict(student)
        cookie["exam"] = exam_to_dict(exam)
        cookie["blueprint"] = blueprint
        return redirect(url_for("question"))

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
                               total=len(exam.form_ids), finished=is_finished(exam))

    @app.route("/exam/end")
    def exam_end():
        """The end of the exam. Until task 5.5 it only says that the exam is over."""
        exam = saved_exam()
        if exam is None:
            return redirect(url_for("index"))
        if not is_finished(exam):
            return redirect(url_for("question"))
        return render_template("end.html", topic=exam_topic())

    @app.route("/cards")
    def cards():
        """The prototype's list of forms: a link to the card of every form."""
        return render_template("cards.html", forms=app.config["CONTENT"].forms)

    @app.route("/card/<form_id>")
    def card(form_id: str):
        """The card of one form, after the demo answer, or after the correct answer with ?correct=1."""
        form = find_form(form_id)
        if form is None:
            abort(404)
        correct = request.args.get("correct") == "1"
        answer = correct_answer(form) if correct else demo_answer(form)
        return render_template("card.html", card=build_card(form, grade(form, answer), app.config["CONTENT"].rules),
                               correct=correct)

    return app
