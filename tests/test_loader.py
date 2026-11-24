"""Tests for reading the Excel file and the JSON files (shoresh.loader)."""

import re

import pytest
from openpyxl import Workbook

from shoresh.loader import (
    DATA_DIR,
    EXCEL_PATH,
    FORM_COLUMNS,
    GIZRA_COLUMNS,
    HEADER_ROW,
    MATRIX_COLUMNS,
    MESSAGE_COLUMNS,
    PHENOMENON_COLUMNS,
    REGULAR_RULE_COLUMNS,
    ContentError,
    clean,
    clean_part,
    load_blueprint,
    load_data,
    load_excel,
    load_forms,
    load_messages,
    load_rules,
    load_topics,
    parse_root,
    read_json,
    save_content,
    split_list,
    write_json,
)
from shoresh.hebrew import same_letter
from shoresh.models import CategoryColor, RuleKind, Topic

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


# ---------------------------------------------------------------------------
# Small workbooks built in memory
# ---------------------------------------------------------------------------


def write_sheet(workbook: Workbook, name: str, columns: tuple, rows: tuple = ()) -> None:
    """Add a sheet: the column names in row 3, then one row per dict (column name -> value)."""
    sheet = workbook.create_sheet(name)
    for number, column in enumerate(columns, start=1):
        sheet.cell(row=HEADER_ROW, column=number, value=column)
    for row_number, row in enumerate(rows, start=HEADER_ROW + 1):
        for number, column in enumerate(columns, start=1):
            sheet.cell(row=row_number, column=number, value=row.get(column))


def make_workbook(sheets: dict) -> Workbook:
    """A workbook in memory. `sheets` maps a sheet name to its column names (written in row 3)."""
    workbook = Workbook()
    workbook.remove(workbook.active)  # a new workbook starts with an empty sheet called "Sheet"
    for name, columns in sheets.items():
        write_sheet(workbook, name, columns)
    return workbook


# ---------------------------------------------------------------------------
# Missing sheets and columns
# ---------------------------------------------------------------------------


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
# A small Excel file where the optional cells are filled in.
# The real file has them all empty, so only this file tests how they are read.
# The values only need the right format; they are not checked as Hebrew grammar.
# ---------------------------------------------------------------------------

FULL_FORM = {
    "מזהה": "V0", "נושא": "שלמים", "צורה מנוקדת": "תִּכְתֹּב",
    "שורש": "כ-ת-ב", "בניין": "קל", "זמן": "עתיד", "גוף": "נוכח",
    "משפט הקשר": "אתה תִּכְתֹּב מכתב.",
    "תחילית": "תִּ", "פ' הפועל": "כְ", "ע' הפועל": "תֹּ", "ל' הפועל": "ב", "סופית": "—",
    "מסיח ניקוד 1": "תְּכַתֵּב", "מסיח ניקוד 2": "תִּכָּתֵב", "מסיח ניקוד 3": "תַּכְתִּיב",
    "גזרה": "שלמים, גרוניות",
    "כתיבים מקובלים": "תכתוב, תכתב",
    "ניקוד חלופי תקין": "תִּכְתוֹב",
    "הערה מיוחדת": "הערה לבדיקה",
    "דגם": "פָּעֵל",
}

EMPTY_FORM = {   # every optional cell is left out, so it is empty in the file
    "מזהה": "V1", "נושא": "שלמים", "צורה מנוקדת": "שָׁמַרְתִּי",
    "שורש": "ש-מ-ר", "בניין": "קל", "זמן": "עבר", "גוף": "מדבר/ת",
    "משפט הקשר": "שָׁמַרְתִּי את הקובץ.",
    "תחילית": "—", "פ' הפועל": "שָׁ", "ע' הפועל": "מַ", "ל' הפועל": "רְ", "סופית": "תִּי",
}

ATTACHED_FORM = {   # a letter attached to a root letter: the ט after the צ
    "מזהה": "V2", "נושא": "שלמים", "צורה מנוקדת": "מִצְטַלֶּמֶת",
    "שורש": "צ-ל-מ", "בניין": "התפעל", "זמן": "הווה", "גוף": "יחידה",
    "משפט הקשר": "הילדה מִצְטַלֶּמֶת.",
    "תחילית": "מִ", "פ' הפועל": "צְטַ", "ע' הפועל": "לֶּ", "ל' הפועל": "מֶ", "סופית": "ת",
}

