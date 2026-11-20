"""Tests for choosing the forms of an exam (shoresh.selection)."""

import random
from collections import Counter

import pytest

from shoresh.loader import load_blueprint, load_data
from shoresh.matching import star_form_ids
from shoresh.models import BINYANIM, Analysis, Blueprint, Form
from shoresh.selection import SelectionError, keeps_forms_for_later, penalty, select_forms, within_caps

# ---------------------------------------------------------------------------
# Small pools built in memory. Only the fields the selector reads matter.
# ---------------------------------------------------------------------------


def make_form(form_id: str, binyan: str = "קל", tense: str = "עבר", person: str = "נסתר",
              root: tuple = ("ש", "מ", "ר"), topic: str = "שלמים") -> Form:
    """A form for selection tests. Its other fields do not matter here."""
    return Form(id=form_id, topic=topic, voweled="", analysis=Analysis(root, binyan, tense, person),
                context="", prefix="", pe="", ayin="", lamed="", suffix="",
                gizrot=(topic,), spellings=("",))


def numbered_forms(count: int, start: int = 0, **fields) -> tuple:
    """`count` forms with the ids V<start>, V<start + 1>..., each with its own root."""
    return tuple(make_form(f"V{number}", root=("א", "ב", str(number)), **fields)
                 for number in range(start, start + count))


# A blueprint without binyan coverage or session limits, for the small pools.
SMALL = Blueprint(topic="שלמים", analysis_questions=10, min_per_binyan=0, max_per_binyan=10,
                  max_per_root=1, min_star_forms=0, max_star_forms=2)


def ids(forms) -> set:
    """The ids of the forms."""
    return {form.id for form in forms}


# ---------------------------------------------------------------------------
# The helpers: penalty and caps
# ---------------------------------------------------------------------------


def test_penalty_counts_shared_tense_person_and_root():
    """One point for each chosen form with the same tense, the same person or the same root."""
    form = make_form("V0", tense="עבר", person="נסתר", root=("ש", "מ", "ר"))
    chosen = [make_form("V1", tense="עבר", person="נסתר", root=("ש", "מ", "ר")),   # 3 points
              make_form("V2", tense="עבר", person="נוכח", root=("כ", "ת", "ב")),   # 1 point
              make_form("V3", tense="הווה", person="יחיד", root=("כ", "ת", "ב"))]  # 0 points
    assert penalty(form, chosen) == 4
    assert penalty(form, []) == 0


def test_keeps_forms_for_later_exams():
    """An extra form of a binyan is held back if a later exam would be left without that binyan."""
    blueprint = Blueprint(topic="שלמים", min_per_binyan=1)
    form = make_form("V0", binyan="פיעל")
    chosen = [make_form("V1", binyan="פיעל")]              # this exam already has its פיעל
    one_left = [form, make_form("V2", binyan="פיעל")]       # after V0, one פיעל is left
    assert keeps_forms_for_later(form, chosen, one_left, blueprint, exams_left=1)
    assert not keeps_forms_for_later(form, chosen, one_left, blueprint, exams_left=2)
    assert keeps_forms_for_later(form, [], [form], blueprint, exams_left=2)   # this exam needs it


def test_caps_are_dropped_in_order():
    """Caps are dropped in order: forms for later exams, max_star_forms, max_per_root, max_per_binyan."""
    blueprint = Blueprint(topic="שלמים", min_per_binyan=1, max_per_binyan=1, max_per_root=1,
                          max_star_forms=0)
    form = make_form("V0", binyan="קל")
    other = [make_form("V1", binyan="פיעל", root=("כ", "ת", "ב"))]
    # A קל form the next exam needs (it is the last one), and also a star form:
    needs_later = [make_form("V1", binyan="קל", root=("כ", "ת", "ב"))]
    assert not within_caps(form, needs_later, [form], blueprint, set(), 1, dropped=0)
    assert within_caps(form, other, [form], blueprint, set(), 1, dropped=0)
    assert not within_caps(form, other, [form], blueprint, {"V0"}, 0, dropped=1)
    assert within_caps(form, other, [form], blueprint, {"V0"}, 0, dropped=2)
    same_root = [make_form("V1", binyan="פיעל", root=form.root)]
    assert not within_caps(form, same_root, [form], blueprint, set(), 0, dropped=2)
    assert within_caps(form, same_root, [form], blueprint, set(), 0, dropped=3)
    same_binyan = [make_form("V1", binyan="קל", root=("כ", "ת", "ב"))]
    assert not within_caps(form, same_binyan, [form], blueprint, set(), 0, dropped=3)
    assert within_caps(form, same_binyan, [form], blueprint, set(), 0, dropped=4)


