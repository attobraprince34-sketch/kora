"""A minimal XLSX (Office Open XML spreadsheet) writer, standard library only.

One worksheet with a bold, frozen header row and an auto-filter. Cells are typed:
numbers, booleans, dates, times and date-times are real spreadsheet values with a
display format, so they can be summed and sorted. Text is written as inline
strings, which spreadsheets never evaluate as formulas. Rows are written as they
come into a temporary file on disk: memory stays flat whatever their number.
"""

from __future__ import annotations

import datetime
import math
import re
import tempfile
import zipfile
from decimal import Decimal
from typing import IO, TYPE_CHECKING, Final
from xml.sax.saxutils import escape, quoteattr

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

Value = str | int | float | Decimal | bool | datetime.date | datetime.time | None

MAX_ROWS: Final = 1_048_576
MAX_COLUMNS: Final = 16_384
MAX_TEXT: Final = 32_767
MIN_WIDTH: Final = 8
MAX_WIDTH: Final = 60
EPOCH: Final = datetime.datetime(1899, 12, 30)
FIRST_DAY: Final = datetime.datetime(1900, 3, 1)
"""Earlier dates are written as text (spreadsheets count a 29 February 1900)."""
MAX_EXACT_INTEGER: Final = 10**15 - 1
"""Larger integers are written as text: spreadsheets keep 15 significant digits."""

# Characters XML 1.0 forbids (control characters but tab, line feed, carriage return).
_ILLEGAL: Final = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_SHEET_NAME_FORBIDDEN: Final = re.compile(r"[\[\]:*?/\\\s]+")

_XML: Final = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_MAIN: Final = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_PACKAGE: Final = "http://schemas.openxmlformats.org/package/2006"
_OFFICE: Final = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_TYPE: Final = "application/vnd.openxmlformats"
_SHEETML: Final = f"{_TYPE}-officedocument.spreadsheetml"

# Style indexes, in the order of cellXfs in styles.xml.
_TEXT, _HEADER, _DATE, _DATETIME, _TIME = range(5)
_FORMATS: Final = ("yyyy-mm-dd", "yyyy-mm-dd hh:mm:ss", "hh:mm:ss")


def _content_types() -> str:
    parts = {
        "/xl/workbook.xml": f"{_SHEETML}.sheet.main+xml",
        "/xl/worksheets/sheet1.xml": f"{_SHEETML}.worksheet+xml",
        "/xl/styles.xml": f"{_SHEETML}.styles+xml",
        "/docProps/core.xml": f"{_TYPE}-package.core-properties+xml",
    }
    overrides = "".join(
        f'<Override PartName="{name}" ContentType="{kind}"/>' for name, kind in parts.items()
    )
    return (
        f'{_XML}<Types xmlns="{_PACKAGE}/content-types">'
        f'<Default Extension="rels" ContentType="{_TYPE}-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f"{overrides}</Types>"
    )


def _relationships(*links: tuple[str, str]) -> str:
    items = "".join(
        f'<Relationship Id="rId{n}" Type="{kind}" Target="{target}"/>'
        for n, (kind, target) in enumerate(links, start=1)
    )
    return f'{_XML}<Relationships xmlns="{_PACKAGE}/relationships">{items}</Relationships>'


def _styles() -> str:
    formats = "".join(
        f'<numFmt numFmtId="{164 + n}" formatCode="{code}"/>' for n, code in enumerate(_FORMATS)
    )
    plain = '<xf numFmtId="{}" fontId="{}" fillId="0" borderId="0" xfId="0"{}/>'
    cells = [
        plain.format(0, 0, ""),
        plain.format(0, 1, ' applyFont="1"'),
        *(plain.format(164 + n, 0, ' applyNumberFormat="1"') for n in range(len(_FORMATS))),
    ]
    return (
        f'{_XML}<styleSheet xmlns="{_MAIN}">'
        f'<numFmts count="{len(_FORMATS)}">{formats}</numFmts>'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>'
        f'</cellStyleXfs><cellXfs count="{len(cells)}">{"".join(cells)}</cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        "</styleSheet>"
    )


def column_name(index: int) -> str:
    """Return the spreadsheet name of the 0-based column ``index``: A, B... Z, AA..."""
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


def clean_text(value: str) -> str:
    """Return ``value`` without the characters XML forbids, cut at the cell limit, escaped."""
    return escape(_ILLEGAL.sub("", value)[:MAX_TEXT])


def sheet_name(title: str) -> str:
    r"""Return a valid worksheet name: none of ``[]:*?/\``, 1 to 31 characters."""
    name = _SHEET_NAME_FORBIDDEN.sub(" ", _ILLEGAL.sub("", title)).strip(" '")
    return name[:31].strip() or "Sheet1"


def _text(reference: str, text: str, style: int = _TEXT) -> str:
    style_attribute = f' s="{style}"' if style else ""
    return (
        f'<c r="{reference}" t="inlineStr"{style_attribute}>'
        f'<is><t xml:space="preserve">{clean_text(text)}</t></is></c>'
    )


def _number(reference: str, value: int | float | Decimal) -> str:
    finite = value.is_finite() if isinstance(value, Decimal) else math.isfinite(value)
    if not finite or (isinstance(value, int) and abs(value) > MAX_EXACT_INTEGER):
        return _text(reference, str(value))
    return f'<c r="{reference}"><v>{value}</v></c>'