MISSING_LETTER_FORM = {   # a missing root letter: the נ of נ-פ-ל is not in the word
    "מזהה": "V3", "נושא": "פ״נ", "צורה מנוקדת": "יִפֹּל",
    "שורש": "נ-פ-ל", "בניין": "קל", "זמן": "עתיד", "גוף": "נסתר",
    "משפט הקשר": "הספר יִפֹּל מהמדף.",
    "תחילית": "יִ", "פ' הפועל": "—", "ע' הפועל": "פֹּ", "ל' הפועל": "ל", "סופית": "—",
}

REGULAR_RULES = (
    {"מזהה": "R0", "כלל": "כלל עם כמה ערכים", "בניין": "פיעל, פועל",
     "זמן": "עבר, הווה", "גוף": "נסתר, נסתרת", "חלק": "פ'"},
    {"מזהה": "R1", "כלל": "כלל בלי תנאים", "חלק": "סופית"},
)

PHENOMENA = (
    {"מזהה": "T0", "כלל": "תופעה עם כל התנאים", "בניין": "התפעל", "חלק": "פ'",
     "שורשים": "י-כ-ל, ש-כ-ב", "מקום האות": "פ'", "אותיות": "ס, שׁ, שׂ",
     "מחליף את": "R1", "סימון ★": "כן", "דגם": "פָּעוּל"},
)

GIZRA_RULES = (
    {"מזהה": "G0", "כלל": "כלל גזרה", "חלק": "ל'", "מחליף את": "R0"},
)

MESSAGES = (   # deliberately not in order: the loader sorts them
    {"מציון": 60, "טקסט": "טוב"},
    {"מציון": 0, "טקסט": "התחלה"},
)

MATRIX = (
    {"בניין": "קל", "עבר": "כן", "הווה": "כן", "עתיד": "כן", "ציווי": "כן", "שם הפועל": "כן"},
    {"בניין": "פועל", "עבר": "כן", "הווה": "כן", "עתיד": "כן", "ציווי": "לא", "שם הפועל": "לא"},
)


