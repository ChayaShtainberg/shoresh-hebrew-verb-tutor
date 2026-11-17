import pytest

from shoresh.loader import (
    EXCEL_PATH,
    ContentError,
    clean,
    clean_part,
    load_blueprint,
    load_data,
    load_excel,
    parse_analysis,
    parse_root,
    save_content,
    split_list,
)
from shoresh.hebrew import same_letter
from shoresh.models import RuleKind

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def test_clean():
    assert clean(None) == ""
    assert clean("  קל  ") == "קל"
    assert clean(40) == "40"


def test_clean_part_turns_dash_into_empty():
    assert clean_part("—") == ""
    assert clean_part("-") == ""
    assert clean_part("הִתְ") == "הִתְ"


def test_split_list():
    assert split_list("פיעל, פועל,התפעל") == ("פיעל", "פועל", "התפעל")
    assert split_list(None) == ()
    assert split_list("א; ב", ";") == ("א", "ב")


def test_parse_root():
    assert parse_root("ש-מ-ר") == ("ש", "מ", "ר")
    assert parse_root(" ש - מ - ר ") == ("ש", "מ", "ר")


def test_parse_analysis():
    analysis = parse_analysis("ק-מ-ם, פיעל, עבר, נסתר")
    assert analysis.root == ("ק", "מ", "ם")
    assert analysis.binyan == "פיעל"
    assert analysis.person == "נסתר"


def test_parse_analysis_needs_four_parts():
    with pytest.raises(ContentError):
        parse_analysis("פיעל, עבר, נסתר")


# ---------------------------------------------------------------------------
# The real Excel file
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def content():
    """Read the Excel file once for all the tests below."""
    return load_excel(EXCEL_PATH)


def test_excel_has_content(content):
    assert len(content.forms) > 0
    assert len(content.rules) > 0
    assert len(content.messages) > 0
    assert len(content.matrix) == 7


def test_form_defaults(content):
    for form in content.forms:
        assert form.gizrot, f"{form.id}: no gizra"
        assert form.spellings, f"{form.id}: no spelling"
        assert "—" not in form.parts.values(), f"{form.id}: a dash was not cleaned"


def test_breakdown_starts_with_the_root_letters(content):
    """In every root column, the first letter is the root letter (or the column is empty)."""
    for form in content.forms:
        for position, (letter, _attached) in zip(form.root, form.root_cells.values()):
            if letter:
                assert same_letter(letter, position), f"{form.id}: {letter} is not {position}"


def test_rule_kinds(content):
    kinds = {rule.kind for rule in content.rules}
    assert RuleKind.REGULAR in kinds
    assert RuleKind.PHENOMENON in kinds
    regular = [rule for rule in content.rules if rule.kind is RuleKind.REGULAR]
    assert not any(rule.star for rule in regular)


def test_messages_sorted(content):
    scores = [message.from_score for message in content.messages]
    assert scores == sorted(scores)


def test_json_round_trip(content, tmp_path):
    """Saving to JSON and reading back gives exactly the same content."""
    save_content(content, tmp_path)
    assert load_data(tmp_path) == content


def test_blueprint():
    blueprint = load_blueprint("shlemim")
    assert blueprint.topic == "שלמים"
    assert blueprint.total_questions == 10
