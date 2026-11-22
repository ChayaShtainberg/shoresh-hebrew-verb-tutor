"""Tests for the content checks in shoresh.validate."""

from dataclasses import replace

import pytest

from shoresh.loader import EXCEL_PATH, Content, load_blueprint, load_excel
from shoresh.models import BINYANIM, PARTS, TENSES, Analysis, Blueprint, EndMessage, Form, Rule, RuleKind
from shoresh.validate import (
    check_context_has_form,
    check_distractors,
    check_enough_forms,
    check_every_part_has_rule,
    check_form_values,
    check_matrix,
    check_messages,
    check_patterns,
    check_person_matches_tense,
    check_phenomenon_conditions,
    check_replaced_ids_exist,
    check_root_format,
    check_root_letters,
    check_rule_values,
    check_star_forms,
    check_unique_ids,
    report,
    validate,
)

# ---------------------------------------------------------------------------
# A small valid content, built in memory. Each test breaks one thing in it.
# The values only need the right format; they are not checked as Hebrew grammar.
# ---------------------------------------------------------------------------

# Every tense exists in every binyan, except the imperative and the infinitive in פועל and הופעל.
MATRIX = {binyan: TENSES if binyan not in ("פועל", "הופעל") else ("עבר", "הווה", "עתיד")
          for binyan in BINYANIM}

SHAMARTI = Form(
    id="V0",
    topic="שלמים",
    voweled="שָׁמַרְתִּי",
    analysis=Analysis(("ש", "מ", "ר"), "קל", "עבר", "מדבר/ת"),
    context="שָׁמַרְתִּי את הקובץ.",
    prefix="",
    pe="שָׁ",
    ayin="מַ",
    lamed="רְ",
    suffix="תִּי",
    gizrot=("שלמים",),
    spellings=("שמרתי",),
    distractors=("שַׁמַּרְתִּי", "שִׁמַּרְתִּי", "שֻׁמַּרְתִּי"),
)

MITSTALEMET = Form(
    id="V1",
    topic="שלמים",
    voweled="מִצְטַלֶּמֶת",
    analysis=Analysis(("צ", "ל", "מ"), "התפעל", "הווה", "יחידה"),
    context="הילדה מִצְטַלֶּמֶת.",
    prefix="מִ",
    pe="צְטַ",    # the root letter צ, and the ט attached to it
    ayin="לֶּ",
    lamed="מֶ",
    suffix="ת",
    gizrot=("שלמים",),
    spellings=("מצטלמת",),
    pattern="פָּעוּל",
)

RULES = (
    Rule(id="R0", text="סיומת תִּי", kind=RuleKind.REGULAR, part="סופית",
         tenses=("עבר",), persons=("מדבר/ת",)),
    Rule(id="R1", text="כלל לשני בניינים", kind=RuleKind.REGULAR, part="פ'",
         binyanim=("פיעל", "פועל"), tenses=("עבר",)),
    Rule(id="R2", text="ציווי בלי בניין", kind=RuleKind.REGULAR, part="ל'",
         tenses=("ציווי",)),   # no binyan = every binyan, so פועל is not checked
    Rule(id="T0", text="תופעה עם תנאי אות", kind=RuleKind.PHENOMENON, part="פ'",
         binyanim=("התפעל",), replaces=("R0",), root_position="פ'", letters=("צ",), star=True),
    Rule(id="T1", text="תופעה עם תנאי דגם", kind=RuleKind.PHENOMENON, part="ע'",
         replaces=("T0",), pattern="פָּעוּל"),   # may replace another phenomenon
) + tuple(
    # One rule without conditions in every column (R3 to R7), so every column of both forms has a rule.
    Rule(id=f"R{number}", text=f"כלל לכל צורה ב{part}", kind=RuleKind.REGULAR, part=part)
    for number, part in enumerate(PARTS, start=3)
)

MESSAGES = (EndMessage(0.0, "התחלה"), EndMessage(60.0, "טוב"))


