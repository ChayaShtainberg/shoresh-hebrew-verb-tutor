"""Check the content for mistakes that the loader cannot see.

Run from the project root:
    python -m shoresh.validate

The loader stops at the first problem it cannot read past (a missing sheet or column).
This module checks content that was read without trouble, and reports every
problem at once, as a list of messages in Hebrew.
"""

from collections import Counter

from shoresh.hebrew import HEBREW_LETTERS, same_letter, strip_nikud
from shoresh.loader import Content, load_blueprint, load_excel
from shoresh.matching import match_rules, star_form_ids
from shoresh.models import (
    BINYANIM,
    PARTS,
    PERSONS,
    PERSONS_BY_TENSE,
    ROOT_LENGTHS,
    ROOT_POSITIONS,
    TENSES,
    Blueprint,
    RuleKind,
)

# The blueprint that the command line checks. Milestone 9 adds more topics.
DEFAULT_BLUEPRINT = "shlemim"


def check_unique_ids(content: Content) -> list[str]:
    """No two forms share an id, and no two rules share an id."""
    errors = []
    for kind, items in (("צורה", content.forms), ("כלל", content.rules)):
        counts = Counter(item.id for item in items)
        for item_id, count in counts.items():
            if count > 1:
                errors.append(f"המזהה {item_id} מופיע {count} פעמים ({kind})")
    return errors


def check_form_values(content: Content) -> list[str]:
    """The binyan, tense and person of every form come from the fixed lists in models.py."""
    errors = []
    for form in content.forms:
        if form.binyan not in BINYANIM:
            errors.append(f'צורה {form.id}: הבניין "{form.binyan}" לא קיים ברשימה')
        if form.tense not in TENSES:
            errors.append(f'צורה {form.id}: הזמן "{form.tense}" לא קיים ברשימה')
        if form.person not in PERSONS:
            errors.append(f'צורה {form.id}: הגוף "{form.person}" לא קיים ברשימה')
    return errors


def check_person_matches_tense(content: Content) -> list[str]:
    """The person of every form is one of the persons that its tense allows."""
    errors = []
    for form in content.forms:
        if form.tense not in PERSONS_BY_TENSE or form.person not in PERSONS:
            continue  # an unknown tense or person is reported by check_form_values
        if form.person not in PERSONS_BY_TENSE[form.tense]:
            errors.append(f'צורה {form.id}: הגוף "{form.person}" לא מתאים לזמן {form.tense}')
    return errors


def check_rule_values(content: Content) -> list[str]:
    """Every binyan, tense, person, part and root position of a rule comes from the fixed lists."""
    errors = []
    for rule in content.rules:
        for field_name, values, allowed in (
            ("הבניין", rule.binyanim, BINYANIM),
            ("הזמן", rule.tenses, TENSES),
            ("הגוף", rule.persons, PERSONS),
        ):
            for value in values:
                if value not in allowed:
                    errors.append(f'כלל {rule.id}: {field_name} "{value}" לא קיים ברשימה')
        if rule.part not in PARTS:
            errors.append(f'כלל {rule.id}: החלק "{rule.part}" לא קיים ברשימה')
        if rule.root_position is not None and rule.root_position not in ROOT_POSITIONS:
            errors.append(f'כלל {rule.id}: מקום האות "{rule.root_position}" לא קיים ברשימה')
    return errors


def check_replaced_ids_exist(content: Content) -> list[str]:
    """Every id in "מחליף את" is the id of some rule (regular, phenomenon or gizra)."""
    rule_ids = {rule.id for rule in content.rules}
    return [f'כלל {rule.id}: הכלל {replaced} ב"מחליף את" לא קיים'
            for rule in content.rules
            for replaced in rule.replaces
            if replaced not in rule_ids]


