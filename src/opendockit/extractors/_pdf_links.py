"""Links of a PDF page: the web addresses of its link annotations, set on the lines whose text they cover
(`ConvertOptions.keep_links`). The text is written `[text](address)` where the paragraphs are rendered
(`_pdf_paragraphs._linked`), through the rules every other reader follows (`_inline`).

The links are found right after the page is read, from the same page object, and touch nothing of how its lines are made:
a link is only a mark on a line. The annotations are read by hand, one level deep (`_link_boxes`): pdfplumber's
`page.hyperlinks` resolves every key of every annotation all the way down, and a few kilobytes of objects that each point
twice to the next took it exponential time (an independent review; the form reader avoids it for the same reason).
"""

from bisect import bisect_left, bisect_right
import math
import re
from urllib.parse import unquote

from pdfminer.pdftypes import resolve1
from pdfminer.psparser import PSLiteral

from opendockit.extractors._inline import LINK_OPEN, link_close, link_target
from opendockit.extractors._pdf_chars import _text_from_chars
from opendockit.extractors._pdf_model import _Line


# The annotations of a page looked at, at most; a page with more web links than `_LINKS_MAX` keeps none (an index or a
# generated catalogue). Characters looked at while placing the links of a page, at most: past it the rest keep no link.
_ANNOTATIONS_MAX = 2000
_LINKS_MAX = 500
_LINK_WORK = 200_000
# A line belongs to a link's rectangle when this share of its height at least lies in it
_LINE_IN_RECTANGLE = 0.5
# The characters the inline marks are made of (`_inline`): text of the document that holds them could open a link
_MARK_CHARACTERS = re.compile("[\x0e-\x14]")


def _name(value: object) -> str | None:
    value = resolve1(value)
    return value.name if isinstance(value, PSLiteral) else None


def _link_boxes(page: object) -> list[tuple[tuple[float, float, float, float], str]]:
    """((x0, top, x1, bottom) in the coordinates of the page's characters, vetted address) of each web link annotation of
    an unrotated page, duplicates once. Only `/Subtype /Link` with an `/A` action of `/S /URI` and a string `/URI`."""
    try:
        if page.page_obj.rotate % 360:
            return []
        box = page.page_obj.mediabox
        references = resolve1(page.page_obj.annots)
    except Exception:  # noqa: BLE001 — the page is read without its links
        return []
    if not isinstance(references, list) or not (isinstance(box, list | tuple) and len(box) == 4):
        return []
    try:
        media_x0, media_y1 = float(box[0]), float(box[3])
        left, top = float(page.mediabox[0]), float(page.mediabox[1])
    except (TypeError, ValueError):
        return []
    found: dict[tuple[float, float, float, float], str] = {}
    for reference in references[:_ANNOTATIONS_MAX]:
        try:
            annotation = resolve1(reference)
            if not isinstance(annotation, dict) or _name(annotation.get("Subtype")) != "Link":
                continue
            action = resolve1(annotation.get("A"))
            if not isinstance(action, dict) or _name(action.get("S")) != "URI":
                continue
            address = resolve1(action.get("URI"))
            address = address.decode("utf-8") if isinstance(address, bytes) else address
            url = link_target(address) if isinstance(address, str) else None
            rect = resolve1(annotation.get("Rect"))
            # a run of dots would be shortened as a leader where the page is written (`_shortened_leaders`)
            if not url or "..." in url or not isinstance(rect, list) or len(rect) != 4:
                continue
            x0, x1 = sorted(float(resolve1(value)) for value in rect[0::2])
            y0, y1 = sorted(float(resolve1(value)) for value in rect[1::2])
        except Exception:  # noqa: BLE001 — one annotation that cannot be read is left out, the others are still read
            continue
        corners = (x0 - media_x0 + left, media_y1 - y1 + top, x1 - media_x0 + left, media_y1 - y0 + top)
        if all(math.isfinite(value) for value in corners) and corners[2] > corners[0] and corners[3] > corners[1]:
            found.setdefault(corners, url)
    return [] if len(found) > _LINKS_MAX else list(found.items())


