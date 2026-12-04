"""The reference of a tagged PDF, written from its own structure tree by a reader none of the tools here ships.

    python fresh_truth.py <pdf> [<reference.md>]

A PDF that Word, Excel, PowerPoint, Publisher or LibreOffice exported with tags states what the author's document was:
which lines are headings and of which level, which cells make a table and how they are merged, and the order the
text is read in. Poppler (`pdfinfo -struct-text`) reads that tree; this module writes it as Markdown in the shape of
the references of opendataloader-bench (`#` headings, HTML tables, paragraphs), so the same scorer scores both.
Nobody marks anything by hand and no converter that is compared takes part in it.

A reference is only used when it can be trusted without looking at what any tool wrote (`problems`): the tree holds
the text of the pages (measured against `pdftotext`, Poppler again), every table is a grid, and the headings are a
small part of the text. The tools are then given the PDF with its tags taken out (`fresh_strip.py`).
"""

from collections import Counter
from dataclasses import dataclass, field
from html import escape
import json
from pathlib import Path
import re
import subprocess
import sys


_ELEMENT = re.compile(r"^( *)([A-Za-z][A-Za-z0-9_]*)(?: \((?:block|inline)\))?(?: \[.*\])?:?$")
_OBJECT = re.compile(r"^ *Object \d+ \d+$")
_HEADING = re.compile(r"^H([1-6])?$")
_WORD = re.compile(r"\w+")
_SPACES = re.compile(r"\s+")
# Elements that only hold others. Anything else that holds no block is one paragraph.
_BLOCKS = {"P", "L", "Table", "H", "H1", "H2", "H3", "H4", "H5", "H6"}
_ROW_GROUPS = {"THead", "TBody", "TFoot"}
TIMEOUT = 60
# What a reference must meet (`problems`). The numbers were set before any tool was run on a drawn document.
WORDS_MIN = 50                 # fewer words say little
TREE_HOLDS_PAGE_MIN = 0.85     # of the words pdftotext reads, the share the tree holds (page headers are no part of it)
PAGE_HOLDS_TREE_MIN = 0.98     # of the words of the tree, the share pdftotext reads
HEADING_SHARE_MAX = 1 / 3      # a document tagged as headings throughout says nothing about headings


@dataclass
class Element:
    kind: str
    attributes: dict[str, str] = field(default_factory=dict)
    children: list["Element | str"] = field(default_factory=list)

    def text(self) -> str:
        """The text under the element in the order of the tree; a picture has none of its own."""
        parts: list[str] = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.kind != "Figure":
                parts.append(child.text())
        return _SPACES.sub(" ", " ".join(parts)).strip()

    def holds_block(self) -> bool:
        return any(isinstance(child, Element) and (child.kind in _BLOCKS or child.holds_block()) for child in self.children)


