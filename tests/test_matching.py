"""Tests for matching rules to forms (shoresh.matching)."""

import pytest

from shoresh.loader import load_data
from shoresh.matching import match_rules, rule_fits, star_form_ids
from shoresh.models import PARTS, Analysis, Form, Rule, RuleKind

# ---------------------------------------------------------------------------
# Small rules and forms built in memory
# ---------------------------------------------------------------------------


def make_form(root: str = "שמר", binyan: str = "קל", tense: str = "עבר", person: str = "מדבר/ת",
              gizrot: tuple = ("שלמים",), pattern: str | None = None, form_id: str = "V0") -> Form:
    """A form for matching tests. The breakdown cells do not matter for matching, so they are left empty."""
    return Form(id=form_id, topic=gizrot[0], voweled="", analysis=Analysis(tuple(root), binyan, tense, person),
                context="", prefix="", pe="", ayin="", lamed="", suffix="",
                gizrot=gizrot, spellings=("",), pattern=pattern)


def make_rule(rule_id: str, part: str = "פ'", kind: RuleKind = RuleKind.REGULAR, **conditions) -> Rule:
    """A rule with this id and part, and only the conditions that are passed in."""
    return Rule(id=rule_id, text=f"כלל {rule_id}", kind=kind, part=part, **conditions)


def ids(rules) -> list:
    """The ids of the rules, in their order."""
    return [rule.id for rule in rules]


# ---------------------------------------------------------------------------
# One condition at a time
# ---------------------------------------------------------------------------


def test_rule_without_conditions_fits_every_form():
    """Empty binyan, tense and person fit every form."""
    rule = make_rule("R0")
    assert rule_fits(rule, make_form())
    assert rule_fits(rule, make_form(binyan="הפעיל", tense="עתיד", person="נסתרת"))


@pytest.mark.parametrize("conditions, fits", [
    ({"binyanim": ("קל", "נפעל")}, True),
    ({"binyanim": ("פיעל",)}, False),
    ({"tenses": ("עבר",)}, True),
    ({"tenses": ("הווה", "עתיד")}, False),
    ({"persons": ("נוכח", "מדבר/ת")}, True),
    ({"persons": ("נסתר",)}, False),
])
def test_binyan_tense_and_person_must_include_the_form(conditions, fits):
    """A condition that is not empty must include the form's value (the form is קל, עבר, מדבר/ת)."""
    assert rule_fits(make_rule("R0", **conditions), make_form()) is fits


def test_letter_condition_reads_the_root():
    """The letter condition checks the root letter at its position, with or without the shin dot."""
    rule = make_rule("T0", kind=RuleKind.PHENOMENON, root_position="פ'", letters=("ס", "שׁ", "שׂ"))
    assert rule_fits(rule, make_form(root="שמר"))
    assert rule_fits(rule, make_form(root="סדר"))
    assert not rule_fits(rule, make_form(root="כתב"))


def test_letter_condition_works_for_a_missing_root_letter():
    """The breakdown cell of a dropped letter is empty (יִפֹּל), but the letter is taken from the root."""
    rule = make_rule("T0", kind=RuleKind.PHENOMENON, root_position="פ'", letters=("נ",))
    form = make_form(root="נפל", tense="עתיד", person="נסתר")
    assert form.pe == ""
    assert rule_fits(rule, form)


def test_letter_condition_at_other_positions():
    """The positions ע' and ל' read the second and the third root letter."""
    form = make_form(root="כתב")
    assert rule_fits(make_rule("T0", kind=RuleKind.PHENOMENON, root_position="ע'", letters=("ת",)), form)
    assert rule_fits(make_rule("T1", kind=RuleKind.PHENOMENON, root_position="ל'", letters=("ב",)), form)
    assert not rule_fits(make_rule("T2", kind=RuleKind.PHENOMENON, root_position="ל'", letters=("ת",)), form)


def test_pattern_condition():
    """A rule with a pattern fits only forms with the same pattern."""
    rule = make_rule("T0", kind=RuleKind.PHENOMENON, pattern="פָּעוּל")
    assert rule_fits(rule, make_form(pattern="פָּעוּל"))
    assert not rule_fits(rule, make_form(pattern="פָּעֵל"))
    assert not rule_fits(rule, make_form())


def test_roots_condition():
    """A rule with a list of roots fits only forms with one of these roots."""
    rule = make_rule("T0", kind=RuleKind.PHENOMENON, roots=(("י", "כ", "ל"), ("ש", "כ", "ב")))
    assert rule_fits(rule, make_form(root="יכל"))
    assert not rule_fits(rule, make_form(root="שמר"))