def _attach_links(page: object, lines: list[_Line]) -> None:
    """Set on each line of `lines` (read from `page`) the (text, address, start) of the web links whose rectangles cover
    part of it: the text is the characters of the line whose middle lies in the rectangle, `start` where that text stands
    in the line's text (the occurrence nearest to the rectangle's place). A link whose text the line does not hold, or
    whose text shows its own address (`_shows_its_address`), is left out (Pinned by: test_pdf_links.py::TestLinks)."""
    links = _link_boxes(page) if lines else []
    if not links:
        return
    chars = sorted((char for char in page.chars if char.get("text") and math.isfinite(char["top"] + char["bottom"])),
                   key=lambda char: (char["top"] + char["bottom"]) / 2)
    middles = [(char["top"] + char["bottom"]) / 2 for char in chars]
    work = 0
    for line in lines:
        height = line.bottom - line.top
        if not height > 0:
            continue
        own = None
        found = []
        for (x0, top, x1, bottom), url in links:
            covered = min(bottom, line.bottom) - max(top, line.top)
            if covered < height * _LINE_IN_RECTANGLE or x1 <= line.x0 or x0 >= line.x1:
                continue
            if own is None:
                own = chars[bisect_left(middles, line.top):bisect_right(middles, line.bottom)]
                own = [char for char in own if line.x0 - 1 <= (char["x0"] + char["x1"]) / 2 <= line.x1 + 1]
            work += len(own)
            if work > _LINK_WORK:
                return
            inside = [char for char in own if x0 <= (char["x0"] + char["x1"]) / 2 <= x1]
            text = _text_from_chars(inside).strip() if inside else ""
            start = _place_in(line, text, x0) if text else -1
            if start >= 0 and not _shows_its_address(text, url):
                found.append((text, url, start))
        if found:
            found.sort(key=lambda link: link[2])
            kept, end = [], 0
            for link in found:  # overlapping links: the first keeps its text
                if link[2] >= end:
                    kept.append(link)
                    end = link[2] + len(link[0])
            line.links = tuple(kept)


def _place_in(line: _Line, text: str, x0: float) -> int:
    """Where `text` stands in the line's text: of its occurrences the one nearest to the share of the line's width left of
    the link (`x0`). -1 when the line does not hold it."""
    starts = [match.start() for match in re.finditer(re.escape(text), line.text)]
    if not starts:
        return -1
    width = line.x1 - line.x0
    expected = (x0 - line.x0) / width * len(line.text) if width > 0 else 0.0
    return min(starts, key=lambda start: abs(start - expected))


# Text that is an address: a scheme, 'www.', or a word with a dot or a slash and no space ('appen.com', '2013/258.')
_ADDRESS_START = re.compile(r"(?i)(?:https?:|www\.|mailto:)")
_ADDRESS_LIKE = re.compile(r"\S*[./]\S*")


def _shows_its_address(text: str, url: str) -> bool:
    """Whether the text of a link is its address, or part of it, set on the page: it starts as an address does ('http',
    'www.'), or it is one word holding a dot or a slash whose letters and digits all stand in the address ('appen.com',
    the first line of an address a line break cut, '2013/258.' with the full stop of its sentence). Written as a link the
    address would stand twice. A word of the text ('report' for '…/annual-report.pdf', 'GitHub') is a link."""
    if _ADDRESS_START.match(text):
        return True
    if not _ADDRESS_LIKE.fullmatch(text):
        return False
    squeezed = re.sub(r"\W+", "", text).lower()
    return bool(squeezed) and squeezed in re.sub(r"\W+", "", unquote(url)).lower()


def _mark_links(text: str, lines: list[_Line]) -> str:
    """`text` (a paragraph written from `lines`) with the text of each link of the lines between the marks of a link
    (`LINK_OPEN` … `link_close`). Each line's text is found after the one before it and its links at their places in it;
    a link whose line or text is not found there is left out. The document's own characters that make the marks are taken
    out first, so its text cannot open a link."""
    text = _MARK_CHARACTERS.sub("", text)
    pieces, position = [], 0
    for line in lines:
        if not line.links:
            continue
        at = text.find(_MARK_CHARACTERS.sub("", line.text), position)
        if at < 0:
            continue
        cursor = at
        for linked, url, start in line.links:
            linked = _MARK_CHARACTERS.sub("", linked)
            where = at + start - len(_MARK_CHARACTERS.findall(line.text[:start]))
            if where < cursor or text[where:where + len(linked)] != linked:
                continue
            pieces.append(text[position:where] if position <= where else "")
            pieces.append(f"{LINK_OPEN}{linked}{link_close(url)}")
            position = cursor = where + len(linked)
    pieces.append(text[position:])
    return "".join(pieces)
