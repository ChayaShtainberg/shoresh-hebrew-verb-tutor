"""The Shoresh website, built with Flask: the entry screen, the exam's questions and cards, and its end.

Run from the project root:
    flask --app app run --debug

The content and the topics are read once, when the app is created. SECRET_KEY comes from the environment:
`flask run` reads it from the .env file (with python-dotenv), and on Render it is set in the settings.
On Render the site runs with gunicorn ("app:create_app()"), and SECURE_COOKIES=1 is set there too: the browser then
sends the session cookie only over HTTPS. On the computer (http://127.0.0.1) and in the tests it is not set.

The exam is kept in Flask's session (a signed cookie), as the plain dicts of shoresh.exam:
- "session": the forms shown so far and the exams started in each topic, for every topic together;
- "exam": the exam in progress, with the answers given so far;
- "blueprint": the topic of that exam, as the name of its blueprint file (e.g. "shlemim");
- "fresh": the number of the question answered just now, until its card is shown once (for the small confetti);
- "reached": the highest question of the exam that was opened, for the list "שאלות קודמות" and for the place
  where the exam goes on;
- "number": the number of the exam in the session (1, 2, 3...), which is part of every address of the exam;
- "ended": True once the end screen of the exam was shown (for the big confetti, only the first time).

Every question and every card has its own address, with the number of the exam (/exam/2/question/4,
/exam/2/card/4), so a refresh shows the same page and the browser's "back" works inside the exam. The pages of the
exam are sent with "Cache-Control: no-store": the browser does not keep them, and "back" always asks the server.
A question already answered is shown locked, with the answer given.

"The current place" is where the student stopped: the highest question that was opened ("reached"), or its card
once it was answered, or the end once the exam is finished. The address of a question or a card that the exam has
not reached yet leads there, without a word. An address of an earlier exam leads there too, with a message, once
(flash). A site cannot stop "back", but this way it never shows an earlier exam.
"""

import os
import random
from dataclasses import dataclass

from flask import Flask, abort, flash, redirect, render_template, request, url_for
from flask import session as cookie

