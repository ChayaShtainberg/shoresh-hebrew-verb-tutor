"""Read the content Excel file and turn it into model objects and JSON files.

Run from the project root:
    python -m shoresh.loader

The Excel file is read only here. The rest of the system reads the JSON
files in data/, which this module also knows how to load back.
"""

import json
import re
import unicodedata
import warnings
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from pathlib import Path

from openpyxl import load_workbook

from shoresh.hebrew import strip_nikud
from shoresh.models import (
    TENSES,
    Analysis,
    Blueprint,
    CategoryColor,
    EndMessage,
    Form,
    Rule,
    RuleKind,
    Topic,
    TopicList,
)

# ---------------------------------------------------------------------------
# Paths and layout of the Excel file
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]   # src/shoresh/loader.py -> the project folder
EXCEL_PATH = PROJECT_ROOT / "content" / "shoresh-content.xlsx"
DATA_DIR = PROJECT_ROOT / "data"
BLUEPRINTS_DIR = PROJECT_ROOT / "config" / "blueprints"
TOPICS_PATH = PROJECT_ROOT / "config" / "topics.json"

HEADER_ROW = 3                     # row 1: title, row 2: explanation, row 3: column names
EMPTY_MARKS = {"—", "–", "-"}      # what "nothing here" looks like in a breakdown cell
GIZRA_SHEET_PREFIX = "גזרה "       # every sheet whose name starts with this holds gizra rules

# Every column must exist in its sheet, even when most of its cells are empty.
# A column whose name was mistyped would otherwise be read as empty without any error.
FORM_COLUMNS = (
    "מזהה", "נושא", "צורה מנוקדת", "שורש", "בניין", "זמן", "גוף",
    "משפט הקשר", "תחילית", "פ' הפועל", "ע' הפועל", "ל' הפועל", "סופית",
    "מסיח ניקוד 1", "מסיח ניקוד 2", "מסיח ניקוד 3", "גזרה", "כתיבים מקובלים",
    "ניקוד חלופי תקין", "הערה מיוחדת", "דגם",
)
REGULAR_RULE_COLUMNS = ("מזהה", "כלל", "בניין", "זמן", "גוף", "חלק")
PHENOMENON_COLUMNS = REGULAR_RULE_COLUMNS + (
    "שורשים", "מקום האות", "אותיות", "מחליף את", "סימון ★", "דגם",
)
GIZRA_COLUMNS = REGULAR_RULE_COLUMNS + ("מחליף את",)
MESSAGE_COLUMNS = ("מציון", "טקסט")
MATRIX_COLUMNS = ("בניין",) + TENSES


class ContentError(Exception):
    """The Excel file is missing a sheet or a column, or a value cannot be read."""


@dataclass(frozen=True)
class Content:
    """Everything that comes from the Excel file."""
    forms: tuple[Form, ...]
    rules: tuple[Rule, ...]
    messages: tuple[EndMessage, ...]
    matrix: dict[str, tuple[str, ...]]   # binyan -> the tenses that exist in it


# ---------------------------------------------------------------------------
# Small helpers for reading cells
# ---------------------------------------------------------------------------

def clean(value) -> str:
    """A cell as clean text: no outer spaces, nikud in one standard order, "" for an empty cell."""
    if value is None:
        return ""
    return unicodedata.normalize("NFC", str(value)).strip()


def clean_part(value) -> str:
    """A breakdown cell: "—" becomes an empty string."""
    text = clean(value)
    return "" if text in EMPTY_MARKS else text


def split_list(value, separator: str = ",") -> tuple[str, ...]:
    """A cell with several values, e.g. "פיעל, פועל" -> ("פיעל", "פועל"). An empty cell gives ()."""
    return tuple(item.strip() for item in clean(value).split(separator) if item.strip())


def parse_root(value) -> tuple[str, ...]:
    """"ש-מ-ר" -> ("ש", "מ", "ר")."""
    return tuple(letter.strip() for letter in clean(value).split("-") if letter.strip())


# ---------------------------------------------------------------------------
# Reading sheets
# ---------------------------------------------------------------------------