def make_small_excel(path) -> None:
    """Write the small Excel file above to `path`, with every sheet the loader reads."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    write_sheet(workbook, "הודעות", MESSAGE_COLUMNS, MESSAGES)
    write_sheet(workbook, "מטריצת_קיום", MATRIX_COLUMNS, MATRIX)
    write_sheet(workbook, "כללים_רגילים", REGULAR_RULE_COLUMNS, REGULAR_RULES)
    write_sheet(workbook, "תופעות", PHENOMENON_COLUMNS, PHENOMENA)
    write_sheet(workbook, "גזרה ל״י", GIZRA_COLUMNS, GIZRA_RULES)
    write_sheet(workbook, "צורות", FORM_COLUMNS,
                (FULL_FORM, EMPTY_FORM, ATTACHED_FORM, MISSING_LETTER_FORM))
    workbook.save(path)


@pytest.fixture
def small(tmp_path):
    """The small Excel file, saved in a temporary folder and loaded with load_excel."""
    path = tmp_path / "small.xlsx"
    make_small_excel(path)
    return load_excel(path)


def by_id(items, item_id):
    """The form or rule with this id."""
    return next(item for item in items if item.id == item_id)


def test_small_excel_loads(small):
    """Every sheet of the small file is read."""
    assert [form.id for form in small.forms] == ["V0", "V1", "V2", "V3"]
    assert [rule.id for rule in small.rules] == ["R0", "R1", "T0", "G0"]
    assert len(small.messages) == 2
    assert set(small.matrix) == {"קל", "פועל"}


def test_filled_optional_cells_are_read(small):
    """A form with every optional cell filled in keeps all of them."""
    form = by_id(small.forms, "V0")
    assert form.gizrot == ("שלמים", "גרוניות")
    assert form.spellings == ("תכתוב", "תכתב")
    assert form.alt_nikud == ("תִּכְתוֹב",)
    assert form.distractors == ("תְּכַתֵּב", "תִּכָּתֵב", "תַּכְתִּיב")
    assert form.can_be_generation_question
    assert form.special_note == "הערה לבדיקה"
    assert form.pattern == "פָּעֵל"


def test_empty_optional_cells_get_defaults(small):
    """A form with empty optional cells gets the defaults: gizra = topic, spelling = no nikud."""
    form = by_id(small.forms, "V1")
    assert form.gizrot == ("שלמים",)
    assert form.spellings == ("שמרתי",)
    assert form.alt_nikud == ()
    assert form.distractors == ()
    assert not form.can_be_generation_question
    assert form.special_note is None
    assert form.pattern is None


def test_breakdown_cells_are_read(small):
    """A dash becomes an empty part, and a root cell is split into the letter and what is attached."""
    assert by_id(small.forms, "V0").suffix == ""
    assert by_id(small.forms, "V1").prefix == ""
    assert by_id(small.forms, "V0").root_cells["פ'"] == ("כְ", "")


def test_root_cells_with_attached_and_missing_letters(small):
    """A root cell keeps the root letter apart from an attached letter, and "—" gives an empty cell."""
    attached = by_id(small.forms, "V2")
    assert attached.pe == "צְטַ"
    assert attached.root_cells["פ'"] == ("צְ", "טַ")
    assert attached.root_cells["ע'"] == ("לֶּ", "")
    missing = by_id(small.forms, "V3")
    assert missing.pe == ""
    assert missing.root_cells["פ'"] == ("", "")
    assert missing.root_cells["ע'"] == ("פֹּ", "")


def test_rule_lists_are_split(small):
    """Cells with several values become tuples, and empty conditions become ()."""
    rule = by_id(small.rules, "R0")
    assert rule.binyanim == ("פיעל", "פועל")
    assert rule.tenses == ("עבר", "הווה")
    assert rule.persons == ("נסתר", "נסתרת")
    empty = by_id(small.rules, "R1")
    assert (empty.binyanim, empty.tenses, empty.persons, empty.replaces) == ((), (), (), ())


def test_phenomenon_columns_are_read(small):
    """Roots, letter position, letters, replaces, ★ and pattern of a phenomenon are read."""
    rule = by_id(small.rules, "T0")
    assert rule.kind is RuleKind.PHENOMENON
    assert rule.roots == (("י", "כ", "ל"), ("ש", "כ", "ב"))
    assert rule.root_position == "פ'"
    assert rule.letters == ("ס", "שׁ", "שׂ")
    assert rule.replaces == ("R1",)
    assert rule.star
    assert rule.pattern == "פָּעוּל"


def test_gizra_sheet_is_read(small):
    """A gizra sheet gives gizra rules: the gizra name from the sheet name, always with ★."""
    rule = by_id(small.rules, "G0")
    assert rule.kind is RuleKind.GIZRA
    assert rule.gizra == "ל״י"
    assert rule.star
    assert rule.replaces == ("R0",)


def test_matrix_is_read(small):
    """Only the tenses marked "כן" exist in a binyan."""
    assert small.matrix["קל"] == ("עבר", "הווה", "עתיד", "ציווי", "שם הפועל")
    assert small.matrix["פועל"] == ("עבר", "הווה", "עתיד")


def test_messages_are_sorted_by_score(small):
    """Messages come sorted by their starting score, and the score is a number."""
    assert [message.from_score for message in small.messages] == [0.0, 60.0]
    assert small.messages[0].text == "התחלה"


def test_message_score_must_be_a_number():
    """A starting score that is not a number is an error, shown alone without Python's own error before it."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    write_sheet(workbook, "הודעות", MESSAGE_COLUMNS, ({"מציון": "שישים", "טקסט": "טוב"},))
    with pytest.raises(ContentError, match="מציון") as error:
        load_messages(workbook)
    assert error.value.__suppress_context__   # "from None": the ValueError is not printed


def test_small_excel_json_round_trip(small, tmp_path):
    """Filled optional fields also survive saving to JSON and reading back."""
    save_content(small, tmp_path)
    assert load_data(tmp_path) == small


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
        for root_letter, (letter, _attached) in zip(form.root, form.root_cells.values()):
            if letter:
                assert same_letter(letter, root_letter), f"{form.id}: {letter} is not {root_letter}"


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


def test_data_folder_is_up_to_date(content):
    """The JSON files in data/ match the Excel file, so the app does not show old content."""
    assert load_data(DATA_DIR) == content, (
        "קבצי ה-JSON בתיקייה data לא תואמים לקובץ האקסל. "
        "הריצי: python -m shoresh.loader"
    )


def test_json_round_trip(content, tmp_path):
    """Saving to JSON and reading back gives exactly the same content."""
    save_content(content, tmp_path)
    assert load_data(tmp_path) == content


def test_blueprint():
    """The blueprint of "שלמים" is read from config/blueprints, with all its limits."""
    blueprint = load_blueprint("shlemim")
    assert blueprint.topic == "שלמים"
    assert blueprint.total_questions == 10
    assert (blueprint.min_per_binyan, blueprint.max_per_binyan) == (1, 2)
    assert blueprint.max_per_root == 1
    assert (blueprint.min_star_forms, blueprint.max_star_forms) == (0, 2)
    assert (blueprint.exams_per_session, blueprint.mixed_exam_forms) == (3, 3)
    assert blueprint.min_forms == 33


