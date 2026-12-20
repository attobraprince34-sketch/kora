"""The standard library XLSX writer: package structure, typed cells and limits."""

import datetime
import zipfile
from decimal import Decimal
from typing import IO, Any
from xml.etree import ElementTree as ET

import pytest

from kora import xlsx
from kora.xlsx import cell, clean_text, column_name, sheet_name, write_xlsx

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
}
STAMP = datetime.datetime(2026, 12, 20, 9, 0, tzinfo=datetime.timezone.utc)


def read(workbook: IO[bytes]) -> dict[str, ET.Element]:
    """Parse every XML part (any malformed part fails the test), then close the file."""
    with workbook, zipfile.ZipFile(workbook) as archive:
        assert archive.testzip() is None
        return {name: ET.fromstring(archive.read(name)) for name in archive.namelist()}  # noqa: S314 - our own output


def values(sheet: ET.Element) -> list[list[tuple[str, str, str]]]:
    """(type, style, text) of every cell, row by row."""
    rows = []
    for row in sheet.iterfind(".//m:row", NS):
        cells = []
        for c in row.iterfind("m:c", NS):
            text = "".join(c.itertext())
            cells.append((c.get("t", "n"), c.get("s", "0"), text))
        rows.append(cells)
    return rows


def test_package_parts_and_relations() -> None:
    parts = read(write_xlsx(["Name"], [["Ada"]], title="Customers", created=STAMP))
    assert set(parts) == {
        "[Content_Types].xml",
        "_rels/.rels",
        "docProps/core.xml",
        "xl/_rels/workbook.xml.rels",
        "xl/styles.xml",
        "xl/worksheets/sheet1.xml",
        "xl/workbook.xml",
    }
    overrides = {
        o.get("PartName") for o in parts["[Content_Types].xml"].iterfind("ct:Override", NS)
    }
    assert overrides == {
        "/xl/workbook.xml",
        "/xl/worksheets/sheet1.xml",
        "/xl/styles.xml",
        "/docProps/core.xml",
    }
    workbook = parts["xl/workbook.xml"]
    assert workbook.find(".//m:sheet", NS).get("name") == "Customers"  # type: ignore[union-attr]
    defined = workbook.find(".//m:definedName", NS)
    assert defined is not None
    assert defined.text == "'Customers'!$A$1:$A$2"
    core = ET.tostring(parts["docProps/core.xml"], encoding="unicode")
    assert "2026-12-20T09:00:00Z" in core
    assert "Customers" in core
    styles = parts["xl/styles.xml"]
    assert styles.find("m:cellXfs", NS).get("count") == "5"  # type: ignore[union-attr]


def test_header_is_bold_frozen_and_filtered() -> None:
    parts = read(write_xlsx(["Name", "A long column heading"], [["x", 1], ["y", 2]]))
    sheet = parts["xl/worksheets/sheet1.xml"]
    assert values(sheet)[0] == [
        ("inlineStr", "1", "Name"),
        ("inlineStr", "1", "A long column heading"),
    ]
    pane = sheet.find(".//m:pane", NS)
    assert pane is not None
    assert pane.get("state") == "frozen"
    assert pane.get("ySplit") == "1"
    filtered = sheet.find("m:autoFilter", NS)
    assert filtered is not None
    assert filtered.get("ref") == "A1:B3"
    widths = [c.get("width") for c in sheet.iterfind(".//m:col", NS)]
    assert widths == [str(xlsx.MIN_WIDTH), "23"]