# ---------------------------------------------------------------------------
# Small pools: what is left out, what is required, and when caps give way
# ---------------------------------------------------------------------------


def test_exam_has_one_form_per_question_and_no_repeats():
    """An exam has exactly the number of questions in the blueprint, with no form twice."""
    exam = select_forms(numbered_forms(15), SMALL, (), set(), random.Random(1))
    assert len(exam) == 10
    assert len(ids(exam)) == 10


def test_shown_forms_are_left_out():
    """Forms already shown in this session are never chosen again."""
    forms = numbered_forms(12)
    exam = select_forms(forms, SMALL, ("V0", "V5"), set(), random.Random(1))
    assert ids(exam) == ids(forms) - {"V0", "V5"}


def test_forms_of_another_topic_are_left_out():
    """Only the forms of the blueprint's topic are chosen."""
    forms = numbered_forms(10) + numbered_forms(5, start=10, topic="פ״נ")
    exam = select_forms(forms, SMALL, (), set(), random.Random(1))
    assert ids(exam) == ids(forms[:10])


def test_not_enough_forms_left_is_an_error():
    """With fewer unseen forms than questions, the selector stops with a clear error."""
    with pytest.raises(SelectionError, match="נשארו 9 צורות"):
        select_forms(numbered_forms(10), SMALL, ("V3",), set(), random.Random(1))


def test_every_binyan_comes_first():
    """With min_per_binyan 1, every binyan that has forms gets one, even when another binyan has more."""
    forms = numbered_forms(20, binyan="קל") + tuple(
        make_form(f"B{number}", binyan=binyan, root=("ב", "נ", str(number)))
        for number, binyan in enumerate(BINYANIM[1:]))
    blueprint = Blueprint(topic="שלמים", min_per_binyan=1, max_per_binyan=10)
    exam = select_forms(forms, blueprint, (), set(), random.Random(1))
    assert {form.binyan for form in exam} == set(BINYANIM)


def test_binyan_with_fewest_forms_comes_first():
    """The קל form shares its root with one נפעל form. Taking the קל first leaves room for the other נפעל."""
    forms = (make_form("K1", binyan="קל", root=("ש", "מ", "ר")),
             make_form("N1", binyan="נפעל", root=("ש", "מ", "ר")),
             make_form("N2", binyan="נפעל", root=("כ", "ת", "ב")))
    blueprint = Blueprint(topic="שלמים", analysis_questions=2, min_per_binyan=1, max_per_root=1,
                          exams_per_session=1)
    for seed in range(20):
        exam = select_forms(forms, blueprint, (), set(), random.Random(seed))
        assert ids(exam) == {"K1", "N2"}


def test_binyan_without_forms_is_skipped():
    """A binyan with no forms left does not stop the exam."""
    forms = tuple(make_form(f"V{number}", binyan=BINYANIM[number % 6], root=("א", "ב", str(number)))
                  for number in range(12))   # no forms of the last binyan (הופעל)
    blueprint = Blueprint(topic="שלמים", min_per_binyan=1, max_per_binyan=2)
    exam = select_forms(forms, blueprint, (), set(), random.Random(1))
    assert len(exam) == 10


def test_caps_give_way_when_no_form_fits():
    """Ten forms of one binyan and one root still make an exam: the caps are dropped."""
    forms = tuple(make_form(f"V{number}") for number in range(10))   # all קל, all ש-מ-ר
    blueprint = Blueprint(topic="שלמים", min_per_binyan=0, max_per_binyan=2, max_per_root=1)
    exam = select_forms(forms, blueprint, (), set(), random.Random(1))
    assert ids(exam) == ids(forms)


def test_later_exam_still_gets_every_binyan():
    """Two exams of 3 questions, from 2 forms of קל and 4 of פיעל: the first exam leaves a קל for the second."""
    forms = numbered_forms(2, binyan="קל") + numbered_forms(4, start=2, binyan="פיעל")
    blueprint = Blueprint(topic="שלמים", analysis_questions=3, min_per_binyan=1, max_per_binyan=3,
                          exams_per_session=2)
    for seed in range(20):
        rng = random.Random(seed)
        first = select_forms(forms, blueprint, (), set(), rng)
        second = select_forms(forms, blueprint, tuple(ids(first)), set(), rng)
        assert {form.binyan for form in second} >= {"קל", "פיעל"}


