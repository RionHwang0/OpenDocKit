"""Word 97-2003 (.doc) read in Python, for a machine without LibreOffice: the text of the main document from its piece
table, its paragraphs, its tables from their cell and row marks, its headings from the built-in heading styles, its
fields by their results, its hyperlinks, its footnotes and endnotes and its text boxes ([MS-DOC]); of a Word 6.0 / 95 file its text.
Pictures, headers and footers, comments, numbering and character formatting are not read: with LibreOffice installed
the document goes through it as before (`legacy.extract_doc`).

Every length the file states is checked against the stream it points into, the pieces are read in CP order once each,
and the characters, pieces, pages and styles read are bounded: a damaged or hostile file ends with fewer paragraphs,
never with a hang or a text larger than its own stream.
"""

from array import array
from dataclasses import dataclass
import struct
import unicodedata

from opendockit.extractors._encoding import decode_text
from opendockit.extractors._inline import LINK_OPEN, field_link, link_close


# The FIB (File Information Block) at the start of the WordDocument stream
_WORD_IDENT = 0xA5EC
_FLAG_TABLE_STREAM = 0x0200  # fWhichTblStm: the table stream is 1Table, not 0Table
_FIB_BASE = 32
# Places in FibRgFcLcb97 (pairs of fc, lcb) and in FibRgLw97
_FC_STSHF, _FC_PLCF_BTE_PAPX, _FC_CLX = 1, 13, 33
_FC_FND_REF, _FC_FND_TXT, _FC_END_REF, _FC_END_TXT = 2, 3, 46, 47
# Word 6.0 / 95: its identifier, and the flag of a file saved fast (its text in pieces)
_WORD6_IDENT = 0xA5DC
_FLAG_COMPLEX = 0x0004
_LW_CCP_TEXT = 3
# A piece of the piece table whose fc has this bit holds 8-bit characters at half the offset
_FC_COMPRESSED = 0x40000000
# Bounds: pieces, FKP pages, styles and characters read at most
_PIECES_MAX = 200_000
_PAGES_MAX = 100_000
_STYLES_MAX = 4096
_CHARS_MAX = 20_000_000
# Paragraph properties: the operand sizes by the spra field of a sprm, and the sprms read
_OPERAND = {0: 1, 1: 1, 2: 2, 3: 4, 4: 2, 5: 2, 7: 3}
_SPRM_IN_TABLE, _SPRM_TTP, _SPRM_INNER_TTP = 0x2416, 0x2417, 0x244C
_SPRM_DEF_TABLE = 0xD608
_SPRM_CHG_TABS, _SPRM_HUGE_PAPX = 0xC615, 0x6646
# Built-in style identifiers (sti) of the headings and the title
_STI_HEADINGS = range(1, 10)
_STI_TITLE = 62


class DocFormatError(Exception):
    """The WordDocument stream is no Word 97-2003 document this reader can read."""


@dataclass(slots=True)
class Paragraph:
    """One paragraph of the main document: its text (fields shown by their results), its heading level (0 for none), and
    whether it is in a table, ends a cell or ends a row."""

    text: str
    level: int = 0
    in_table: bool = False
    row_end: bool = False
    cell_end: bool = False


@dataclass(slots=True)
class DocContent:
    """What is read of a document: the paragraphs of the main document, its notes as (label, text) in the order of their
    references, and the paragraphs of its text boxes."""

    paragraphs: list[Paragraph]
    notes: list[tuple[str, str]]
    boxes: list[str]


