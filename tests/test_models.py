"""Tests for the data classes in shoresh.models."""

from shoresh.models import PERSONS, PERSONS_BY_TENSE, TENSES, Analysis, Blueprint, Form, Rule, RuleKind


def make_form(**changes):
    """A small valid form for tests. Pass keyword arguments to change fields."""
    values = dict(
        id="V0",
        topic="שלמים",
        voweled="שָׁמַרְתִּי",
        analysis=Analysis(("ש", "מ", "ר"), "קל", "עבר", "מדבר/ת"),
        context="שָׁמַרְתִּי את הקובץ במחשב.",
        prefix="",
        pe="שָׁ",
        ayin="מַ",
        lamed="רְ",
        suffix="תִּי",
        gizrot=("שלמים",),
        spellings=("שמרתי",),
    )
    values.update(changes)
    return Form(**values)


def test_form_shortcuts():
    """form.root, form.binyan etc. read from the form's analysis."""
    form = make_form()
    assert form.root == ("ש", "מ", "ר")
    assert form.binyan == "קל"
    assert form.tense == "עבר"
    assert form.person == "מדבר/ת"


def test_parts_are_in_reading_order():
    """The five parts come in reading order, from the prefix to the suffix."""
    form = make_form()
    assert list(form.parts) == ["תחילית", "פ'", "ע'", "ל'", "סופית"]
    assert form.parts["סופית"] == "תִּי"


def test_generation_needs_three_distractors():
    """A form is a generation question only with exactly three distractors."""
    assert not make_form().can_be_generation_question
    assert make_form(distractors=("א", "ב", "ג")).can_be_generation_question


def test_blueprint_total():
    """The total is the analysis questions plus the generation questions."""
    assert Blueprint(topic="שלמים").total_questions == 10
    assert Blueprint(topic="שלמים", analysis_questions=6, generation_questions=4).total_questions == 10


def test_blueprint_min_forms():
    """A topic needs forms for every exam of a session, plus the extra forms for the mixed exam."""
    assert Blueprint(topic="שלמים").min_forms == 33
    assert Blueprint(topic="שלמים", exams_per_session=4, mixed_exam_forms=2).min_forms == 42


def test_pattern_is_optional():
    """A form has no pattern unless one is given."""
    assert make_form().pattern is None
    assert make_form(pattern="פָּעוּל").pattern == "פָּעוּל"


def test_rule_conditions_default_to_empty():
    """A rule with no conditions matches everything: empty tuples and None."""
    rule = Rule(id="R1", text="קמץ בפ' הפועל", kind=RuleKind.REGULAR, part="פ'")
    assert rule.binyanim == ()
    assert rule.pattern is None
    assert rule.roots == ()


def test_phenomenon_for_one_root():
    """A phenomenon can be limited to a list of specific roots."""
    rule = Rule(
        id="T20",
        text="תחילית בשורוק, וי' נשמטת (י-כ-ל)",
        kind=RuleKind.PHENOMENON,
        part="תחילית",
        tenses=("עתיד",),
        roots=(("י", "כ", "ל"),),
    )
    assert ("י", "כ", "ל") in rule.roots


def test_persons_by_tense_cover_the_lists():
    """Every tense has its persons, and every person belongs to at least one tense."""
    assert tuple(PERSONS_BY_TENSE) == TENSES
    assert {person for persons in PERSONS_BY_TENSE.values() for person in persons} == set(PERSONS)