def test_star_cap_is_kept_when_possible():
    """No more than max_star_forms star forms, as long as there are other forms."""
    forms = numbered_forms(20)
    stars = {f"V{number}" for number in range(10)}
    for seed in range(20):
        exam = select_forms(forms, SMALL, (), stars, random.Random(seed))
        assert len(ids(exam) & stars) <= 2


def test_min_star_forms_are_chosen():
    """With min_star_forms 3, the exam has at least 3 star forms, even when they are few."""
    forms = numbered_forms(20)
    stars = {"V4", "V11", "V17"}
    blueprint = Blueprint(topic="שלמים", min_per_binyan=0, max_per_binyan=10,
                          min_star_forms=3, max_star_forms=3)
    for seed in range(20):
        exam = select_forms(forms, blueprint, (), stars, random.Random(seed))
        assert ids(exam) & stars == stars


def test_gizra_exam_has_only_star_forms():
    """A gizra blueprint with min_star_forms 10: every question has a ★ rule."""
    forms = numbered_forms(25)
    stars = {f"V{number}" for number in range(0, 25, 2)}   # 13 star forms
    blueprint = Blueprint(topic="שלמים", min_per_binyan=0, max_per_binyan=10,
                          min_star_forms=10, max_star_forms=10)
    exam = select_forms(forms, blueprint, (), stars, random.Random(1))
    assert ids(exam) <= stars


def test_same_seed_same_exam():
    """The same seed always gives the same exam, so tests can rely on it."""
    forms = numbered_forms(30)
    first = select_forms(forms, SMALL, (), set(), random.Random(7))
    second = select_forms(forms, SMALL, (), set(), random.Random(7))
    assert first == second


# ---------------------------------------------------------------------------
# The real forms of "שלמים", over many seeds
# ---------------------------------------------------------------------------

SEEDS = range(200)


@pytest.fixture(scope="module")
def real():
    """The forms, the blueprint of "שלמים" and the ids of the ★ forms, read once for all the tests below."""
    content = load_data()
    return content.forms, load_blueprint("shlemim"), star_form_ids(content.forms, content.rules)


def sessions(real):
    """For every seed: the exams of one whole session (exams_per_session exams in a row)."""
    forms, blueprint, star_ids = real
    for seed in SEEDS:
        rng = random.Random(seed)
        shown, exams = (), []
        for _ in range(blueprint.exams_per_session):
            exam = select_forms(forms, blueprint, shown, star_ids, rng)
            shown += tuple(form.id for form in exam)
            exams.append(exam)
        yield exams


def test_real_exams_follow_the_blueprint(real):
    """In every exam of every session: all binyanim, at most 2 per binyan, at most 2 stars."""
    _forms, blueprint, star_ids = real
    for exams in sessions(real):
        for exam in exams:
            binyanim = Counter(form.binyan for form in exam)
            assert len(exam) == blueprint.total_questions
            assert set(binyanim) == set(BINYANIM)
            assert max(binyanim.values()) <= blueprint.max_per_binyan
            assert len(ids(exam) & star_ids) <= blueprint.max_star_forms


def test_real_exams_repeat_a_root_only_when_forced(real):
    """No root twice in an exam. Rarely, in the last exam of a session, the only forms left of two
    binyanim share a root (ש-מ-ר in קל and in נפעל); covering every binyan comes first, so one pair is allowed."""
    for exams in sessions(real):
        *earlier, last = exams
        for exam in earlier:
            assert len({form.root for form in exam}) == len(exam)
        assert len({form.root for form in last}) >= len(last) - 1


def test_real_session_has_no_repeats(real):
    """The exams of one session never repeat a form."""
    _forms, blueprint, _star_ids = real
    for exams in sessions(real):
        all_ids = [form.id for exam in exams for form in exam]
        assert len(all_ids) == len(set(all_ids)) == blueprint.exams_per_session * blueprint.total_questions


def test_real_exam_order_is_shuffled(real):
    """The first questions are not always one from each binyan: the order is shuffled."""
    forms, blueprint, star_ids = real
    first_seven = [select_forms(forms, blueprint, (), star_ids, random.Random(seed))[:7] for seed in SEEDS]
    assert any(len({form.binyan for form in exam}) < 7 for exam in first_seven)