def read_sheet(workbook, sheet_name: str, required_columns) -> list[dict]:
    """All non-empty rows of a sheet, each as a dict from column name to cell value."""
    if sheet_name not in workbook.sheetnames:
        raise ContentError(f'חסרה הלשונית "{sheet_name}" בקובץ האקסל')
    sheet = workbook[sheet_name]

    headers = [clean(cell.value) for cell in sheet[HEADER_ROW]]
    missing = [column for column in required_columns if column not in headers]
    if missing:
        raise ContentError(f'בלשונית "{sheet_name}" חסרות העמודות: {", ".join(missing)}')

    rows = []
    for values in sheet.iter_rows(min_row=HEADER_ROW + 1, values_only=True):
        if all(clean(value) == "" for value in values):
            continue  # skip empty rows
        rows.append(dict(zip(headers, values)))
    return rows


def form_from_row(row: dict) -> Form:
    """Build a Form from one row of the sheet "צורות", filling in the defaults for empty cells."""
    topic = clean(row["נושא"])
    voweled = clean(row["צורה מנוקדת"])
    distractors = (clean(row[f"מסיח ניקוד {i}"]) for i in (1, 2, 3))
    return Form(
        id=clean(row["מזהה"]),
        topic=topic,
        voweled=voweled,
        analysis=Analysis(
            root=parse_root(row["שורש"]),
            binyan=clean(row["בניין"]),
            tense=clean(row["זמן"]),
            person=clean(row["גוף"]),
        ),
        context=clean(row["משפט הקשר"]),
        prefix=clean_part(row["תחילית"]),
        pe=clean_part(row["פ' הפועל"]),
        ayin=clean_part(row["ע' הפועל"]),
        lamed=clean_part(row["ל' הפועל"]),
        suffix=clean_part(row["סופית"]),
        gizrot=split_list(row["גזרה"]) or (topic,),
        spellings=split_list(row["כתיבים מקובלים"]) or (strip_nikud(voweled),),
        alt_nikud=split_list(row["ניקוד חלופי תקין"]),
        distractors=tuple(d for d in distractors if d),
        special_note=clean(row["הערה מיוחדת"]) or None,
        pattern=clean(row["דגם"]) or None,
    )


def rule_from_row(row: dict, kind: RuleKind, gizra: str | None = None) -> Rule:
    """Build a Rule from one row of a rules sheet (regular, phenomena or gizra)."""
    # row[...] for the columns that every rules sheet has.
    # row.get(...) for the columns that only some sheets have: the regular rules sheet has
    # no "מחליף את", "דגם" etc., and get() gives None ("none") for them. Phenomena and
    # gizra sheets were already checked for their own columns in read_sheet.
    if kind is RuleKind.PHENOMENON:
        star = clean(row.get("סימון ★")) == "כן"
    else:
        star = kind is RuleKind.GIZRA   # gizra rules are always shown with ★
    return Rule(
        id=clean(row["מזהה"]),
        text=clean(row["כלל"]),
        kind=kind,
        part=clean(row["חלק"]),
        binyanim=split_list(row["בניין"]),
        tenses=split_list(row["זמן"]),
        persons=split_list(row["גוף"]),
        replaces=split_list(row.get("מחליף את")),
        star=star,
        root_position=clean(row.get("מקום האות")) or None,
        letters=split_list(row.get("אותיות")),
        pattern=clean(row.get("דגם")) or None,
        roots=tuple(parse_root(text) for text in split_list(row.get("שורשים"))),
        gizra=gizra,
    )


def load_forms(workbook) -> tuple[Form, ...]:
    """Read all the forms from the sheet "צורות"."""
    return tuple(form_from_row(row) for row in read_sheet(workbook, "צורות", FORM_COLUMNS))