def test_gizra_rule_needs_the_form_gizra():
    """A gizra rule fits only a form whose gizrot include the rule's gizra. A form can have two gizrot."""
    rule = make_rule("G0", kind=RuleKind.GIZRA, gizra="ל״י", star=True)
    assert rule_fits(rule, make_form(root="בנה", gizrot=("ל״י",)))
    assert rule_fits(rule, make_form(root="נטה", gizrot=("פ״נ", "ל״י")))
    assert not rule_fits(rule, make_form(gizrot=("שלמים",)))


def test_short_root_does_not_fit():
    """A root with a missing letter fits no letter condition at that position, and does not crash."""
    rule = make_rule("T0", kind=RuleKind.PHENOMENON, root_position="ל'", letters=("ר",))
    assert not rule_fits(rule, make_form(root="שמ"))


def test_unknown_position_does_not_fit():
    """A letter condition with an unknown position fits no form, and does not crash (validate reports it)."""
    rule = make_rule("T0", kind=RuleKind.PHENOMENON, root_position="ק'", letters=("ש",))
    assert not rule_fits(rule, make_form())


# ---------------------------------------------------------------------------
# The whole table: columns, order and replacing
# ---------------------------------------------------------------------------


def test_every_part_is_in_the_table():
    """The table has the five parts in reading order, with an empty tuple where no rule fits."""
    table = match_rules(make_form(), (make_rule("R0", part="סופית"),))
    assert list(table) == list(PARTS)
    assert ids(table["סופית"]) == ["R0"]
    assert table["תחילית"] == ()


def test_rules_go_to_the_column_of_their_part():
    """Each rule is shown in the column named in its part."""
    rules = (make_rule("R0", part="תחילית"), make_rule("R1", part="ע'"), make_rule("R2", part="ע'"))
    table = match_rules(make_form(), rules)
    assert ids(table["תחילית"]) == ["R0"]
    assert ids(table["ע'"]) == ["R1", "R2"]


def test_rule_with_unknown_part_is_left_out():
    """A rule whose part is not one of the five parts is not shown (validate reports it)."""
    table = match_rules(make_form(), (make_rule("R0", part="אמצע"),))
    assert all(rules == () for rules in table.values())


def test_order_is_regular_then_gizra_then_phenomena():
    """Inside a column: regular rules, then gizra rules, then phenomena, whatever the order of the list."""
    form = make_form(gizrot=("שלמים", "ל״י"))
    rules = (make_rule("T0", kind=RuleKind.PHENOMENON, root_position="פ'", letters=("ש",)),
             make_rule("G0", kind=RuleKind.GIZRA, gizra="ל״י"),
             make_rule("R0"))
    assert ids(match_rules(form, rules)["פ'"]) == ["R0", "G0", "T0"]


def test_excel_order_is_kept_inside_each_kind():
    """Rules of the same kind keep the order of the Excel rows, not the order of their ids."""
    rules = (make_rule("T11", kind=RuleKind.PHENOMENON, root_position="פ'", letters=("ש",)),
             make_rule("T6", kind=RuleKind.PHENOMENON, root_position="פ'", letters=("ש",)))
    assert ids(match_rules(make_form(), rules)["פ'"]) == ["T11", "T6"]


def test_replaced_rule_is_removed():
    """A rule named in "מחליף את" of a fitting rule is not shown."""
    rules = (make_rule("R0"), make_rule("T0", kind=RuleKind.PHENOMENON, root_position="פ'",
                                        letters=("ש",), replaces=("R0",)))
    assert ids(match_rules(make_form(), rules)["פ'"]) == ["T0"]


def test_rule_that_does_not_fit_replaces_nothing():
    """A rule replaces others only when it fits the form itself."""
    rules = (make_rule("R0"), make_rule("T0", kind=RuleKind.PHENOMENON, root_position="פ'",
                                        letters=("ס",), replaces=("R0",)))
    assert ids(match_rules(make_form(root="שמר"), rules)["פ'"]) == ["R0"]


def test_phenomenon_can_replace_a_phenomenon():
    """Like התלכדות (T9), which removes the dagesh kal rule (T2)."""
    rules = (make_rule("T2", kind=RuleKind.PHENOMENON, root_position="פ'", letters=("ת",)),
             make_rule("T9", kind=RuleKind.PHENOMENON, root_position="פ'", letters=("ת",),
                       replaces=("T2",)))
    assert ids(match_rules(make_form(root="תמם"), rules)["פ'"]) == ["T9"]