@pytest.fixture
def valid():
    """A small content that passes every check."""
    return Content(forms=(SHAMARTI, MITSTALEMET), rules=RULES, messages=MESSAGES, matrix=MATRIX)


@pytest.fixture
def blueprint():
    """A blueprint that the two forms of the valid content are enough for: one exam of 2 questions."""
    return Blueprint(topic="שלמים", analysis_questions=2, min_per_binyan=0,
                     exams_per_session=1, mixed_exam_forms=0)


def change_form(content: Content, form_id: str, **changes) -> Content:
    """The same content, with some fields of one form changed."""
    forms = tuple(replace(form, **changes) if form.id == form_id else form for form in content.forms)
    return replace(content, forms=forms)


def change_analysis(content: Content, form_id: str, **changes) -> Content:
    """The same content, with some fields of one form's analysis changed (binyan, tense...)."""
    form = next(form for form in content.forms if form.id == form_id)
    return change_form(content, form_id, analysis=replace(form.analysis, **changes))


def change_rule(content: Content, rule_id: str, **changes) -> Content:
    """The same content, with some fields of one rule changed."""
    rules = tuple(replace(rule, **changes) if rule.id == rule_id else rule for rule in content.rules)
    return replace(content, rules=rules)


# ---------------------------------------------------------------------------
# Valid content passes
# ---------------------------------------------------------------------------


def test_valid_content_has_no_errors(valid, blueprint):
    """The small valid content passes every check."""
    assert validate(valid, blueprint) == []


def test_real_excel_is_valid():
    """The real Excel file passes every check, with the blueprint of "שלמים"."""
    errors = validate(load_excel(EXCEL_PATH), load_blueprint("shlemim"))
    assert errors == [], report(errors)


# ---------------------------------------------------------------------------
# One test for each check: a single mistake, and the message it gives
# ---------------------------------------------------------------------------


def test_duplicate_ids(valid):
    """Two forms with the same id, or two rules with the same id, are reported."""
    content = change_form(valid, "V1", id="V0")
    assert check_unique_ids(content) == ["המזהה V0 מופיע 2 פעמים (צורה)"]
    content = change_rule(valid, "R1", id="R0")
    assert check_unique_ids(content) == ["המזהה R0 מופיע 2 פעמים (כלל)"]


def test_form_value_not_in_lists(valid):
    """A form whose binyan, tense or person is not in the fixed lists is reported."""
    content = change_analysis(valid, "V0", binyan="קלל", tense="עבר ", person="אני")
    assert check_form_values(content) == [
        'צורה V0: הבניין "קלל" לא קיים ברשימה',
        'צורה V0: הזמן "עבר " לא קיים ברשימה',
        'צורה V0: הגוף "אני" לא קיים ברשימה',
    ]


def test_person_must_fit_the_tense(valid):
    """A form whose person does not exist in its tense is reported (V0 is in the past)."""
    content = change_analysis(valid, "V0", person="נוכחים/ות")
    assert check_person_matches_tense(content) == ['צורה V0: הגוף "נוכחים/ות" לא מתאים לזמן עבר']


def test_unknown_person_is_not_reported_twice(valid):
    """A person that is not in the lists is left to check_form_values."""
    content = change_analysis(valid, "V0", person="אני")
    assert check_person_matches_tense(content) == []


def test_rule_value_not_in_lists(valid):
    """A rule with an unknown binyan, tense, person, part or root position is reported."""
    content = change_rule(valid, "T0", binyanim=("התפעל", "פעל"), tenses=("עתידד",),
                          persons=("אני",), part="אמצע", root_position="ק'")
    assert check_rule_values(content) == [
        'כלל T0: הבניין "פעל" לא קיים ברשימה',
        'כלל T0: הזמן "עתידד" לא קיים ברשימה',
        'כלל T0: הגוף "אני" לא קיים ברשימה',
        'כלל T0: החלק "אמצע" לא קיים ברשימה',
        'כלל T0: מקום האות "ק\'" לא קיים ברשימה',
    ]


