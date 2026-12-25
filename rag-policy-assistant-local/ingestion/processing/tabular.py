"""Excel, CSV, SQLite and saved web pages as text pages, using only the standard library.

A row becomes one line, "column: value | column: value", so a chunk stays readable on its own.
"""
import csv
import posixpath
import sqlite3
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

MAX_ROWS = 20_000
MAX_UNPACKED = 100_000_000
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _rows_to_text(title: str, rows: list[list[str]]) -> str:
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if not rows:
        return ""
    header, body = rows[0], rows[1:]
    if not body:
        return f"{title}\n" + " | ".join(cell for cell in header if cell.strip())
    lines = [title]
    for row in body:
        names = header + [""] * (len(row) - len(header))
        lines.append(" | ".join(f"{name}: {cell}" if name.strip() else cell
                                for name, cell in zip(names, row) if cell.strip()))
    return "\n".join(lines)


def _limit(count: int) -> None:
    # refusing is better than silently indexing part of a file
    if count > MAX_ROWS:
        raise ValueError(f"More than {MAX_ROWS} rows; split the file")


def _pages(texts: list[str]) -> list[dict]:
    return [{"page_number": number, "text": text} for number, text in enumerate(texts, 1) if text]


def load_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as handle:
        rows = list(csv.reader(handle))
    _limit(len(rows))
    return _pages([_rows_to_text(path.stem, rows)])


def _column(reference: str) -> int:
    number = 0
    for letter in reference:
        if not letter.isalpha():
            break
        number = number * 26 + ord(letter.upper()) - 64
    return number - 1


def load_xlsx(path: Path) -> list[dict]:
    """One page per sheet. Dates appear as Excel's day numbers."""
    with zipfile.ZipFile(path) as book:
        if sum(i.file_size for i in book.infolist()) > MAX_UNPACKED:
            raise ValueError("Workbook is too large when unpacked")

        def xml(name):
            return ElementTree.fromstring(book.read(name))

        shared = []
        if "xl/sharedStrings.xml" in book.namelist():
            shared = ["".join(t.text or "" for t in item.iter(f"{NS}t")) for item in xml("xl/sharedStrings.xml")]
        targets = {r.get("Id"): r.get("Target") for r in xml("xl/_rels/workbook.xml.rels")}
        texts, total = [], 0
        for sheet in xml("xl/workbook.xml").iter(f"{NS}sheet"):
            target = targets[sheet.get(REL)]
            name = target.lstrip("/") if target.startswith("/") else posixpath.normpath(f"xl/{target}")
            rows = []
            for row in xml(name).iter(f"{NS}row"):
                cells: dict[int, str] = {}
                for position, cell in enumerate(row.iter(f"{NS}c")):
                    kind, value = cell.get("t"), cell.findtext(f"{NS}v") or ""
                    if kind == "s" and value:
                        value = shared[int(value)]
                    elif kind == "inlineStr":
                        value = "".join(t.text or "" for t in cell.iter(f"{NS}t"))
                    column = _column(cell.get("r", "")) if cell.get("r") else position
                    if column < 16_384:
                        cells[column] = value
                rows.append([cells.get(i, "") for i in range(max(cells, default=-1) + 1)])
            total += len(rows)
            _limit(total)
            texts.append(_rows_to_text(f"Sheet: {sheet.get('name')}", rows))
    return _pages(texts)


def load_sqlite(path: Path) -> list[dict]:
    """One page per table, opened read-only."""
    database = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        texts, total = [], 0
        for (table,) in database.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                         "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
            quoted = table.replace('"', '""')
            cursor = database.execute(f'SELECT * FROM "{quoted}" LIMIT {MAX_ROWS + 1}')
            header = [column[0] for column in cursor.description]
            rows = [["" if v is None or isinstance(v, bytes) else str(v) for v in row] for row in cursor]
            total += len(rows)
            _limit(total)
            texts.append(_rows_to_text(f"Table: {table}", [header, *rows]) if rows else "")
    finally:
        database.close()
    return _pages(texts)


class _Visible(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg"}
    BLOCK = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        self.skipping += tag in self.SKIP
        if tag in self.BLOCK:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        self.skipping -= tag in self.SKIP and self.skipping > 0
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def load_html(path: Path) -> list[dict]:
    parser = _Visible()
    parser.feed(path.read_text(encoding="utf-8", errors="replace"))
    lines = [line.strip() for line in "".join(parser.parts).splitlines()]
    return _pages(["\n".join(line for line in lines if line)])


LOADERS = {".csv": load_csv, ".xlsx": load_xlsx, ".sqlite": load_sqlite, ".db": load_sqlite,
           ".html": load_html, ".htm": load_html}
