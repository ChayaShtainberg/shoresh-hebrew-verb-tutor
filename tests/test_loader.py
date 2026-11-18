"""Tests for reading the Excel file and the JSON files (shoresh.loader)."""

import pytest
from openpyxl import Workbook

from shoresh.loader import (
    EXCEL_PATH,
    FORM_COLUMNS,
    HEADER_ROW,
    PHENOMENON_COLUMNS,
    REGULAR_RULE_COLUMNS,
    ContentError,
    clean,
    clean_part,
    load_blueprint,
    load_data,
    load_excel,
    load_forms,
    load_rules,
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
    """Empty cells become "", outer spaces are removed, numbers become text."""
    assert clean(None) == ""
    assert clean("  קל  ") == "קל"
    assert clean(40) == "40"


def test_clean_part_turns_dash_into_empty():
    """A dash in a breakdown cell means "nothing here"."""
    assert clean_part("—") == ""
    assert clean_part("-") == ""
    assert clean_part("הִתְ") == "הִתְ"


def test_split_list():
    """A cell with several values becomes a tuple; an empty cell becomes ()."""
    assert split_list("פיעל, פועל,התפעל") == ("פיעל", "פועל", "התפעל")
    assert split_list(None) == ()
    assert split_list("א; ב", ";") == ("א", "ב")


def test_parse_root():
    """A root written with dashes becomes a tuple of letters, spaces ignored."""
    assert parse_root("ש-מ-ר") == ("ש", "מ", "ר")
    assert parse_root(" ש - מ - ר ") == ("ש", "מ", "ר")


def test_parse_analysis():
    """An extra analysis "root, binyan, tense, person" is read into an Analysis."""
    analysis = parse_analysis("ק-מ-ם, פיעל, עבר, נסתר")
    assert analysis.root == ("ק", "מ", "ם")
    assert analysis.binyan == "פיעל"
    assert analysis.person == "נסתר"


def test_parse_analysis_needs_four_parts():
    """An extra analysis with a missing part is an error."""
    with pytest.raises(ContentError):
        parse_analysis("פיעל, עבר, נסתר")


# ---------------------------------------------------------------------------
# Missing sheets and columns (small workbooks built in memory)
# ---------------------------------------------------------------------------


def make_workbook(sheets: dict) -> Workbook:
    """A workbook in memory. `sheets` maps a sheet name to its column names (written in row 3)."""
    workbook = Workbook()
    workbook.remove(workbook.active)  # a new workbook starts with an empty sheet called "Sheet"
    for name, columns in sheets.items():
        sheet = workbook.create_sheet(name)
        for number, column in enumerate(columns, start=1):
            sheet.cell(row=HEADER_ROW, column=number, value=column)
    return workbook


def without(columns: tuple, missing: str) -> tuple:
    """The same columns, without one of them."""
    return tuple(column for column in columns if column != missing)


def test_missing_sheet():
    """A missing sheet stops the loading with an error that names the sheet."""
    with pytest.raises(ContentError, match="צורות"):
        load_forms(make_workbook({}))


def test_forms_need_every_column():
    """The forms sheet must have every column, even an optional one like "דגם"."""
    workbook = make_workbook({"צורות": without(FORM_COLUMNS, "דגם")})
    with pytest.raises(ContentError, match="דגם"):
        load_forms(workbook)


def test_phenomena_need_every_column():
    """The phenomena sheet must have its own columns too, e.g. "סימון ★"."""
    workbook = make_workbook({
        "כללים_רגילים": REGULAR_RULE_COLUMNS,
        "תופעות": without(PHENOMENON_COLUMNS, "סימון ★"),
    })
    with pytest.raises(ContentError, match="סימון ★"):
        load_rules(workbook)


def test_gizra_sheets_need_replaces_column():
    """A gizra sheet must have the column "מחליף את"."""
    workbook = make_workbook({
        "כללים_רגילים": REGULAR_RULE_COLUMNS,
        "תופעות": PHENOMENON_COLUMNS,
        "גזרה ל״י": REGULAR_RULE_COLUMNS,  # no "מחליף את"
    })
    with pytest.raises(ContentError, match="מחליף את"):
        load_rules(workbook)


# ---------------------------------------------------------------------------
# The real Excel file
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def content():
    """Read the Excel file once for all the tests below."""
    return load_excel(EXCEL_PATH)


def test_excel_has_content(content):
    """The real Excel file has forms, rules, messages and all seven binyanim."""
    assert len(content.forms) > 0
    assert len(content.rules) > 0
    assert len(content.messages) > 0
    assert len(content.matrix) == 7


def test_form_defaults(content):
    """Every form got its defaults, and no dash was left in the breakdown."""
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
    """There are regular rules and phenomena, and regular rules never have ★."""
    kinds = {rule.kind for rule in content.rules}
    assert RuleKind.REGULAR in kinds
    assert RuleKind.PHENOMENON in kinds
    regular = [rule for rule in content.rules if rule.kind is RuleKind.REGULAR]
    assert not any(rule.star for rule in regular)


def test_messages_sorted(content):
    """The end messages come sorted by their starting score."""
    scores = [message.from_score for message in content.messages]
    assert scores == sorted(scores)


def test_json_round_trip(content, tmp_path):
    """Saving to JSON and reading back gives exactly the same content."""
    save_content(content, tmp_path)
    assert load_data(tmp_path) == content


def test_blueprint():
    """The blueprint of "שלמים" is read from config/blueprints."""
    blueprint = load_blueprint("shlemim")
    assert blueprint.topic == "שלמים"
    assert blueprint.total_questions == 10
