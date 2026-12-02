"""Links of a PDF page: the web addresses of its link annotations, set on the lines whose text they cover
(`ConvertOptions.keep_links`). The text is written `[text](address)` where the paragraphs are rendered
(`_pdf_paragraphs._linked`), through the rules every other reader follows (`_inline`).

The links are found after the page is read and touch nothing of how its lines are made: a link is only a mark on a line.
"""

import re
from urllib.parse import unquote

from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import MalformedPDFException

from opendockit.extractors._inline import LINK_OPEN, link_close, link_target
from opendockit.extractors._pdf_chars import _text_from_chars
from opendockit.extractors._pdf_model import _Line, _Page


# A page with more link annotations than this keeps none (a page of an index or a generated catalogue)
_LINKS_MAX = 500
# A line belongs to a link's rectangle when this share of its height at least lies in it
_LINE_IN_RECTANGLE = 0.5


def _attach_links(page: object, read: _Page) -> None:
    """Set on each line of `read` the (text, address) of the web links whose rectangles cover part of it. The text of a
    link is the characters of the line whose middle lies in its rectangle, kept only where the line holds that text
    (Pinned by: test_pdf_links.py::TestLinks)."""
    try:
        annotations = page.hyperlinks
    except (AttributeError, KeyError, TypeError, ValueError, UnicodeDecodeError, RecursionError, PSException,
            MalformedPDFException):
        return  # an annotation the parser cannot read leaves the page without links
    links = []
    for annotation in annotations[:_LINKS_MAX + 1]:
        url = link_target(annotation.get("uri"))
        box = tuple(annotation.get(key) for key in ("x0", "top", "x1", "bottom"))
        if url and all(isinstance(value, (int, float)) and value == value for value in box) and box[2] > box[0] and box[3] > box[1]:
            links.append((box, url))
    if not links or len(links) > _LINKS_MAX or not read.lines:
        return
    chars = [char for char in page.chars if char.get("text")]
    for line in read.lines:
        height = line.bottom - line.top
        if height <= 0:
            continue
        found = []
        for (x0, top, x1, bottom), url in links:
            covered = min(bottom, line.bottom) - max(top, line.top)
            if covered < height * _LINE_IN_RECTANGLE or x1 <= line.x0 or x0 >= line.x1:
                continue
            inside = [char for char in chars if x0 <= (char["x0"] + char["x1"]) / 2 <= x1
                      and line.top <= (char["top"] + char["bottom"]) / 2 <= line.bottom]
            text = _text_from_chars(inside).strip() if inside else ""
            if text and text in line.text and not _shows_its_address(text, url):
                found.append((text, url))
        if found:
            line.links = tuple(found)


def _shows_its_address(text: str, url: str) -> bool:
    """Whether the text of a link is its address, or part of it, set on the page: it starts as an address does ('http',
    'www.') or its letters and digits all stand in the address in that order ('appen.com', the first line of an address
    a line break cut, '2013/258.' with the full stop of its sentence). The address is there to read; written as a link
    it would stand twice, its piece in the brackets."""
    if re.match(r"(?i)(?:https?:|www\.|mailto:)", text):
        return True
    squeezed = re.sub(r"\W+", "", text).lower()
    return bool(squeezed) and squeezed in re.sub(r"\W+", "", unquote(url)).lower()


def _mark_links(text: str, lines: list[_Line]) -> str:
    """`text` (a paragraph or cell written from `lines`) with the text of each link of the lines between the marks of a
    link (`LINK_OPEN` … `link_close`), each found after the one before it; a link whose text is not there is left out."""
    position = 0
    for line in lines:
        for linked, url in line.links:
            at = text.find(linked, position)
            if at < 0:
                continue
            marked = f"{LINK_OPEN}{linked}{link_close(url)}"
            text = text[:at] + marked + text[at + len(linked):]
            position = at + len(marked)
    return text