def check_matrix(content: Content) -> list[str]:
    """Every binyan + tense of a form, and every possible pair of a rule, exists in the matrix."""
    errors = []
    for form in content.forms:
        if form.binyan in content.matrix and form.tense not in content.matrix[form.binyan]:
            errors.append(f"צורה {form.id}: הצירוף {form.binyan} + {form.tense} "
                          f"לא קיים לפי מטריצת_קיום")
    for rule in content.rules:
        # An empty binyan or tense means "all of them", so there is no pair to check.
        for binyan in rule.binyanim:
            if binyan not in content.matrix:
                continue  # an unknown binyan is reported by check_rule_values
            for tense in rule.tenses:
                if tense not in content.matrix[binyan]:
                    errors.append(f"כלל {rule.id}: הצירוף {binyan} + {tense} "
                                  f"לא קיים לפי מטריצת_קיום")
    return errors


def check_root_letters(content: Content) -> list[str]:
    """A root column that is not empty starts with the matching root letter. An empty one is allowed."""
    errors = []
    for form in content.forms:
        for position, root_letter in zip(ROOT_POSITIONS, form.root):
            letter, _attached = form.root_cells[position]
            if letter and not same_letter(letter, root_letter):
                errors.append(f"צורה {form.id}: בעמודה {position} האות הראשונה היא "
                              f"{letter}, אבל אות השורש היא {root_letter}")
    return errors


def check_root_format(content: Content) -> list[str]:
    """Every root, of a form or of a phenomenon, has 3 or 4 letters, each one of the 22 regular letters."""
    roots = [(f"צורה {form.id}", form.root) for form in content.forms]
    roots += [(f"תופעה {rule.id}", root) for rule in content.rules for root in rule.roots]
    lengths = " או ".join(str(length) for length in ROOT_LENGTHS)
    errors = []
    for owner, root in roots:
        text = "-".join(root)
        if len(root) not in ROOT_LENGTHS:
            errors.append(f'{owner}: בשורש "{text}" יש {len(root)} אותיות, וצריך {lengths}')
        others = [letter for letter in root if letter not in HEBREW_LETTERS]
        if others:
            errors.append(f'{owner}: בשורש "{text}" יש תווים שאינם אותיות רגילות: {", ".join(others)}')
    return errors


def check_phenomenon_conditions(content: Content) -> list[str]:
    """Every phenomenon has a condition: a letter (position and letters together), a pattern, or roots."""
    errors = []
    for rule in content.rules:
        if rule.kind is not RuleKind.PHENOMENON:
            continue
        has_position = rule.root_position is not None
        has_letters = bool(rule.letters)
        if has_position != has_letters:
            errors.append(f'תופעה {rule.id}: צריך למלא גם "מקום האות" וגם "אותיות", או אף אחד מהם')
        if not (has_position or has_letters or rule.pattern or rule.roots):
            errors.append(f"תופעה {rule.id}: אין לה אף תנאי (אות, דגם או שורשים)")
    return errors


def check_patterns(content: Content) -> list[str]:
    """Every pattern of a phenomenon appears in some form, and every pattern of a form in some phenomenon."""
    form_patterns = {form.pattern for form in content.forms if form.pattern}
    rule_patterns = {rule.pattern for rule in content.rules
                     if rule.kind is RuleKind.PHENOMENON and rule.pattern}
    errors = []
    for rule in content.rules:
        if rule.kind is RuleKind.PHENOMENON and rule.pattern and rule.pattern not in form_patterns:
            errors.append(f'תופעה {rule.id}: אין אף צורה עם הדגם "{rule.pattern}"')
    for form in content.forms:
        if form.pattern and form.pattern not in rule_patterns:
            errors.append(f'צורה {form.id}: אין אף תופעה עם הדגם "{form.pattern}"')
    return errors


def check_distractors(content: Content) -> list[str]:
    """A form with distractors has exactly three, with the same letters, and none equal to the answer."""
    errors = []
    for form in content.forms:
        if not form.distractors:
            continue
        if len(form.distractors) != 3:
            errors.append(f"צורה {form.id}: יש {len(form.distractors)} מסיחים במקום 3")
        letters = strip_nikud(form.voweled)
        for distractor in form.distractors:
            if distractor == form.voweled:
                errors.append(f"צורה {form.id}: המסיח {distractor} זהה לתשובה")
            elif strip_nikud(distractor) != letters:
                errors.append(f"צורה {form.id}: במסיח {distractor} האותיות שונות מהאותיות של {form.voweled}")
    return errors


