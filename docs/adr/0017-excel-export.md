# ADR 0017 — Excel export with the standard library

* Status: accepted (2026-12-20)
* Date: 2026-12-20

## Context

CSV loses types: a spreadsheet guesses dates and numbers from text, often wrongly
(locale decimal separators, day/month order), and needs formula escaping. People
asked for a real `.xlsx`. Libraries such as `openpyxl` or `XlsxWriter` would do
it, but Kora's promise is no runtime dependency besides Django.

## Decision

* **A minimal writer in `kora/xlsx.py`**, standard library only (`zipfile`,
  `xml.sax.saxutils`, `tempfile`): one worksheet, the parts Excel, LibreOffice,
  Numbers and Google Sheets require (content types, relationships, workbook,
  styles, core properties) and nothing else.
* **Typed cells.** Numbers, booleans, dates, times and date-times are written as
  values with a display format (`yyyy-mm-dd`, `yyyy-mm-dd hh:mm:ss`, `hh:mm:ss`).
  Date-times are exported in the current time zone, as on the page. Values a
  spreadsheet would misread are written as text: dates before 1 March 1900
  (the 1900 leap-year bug), integers beyond 15 digits, infinities and NaN.
* **Text is inline strings** (`t="inlineStr"`): never a formula, so no `'`
  prefix is needed, unlike CSV. Characters XML forbids are removed and cells are
  cut at the format's 32,767 characters.
* **Usable at once:** a bold, frozen header row with an auto-filter, columns
  sized from their headings.
* **Flat memory.** Rows are written one by one into a `TemporaryFile` on disk
  through `ZipFile.open(..., "w")` (not a `SpooledTemporaryFile`: `zipfile`
  needs `seekable()`, which it only has from Python 3.11), read from
  the database with `iterator()` and the relations joined, then sent with
  `FileResponse`. A ZIP cannot be streamed before it is complete, so the response
  starts once the file is written.
* **Same action rules as CSV**, shared code: the change list's columns, the view
  permission, nothing in popups, with `actions = None`, a customised
  `get_actions`, or an existing action of the same name. Feature key
  `xlsx_export`, action `kora_export_xlsx`.
* The writer is checked by reading its output back with `zipfile` and
  `ElementTree` in the tests, and was checked once with an independent reader.

## Consequences

* No dependency; about 250 lines to maintain.
* No formulas, several sheets, merged cells, charts or rich styles: an export,
  not a report builder.
* Exporting 100,000 rows takes about as long as the CSV export, and the file is
  about half its size.
