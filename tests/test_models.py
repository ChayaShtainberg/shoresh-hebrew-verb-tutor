from shoresh.models import Analysis, Blueprint, Form, Rule, RuleKind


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
    form = make_form()
    assert form.root == ("ש", "מ", "ר")
    assert form.binyan == "קל"
    assert form.tense == "עבר"
    assert form.person == "מדבר/ת"


def test_parts_are_in_reading_order():
    form = make_form()
    assert list(form.parts) == ["תחילית", "פ'", "ע'", "ל'", "סופית"]
    assert form.parts["סופית"] == "תִּי"


def test_generation_needs_three_distractors():
    assert not make_form().can_be_generation_question
    assert make_form(distractors=("א", "ב", "ג")).can_be_generation_question


def test_blueprint_total():
    assert Blueprint(topic="שלמים").total_questions == 10
    assert Blueprint(topic="שלמים", analysis_questions=6, generation_questions=4).total_questions == 10


def test_pattern_is_optional():
    assert make_form().pattern is None
    assert make_form(pattern="פָּעוּל").pattern == "פָּעוּל"


def test_rule_conditions_default_to_empty():
    rule = Rule(id="R1", text="קמץ בפ' הפועל", kind=RuleKind.REGULAR, part="פ'")
    assert rule.binyanim == ()
    assert rule.pattern is None
    assert rule.roots == ()


def test_phenomenon_for_one_root():
    rule = Rule(
        id="T20",
        text="תחילית בשורוק, וי' נשמטת (י-כ-ל)",
        kind=RuleKind.PHENOMENON,
        part="תחילית",
        tenses=("עתיד",),
        roots=(("י", "כ", "ל"),),
    )
    assert ("י", "כ", "ל") in rule.roots