def read_doc(word: bytes, table: bytes, data: bytes = b"") -> DocContent:
    """The main document, notes and text boxes of a Word 97-2003 file, from its WordDocument, table and Data streams."""
    fib = _Fib(word)
    pieces = _pieces(table, fib.fc_lcb(_FC_CLX))
    counts = fib.story_lengths()
    characters, offsets = _text(word, pieces, sum(counts))
    styles = _heading_styles(table, fib.fc_lcb(_FC_STSHF))
    properties = _paragraph_properties(word, table, fib.fc_lcb(_FC_PLCF_BTE_PAPX), data)
    text_end = counts[0]
    starts = [sum(counts[:index]) for index in range(len(counts))]
    notes: list[tuple[str, str]] = []
    markers: dict[int, str] = {}
    for story, (ref, txt) in ((1, (_FC_FND_REF, _FC_FND_TXT)), (4, (_FC_END_REF, _FC_END_TXT))):
        story_text = characters[starts[story]:starts[story] + counts[story]]
        for cp, text in zip(_plc_cps(table, fib.fc_lcb(ref), 2), _note_texts(table, fib.fc_lcb(txt), story_text), strict=False):
            if 0 <= cp < text_end and characters[cp:cp + 1] == "\x02" and cp not in markers:
                label = str(len(notes) + 1)
                markers[cp] = f"[^{label}]"
                notes.append((label, text))
    boxes_text = characters[starts[5]:starts[5] + counts[5]]
    boxes = [text for text in _shown_paragraphs(boxes_text.replace("\x07", "\r").split("\r")) if text]
    paragraphs = _paragraphs(characters[:text_end], offsets[:text_end], properties, styles, markers)
    return DocContent(paragraphs, notes, boxes)


def read_word6(word: bytes) -> DocContent:
    """The paragraphs of a Word 6.0 / 95 file (identifier 0xA5DC): its text only, from fcMin or from its piece table in
    the WordDocument stream, one byte a character; table cells as paragraphs."""
    if len(word) < 0x168 or struct.unpack_from("<H", word, 0)[0] != _WORD6_IDENT:
        raise DocFormatError
    flags = struct.unpack_from("<H", word, 10)[0]
    fc_min = struct.unpack_from("<I", word, 0x18)[0]
    ccp_text = min(struct.unpack_from("<i", word, 0x34)[0], _CHARS_MAX)
    if ccp_text < 0:
        raise DocFormatError
    if flags & _FLAG_COMPLEX:
        raw = bytearray()
        for start, end, offset, _ in _pieces(word, struct.unpack_from("<II", word, 0x160)):
            raw += word[offset:offset + min(end - start, ccp_text - len(raw))]
            if len(raw) >= ccp_text:
                break
        raw = bytes(raw)
    else:
        raw = word[fc_min:fc_min + ccp_text]
    # the lid of a Word 6 file is the language of the Word that wrote it, not of its text: the code page is read from
    # the text itself (`decode_text`), a CP being a byte of it (fcMin + CP)
    characters = decode_text(raw)[0]
    paragraphs = [Paragraph(text=_shown_text(part)) for part in characters.replace("\x07", "\r").split("\r")]
    return DocContent(paragraphs, [], [])