from shoresh.answers import (
    CHOICES,
    LETTERS_ONLY_MESSAGE,
    MISSING_FIELDS_MESSAGE,
    SHORT_ROOT_MESSAGE,
    InputError,
    combination_messages,
    person_only_pairs,
    read_answer,
)
from shoresh.card import Card, build_card, split_sentence
from shoresh.exam import (
    Exam,
    Session,
    can_start_exam,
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
from shoresh.grading import POINTS_PER_FIELD, Answer, grade, root_text
from shoresh.hebrew import HEBREW_LETTERS
from shoresh.loader import BLUEPRINTS_DIR, load_blueprint, load_data, load_topics
from shoresh.models import Blueprint, CategoryColor, Form, Topic, TopicList

# Shown when SECRET_KEY is missing: the app does not start without it.
MISSING_KEY_MESSAGE = ("חסר המפתח SECRET_KEY. יש ליצור בתיקיית הפרויקט קובץ .env לפי הקובץ .env.example, "
                       "ולהפעיל את האתר מחדש.")

# From this score up, the end screen shows the big confetti.
CONFETTI_SCORE = 60

# Shown once at the current place, after "back" (or a saved address) led to a page of an earlier exam.
OLD_EXAM_MESSAGE = "המבחן הקודם הסתיים. המבחן הנוכחי ממשיך כאן."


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


@dataclass(frozen=True)
class QuestionRow:
    """One row of the list "שאלות קודמות": the number of a question, its form, and its score if it was answered."""
    number: int
    word: str                    # the form, voweled
    score: float | None          # None for the current question, not answered yet
    max_score: float | None


@dataclass(frozen=True)
class WayBack:
    """The way from an earlier page of the exam to the current place: the number of the question where the exam
    goes on (None once it is finished, when the way leads to the end), the address, and the text of the button."""
    number: int | None
    url: str
    text: str


@dataclass(frozen=True)
class ReviewItem:
    """One card on the page of all the cards: the number of its question, and the card."""
    number: int
    card: Card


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
    """What the question screen's JavaScript needs: the letters of the root, the messages, the combinations, and
    the combinations that mark only the person field."""
    return {
        "letters": "".join(HEBREW_LETTERS),
        "messages": {"letters": LETTERS_ONLY_MESSAGE, "short": SHORT_ROOT_MESSAGE, "missing": MISSING_FIELDS_MESSAGE},
        "combinations": combination_messages(),
        "personOnly": person_only_pairs(),
    }


def answer_values(answer: Answer) -> dict:
    """An answer as the values of the question's fields: the root with dashes, and the three lists."""
    return {"root": root_text(answer.root), "binyan": answer.binyan, "tense": answer.tense, "person": answer.person}


def create_app(test_config: dict | None = None) -> Flask:
    """Create the app: its settings, the content, the topics, and its pages. Tests pass their own settings."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
    # Only where SECURE_COOKIES is "1" (on Render): the session cookie is sent over HTTPS only.
    app.config["SESSION_COOKIE_SECURE"] = os.environ.get("SECURE_COOKIES") == "1"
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

    def card_of(exam: Exam, question: int) -> Card:
        """The card of an answered question of the exam (numbered from 1)."""
        form = find_form(exam.form_ids[question - 1])
        return build_card(form, grade(form, exam.answers[question - 1]), app.config["CONTENT"].rules)

    def previous_rows(exam: Exam) -> tuple[QuestionRow, ...]:
        """The rows of "שאלות קודמות": every question from the first to the last one that was answered or opened.
        The list starts on the card of question 1, with question 1 alone; a question is added once it is opened,
        and stays. Empty before the first answer."""
        if not exam.answers:
            return ()
        last = max(len(exam.answers), cookie.get("reached", 1))
        rows = []
        for question in range(1, last + 1):
            form = find_form(exam.form_ids[question - 1])
            if question <= len(exam.answers):
                result = grade(form, exam.answers[question - 1])
                rows.append(QuestionRow(question, form.voweled, result.total, POINTS_PER_FIELD * len(result.fields)))
            else:
                rows.append(QuestionRow(question, form.voweled, None, None))
        return tuple(rows)

    def check_number(exam: Exam, question: int) -> None:
        """A number that is not a question of the exam (0, 11) is not found."""
        if not 1 <= question <= len(exam.form_ids):
            abort(404)

    def exam_number() -> int:
        """The number of the exam in progress in the session (1 for the first exam)."""
        return cookie.get("number", 1)

    def place_number(exam: Exam) -> int:
        """The question where the exam goes on: the highest one that was opened."""
        return max(cookie.get("reached", 1), len(exam.answers))

    def place_url(exam: Exam) -> str:
        """The address of the current place: the end once the exam is finished, the card of the highest question
        opened once it was answered, and otherwise that question."""
        if is_finished(exam):
            return url_for("exam_end", exam_no=exam_number())
        place = place_number(exam)
        if place <= len(exam.answers):
            return url_for("exam_card", exam_no=exam_number(), number=place)
        return url_for("question", exam_no=exam_number(), number=place)

    def way_back(exam: Exam) -> WayBack:
        """The way from an earlier page to the current place, or to the end once the exam is finished."""
        if is_finished(exam):
            return WayBack(None, place_url(exam), "לסיום המבחן ←")
        place = place_number(exam)
        return WayBack(place, place_url(exam), f"חזרה לשאלה {place} ←")

    def open_exam(exam_no: int) -> Exam:
        """The exam in progress, for a page of exam number `exam_no`. Without an exam, the page leads to the entry
        screen. A page of an earlier exam leads to the current place, with a message; a number that no exam had
        yet is not found."""
        exam = saved_exam()
        if exam is None:
            abort(redirect(url_for("index")))
        if exam_no < exam_number():
            flash(OLD_EXAM_MESSAGE)
            abort(redirect(place_url(exam)))
        if exam_no > exam_number():
            abort(404)
        return exam

    @app.after_request
    def no_store(response):
        """The pages of the exam are not kept by the browser, so that "back" always asks the server."""
        if request.path.startswith("/exam"):
            response.headers["Cache-Control"] = "no-store"
        return response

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
        cookie.pop("fresh", None)
        cookie.pop("ended", None)
        cookie["reached"] = 1
        cookie["number"] = cookie.get("number", 0) + 1
        return redirect(url_for("question", exam_no=cookie["number"], number=1))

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

    def show_question(exam: Exam, question: int, error: str | None = None, values=None, status: int = 200):
        """The question screen of one question: open, with a message and the values sent, if any; or locked, with
        the answer given, when it was already answered. Opening the current question adds it to "שאלות קודמות".
        A locked question that is not the current place also shows the way back to it (`back`)."""
        form = find_form(exam.form_ids[question - 1])
        locked = question <= len(exam.answers)
        back = None
        if locked:
            values = answer_values(exam.answers[question - 1])
            if is_finished(exam) or question != place_number(exam):
                back = way_back(exam)
        else:
            cookie["reached"] = question
        page = render_template(
            "question.html", topic=exam_topic(), form=form, sentence=split_sentence(form.context, form.voweled),
            number=question, total=len(exam.form_ids), choices=CHOICES, locked=locked, back=back,
            rows=previous_rows(exam), exam_no=exam_number(), data=question_data(), error=error, values=values or {})
        return page, status

    @app.route("/exam/question")
    def question_now():
        """The current question of the exam, or the end when every question was answered."""
        exam = saved_exam()
        if exam is None:
            return redirect(url_for("index"))
        if is_finished(exam):
            return redirect(url_for("exam_end", exam_no=exam_number()))
        return redirect(url_for("question", exam_no=exam_number(), number=len(exam.answers) + 1))

    @app.route("/exam/<int:exam_no>/question/<int:number>", methods=["GET", "POST"])
    def question(exam_no: int, number: int):
        """Show a question (GET), or take the answer to the current question and go to its card (POST)."""
        exam = open_exam(exam_no)
        check_number(exam, number)
        answered = len(exam.answers)
        if request.method == "GET":
            if number > answered + 1:
                return redirect(place_url(exam))
            return show_question(exam, number)
        # An answer to a question already answered (after "back", or sent twice) is not taken, nor one to a
        # question that the exam has not reached yet.
        if number != answered + 1:
            return redirect(url_for("exam_card", exam_no=exam_no, number=number) if number <= answered
                            else place_url(exam))
        try:
            answer = read_answer(request.form)
        except InputError as error:
            return show_question(exam, number, str(error), request.form, status=400)
        cookie["exam"] = exam_to_dict(submit_answer(exam, answer))
        cookie["fresh"] = number
        return redirect(url_for("exam_card", exam_no=exam_no, number=number))

    @app.route("/exam/card")
    def card_now():
        """The card of the question answered last, or the first question when none was answered."""
        exam = saved_exam()
        if exam is None:
            return redirect(url_for("index"))
        if not exam.answers:
            return redirect(url_for("question_now"))
        return redirect(url_for("exam_card", exam_no=exam_number(), number=len(exam.answers)))

    @app.route("/exam/<int:exam_no>/card/<int:number>")
    def exam_card(exam_no: int, number: int):
        """The card of an answered question, with the way on. The card of the question answered last leads to the
        next question (or to the end); an earlier card says so, and leads back to the current place."""
        exam = open_exam(exam_no)
        check_number(exam, number)
        answered = len(exam.answers)
        if number > answered:
            return redirect(place_url(exam))
        card = card_of(exam, number)
        fresh = cookie.pop("fresh", None) == number
        return render_template("exam_card.html", card=card, topic=exam_topic(), number=number,
                               total=len(exam.form_ids), finished=is_finished(exam), latest=number == answered,
                               next_number=answered + 1, back=way_back(exam), rows=previous_rows(exam),
                               exam_no=exam_no, perfect=fresh and card.score == card.max_score)

    @app.route("/exam/<int:exam_no>/cards")
    def review(exam_no: int):
        """All the cards of the exam, one under the other. Only after the exam is finished."""
        exam = open_exam(exam_no)
        if not is_finished(exam):
            return redirect(place_url(exam))
        items = tuple(ReviewItem(question, card_of(exam, question)) for question in range(1, len(exam.form_ids) + 1))
        return render_template("review.html", topic=exam_topic(), items=items, exam_no=exam_no)

    @app.route("/exam/<int:exam_no>/end")
    def exam_end(exam_no: int):
        """The end screen: the score out of 100, its message, and the ways on. After the topic's last exam
        it also offers a new round in the topic. The big confetti comes only the first time it is shown."""
        exam = open_exam(exam_no)
        if not is_finished(exam):
            return redirect(place_url(exam))
        content = app.config["CONTENT"]
        score = round(final_score(exam, content.forms), 1)
        blueprint = cookie.get("blueprint", "")
        topic, plan = find_plan(blueprint)
        last = not can_start_exam(saved_session(), plan)
        first_time = not cookie.get("ended", False)
        cookie["ended"] = True
        return render_template("end.html", topic=topic, blueprint=blueprint, score=score, exam_no=exam_no,
                               total=len(exam.form_ids), message=end_message(score, content.messages).text,
                               confetti=first_time and score >= CONFETTI_SCORE,
                               limit=limit_message(plan.exams_per_session) if last else None)

    @app.route("/thanks")
    def thanks():
        """The page after "סיום": thanks, and the way back to the entry screen."""
        return render_template("thanks.html")

    return app