def test_typed_cells() -> None:
    row: list[Any] = [
        'Ada <&> "x"',
        42,
        Decimal("19.90"),
        1.5,
        True,
        datetime.date(2026, 12, 20),
        datetime.datetime(2026, 12, 20, 12, 0),
        datetime.time(6, 0),
        None,
        "=SUM(A1)",
    ]
    sheet = read(write_xlsx([f"c{n}" for n in range(10)], [row]))["xl/worksheets/sheet1.xml"]
    assert values(sheet)[1] == [
        ("inlineStr", "0", 'Ada <&> "x"'),
        ("n", "0", "42"),
        ("n", "0", "19.90"),
        ("n", "0", "1.5"),
        ("b", "0", "1"),
        ("n", "2", "46376"),
        ("n", "3", "46376.5"),
        ("n", "4", "0.25"),
        ("inlineStr", "0", "=SUM(A1)"),  # text, never a formula
    ]
    assert sheet.find(".//m:f", NS) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (10**15, "1000000000000000"),
        (float("inf"), "inf"),
        (Decimal("NaN"), "NaN"),
        (datetime.date(1900, 2, 28), "1900-02-28"),
        (datetime.datetime(1899, 1, 1, 1, 0), "1899-01-01T01:00:00"),
    ],
)
def test_values_a_spreadsheet_would_misread_are_text(value: Any, expected: str) -> None:
    element = ET.fromstring(f'<x xmlns="{NS["m"]}">{cell("A1", value)}</x>')  # noqa: S314 - our own output
    c = element.find("m:c", NS)
    assert c is not None
    assert c.get("t") == "inlineStr"
    assert "".join(c.itertext()) == expected


def test_aware_date_times_keep_their_wall_clock() -> None:
    aware = datetime.datetime(2026, 12, 20, 12, 0, tzinfo=datetime.timezone.utc)
    assert cell("A1", aware) == cell("A1", aware.replace(tzinfo=None))


def test_text_is_cleaned_and_cut() -> None:
    assert clean_text("a\x00b\x1fc\td\n<") == "abc\td\n&lt;"
    assert len(clean_text("x" * 40_000)) == xlsx.MAX_TEXT


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Orders", "Orders"),
        ("a/b:c [d]*?\\e", "a b c d e"),
        ("'quoted'", "quoted"),
        ("x" * 40, "x" * 31),
        ("[]", "Sheet1"),
        ("", "Sheet1"),
    ],
)
def test_sheet_names(title: str, expected: str) -> None:
    assert sheet_name(title) == expected


def test_quotes_in_the_sheet_name_are_escaped() -> None:
    workbook = read(write_xlsx(["a"], [], title='Bob\'s "list"'))["xl/workbook.xml"]
    assert workbook.find(".//m:sheet", NS).get("name") == 'Bob\'s "list"'  # type: ignore[union-attr]
    defined = workbook.find(".//m:definedName", NS)
    assert defined is not None
    assert defined.text == "'Bob''s \"list\"'!$A$1:$A$1"


@pytest.mark.parametrize(
    ("index", "name"), [(0, "A"), (25, "Z"), (26, "AA"), (701, "ZZ"), (702, "AAA")]
)
def test_column_names(index: int, name: str) -> None:
    assert column_name(index) == name


def test_rows_and_cells_are_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(xlsx, "MAX_ROWS", 3)
    sheet = read(write_xlsx(["a"], ([n, "extra"] for n in range(10))))["xl/worksheets/sheet1.xml"]
    assert [[text for _, _, text in row] for row in values(sheet)] == [["a"], ["0"], ["1"]]


def test_a_sheet_without_header() -> None:
    parts = read(write_xlsx([], [[1, 2]]))
    sheet = parts["xl/worksheets/sheet1.xml"]
    assert values(sheet) == [[("n", "0", "1"), ("n", "0", "2")]]
    assert sheet.find("m:autoFilter", NS) is None
    assert sheet.find("m:cols", NS) is None
    assert parts["xl/workbook.xml"].find(".//m:definedName", NS) is None


def test_the_workbook_is_a_file_on_disk() -> None:
    workbook = write_xlsx(["n"], ([n] for n in range(5000)))
    assert workbook.seekable()
    assert workbook.tell() == 0
    assert isinstance(workbook.fileno(), int)  # a real file, not a buffer in memory
    assert len(values(read(workbook)["xl/worksheets/sheet1.xml"])) == 5001