def structure(pdf: Path) -> Element | None:
    """The structure tree as Poppler prints it, or None when it prints none."""
    try:
        listing = subprocess.run(["pdfinfo", "-struct-text", str(pdf)], capture_output=True, timeout=TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if listing.returncode != 0:
        return None
    return parse(listing.stdout.decode("utf-8", "replace"))


def parse(listing: str) -> Element | None:
    root = Element("Root")
    open_elements: list[tuple[int, Element]] = [(-1, root)]
    lines = listing.split("\n")
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        stripped = line.strip()
        if not stripped or _OBJECT.match(line):
            continue
        if stripped.startswith('"'):
            # the text of a piece of content, between quotes; it may run over lines
            while (len(stripped) < 2 or not stripped.endswith('"')) and index < len(lines):
                stripped += "\n" + lines[index].strip()
                index += 1
            open_elements[-1][1].children.append(stripped[1:-1] if stripped.endswith('"') and len(stripped) > 1 else stripped[1:])
            continue
        if stripped.startswith("/"):
            name, _, value = stripped[1:].partition(" ")
            open_elements[-1][1].attributes.setdefault(name, value)
            continue
        match = _ELEMENT.match(line)
        if match is None:
            continue
        depth = len(match.group(1))
        while open_elements[-1][0] >= depth:
            open_elements.pop()
        element = Element(match.group(2))
        open_elements[-1][1].children.append(element)
        open_elements.append((depth, element))
    return root if root.children else None


def _span(cell: Element, name: str) -> int:
    try:
        return max(1, min(int(cell.attributes.get(name, "1")), 1000))
    except ValueError:
        return 1


def _rows(table: Element) -> list[list[Element]] | None:
    """The cells of each row; None when a row holds text outside a cell."""
    rows: list[list[Element]] = []
    for child in table.children:
        if isinstance(child, str):
            if child.strip():
                return None
            continue
        if child.kind in _ROW_GROUPS:
            inner = _rows(child)
            if inner is None:
                return None
            rows.extend(inner)
        elif child.kind == "TR":
            cells = []
            for part in child.children:
                if isinstance(part, Element) and part.kind in ("TH", "TD"):
                    cells.append(part)
                elif (part if isinstance(part, str) else part.text()).strip():
                    return None
            if cells:  # a row without a cell is no row of the grid
                rows.append(cells)
        elif child.kind != "Caption" and child.text():
            return None
    return rows


def _grid_width(rows: list[list[Element]]) -> int | None:
    """How many columns the rows fill, each to the same width once merged cells are laid out; None when they do not."""
    taken: dict[tuple[int, int], bool] = {}
    widths = []
    for number, cells in enumerate(rows):
        column = 0
        for cell in cells:
            while taken.get((number, column)):
                column += 1
            for down in range(_span(cell, "RowSpan")):
                for across in range(_span(cell, "ColSpan")):
                    taken[(number + down, column + across)] = True
            column += _span(cell, "ColSpan")
        widths.append(max((c for (r, c) in taken if r == number), default=-1) + 1)
    if not widths or len(set(widths)) != 1 or max(r for r, _ in taken) >= len(rows):
        return None
    return widths[0]


class Reference:
    """The Markdown of one tree, with what `problems` needs to know about it."""

    def __init__(self, root: Element) -> None:
        self.blocks: list[str] = []
        self.headings = 0
        self.heading_words = 0
        self.tables = 0
        self.ragged_tables = 0
        self._walk(root)
        self.markdown = "\n\n".join(self.blocks) + "\n"

    def _paragraph(self, text: str) -> None:
        text = _SPACES.sub(" ", text).strip()
        if text:
            self.blocks.append(text)

    def _walk(self, element: Element) -> None:
        for child in element.children:
            if isinstance(child, str):
                self._paragraph(child)
            elif child.kind == "Figure":
                continue
            elif _HEADING.match(child.kind):
                text = child.text()
                if text:
                    self.headings += 1
                    self.heading_words += len(_WORD.findall(text))
                    self.blocks.append("#" * int(_HEADING.match(child.kind).group(1) or 1) + " " + text)
            elif child.kind == "Table":
                self._table(child)
            elif child.holds_block() or child.kind in _ROW_GROUPS or child.kind in ("TR", "L"):  # a list is its items, one a line
                self._walk(child)
            else:
                self._paragraph(child.text())

    def _table(self, table: Element) -> None:
        rows = _rows(table)
        width = _grid_width(rows) if rows else None
        if rows is None or (rows and width is None):
            self.ragged_tables += 1
        if not rows or width is None or width < 2 or len(rows) < 2:
            # no grid of two rows and two columns: its text is read as the paragraphs it is
            self._walk(table)
            return
        self.tables += 1
        lines = ["<table>"]
        for cells in rows:
            line = "<tr>"
            for cell in cells:
                spans = "".join(f' {name.lower()}="{_span(cell, name)}"' for name in ("ColSpan", "RowSpan") if _span(cell, name) > 1)
                tag = "th" if cell.kind == "TH" else "td"
                line += f"<{tag}{spans}>{escape(cell.text(), quote=False)}</{tag}>"
            lines.append(line + "</tr>")
        lines.append("</table>")
        self.blocks.append("\n".join(lines))


def page_words(pdf: Path) -> Counter[str] | None:
    """The words `pdftotext` reads on the pages."""
    try:
        text = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, timeout=TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if text.returncode != 0:
        return None
    return Counter(word.lower() for word in _WORD.findall(text.stdout.decode("utf-8", "replace")))


def problems(reference: Reference, page: Counter[str] | None) -> list[str]:
    """Why the reference is not used; empty when it is. Nothing here looks at what a converter wrote."""
    found = []
    tree = Counter(word.lower() for word in _WORD.findall(re.sub(r"<[^>]+>", " ", reference.markdown)))
    total = sum(tree.values())
    if total < WORDS_MIN:
        found.append("few words")
    if page is None:
        found.append("pages not read")
    elif total and sum(page.values()):
        shared = sum((tree & page).values())
        if shared / sum(page.values()) < TREE_HOLDS_PAGE_MIN:
            found.append("tree lacks text of the pages")
        if shared / total < PAGE_HOLDS_TREE_MIN:
            found.append("tree holds text the pages lack")
    else:
        found.append("no text")
    if reference.ragged_tables:
        found.append("table is no grid")
    if total and reference.heading_words / total > HEADING_SHARE_MAX:
        found.append("headings throughout")
    return found


def main() -> None:
    pdf = Path(sys.argv[1])
    root = structure(pdf)
    if root is None:
        print(json.dumps({"problems": ["no structure tree"]}))
        return
    reference = Reference(root)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(reference.markdown, encoding="utf-8")
    print(json.dumps({"problems": problems(reference, page_words(pdf)), "headings": reference.headings, "tables": reference.tables}))


if __name__ == "__main__":
    main()
