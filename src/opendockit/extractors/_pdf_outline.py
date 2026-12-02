"""The outline (bookmarks) of a PDF: the author's own list of headings. A line whose text is the title of an entry that
points at its page is a heading at the entry's depth (`_outline_titles`, `_mark_outline_headings`), as the tag tree is
trusted for tables only where the page agrees with it.

The outline and the named destinations are walked by hand, each object once and a bounded number in all: pdfminer's
`get_outlines` and `lookup_name` follow `/Next`, `/First` and `/Kids` without remembering where they have been, and an
outline that points back at itself never ends.
"""

import unicodedata

from pdfminer.pdftypes import PDFObjRef, resolve1
from pdfminer.psparser import PSLiteral
from pdfminer.utils import decode_text

from opendockit.extractors._pdf_model import _Line


# Outline entries and named destinations read at most, and the depth of an entry kept as a heading level at most
_ENTRIES_MAX = 2000
_NAMES_MAX = 20000
_DEPTH_MAX = 6
# A title is matched over this many consecutive lines at most (a title wrapped in its column)
_TITLE_LINES_MAX = 3
# Titles shorter than this (letters and digits) say too little to find a line by ('1', 'A')
_TITLE_MIN = 3


def _squeezed(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKC", text) if char.isalnum()).casefold()


def _outline_titles(document: object, page_ids: list[int]) -> dict[int, list[tuple[int, str]]]:
    """Page index → [(depth from 1, squeezed title)] of the outline entries that point at a page of the document. Empty
    when the document has no outline or it cannot be read."""
    try:
        root = resolve1(document.catalog.get("Outlines"))
    except Exception:  # noqa: BLE001 — a document whose catalog cannot be read has no outline to use
        return {}
    if not isinstance(root, dict):
        return {}
    index = {page_id: number for number, page_id in enumerate(page_ids)}
    names: dict[str, object] | None = None
    found: dict[int, list[tuple[int, str]]] = {}
    seen: set[int] = set()
    stack: list[tuple[object, int]] = [(root.get("First"), 1)]
    entries = 0
    while stack and entries < _ENTRIES_MAX:
        reference, depth = stack.pop()
        while reference is not None and entries < _ENTRIES_MAX:
            if isinstance(reference, PDFObjRef):
                if reference.objid in seen:
                    break
                seen.add(reference.objid)
            try:
                entry = resolve1(reference)
            except Exception:  # noqa: BLE001 — an entry that cannot be read ends its level
                break
            if not isinstance(entry, dict):
                break
            entries += 1
            try:
                title = _squeezed(decode_text(resolve1(entry.get("Title")))) if isinstance(resolve1(entry.get("Title")), bytes) else ""
                destination = _destination(entry)
                if isinstance(destination, (bytes, str, PSLiteral)):
                    if names is None:
                        names = _named_destinations(document)
                    key = destination.name if isinstance(destination, PSLiteral) else destination
                    key = key.decode("latin-1") if isinstance(key, bytes) else key
                    destination = resolve1(names.get(key))
                    if isinstance(destination, dict):
                        destination = resolve1(destination.get("D"))
                page = _page_of(destination, index)
            except Exception:  # noqa: BLE001 — an entry whose title or target cannot be read is left out
                title, page = "", None
            if page is not None and len(title) >= _TITLE_MIN:
                found.setdefault(page, []).append((min(depth, _DEPTH_MAX), title))
            if entry.get("First") is not None and depth < 64:
                stack.append((entry.get("First"), depth + 1))
            reference = entry.get("Next")
    return found


def _destination(entry: dict) -> object:
    destination = resolve1(entry.get("Dest"))
    if destination is None:
        action = resolve1(entry.get("A"))
        if isinstance(action, dict) and getattr(resolve1(action.get("S")), "name", None) == "GoTo":
            destination = resolve1(action.get("D"))
    return destination


def _page_of(destination: object, index: dict[int, int]) -> int | None:
    """The page index an explicit destination `[page /XYZ …]` points at, or None."""
    if isinstance(destination, list) and destination and isinstance(destination[0], PDFObjRef):
        return index.get(destination[0].objid)
    return None


def _named_destinations(document: object) -> dict[str, object]:
    """Name → destination of the document's `/Dests` dictionary (PDF 1.1) and `/Names /Dests` tree, each node once and
    `_NAMES_MAX` names at most."""
    found: dict[str, object] = {}
    try:
        catalog = document.catalog
        old = resolve1(catalog.get("Dests"))
        if isinstance(old, dict):
            for key in list(old)[:_NAMES_MAX]:
                found[str(key)] = old[key]
        names = resolve1(catalog.get("Names"))
        tree = resolve1(names.get("Dests")) if isinstance(names, dict) else None
    except Exception:  # noqa: BLE001 — what was read is kept
        return found
    seen: set[int] = set()
    stack = [tree]
    while stack and len(found) < _NAMES_MAX:
        node = stack.pop()
        if isinstance(node, PDFObjRef):
            if node.objid in seen:
                continue
            seen.add(node.objid)
        try:
            node = resolve1(node)
            if not isinstance(node, dict):
                continue
            pairs = resolve1(node.get("Names"))
            if isinstance(pairs, list):
                for key, value in zip(pairs[0::2], pairs[1::2], strict=False):
                    key = resolve1(key)
                    if isinstance(key, bytes):
                        found[key.decode("latin-1")] = value
            kids = resolve1(node.get("Kids"))
            if isinstance(kids, list):
                stack.extend(kids[:_NAMES_MAX])
        except Exception:  # noqa: BLE001 — a node that cannot be read is left out
            continue
    return found


def _mark_outline_headings(lines: list[_Line], titles: list[tuple[int, str]]) -> None:
    """Set the outline depth on the lines whose text, alone or with the next one or two lines, is the title of an outline
    entry of their page. Each title marks the first lines that match it, top to bottom (Pinned by:
    test_pdf_outline.py)."""
    if not titles or not lines:
        return
    ordered = sorted(lines, key=lambda line: (line.top, line.x0))
    texts = [_squeezed(line.text) for line in ordered]
    for depth, title in titles:
        for start in range(len(ordered)):
            end = _title_end(texts, start, title)
            if end is not None and not any(line.outline_level for line in ordered[start:end + 1]):
                for line in ordered[start:end + 1]:
                    line.outline_level = depth
                break


def _title_end(texts: list[str], start: int, title: str) -> int | None:
    """The last of the lines from `start` on whose squeezed texts joined are `title`, or None."""
    joined = ""
    for end in range(start, min(start + _TITLE_LINES_MAX, len(texts))):
        if not texts[end]:
            return None
        joined += texts[end]
        if joined == title:
            return end
        if not title.startswith(joined):
            return None
    return None