def test_replaced_id_must_exist(valid):
    """An id in "מחליף את" that is not the id of any rule is reported."""
    content = change_rule(valid, "T0", replaces=("R0", "R9"))
    assert check_replaced_ids_exist(content) == ['כלל T0: הכלל R9 ב"מחליף את" לא קיים']


def test_form_pair_must_exist_in_matrix(valid):
    """A form whose binyan + tense does not exist in the matrix is reported."""
    content = change_analysis(valid, "V0", binyan="פועל", tense="ציווי")
    assert check_matrix(content) == ["צורה V0: הצירוף פועל + ציווי לא קיים לפי מטריצת_קיום"]


def test_every_pair_of_a_rule_must_exist_in_matrix(valid):
    """In a rule with several binyanim and tenses, every pair is checked (like T1 before the fix)."""
    content = change_rule(valid, "R1", tenses=("עבר", "ציווי"))
    assert check_matrix(content) == ["כלל R1: הצירוף פועל + ציווי לא קיים לפי מטריצת_קיום"]


def test_root_letter_must_match_the_root(valid):
    """A root column that starts with a letter that is not the root letter is reported."""
    content = change_form(valid, "V0", pe="מָ")
    assert check_root_letters(content) == [
        "צורה V0: בעמודה פ' האות הראשונה היא מָ, אבל אות השורש היא ש"
    ]


def test_missing_root_letter_is_allowed(valid):
    """An empty root column ("—" in the Excel file) is always allowed."""
    content = change_form(valid, "V0", ayin="")
    assert check_root_letters(content) == []


def test_root_must_have_three_or_four_letters(valid):
    """A root with fewer than 3 letters, or more than 4, is reported."""
    content = change_analysis(valid, "V0", root=("ש", "מ"))
    assert check_root_format(content) == ['צורה V0: בשורש "ש-מ" יש 2 אותיות, וצריך 3 או 4']


def test_four_letter_root_is_allowed(valid):
    """A quadriliteral root is a valid root."""
    content = change_analysis(valid, "V0", root=("ג", "ל", "ג", "ל"))
    assert check_root_format(content) == []


def test_root_letters_must_be_regular(valid):
    """A final letter in a root is reported: roots are written with regular letters only."""
    content = change_analysis(valid, "V0", root=("ר", "ש", "ם"))
    assert check_root_format(content) == [
        'צורה V0: בשורש "ר-ש-ם" יש תווים שאינם אותיות רגילות: ם'
    ]


def test_roots_of_a_phenomenon_are_checked(valid):
    """The roots of a phenomenon are checked too, e.g. a letter with nikud."""
    content = change_rule(valid, "T1", roots=(("י", "כ", "לְ"),))
    assert check_root_format(content) == [
        'תופעה T1: בשורש "י-כ-לְ" יש תווים שאינם אותיות רגילות: לְ'
    ]


def test_letter_condition_needs_position_and_letters(valid):
    """A phenomenon with a root position but no letters is reported."""
    content = change_rule(valid, "T0", letters=())
    assert check_phenomenon_conditions(content) == [
        'תופעה T0: צריך למלא גם "מקום האות" וגם "אותיות", או אף אחד מהם'
    ]


def test_phenomenon_needs_a_condition(valid):
    """A phenomenon with no letter, pattern or roots condition is reported."""
    content = change_rule(valid, "T1", pattern=None)
    assert check_phenomenon_conditions(content) == [
        "תופעה T1: אין לה אף תנאי (אות, דגם או שורשים)"
    ]


def test_phenomenon_with_roots_is_enough(valid):
    """A list of roots alone is a valid condition."""
    content = change_rule(valid, "T1", pattern=None, roots=(("י", "כ", "ל"),))
    assert check_phenomenon_conditions(content) == []


def test_pattern_of_a_phenomenon_needs_a_form(valid):
    """A phenomenon whose pattern no form has is reported."""
    content = change_form(valid, "V1", pattern=None)
    assert check_patterns(content) == ['תופעה T1: אין אף צורה עם הדגם "פָּעוּל"']