def load_rules(workbook) -> tuple[Rule, ...]:
    """Regular rules first, then phenomena, then every gizra sheet."""
    rules = [rule_from_row(row, RuleKind.REGULAR)
             for row in read_sheet(workbook, "כללים_רגילים", REGULAR_RULE_COLUMNS)]
    rules += [rule_from_row(row, RuleKind.PHENOMENON)
              for row in read_sheet(workbook, "תופעות", PHENOMENON_COLUMNS)]
    for sheet_name in workbook.sheetnames:
        if sheet_name.startswith(GIZRA_SHEET_PREFIX):
            gizra = sheet_name[len(GIZRA_SHEET_PREFIX):].strip()
            rules += [rule_from_row(row, RuleKind.GIZRA, gizra)
                      for row in read_sheet(workbook, sheet_name, GIZRA_COLUMNS)]
    return tuple(rules)


def load_messages(workbook) -> tuple[EndMessage, ...]:
    """Read the end-of-exam messages, sorted by their starting score."""
    messages = []
    for row in read_sheet(workbook, "הודעות", MESSAGE_COLUMNS):
        try:
            from_score = float(row["מציון"])
        except (TypeError, ValueError):
            raise ContentError(f'בלשונית "הודעות", הערך בעמודה "מציון" אינו מספר: {row["מציון"]}') from None
        messages.append(EndMessage(from_score, clean(row["טקסט"])))
    return tuple(sorted(messages, key=lambda message: message.from_score))


def load_matrix(workbook) -> dict[str, tuple[str, ...]]:
    """Read which tenses exist in each binyan, from the sheet "מטריצת_קיום"."""
    matrix = {}
    for row in read_sheet(workbook, "מטריצת_קיום", MATRIX_COLUMNS):
        binyan = clean(row["בניין"])
        matrix[binyan] = tuple(tense for tense in TENSES if clean(row[tense]) == "כן")
    return matrix


def load_excel(path: Path = EXCEL_PATH) -> Content:
    """Read the whole Excel file."""
    with warnings.catch_warnings():
        # openpyxl warns that it cannot read Excel's drop-down lists. We don't need them.
        warnings.simplefilter("ignore", UserWarning)
        workbook = load_workbook(path, data_only=True)
    return Content(
        forms=load_forms(workbook),
        rules=load_rules(workbook),
        messages=load_messages(workbook),
        matrix=load_matrix(workbook),
    )


# ---------------------------------------------------------------------------
# JSON: writing and reading back
# ---------------------------------------------------------------------------