def _serial(value: datetime.date | datetime.time) -> int | float | None:
    """Return the spreadsheet serial number of ``value`` (``None``: write it as text)."""
    if isinstance(value, datetime.time):
        seconds = value.hour * 3600 + value.minute * 60 + value.second
        return (seconds + value.microsecond / 1_000_000) / 86_400
    if not isinstance(value, datetime.datetime):
        return (value - EPOCH.date()).days if value >= FIRST_DAY.date() else None
    moment = value.replace(tzinfo=None)
    if moment < FIRST_DAY:
        return None
    delta = moment - EPOCH
    return delta.days + (delta.seconds + delta.microseconds / 1_000_000) / 86_400


def cell(reference: str, value: Value) -> str:
    """Return the ``<c>`` element of one value (an empty string for ``None``)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return f'<c r="{reference}" t="b"><v>{int(value)}</v></c>'
    if isinstance(value, (int, float, Decimal)):
        return _number(reference, value)
    if isinstance(value, (datetime.date, datetime.time)):
        serial = _serial(value)
        style = (
            _DATETIME
            if isinstance(value, datetime.datetime)
            else _DATE
            if isinstance(value, datetime.date)
            else _TIME
        )
        if serial is None:
            return _text(reference, value.isoformat())
        return f'<c r="{reference}" s="{style}"><v>{serial!r}</v></c>'
    return _text(reference, str(value))


def _row(number: int, values: Iterable[Value], letters: Sequence[str]) -> bytes:
    """Return a ``<row>``; values beyond the columns are dropped (``strict=False``)."""
    pairs = zip(letters, values, strict=False)
    cells = "".join(cell(f"{letter}{number}", value) for letter, value in pairs)
    return f'<row r="{number}">{cells}</row>'.encode()


def _sheet_start(header: Sequence[str]) -> bytes:
    widths = "".join(
        f'<col min="{i}" max="{i}" width="{max(MIN_WIDTH, min(MAX_WIDTH, len(text) + 2))}"'
        ' customWidth="1"/>'
        for i, text in enumerate(header, start=1)
    )
    first = "".join(_text(f"{column_name(i)}1", text, _HEADER) for i, text in enumerate(header))
    return (
        f'{_XML}<worksheet xmlns="{_MAIN}"><sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        "</sheetView></sheetViews>"
        + (f"<cols>{widths}</cols>" if widths else "")
        + "<sheetData>"
        + (f'<row r="1">{first}</row>' if first else "")
    ).encode()


def _workbook(sheet: str, area: str) -> str:
    absolute = re.sub(r"([A-Z]+)(\d+)", r"$\1$\2", area)
    quoted = "'" + sheet.replace("'", "''") + "'"
    names = (
        '<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">'
        f"{escape(quoted)}!{absolute}</definedName></definedNames>"
        if area
        else ""
    )
    return (
        f'{_XML}<workbook xmlns="{_MAIN}" xmlns:r="{_OFFICE}">'
        f'<sheets><sheet name={quoteattr(sheet)} sheetId="1" r:id="rId1"/></sheets>'
        f"{names}</workbook>"
    )


def _core(title: str, created: datetime.datetime) -> str:
    stamp = created.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        f'{_XML}<cp:coreProperties xmlns:cp="{_PACKAGE}/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{clean_text(title)}</dc:title><dc:creator>Kora</dc:creator>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{stamp}</dcterms:created>'
        "</cp:coreProperties>"
    )


def write_xlsx(
    header: Sequence[str],
    rows: Iterable[Sequence[Value]],
    *,
    title: str = "Sheet1",
    created: datetime.datetime | None = None,
) -> IO[bytes]:
    """Write a workbook and return it as a binary file positioned at its start.

    ``title`` names the worksheet (made valid) and the document. Rows beyond the
    format's limit (1,048,576 with the header) and cells beyond the header's
    columns are not written.
    """
    header = list(header)[:MAX_COLUMNS]
    width = len(header) or MAX_COLUMNS
    # A plain temporary file: zipfile needs seekable(), which SpooledTemporaryFile
    # only has from Python 3.11.
    output = tempfile.TemporaryFile()  # noqa: SIM115 - returned open
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _content_types())
        archive.writestr(
            "_rels/.rels",
            _relationships(
                (f"{_OFFICE}/officeDocument", "xl/workbook.xml"),
                (f"{_PACKAGE}/relationships/metadata/core-properties", "docProps/core.xml"),
            ),
        )
        moment = created or datetime.datetime.now(datetime.timezone.utc)
        archive.writestr("docProps/core.xml", _core(title, moment))
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            _relationships(
                (f"{_OFFICE}/worksheet", "worksheets/sheet1.xml"),
                (f"{_OFFICE}/styles", "styles.xml"),
            ),
        )
        archive.writestr("xl/styles.xml", _styles())
        letters = [column_name(i) for i in range(width)]
        last_row = 1 if header else 0
        with archive.open("xl/worksheets/sheet1.xml", "w") as sheet:
            sheet.write(_sheet_start(header))
            for values in rows:
                if last_row >= MAX_ROWS:
                    break
                last_row += 1
                sheet.write(_row(last_row, values, letters))
            area = f"A1:{column_name(len(header) - 1)}{last_row}" if header else ""
            sheet.write(
                (
                    "</sheetData>"
                    + (f'<autoFilter ref="{area}"/>' if area else "")
                    + "</worksheet>"
                ).encode()
            )
        archive.writestr("xl/workbook.xml", _workbook(sheet_name(title), area))
    output.seek(0)
    return output