def test_pattern_of_a_form_needs_a_phenomenon(valid):
    """A form whose pattern no phenomenon has is reported."""
    content = change_form(valid, "V0", pattern="פָּעֵל")
    assert check_patterns(content) == ['צורה V0: אין אף תופעה עם הדגם "פָּעֵל"']


def test_distractors_must_be_three(valid):
    """A form with distractors must have exactly three."""
    content = change_form(valid, "V0", distractors=("שַׁמַּרְתִּי", "שִׁמַּרְתִּי"))
    assert check_distractors(content) == ["צורה V0: יש 2 מסיחים במקום 3"]


def test_distractor_equal_to_the_answer(valid):
    """A distractor that is the correct answer is reported."""
    content = change_form(valid, "V0", distractors=("שַׁמַּרְתִּי", "שִׁמַּרְתִּי", "שָׁמַרְתִּי"))
    assert check_distractors(content) == ["צורה V0: המסיח שָׁמַרְתִּי זהה לתשובה"]


def test_distractor_with_other_letters(valid):
    """A distractor with different letters from the answer is reported."""
    content = change_form(valid, "V0", distractors=("שַׁמַּרְתִּי", "שִׁמַּרְתִּי", "שָׁמַרְתְּ"))
    assert check_distractors(content) == [
        "צורה V0: במסיח שָׁמַרְתְּ האותיות שונות מהאותיות של שָׁמַרְתִּי"
    ]


def test_form_missing_from_its_context(valid):
    """A form that does not appear in its context sentence is reported: the card cannot bold it."""
    content = change_form(valid, "V0", context="שמרתי את הקובץ.")
    assert check_context_has_form(content) == ["צורה V0: הצורה לא מופיעה במשפט ההקשר"]


def test_form_twice_in_its_context(valid):
    """A form that appears twice in its context sentence is reported: it is not clear which one to bold."""
    content = change_form(valid, "V0", context="שָׁמַרְתִּי ושוב שָׁמַרְתִּי את הקובץ.")
    assert check_context_has_form(content) == ["צורה V0: הצורה מופיעה במשפט ההקשר 2 פעמים"]


def test_not_enough_forms_for_a_session(valid, blueprint):
    """A topic needs forms for every exam of a session, plus its share of the mixed exam."""
    session = replace(blueprint, exams_per_session=2, mixed_exam_forms=1)
    assert check_enough_forms(valid, session) == [
        'בנושא "שלמים" יש 2 צורות, וצריך לפחות 5 (2 × 2 למבחנים בסשן, ועוד 1 למבחן המעורב)'
    ]


def test_not_enough_forms_in_a_binyan(valid, blueprint):
    """Every binyan with fewer than min_per_binyan forms is reported, in the usual order."""
    errors = check_enough_forms(valid, replace(blueprint, min_per_binyan=1))
    assert errors == [
        f'בנושא "שלמים" יש 0 צורות בבניין {binyan}, וצריך לפחות 1'
        for binyan in BINYANIM if binyan not in ("קל", "התפעל")
    ]


def test_forms_of_another_topic_are_not_counted(valid, blueprint):
    """Only the forms of the blueprint's topic are counted."""
    content = change_form(valid, "V1", topic="פ״נ")
    assert check_enough_forms(content, blueprint) == [
        'בנושא "שלמים" יש 1 צורות, וצריך לפחות 2 (1 × 2 למבחנים בסשן, ועוד 0 למבחן המעורב)'
    ]


def test_column_without_rule(valid):
    """A column of a form's table with no rule is reported (R5 is the only ע' rule of V0)."""
    content = change_rule(valid, "R5", binyanim=("התפעל",))
    assert check_every_part_has_rule(content) == ["צורה V0: אין כלל בעמודה ע'"]


def test_column_left_empty_by_replacing(valid):
    """A column whose only rule was replaced is empty: T1 (shown under ע') replaces R6, V1's only ל' rule."""
    content = change_rule(valid, "T1", replaces=("R6",))
    assert check_every_part_has_rule(content) == ["צורה V1: אין כלל בעמודה ל'"]