def to_jsonable(value):
    """Turn model objects into plain lists, dicts, strings and numbers that JSON can store."""
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {field.name: to_jsonable(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: to_jsonable(item) for key, item in value.items()}
    return value


def write_json(path: Path, value) -> None:
    """Write a value (model objects included) to a JSON file, keeping Hebrew readable."""
    path.write_text(json.dumps(to_jsonable(value), ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path: Path):
    """Read a JSON file into plain lists, dicts, strings and numbers."""
    return json.loads(path.read_text(encoding="utf-8"))


def save_content(content: Content, folder: Path = DATA_DIR) -> None:
    """Write the content to four JSON files: forms, rules, messages and matrix."""
    folder.mkdir(parents=True, exist_ok=True)
    write_json(folder / "forms.json", content.forms)
    write_json(folder / "rules.json", content.rules)
    write_json(folder / "messages.json", content.messages)
    write_json(folder / "matrix.json", content.matrix)


def analysis_from_dict(data: dict) -> Analysis:
    """Build an Analysis from its JSON dict."""
    return Analysis(tuple(data["root"]), data["binyan"], data["tense"], data["person"])


def form_from_dict(data: dict) -> Form:
    """Build a Form from its JSON dict."""
    return Form(
        id=data["id"],
        topic=data["topic"],
        voweled=data["voweled"],
        analysis=analysis_from_dict(data["analysis"]),
        context=data["context"],
        prefix=data["prefix"],
        pe=data["pe"],
        ayin=data["ayin"],
        lamed=data["lamed"],
        suffix=data["suffix"],
        gizrot=tuple(data["gizrot"]),
        spellings=tuple(data["spellings"]),
        alt_nikud=tuple(data["alt_nikud"]),
        distractors=tuple(data["distractors"]),
        special_note=data["special_note"],
        pattern=data["pattern"],
    )


def rule_from_dict(data: dict) -> Rule:
    """Build a Rule from its JSON dict."""
    return Rule(
        id=data["id"],
        text=data["text"],
        kind=RuleKind(data["kind"]),
        part=data["part"],
        binyanim=tuple(data["binyanim"]),
        tenses=tuple(data["tenses"]),
        persons=tuple(data["persons"]),
        replaces=tuple(data["replaces"]),
        star=data["star"],
        root_position=data["root_position"],
        letters=tuple(data["letters"]),
        pattern=data["pattern"],
        roots=tuple(tuple(root) for root in data["roots"]),
        gizra=data["gizra"],
    )


def load_data(folder: Path = DATA_DIR) -> Content:
    """Read the JSON files back into model objects. This is what the app uses."""
    return Content(
        forms=tuple(form_from_dict(item) for item in read_json(folder / "forms.json")),
        rules=tuple(rule_from_dict(item) for item in read_json(folder / "rules.json")),
        messages=tuple(EndMessage(item["from_score"], item["text"])
                       for item in read_json(folder / "messages.json")),
        matrix={binyan: tuple(tenses) for binyan, tenses in read_json(folder / "matrix.json").items()},
    )


def load_blueprint(topic_file: str, folder: Path = BLUEPRINTS_DIR) -> Blueprint:
    """Read one exam blueprint, e.g. load_blueprint("shlemim")."""
    return Blueprint(**read_json(folder / f"{topic_file}.json"))


# A color in topics.json: "#" and six hexadecimal digits, e.g. "#236473".
COLOR_PATTERN = re.compile(r"#[0-9A-Fa-f]{6}")


def load_topics(path: Path = TOPICS_PATH, blueprints: Path = BLUEPRINTS_DIR) -> TopicList:
    """Read the topics of the entry screen and the category colors, and stop at a mistake in them."""
    data = read_json(path)
    colors = tuple(CategoryColor(**item) for item in data["category_colors"])
    topics = tuple(Topic(**item) for item in data["topics"])
    for color in colors:
        for value in (color.strip, color.text):
            if not COLOR_PATTERN.fullmatch(value):
                raise ContentError(f'בקובץ topics.json, הצבע "{value}" לא כתוב כמו "#236473"')
    seen = set()
    for topic in topics:
        if topic.blueprint in seen:
            raise ContentError(f'בקובץ topics.json, המפרט "{topic.blueprint}" מופיע ביותר מנושא אחד')
        seen.add(topic.blueprint)
        if not (blueprints / f"{topic.blueprint}.json").exists():
            raise ContentError(f'בקובץ topics.json, לנושא "{topic.name}" אין מפרט מבחן: '
                               f"config/blueprints/{topic.blueprint}.json")
    categories = [topic.category for topic in topics]
    order = [category for number, category in enumerate(categories)
             if number == 0 or category != categories[number - 1]]
    for category in order:
        if order.count(category) > 1:
            raise ContentError(f'בקובץ topics.json, הנושאים של הקטגוריה "{category}" לא נמצאים ברצף')
    if len(order) > len(colors):
        raise ContentError(f"בקובץ topics.json יש {len(order)} קטגוריות, ורק {len(colors)} צבעים")
    return TopicList(colors, topics)


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def main() -> None:
    """Read the Excel file, save it as JSON in data/, print a summary, then the content problems."""
    # Imported here and not at the top: validate.py imports this module,
    # so importing it at the top would make a circular import, which fails.
    from shoresh.validate import DEFAULT_BLUEPRINT, report, validate

    content = load_excel()
    save_content(content)
    print(f"נטענו {len(content.forms)} צורות, {len(content.rules)} כללים, "
          f"{len(content.messages)} הודעות, {len(content.matrix)} בניינים במטריצה.")
    print(f"קבצי JSON נשמרו בתיקייה: {DATA_DIR}")
    print()
    print(report(validate(content, load_blueprint(DEFAULT_BLUEPRINT))))


if __name__ == "__main__":
    main()