# ---------------------------------------------------------------------------
# The topics of the entry screen (config/topics.json)
# ---------------------------------------------------------------------------

# The seven colors chosen on 24.11.2026, in order. The mustard (third) is darker as text, so that it can be read.
CHOSEN_COLORS = (
    CategoryColor("#236473", "#236473"), CategoryColor("#476D2D", "#476D2D"),
    CategoryColor("#C09200", "#8F6D00"), CategoryColor("#B45210", "#B45210"),
    CategoryColor("#AA1E5D", "#AA1E5D"), CategoryColor("#65195A", "#65195A"),
    CategoryColor("#183C5C", "#183C5C"),
)


def test_real_topics():
    """The real file: the seven colors in their order, and one topic, גזרת השלמים, in focus."""
    topics = load_topics()
    assert topics.colors == CHOSEN_COLORS
    assert topics.topics == (Topic("יסודות", "גזרת השלמים", "כָּתַב, נִכְתַּב", "shlemim", True),)


def write_topics(folder, topics, colors=2, blueprints=("shlemim", "pn")):
    """Write a topics.json and empty blueprint files in `folder`, and return the paths to load them."""
    (folder / "blueprints").mkdir()
    for name in blueprints:
        (folder / "blueprints" / f"{name}.json").write_text("{}", encoding="utf-8")
    write_json(folder / "topics.json", {
        "category_colors": [{"strip": f"#00000{n}", "text": f"#11111{n}"} for n in range(colors)],
        "topics": topics,
    })
    return folder / "topics.json", folder / "blueprints"


def item(category, name, blueprint, **more):
    """One topic as it is written in topics.json."""
    return {"category": category, "name": name, "example": "דוגמה", "blueprint": blueprint, **more}


def test_topics_are_read_with_in_focus(tmp_path):
    """Every field is read; in_focus is True when it is missing, and can be set to false."""
    path, blueprints = write_topics(tmp_path, [item("יסודות", "שלמים", "shlemim"),
                                               item("חסרים", 'פ"נ', "pn", in_focus=False)])
    topics = load_topics(path, blueprints)
    assert [(t.category, t.name, t.blueprint, t.in_focus) for t in topics.topics] == [
        ("יסודות", "שלמים", "shlemim", True), ("חסרים", 'פ"נ', "pn", False)]
    assert topics.colors == (CategoryColor("#000000", "#111110"), CategoryColor("#000001", "#111111"))


@pytest.mark.parametrize("topics, colors, message", [
    ([item("יסודות", "שלמים", "shlemim"), item("חסרים", 'פ"נ', "lo")], 2,
     'לנושא "פ"נ" אין מפרט מבחן: config/blueprints/lo.json'),
    ([item("יסודות", "שלמים", "shlemim"), item("יסודות", "שוב", "shlemim")], 2,
     'המפרט "shlemim" מופיע ביותר מנושא אחד'),
    ([item("יסודות", "שלמים", "shlemim"), item("חסרים", 'פ"נ', "pn"), item("יסודות", "ג", "g")], 3,
     'הנושאים של הקטגוריה "יסודות" לא נמצאים ברצף'),
    ([item("יסודות", "שלמים", "shlemim"), item("חסרים", 'פ"נ', "pn")], 1,
     "יש 2 קטגוריות, ורק 1 צבעים"),
], ids=["no-blueprint", "same-blueprint", "category-apart", "few-colors"])
def test_topic_mistakes_stop_the_loading(tmp_path, topics, colors, message):
    """A missing blueprint, a blueprint twice, a category in two places, or too few colors: a Hebrew error."""
    path, blueprints = write_topics(tmp_path, topics, colors, blueprints=("shlemim", "pn", "g"))
    with pytest.raises(ContentError, match=re.escape(message)):
        load_topics(path, blueprints)


@pytest.mark.parametrize("value", ["236473", "#23647", "#2364733", "#23647G", "red"])
def test_color_must_be_written_with_a_hash_and_six_digits(tmp_path, value):
    """A color that is not "#" and six hexadecimal digits stops the loading."""
    path, blueprints = write_topics(tmp_path, [item("יסודות", "שלמים", "shlemim")], colors=1)
    data = read_json(path)
    data["category_colors"][0]["text"] = value
    write_json(path, data)
    with pytest.raises(ContentError, match=f'הצבע "{re.escape(value)}" לא כתוב כמו "#236473"'):
        load_topics(path, blueprints)