def test_replacing_in_a_chain():
    """A replaces B and B replaces C: B and C are both removed, because every replacement applies."""
    rules = (make_rule("A", replaces=("B",)), make_rule("B", replaces=("C",)), make_rule("C"))
    assert ids(match_rules(make_form(), rules)["פ'"]) == ["A"]


def test_star_forms():
    """A form is a ★ form if its table shows a ★ rule. A replaced ★ rule does not count."""
    star = make_rule("T0", kind=RuleKind.PHENOMENON, root_position="פ'", letters=("ס",), star=True)
    hides_star = make_rule("T1", kind=RuleKind.PHENOMENON, root_position="פ'", letters=("ס",),
                           replaces=("T0",))
    forms = (make_form(root="סדר", form_id="V0"), make_form(root="שמר", form_id="V1"))
    assert star_form_ids(forms, (star,)) == {"V0"}
    assert star_form_ids(forms, (star, hides_star)) == set()


# ---------------------------------------------------------------------------
# The real rules. The expected lists were checked by hand (20.11.2026; renumbered on 21.11.2026, and again
# on 23.11.2026, after the review of the cards in task 2.4).
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def real():
    """The forms and the rules of the real content, read once for all the tests below."""
    return load_data()


def table_ids(form: Form, rules) -> dict:
    """The ids of the rules in each column of the form's table."""
    return {part: ids(column) for part, column in match_rules(form, rules).items()}


# Five example forms, built in memory and matched with the real rules (none of them is in the Excel file).
# The breakdown cells are left empty: they do not change which rules fit.
EXAMPLES = [
    (make_form(root="כתב", person="נסתר"),                                    # כָּתַב
     {"תחילית": ["R5"], "פ'": ["R40", "T0"], "ע'": ["R57"], "ל'": ["R94"], "סופית": ["R112"]}),
    (make_form(root="כתב", person="מדבר/ת"),                                  # כָּתַבְתִּי
     {"תחילית": ["R5"], "פ'": ["R40", "T0"], "ע'": ["R56"], "ל'": ["R93"], "סופית": ["R109", "R130"]}),
    (make_form(root="כתב", person="נסתרת"),                                   # כָּתְבָה
     {"תחילית": ["R5"], "פ'": ["R40", "T0"], "ע'": ["R58"], "ל'": ["R95"], "סופית": ["R113"]}),
    (make_form(root="לבש", binyan="התפעל", person="מדברים/ות"),               # הִתְלַבַּשְׁנוּ
     {"תחילית": ["R12", "R14"], "פ'": ["R51"], "ע'": ["R56", "R92"], "ל'": ["R93"], "סופית": ["R114"]}),
    (make_form(root="סדר", binyan="התפעל", person="נסתר"),                   # הִסְתַּדֵּר
     {"תחילית": ["R12", "R14"], "פ'": ["R51", "T6", "T11"], "ע'": ["R61", "R92"], "ל'": ["R94"],
      "סופית": ["R112"]}),
]


@pytest.mark.parametrize("form, expected", EXAMPLES,
                         ids=["katav", "katavti", "katva", "hitlabashnu", "histader"])
def test_example_forms_get_the_rules_checked_by_hand(real, form, expected):
    """Each example form gets exactly the rules that were checked by hand, in the same order."""
    assert table_ids(form, real.rules) == expected


@pytest.mark.parametrize("form_id, expected", [
    ("V20", {"תחילית": ["R0", "R1", "R34"], "פ'": ["R51", "T6", "T11"], "ע'": ["R81", "R92"],
             "ל'": ["R102"], "סופית": ["R123"]}),                              # אֶשְׁתַּדֵּל: שיכול
    ("V32", {"תחילית": ["R0", "R2", "R13", "R131"], "פ'": ["R51", "T8", "T12"], "ע'": ["R81", "R92"],
             "ל'": ["R105"], "סופית": ["R125"]}),                              # תִּזְדַּמֵּן: שיכול והידמות
    ("V33", {"תחילית": ["R12", "R14"], "פ'": ["R51", "T9"], "ע'": ["R56", "R92"], "ל'": ["R93"],
             "סופית": ["R111", "R130"]}),                                      # הִתַּמַּמְתְּ: T9 removes T2
])
def test_real_forms_get_the_rules_checked_by_hand(real, form_id, expected):
    """Three real forms with ★ rules get exactly the rules that were checked by hand."""
    form = next(form for form in real.forms if form.id == form_id)
    assert table_ids(form, real.rules) == expected


def test_real_star_forms(real):
    """The real ★ forms are the four התפעל forms with שיכול, הידמות or התלכדות."""
    assert star_form_ids(real.forms, real.rules) == {"V19", "V20", "V32", "V33"}
