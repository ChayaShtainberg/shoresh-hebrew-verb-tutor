"""Find the rules that apply to a form, and the column of the breakdown table where each one is shown.

A rule fits a form when every condition it has is met:
- binyan, tense and person: an empty condition fits every form; otherwise it must include the form's value.
- gizra rules: the form's gizrot must include the rule's gizra.
- phenomena may also have a letter condition (the root letter at a position is one of the letters),
  a pattern condition, and a list of roots.

After every fitting rule is found, the rules named in "מחליף את" of a fitting rule are removed.
A rule removed this way still removes the rules it replaces.

In each column the rules come in a fixed order: regular rules, then gizra rules, then phenomena,
and within each kind in the order of the rows in the Excel file.
"""

from shoresh.hebrew import same_letter
from shoresh.models import PARTS, ROOT_POSITIONS, Form, Rule, RuleKind

# The order of the kinds of rules inside one column of the breakdown table.
KIND_ORDER = (RuleKind.REGULAR, RuleKind.GIZRA, RuleKind.PHENOMENON)


def fits_value(allowed: tuple[str, ...], value: str) -> bool:
    """True if the condition is empty (it fits everything) or includes the value."""
    return not allowed or value in allowed


def root_letter(form: Form, position: str) -> str:
    """The root letter at a position ("פ'", "ע'" or "ל'"), taken from the root and not from the breakdown.

    The breakdown cell can be empty when the letter dropped out of the word (יִפֹּל, נ-פ-ל),
    but the root always has the letter. Returns "" for a position that the root does not have.
    """
    if position not in ROOT_POSITIONS:
        return ""   # an unknown position is reported by check_rule_values
    index = ROOT_POSITIONS.index(position)
    return form.root[index] if index < len(form.root) else ""


def fits_letter(rule: Rule, form: Form) -> bool:
    """True if the rule has no letter condition, or the root letter at its position is one of its letters."""
    if rule.root_position is None:
        return True
    letter = root_letter(form, rule.root_position)
    return bool(letter) and any(same_letter(letter, other) for other in rule.letters)


def rule_fits(rule: Rule, form: Form) -> bool:
    """True if every condition of the rule is met by the form."""
    return (
        fits_value(rule.binyanim, form.binyan)
        and fits_value(rule.tenses, form.tense)
        and fits_value(rule.persons, form.person)
        and (rule.kind is not RuleKind.GIZRA or rule.gizra in form.gizrot)
        and fits_letter(rule, form)
        and (rule.pattern is None or rule.pattern == form.pattern)
        and (not rule.roots or form.root in rule.roots)
    )


def matching_rules(form: Form, rules: tuple[Rule, ...]) -> list[Rule]:
    """The rules that fit the form, without the rules that a fitting rule replaces."""
    fitting = [rule for rule in rules if rule_fits(rule, form)]
    replaced = {rule_id for rule in fitting for rule_id in rule.replaces}
    return [rule for rule in fitting if rule.id not in replaced]


def match_rules(form: Form, rules: tuple[Rule, ...]) -> dict[str, tuple[Rule, ...]]:
    """The rules of each column of the form's breakdown table, keyed by part name, in reading order.

    Every part is in the result, with an empty tuple if no rule fits it.
    A rule whose part is not one of PARTS is left out (check_rule_values reports it).
    """
    # sorted() keeps the order of rules with the same kind, so the Excel order stays inside each kind.
    shown = sorted(matching_rules(form, rules), key=lambda rule: KIND_ORDER.index(rule.kind))
    return {part: tuple(rule for rule in shown if rule.part == part) for part in PARTS}


def star_form_ids(forms: tuple[Form, ...], rules: tuple[Rule, ...]) -> set[str]:
    """The ids of the forms whose breakdown table shows at least one rule with ★."""
    return {form.id for form in forms if any(rule.star for rule in matching_rules(form, rules))}
