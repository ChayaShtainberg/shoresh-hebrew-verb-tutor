"""The Shoresh website, built with Flask. For now it is a prototype that shows the feedback card of a form.

Run from the project root:
    flask --app app run --debug

The content is read from data/ once, when the app is created. SECRET_KEY comes from the environment:
`flask run` reads it from the .env file (with python-dotenv), and on Render it is set in the settings.
"""

import os

from flask import Flask, abort, render_template, request

from shoresh.card import build_card
from shoresh.grading import Answer, grade
from shoresh.loader import load_data
from shoresh.models import BINYANIM, Form

# Shown when SECRET_KEY is missing: the app does not start without it.
MISSING_KEY_MESSAGE = ("חסר המפתח SECRET_KEY. יש ליצור בתיקיית הפרויקט קובץ .env לפי הקובץ .env.example, "
                       "ולהפעיל את האתר מחדש.")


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
    """Create the app: its settings, the content, and its pages. Tests pass their own settings."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
    if test_config:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError(MISSING_KEY_MESSAGE)
    app.config["CONTENT"] = load_data()
    app.add_template_filter(number)

    @app.route("/")
    def index():
        """The prototype's home page: a link to the card of every form."""
        return render_template("index.html", forms=app.config["CONTENT"].forms)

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