def _plc_cps(table: bytes, plc: tuple[int, int], data_size: int) -> list[int]:
    """The CPs of a PLC with data of `data_size` bytes each, the last (the end) left out."""
    at, length = plc
    if length < 4 or at + length > len(table):
        return []
    count = min((length - 4) // (4 + data_size), _PIECES_MAX)
    return list(struct.unpack_from(f"<{count}I", table, at)) if count else []


def _note_texts(table: bytes, plc: tuple[int, int], story: str) -> list[str]:
    """The text of each note of a notes story, cut at the CPs of its PLC (no data), its own reference mark left out."""
    at, length = plc
    if length < 8 or at + length > len(table):
        return []
    count = min(length // 4, _PIECES_MAX)
    cps = struct.unpack_from(f"<{count}I", table, at)
    texts = []
    for start, end in zip(cps, cps[1:], strict=False):
        part = story[start:end] if 0 <= start <= end else ""
        texts.append(" ".join(text for text in _shown_paragraphs(part.split("\r")) if text))
    return texts


def table_stream_name(word: bytes) -> str:
    """The name of the table stream the FIB names: 1Table or 0Table."""
    if len(word) < 12 or struct.unpack_from("<H", word, 0)[0] != _WORD_IDENT:
        raise DocFormatError
    return "1Table" if struct.unpack_from("<H", word, 10)[0] & _FLAG_TABLE_STREAM else "0Table"


class _Fib:
    def __init__(self, word: bytes) -> None:
        if len(word) < _FIB_BASE + 2 or struct.unpack_from("<H", word, 0)[0] != _WORD_IDENT:
            raise DocFormatError
        at = _FIB_BASE
        csw = struct.unpack_from("<H", word, at)[0]
        at += 2 + csw * 2
        if at + 2 > len(word):
            raise DocFormatError
        cslw = struct.unpack_from("<H", word, at)[0]
        lw = at + 2
        at = lw + cslw * 4
        if cslw <= _LW_CCP_TEXT or at + 2 > len(word):
            raise DocFormatError
        self.ccp_text = struct.unpack_from("<i", word, lw + _LW_CCP_TEXT * 4)[0]
        self._lw, self._cslw = lw, cslw
        count = struct.unpack_from("<H", word, at)[0]
        self._blob = at + 2
        self._count = count
        self._word = word
        if self.ccp_text < 0 or self._blob + count * 8 > len(word):
            raise DocFormatError

    def story_lengths(self) -> list[int]:
        """The lengths in characters of the main document, footnotes, headers, comments, endnotes and text boxes."""
        lengths = []
        for index in (_LW_CCP_TEXT, 4, 5, 7, 8, 9):
            value = struct.unpack_from("<i", self._word, self._lw + index * 4)[0] if index < self._cslw else 0
            lengths.append(max(0, min(value, _CHARS_MAX)))
        return lengths

    def fc_lcb(self, index: int) -> tuple[int, int]:
        """The (offset, length) pair `index` of FibRgFcLcb, or (0, 0) when the FIB has fewer."""
        if index >= self._count:
            return 0, 0
        return struct.unpack_from("<II", self._word, self._blob + index * 8)


def _pieces(table: bytes, clx: tuple[int, int]) -> list[tuple[int, int, int, bool]]:
    """(cp start, cp end, stream offset, 8-bit) of each piece of the piece table (Clx: Prc entries, then the Pcdt)."""
    at, length = clx
    end = at + length
    if not length or end > len(table):
        raise DocFormatError
    while at < end and table[at] == 0x01:  # Prc: a grpprl the pieces refer to, not read here
        if at + 3 > end:
            raise DocFormatError
        size = struct.unpack_from("<h", table, at + 1)[0]
        if size < 0:
            raise DocFormatError  # a negative size would walk back for ever
        at += 3 + size
    if at + 5 > end or table[at] != 0x02:
        raise DocFormatError
    size = struct.unpack_from("<I", table, at + 1)[0]
    at += 5
    if size < 4 or at + size > end:
        raise DocFormatError
    count = min((size - 4) // 12, _PIECES_MAX)
    cps = struct.unpack_from(f"<{count + 1}I", table, at)
    descriptors = at + (count + 1) * 4
    pieces = []
    for index in range(count):
        fc = struct.unpack_from("<I", table, descriptors + index * 8 + 2)[0] & 0x7FFFFFFF
        compressed = bool(fc & _FC_COMPRESSED)
        offset = (fc & ~_FC_COMPRESSED) // 2 if compressed else fc
        # the CPs of the pieces follow each other: a piece that goes back over CPs already read is left out, so the text
        # is never read more than once whatever the table says
        if cps[index + 1] > cps[index] >= (pieces[-1][1] if pieces else 0):
            pieces.append((cps[index], cps[index + 1], offset, compressed))
    return pieces


def _text(word: bytes, pieces: list[tuple[int, int, int, bool]], ccp_text: int) -> tuple[str, list[int]]:
    """The characters of the main document (CPs 0 to `ccp_text`) and the stream offset of each, for its properties."""
    characters: list[str] = []
    offsets: list[int] = []
    # a stream holds no more characters than its bytes: pieces at other CPs over the same bytes read them once in all
    wanted = min(ccp_text, _CHARS_MAX, len(word))
    total = 0
    for start, end, offset, compressed in pieces:
        if start >= wanted:
            break
        width = 1 if compressed else 2
        count = min(end, wanted) - start
        count = min(count, max(0, wanted - total))
        raw = word[offset:offset + count * width]
        count = len(raw) // width
        if compressed:
            characters.append(raw[:count].decode("latin-1").translate(_CP1252))
        else:
            # one string character per code unit, so that a string index stays a CP past a surrogate pair (`_whole`)
            characters.append("".join(map(chr, array("H", raw[:count * 2]))))
        offsets.extend(range(offset, offset + count * width, width))
        total += count
        if total >= wanted:
            break
    return "".join(characters), offsets


def _heading_styles(table: bytes, stshf: tuple[int, int]) -> dict[int, int]:
    """istd → heading level (1 to 9; the title 1) of the styles of the STSH that are the built-in headings or title."""
    at, length = stshf
    end = at + length
    if length < 4 or end > len(table):
        return {}
    header = struct.unpack_from("<H", table, at)[0]
    if header < 4 or at + 2 + header > end:
        return {}
    count = min(struct.unpack_from("<H", table, at + 2)[0], _STYLES_MAX)
    at += 2 + header
    levels = {}
    for istd in range(count):
        if at + 2 > end:
            break
        size = struct.unpack_from("<H", table, at)[0]
        if size >= 2 and at + 2 + size <= end:
            sti = struct.unpack_from("<H", table, at + 2)[0] & 0x0FFF
            if sti in _STI_HEADINGS:
                levels[istd] = sti
            elif sti == _STI_TITLE:
                levels[istd] = 1
        at += 2 + size
    return levels


@dataclass(slots=True)
class _Properties:
    istd: int
    in_table: bool
    row_end: bool


def _paragraph_properties(word: bytes, table: bytes, plcf: tuple[int, int], data: bytes = b"") -> list[tuple[int, int, _Properties]]:
    """(stream offset start, end, properties) of the paragraph runs of the PAPX FKP pages, in order."""
    at, length = plcf
    if length < 12 or at + length > len(table):
        return []
    count = min((length - 4) // 8, _PAGES_MAX)
    pages = struct.unpack_from(f"<{count}I", table, at + (count + 1) * 4)
    runs = []
    for page in pages:
        base = (page & 0x3FFFFF) * 512
        if base + 512 > len(word):
            continue
        fkp = word[base:base + 512]
        crun = fkp[511]
        if crun == 0 or (crun + 1) * 4 + crun * 13 > 511:
            continue
        fcs = struct.unpack_from(f"<{crun + 1}I", fkp, 0)
        for run in range(crun):
            offset = fkp[(crun + 1) * 4 + run * 13] * 2
            runs.append((fcs[run], fcs[run + 1], _papx(fkp, offset, data)))
    runs.sort(key=lambda run: run[0])
    return runs


def _papx(fkp: bytes, offset: int, data: bytes = b"") -> _Properties:
    """The style and the table sprms of the PapxInFkp at `offset` of an FKP page; the properties too many for the page
    are in the Data stream where sprmPHugePapx points (a wide table's row marks hold their TTP there)."""
    if offset == 0 or offset >= 511:
        return _Properties(0, False, False)
    size = fkp[offset]
    start = offset + 1
    if size == 0:
        if start >= 511:
            return _Properties(0, False, False)
        size = fkp[start] * 2
        start += 1
    else:
        size = size * 2 - 1
    end = min(start + size, 511)
    if end - start < 2:
        return _Properties(0, False, False)
    istd = struct.unpack_from("<H", fkp, start)[0]
    in_table, row_end, huge = _table_sprms(fkp, start + 2, end)
    if huge is not None and huge + 2 <= len(data):
        length = struct.unpack_from("<H", data, huge)[0]
        more_in_table, more_row_end, _ = _table_sprms(data, huge + 2, min(huge + 2 + length, len(data)))
        in_table, row_end = in_table or more_in_table, row_end or more_row_end
    return _Properties(istd, in_table, row_end)


def _table_sprms(buffer: bytes, at: int, end: int) -> tuple[bool, bool, int | None]:
    """(in a table, ends a row, offset of a huge PAPX in the Data stream) from the sprms between `at` and `end`."""
    in_table = row_end = False
    huge = None
    while at + 2 <= end:
        sprm = struct.unpack_from("<H", buffer, at)[0]
        at += 2
        spra = sprm >> 13
        if spra == 6:  # variable: a byte of size, two for sprmTDefTable
            if sprm == _SPRM_DEF_TABLE:
                if at + 2 > end:
                    break
                operand = struct.unpack_from("<H", buffer, at)[0] + 1
            else:
                if at >= end or (sprm == _SPRM_CHG_TABS and buffer[at] == 255):
                    break  # sprmPChgTabs of 255 is sized by its contents: the walk ends here
                operand = buffer[at] + 1
        else:
            operand = _OPERAND[spra]
        if at + operand > end:
            break
        if sprm == _SPRM_IN_TABLE:
            in_table = bool(buffer[at])
        elif sprm in (_SPRM_TTP, _SPRM_INNER_TTP):
            row_end = row_end or bool(buffer[at])
        elif sprm == _SPRM_HUGE_PAPX:
            huge = struct.unpack_from("<I", buffer, at)[0]
        at += operand
    return in_table, row_end, huge


def _paragraphs(characters: str, offsets: list[int], runs: list[tuple[int, int, _Properties]],
                levels: dict[int, int], markers: dict[int, str] | None = None) -> list[Paragraph]:
    """The paragraphs of the text: each ends at a paragraph mark (CR) or a cell mark (BEL), and takes the properties of
    the run that holds its mark; fields are shown by their results."""
    starts = [run[0] for run in runs]
    paragraphs = []
    current: list[str] = []
    markers = markers or {}
    fields: list[bool] = []
    hidden = 0  # paragraphs an open instruction has run over
    for index, char in enumerate(characters):
        if char not in "\r\x07":
            current.append(markers.get(index, char) if char == "\x02" else char)
            continue
        properties = _run_at(runs, starts, offsets[index]) if index < len(offsets) else None
        text = _shown_text("".join(current), fields)
        current = []
        hidden = hidden + 1 if fields and not all(fields) else 0
        if hidden > _INSTRUCTION_PARAGRAPHS:
            fields.clear()
            hidden = 0
        if properties is None:
            properties = _Properties(0, char == "\x07", False)
        paragraphs.append(Paragraph(text=text, level=levels.get(properties.istd, 0),
                                    in_table=properties.in_table or char == "\x07", row_end=properties.row_end and char == "\x07",
                                    cell_end=char == "\x07"))
    if current:
        paragraphs.append(Paragraph(text=_shown_text("".join(current), fields)))
    return paragraphs


def _run_at(runs: list[tuple[int, int, _Properties]], starts: list[int], offset: int) -> _Properties | None:
    from bisect import bisect_right

    index = bisect_right(starts, offset) - 1
    if index >= 0 and runs[index][0] <= offset < runs[index][1]:
        return runs[index][2]
    return None


# The bytes 0x80-0x9F of an 8-bit piece in Windows-1252; the five it leaves undefined stay themselves ([MS-DOC])
_CP1252 = {byte: bytes([byte]).decode("cp1252") for byte in range(0x80, 0xA0) if byte not in (0x81, 0x8D, 0x8F, 0x90, 0x9D)}


def _whole(text: str) -> str:
    """The text with the surrogate pairs of UTF-16 pieces joined into their characters; a lone half is replaced."""
    if not any("\ud800" <= char <= "\udfff" for char in text):
        return text
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


# Characters of the text that are marks, not text: a picture, a drawn object, a footnote or comment reference; and the
# control characters that are the temporary marks of links (`_inline`), which the text of a document must not forge
_MARKS = (dict.fromkeys(map(ord, "\x01\x02\x05\x08\x1f\x0f\x10\x11\x12\x13\x14\x15"), None)
          | {0x0B: "\n", 0x0C: "\n", 0x0E: "\n", 0x1E: "-"})


# Paragraphs an open field's instruction may run over at most: past them the field is taken for one that never closes,
# and what follows is shown (a damaged field would otherwise hide the rest of the document)
_INSTRUCTION_PARAGRAPHS = 3
# Characters of a field's instruction kept to look for the address of a link
_INSTRUCTION_MAX = 4096


def _shown_text(text: str, stack: list[bool] | None = None) -> str:
    """The text as shown: a field (0x13 instruction 0x14 result 0x15) by its result, nested fields alike; a field with no
    result shows nothing; marks of pictures and references dropped. `stack` (whether each open field's result has
    begun) carries a field over a paragraph mark: an instruction that runs into the next paragraph hides it there too.

    The result of a HYPERLINK field that opens and closes in this text, outside any other field, is set between the
    temporary marks of a link with the address its instruction names (`_inline.field_link`, `resolve_inline`); the
    result of one that runs over a paragraph mark is text, and so is one whose instruction is longer than
    `_INSTRUCTION_MAX`, whose address has a space in its host, or that shows nothing to read."""
    if stack is None:
        stack = []
    if "\x13" not in text and not stack:
        return _whole(text.translate(_MARKS))
    shown: list[str] = []  # stretches of text, and the marks of links between them (`marks`: their places in it)
    marks: set[int] = set()
    run: list[str] = []
    instruction: list[str] | None = None  # of the field opened in this text outside any other, while it is read
    link: tuple[int, str] | None = None  # the place in `shown` where its result begins, and its address
    whole = True  # the instruction is all there, not cut at `_INSTRUCTION_MAX`

    def cut() -> None:
        if run:
            shown.append("".join(run))
            run.clear()

    for char in text:
        if char == "\x13":
            if not stack:
                instruction, link, whole = [], None, True
            else:
                instruction = None  # a field inside the instruction: the address is not what is written there
            stack.append(False)
        elif char == "\x14":
            if stack:
                stack[-1] = True
                if len(stack) == 1 and instruction is not None:
                    # an instruction that was cut names half an address, or none
                    url = _address(field_link("".join(instruction))) if whole else None
                    if url is not None:
                        cut()
                        link = (len(shown), url)
                instruction = None
        elif char == "\x15":
            if stack:
                stack.pop()
                if not stack and link is not None:
                    cut()
                    # The link holds the result without the white space and line breaks at its ends, and a result
                    # with nothing to read (a picture, a mark) is no link: the mark of the link kept a paragraph of
                    # nothing from being empty, and a line break inside it from being the end of the paragraph
                    result = "".join(shown[link[0]:]).translate(_MARKS)
                    core = result.strip()
                    del shown[link[0]:]
                    if any(unicodedata.category(one)[0] not in "CZ" for one in core):
                        start = result.index(core)
                        marks.update((len(shown) + 1, len(shown) + 3))
                        shown += [result[:start], LINK_OPEN, core, link_close(link[1]), result[start + len(core):]]
                    else:
                        shown.append(result)
                if not stack:
                    link = None
        elif not stack or all(stack):
            run.append(char)
        elif instruction is not None:
            if len(instruction) < _INSTRUCTION_MAX:
                instruction.append(char)
            else:
                whole = False
    cut()
    return _whole("".join(piece if place in marks else piece.translate(_MARKS) for place, piece in enumerate(shown)))


def _address(url: str | None) -> str | None:
    """The address of a link, or None for one whose host holds a space ('http:// www.nps.gov/volunteer' typed into the
    field: written with the space encoded it leads nowhere)."""
    if url is None:
        return None
    host = url.partition("://")[2].partition("/")[0] if "://" in url else url
    return None if "%20" in host else url


def _shown_paragraphs(parts: list[str]) -> list[str]:
    """The shown text of each paragraph of a story, a field carried over its paragraph marks as in the main document."""
    fields: list[bool] = []
    shown, hidden = [], 0
    for part in parts:
        shown.append(_shown_text(part, fields).strip())
        hidden = hidden + 1 if fields and not all(fields) else 0
        if hidden > _INSTRUCTION_PARAGRAPHS:
            fields.clear()
            hidden = 0
    return shown


def doc_blocks(paragraphs: list[Paragraph]) -> list[tuple[int, str] | list[list[str]]]:
    """The blocks of the document in order: a paragraph as (heading level, 0 for none, text), or a table as rows of cells.
    A cell holds the paragraphs up to its cell mark; a row ends at the mark of the row (TTP), whose own paragraph is no
    cell."""
    blocks: list[tuple[int, str] | list[list[str]]] = []
    rows: list[list[str]] = []
    row: list[str] = []
    cell: list[str] = []
    for paragraph in paragraphs:
        if paragraph.in_table:
            if paragraph.row_end:
                if cell:
                    row.append("\n".join(cell))
                    cell = []
                if row:
                    rows.append(row)
                row = []
            elif paragraph.cell_end:
                cell.append(paragraph.text.strip())
                row.append("\n".join(part for part in cell if part))
                cell = []
            else:
                cell.append(paragraph.text.strip())
            continue
        if row or cell:
            row.append("\n".join(part for part in cell if part)) if cell else None
            rows.append(row)
            row, cell = [], []
        if rows:
            blocks.append(rows)
            rows = []
        text = paragraph.text.strip()
        if text:
            blocks.append((min(paragraph.level, 6), text))
    if cell:
        row.append("\n".join(part for part in cell if part))
    if row:
        rows.append(row)
    if rows:
        blocks.append(rows)
    return blocks
