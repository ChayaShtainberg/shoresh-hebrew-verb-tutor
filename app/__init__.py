"""The Shoresh website, built with Flask: the entry screen, and a prototype of the feedback card.

Run from the project root:
    flask --app app run --debug

The content and the topics are read once, when the app is created. SECRET_KEY comes from the environment:
`flask run` reads it from the .env file (with python-dotenv), and on Render it is set in the settings.
"""

import os
from dataclasses import dataclass

from flask import Flask, abort, render_template, request

from shoresh.card import build_card
from shoresh.grading import Answer, grade
from shoresh.loader import load_data, load_topics
from shoresh.models import BINYANIM, CategoryColor, Form, Topic, TopicList

# Shown when SECRET_KEY is missing: the app does not start without it.
MISSING_KEY_MESSAGE = ("חסר המפתח SECRET_KEY. יש ליצור בתיקיית הפרויקט קובץ .env לפי הקובץ .env.example, "
                       "ולהפעיל את האתר מחדש.")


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


def create_app(test_config: dict | None = None) -> Flask:
    """Create the app: its settings, the content, the topics, and its pages. Tests pass their own settings."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
    if test_config:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError(MISSING_KEY_MESSAGE)
    app.config["CONTENT"] = load_data()
    if "TOPICS" not in app.config:      # tests may pass topics of their own
        app.config["TOPICS"] = load_topics()
    app.add_template_filter(number)

    @app.route("/")
    def index():
        """The entry screen: a short explanation, and the list of topics that opens."""
        return render_template("index.html", categories=topic_categories(app.config["TOPICS"]))

    @app.route("/start/<blueprint>", methods=["POST"])
    def start(blueprint: str):
        """Start an exam in a topic. Until task 5.3 it only shows which topic was chosen."""
        topic = next((topic for topic in app.config["TOPICS"].topics if topic.blueprint == blueprint), None)
        if topic is None:
            abort(404)
        return render_template("start.html", topic=topic)

    @app.route("/cards")
    def cards():
        """The prototype's list of forms: a link to the card of every form."""
        return render_template("cards.html", forms=app.config["CONTENT"].forms)

    @app.route("/card/<form_id>")
    def card(form_id: str):
        """The card of one form, after the demo answer, or after the correct answer with ?correct=1."""
        content = app.config["CONTENT"]
        form = next((form for form in content.forms if form.id == form_id), None)
        if form is None:
            abort(404)
        correct = request.args.get("correct") == "1"
        answer = correct_answer(form) if correct else demo_answer(form)
        return render_template("card.html", card=build_card(form, grade(form, answer), content.rules),
                               correct=correct)

    return app
