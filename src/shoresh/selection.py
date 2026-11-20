"""Choose the forms of one exam.

Every exam is built anew from the forms of its topic, following the topic's blueprint:
- Only forms that were not shown yet in this session (in any topic) can be chosen.
- First one form from each binyan (min_per_binyan), then the rest of the questions.
- Caps: max_per_binyan, max_per_root, and between min_star_forms and max_star_forms forms with a ★ rule.
  One more cap keeps forms for the later exams of the session: an extra form of a binyan is not
  taken if a later exam would then have fewer than min_per_binyan forms of that binyan left.
- Variety: among the forms that may come next, the one with the fewest shared tenses,
  persons and roots with the forms already chosen. Ties are broken at random.
- When no form fits every cap, caps are dropped one at a time: first the one that keeps forms
  for later exams, then max_star_forms, then max_per_root, and max_per_binyan last.
  Covering every binyan comes before all the caps.

The forms with a ★ rule are passed in as a set of ids, because finding them needs
rule matching (task 4.3). The random choices come from an `rng` object, so that tests
can pass one with a fixed seed and always get the same exam.
"""

import random
from collections import Counter

from shoresh.models import Blueprint, Form


class SelectionError(Exception):
    """Not enough forms are left for an exam. A bug or a content problem, never shown to students."""


def penalty(form: Form, chosen: list[Form]) -> int:
    """One point for every chosen form with the same tense, one for the same person, one for the same root."""
    return sum((other.tense == form.tense) + (other.person == form.person) + (other.root == form.root)
               for other in chosen)


def keeps_forms_for_later(form: Form, chosen: list[Form], remaining: list[Form],
                          blueprint: Blueprint, exams_left: int) -> bool:
    """False if the form is an extra form of its binyan that a later exam of the session will need."""
    if sum(other.binyan == form.binyan for other in chosen) < blueprint.min_per_binyan:
        return True   # this exam needs a form of this binyan anyway
    left_after = sum(other.binyan == form.binyan for other in remaining if other is not form)
    return left_after >= exams_left * blueprint.min_per_binyan


def within_caps(form: Form, chosen: list[Form], remaining: list[Form], blueprint: Blueprint,
                star_ids: set[str], exams_left: int, dropped: int) -> bool:
    """True if choosing the form keeps every cap, except the first `dropped` caps.

    The caps, in the order they are dropped: keeping forms for later exams, max_star_forms,
    max_per_root, max_per_binyan.
    """
    caps = (
        keeps_forms_for_later(form, chosen, remaining, blueprint, exams_left),
        form.id not in star_ids
        or sum(other.id in star_ids for other in chosen) < blueprint.max_star_forms,
        sum(other.root == form.root for other in chosen) < blueprint.max_per_root,
        sum(other.binyan == form.binyan for other in chosen) < blueprint.max_per_binyan,
    )
    return all(caps[dropped:])


def candidates(pool: list[Form], chosen: list[Form], blueprint: Blueprint,
               star_ids: set[str], exams_left: int) -> list[Form]:
    """The forms that may come next: the required ones, within as many caps as possible."""
    remaining = [form for form in pool if form not in chosen]
    options = remaining

    # Star forms are required when the places left are only enough for the missing ones.
    stars_missing = blueprint.min_star_forms - sum(form.id in star_ids for form in chosen)
    if stars_missing >= blueprint.total_questions - len(chosen):
        options = [form for form in options if form.id in star_ids] or options

    # A binyan with fewer than min_per_binyan forms comes first, if any of its forms are left.
    # Of those, the binyan with the fewest forms left goes first, so it is not blocked later.
    missing = Counter(form.binyan for form in options
                      if sum(other.binyan == form.binyan for other in chosen) < blueprint.min_per_binyan)
    if missing:
        fewest = min(missing.values())
        options = [form for form in options if missing[form.binyan] == fewest]

    for dropped in range(4):
        fitting = [form for form in options
                   if within_caps(form, chosen, remaining, blueprint, star_ids, exams_left, dropped)]
        if fitting:
            return fitting
    return options   # every cap is dropped


def select_forms(forms: tuple[Form, ...], blueprint: Blueprint, shown: tuple[str, ...],
                 star_ids: set[str], rng: random.Random) -> tuple[Form, ...]:
    """Choose the forms of one exam, in a random order.

    `shown` holds the ids of the forms already shown in this session, in every topic.
    """
    topic_forms = [form for form in forms if form.topic == blueprint.topic]
    pool = [form for form in topic_forms if form.id not in shown]
    exams_done = (len(topic_forms) - len(pool)) // blueprint.total_questions
    exams_left = max(blueprint.exams_per_session - exams_done - 1, 0)   # after this exam
    if len(pool) < blueprint.total_questions:
        raise SelectionError(f'בנושא "{blueprint.topic}" נשארו {len(pool)} צורות שעוד לא הוצגו בסשן, '
                             f"וצריך {blueprint.total_questions}")
    chosen = []
    while len(chosen) < blueprint.total_questions:
        options = candidates(pool, chosen, blueprint, star_ids, exams_left)
        lowest = min(penalty(form, chosen) for form in options)
        chosen.append(rng.choice([form for form in options if penalty(form, chosen) == lowest]))
    rng.shuffle(chosen)   # otherwise the first questions would always be one from each binyan
    return tuple(chosen)