def check_context_has_form(content: Content) -> list[str]:
    """Every form appears exactly once in its context sentence, so that the card can bold it."""
    errors = []
    for form in content.forms:
        count = form.context.count(form.voweled)
        if count == 0:
            errors.append(f"צורה {form.id}: הצורה לא מופיעה במשפט ההקשר")
        elif count > 1:
            errors.append(f"צורה {form.id}: הצורה מופיעה במשפט ההקשר {count} פעמים")
    return errors


def check_enough_forms(content: Content, blueprint: Blueprint) -> list[str]:
    """The topic has at least min_per_binyan forms in each binyan, and enough forms for a whole session."""
    forms = [form for form in content.forms if form.topic == blueprint.topic]
    errors = []
    if len(forms) < blueprint.min_forms:
        errors.append(f'בנושא "{blueprint.topic}" יש {len(forms)} צורות, '
                      f"וצריך לפחות {blueprint.min_forms} "
                      f"({blueprint.exams_per_session} × {blueprint.total_questions} למבחנים בסשן, "
                      f"ועוד {blueprint.mixed_exam_forms} למבחן המעורב)")
    counts = Counter(form.binyan for form in forms)
    for binyan in BINYANIM:
        if counts[binyan] < blueprint.min_per_binyan:
            errors.append(f'בנושא "{blueprint.topic}" יש {counts[binyan]} צורות בבניין {binyan}, '
                          f"וצריך לפחות {blueprint.min_per_binyan}")
    return errors


def check_every_part_has_rule(content: Content) -> list[str]:
    """Every column of every form's breakdown table shows at least one rule."""
    return [f"צורה {form.id}: אין כלל בעמודה {part}"
            for form in content.forms
            for part, rules in match_rules(form, content.rules).items()
            if not rules]


def check_star_forms(content: Content, blueprint: Blueprint) -> list[str]:
    """In a topic where every question needs a ★ rule (a gizra), every form of the topic has one."""
    if blueprint.min_star_forms < blueprint.total_questions:
        return []
    star_ids = star_form_ids(content.forms, content.rules)
    return [f'צורה {form.id}: בנושא "{blueprint.topic}" כל הצורות צריכות כלל ★, ולצורה הזו אין'
            for form in content.forms
            if form.topic == blueprint.topic and form.id not in star_ids]


def check_messages(content: Content) -> list[str]:
    """The end messages have different starting scores, and the lowest one is 0."""
    scores = [message.from_score for message in content.messages]
    if not scores:
        return ["אין הודעות סיום בלשונית הודעות"]
    errors = []
    for score, count in Counter(scores).items():
        if count > 1:
            errors.append(f'בלשונית הודעות, הערך {score:g} בעמודה "מציון" מופיע {count} פעמים')
    if min(scores) != 0:
        errors.append(f'בלשונית הודעות, הערך הראשון בעמודה "מציון" צריך להיות 0, והוא {min(scores):g}')
    return errors


def validate(content: Content, blueprint: Blueprint) -> list[str]:
    """Run every check and return all the problems found. An empty list means the content is valid."""
    return (
        check_unique_ids(content)
        + check_form_values(content)
        + check_person_matches_tense(content)
        + check_rule_values(content)
        + check_replaced_ids_exist(content)
        + check_matrix(content)
        + check_root_letters(content)
        + check_root_format(content)
        + check_phenomenon_conditions(content)
        + check_patterns(content)
        + check_distractors(content)
        + check_context_has_form(content)
        + check_enough_forms(content, blueprint)
        + check_every_part_has_rule(content)
        + check_star_forms(content, blueprint)
        + check_messages(content)
    )


def report(errors: list[str]) -> str:
    """The problems as text to print, or a short line saying that the content is valid."""
    if not errors:
        return "התוכן תקין."
    lines = [f"נמצאו {len(errors)} שגיאות בתוכן:"]
    lines += [f"- {error}" for error in errors]
    return "\n".join(lines)


def main() -> None:
    """Read the Excel file, run every check, and print the result."""
    content = load_excel()
    print(report(validate(content, load_blueprint(DEFAULT_BLUEPRINT))))


if __name__ == "__main__":
    main()