def test_gizra_topic_needs_a_star_rule_in_every_form(valid, blueprint):
    """When every question needs a ★ rule, a form without one is reported. T1 now has ★, so V1 is fine."""
    gizra = replace(blueprint, min_star_forms=2, max_star_forms=2)
    content = change_rule(valid, "T1", star=True)
    assert check_star_forms(content, gizra) == [
        'צורה V0: בנושא "שלמים" כל הצורות צריכות כלל ★, ולצורה הזו אין'
    ]
    other_topic = change_form(content, "V0", topic="פ״נ")   # only forms of the blueprint's topic are checked
    assert check_star_forms(other_topic, gizra) == []


def test_replaced_star_rule_does_not_count(valid, blueprint):
    """V1 fits the ★ rule T0, but T1 replaces it, so V1 has no ★ rule in its table."""
    gizra = replace(blueprint, min_star_forms=2, max_star_forms=2)
    assert check_star_forms(valid, gizra) == [
        'צורה V0: בנושא "שלמים" כל הצורות צריכות כלל ★, ולצורה הזו אין',
        'צורה V1: בנושא "שלמים" כל הצורות צריכות כלל ★, ולצורה הזו אין',
    ]


def test_star_forms_are_not_checked_when_some_questions_need_none(valid, blueprint):
    """In a topic like "שלמים", where not every question needs ★, forms without ★ are fine."""
    assert check_star_forms(valid, replace(blueprint, min_star_forms=1)) == []


def test_message_scores_must_differ(valid):
    """Two end messages with the same starting score are reported."""
    content = replace(valid, messages=MESSAGES + (EndMessage(60.0, "שוב טוב"),))
    assert check_messages(content) == ['בלשונית הודעות, הערך 60 בעמודה "מציון" מופיע 2 פעמים']


def test_first_message_starts_at_zero(valid):
    """The lowest starting score must be 0."""
    content = replace(valid, messages=(EndMessage(10.0, "התחלה"), EndMessage(60.0, "טוב")))
    assert check_messages(content) == [
        'בלשונית הודעות, הערך הראשון בעמודה "מציון" צריך להיות 0, והוא 10'
    ]


def test_no_messages(valid):
    """Content without end messages is reported."""
    assert check_messages(replace(valid, messages=())) == ["אין הודעות סיום בלשונית הודעות"]


# ---------------------------------------------------------------------------
# All the problems together, and how they are printed
# ---------------------------------------------------------------------------


def test_validate_reports_every_problem(valid, blueprint):
    """validate does not stop at the first problem: it returns the problems of every check."""
    content = change_form(valid, "V0", pe="מָ")
    content = change_rule(content, "T0", replaces=("R9",))
    assert validate(content, blueprint) == [
        'כלל T0: הכלל R9 ב"מחליף את" לא קיים',
        "צורה V0: בעמודה פ' האות הראשונה היא מָ, אבל אות השורש היא ש",
    ]


def test_validate_runs_the_rule_matching_checks(valid, blueprint):
    """validate also reports a column without a rule and a gizra form without a ★ rule."""
    gizra = replace(blueprint, min_star_forms=2, max_star_forms=2)
    content = change_rule(valid, "R5", binyanim=("התפעל",))
    content = change_rule(content, "T1", star=True)
    assert validate(content, gizra) == [
        "צורה V0: אין כלל בעמודה ע'",
        'צורה V0: בנושא "שלמים" כל הצורות צריכות כלל ★, ולצורה הזו אין',
    ]


def test_validate_runs_the_context_check(valid, blueprint):
    """validate also reports a form that does not appear in its context sentence."""
    content = change_form(valid, "V0", context="שמרתי את הקובץ.")
    assert validate(content, blueprint) == ["צורה V0: הצורה לא מופיעה במשפט ההקשר"]


def test_report_without_errors():
    """No problems: one short line."""
    assert report([]) == "התוכן תקין."


def test_report_with_errors():
    """Problems: a count line, then one line per problem."""
    assert report(["שגיאה א", "שגיאה ב"]) == "נמצאו 2 שגיאות בתוכן:\n- שגיאה א\n- שגיאה ב"
