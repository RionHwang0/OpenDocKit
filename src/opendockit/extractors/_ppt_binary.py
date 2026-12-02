"""PowerPoint 97-2003 (.ppt) read in Python, for a machine without LibreOffice: the text of each slide in order, its
title, and its speaker notes ([MS-PPT]). Pictures, tables (groups of shapes in this format), charts and formatting are
not read: with LibreOffice installed the presentation goes through it as before (`legacy.extract_ppt`).

The slides are found as PowerPoint finds them: the last edit named by the Current User stream, the chain of edits
before it and their persist directories, the document's list of slides, and each slide's container. Every offset is
checked against the stream, each edit and each record is visited once, and records, slides and characters are bounded.
"""

from dataclasses import dataclass, field
import struct
import zlib

from opendockit.extractors._mtef import is_equation, ole_equation_latex


# Record types
_DOCUMENT = 0x03E8
_SLIDE = 0x03EE
_NOTES = 0x03F0
_SLIDE_ATOM = 0x03EF
_SLIDE_PERSIST = 0x03F3
_SLIDE_LIST = 0x0FF0
_TEXT_HEADER = 0x0F9F
_TEXT_CHARS = 0x0FA0
_TEXT_BYTES = 0x0FA8
_OUTLINE_TEXT_REF = 0x0F9E
_USER_EDIT = 0x0FF5
_PERSIST_DIRECTORY = 0x1772
_CLIENT_TEXTBOX = 0xF00D
_SLIDE_INFO = 0x03F9
# The atoms of fields in a text box: slide number, date and time, generic date, header, footer, RTF date
_FIELDS = frozenset((0x0FD8, 0x0FF7, 0x0FF8, 0x0FF9, 0x0FFA, 0x1015))
_EX_OBJ_LIST = 0x0409
_EX_EMBED = 0x0FCC
_EX_OLE_OBJ = 0x0FC3
_EX_OBJ_REF = 0x0BC1
_CSTRING = 0x0FBA
_OLE_STORAGE = 0x1011
# The text type given to an equation read from an OLE object on the slide
_EQUATION = -1
# An equation object's storage is decompressed to this size at most (real ones are a few kilobytes)
_STORAGE_MAX = 4_000_000
# and all the storages of a presentation to this size together
_INFLATED_MAX = 64_000_000
# Text types of a TextHeaderAtom that are a slide's title
_TITLE_TYPES = (0, 6)
# Text types of a slide's body placeholders (bulleted by default)
_BODY_TYPES = (1, 7, 8)
# Bounds: edits in the chain, records walked, slides, bytes of text decoded in all, depth of containers
_EDITS_MAX = 1000
_RECORDS_MAX = 2_000_000
_SLIDES_MAX = 10_000
_CHARS_MAX = 20_000_000
_DEPTH_MAX = 32


class PptFormatError(Exception):
    """The streams are no PowerPoint 97-2003 presentation this reader can read."""


@dataclass(slots=True)
class Slide:
    """One slide: its title (None when it has none), its other texts in order as (role, text) — the role "body" for a body
    placeholder's paragraphs, "equation" for the LaTeX of an equation object, "text" for any other — and its speaker
    notes."""

    title: str | None = None
    texts: list[tuple[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    hidden: bool = False


def read_ppt(document: bytes, current_user: bytes) -> list[Slide]:
    """The slides of a PowerPoint 97-2003 presentation, from its "PowerPoint Document" and "Current User" streams."""
    persist = _persist_directory(document, _current_edit(current_user))
    reader = _Records(document)
    root = _record_at(document, persist.get(persist.pop(-1), -1), _DOCUMENT)
    if root is None:
        raise PptFormatError
    slides_list = reader.slide_list(root)
    notes_by_id = reader.notes_list(root)
    reader.equations = reader.equation_objects(root, persist)
    slides = []
    for persist_id, outline in slides_list[:_SLIDES_MAX]:
        container = _record_at(document, persist.get(persist_id, -1), _SLIDE)
        slide = Slide()
        texts: list[tuple[int, str]] = []
        notes_id = None
        if container is not None:
            texts, notes_id = reader.slide_texts(container, outline)
            slide.hidden = reader.hidden
        if not texts:
            texts = outline  # the text kept in the list of slides, for a slide whose shapes hold none of their own
        for kind, text in texts:
            if kind in _TITLE_TYPES and slide.title is None:
                slide.title = " ".join(text.split())
            elif text.strip():
                slide.texts.append(("equation" if kind == _EQUATION else "body" if kind in _BODY_TYPES else "text", text))
        if notes_id and notes_id in notes_by_id:
            notes = _record_at(document, persist.get(notes_by_id[notes_id], -1), _NOTES)
            if notes is not None:
                # every text box of the notes page: its body, or a text box of another kind (a deck that keeps its notes
                # in a box of its own)
                slide.notes = [text for _, text in reader.slide_texts(notes, [])[0] if text.strip()]
        slides.append(slide)
    return slides


def _current_edit(current_user: bytes) -> int:
    """The offset of the last UserEditAtom, from the CurrentUserAtom."""
    if len(current_user) < 20:
        raise PptFormatError
    record_type = struct.unpack_from("<H", current_user, 2)[0]
    if record_type != 0x0FF6:
        raise PptFormatError
    return struct.unpack_from("<I", current_user, 16)[0]


def _persist_directory(document: bytes, edit: int) -> dict[int, int]:
    """persist id → offset in the PowerPoint Document stream, the newest edit's entries over the older ones."""
    entries: dict[int, int] = {}
    seen: set[int] = set()
    directories: set[int] = set()  # a directory named by several edits is read once
    entries_max = len(document) // 4  # an entry takes four bytes of the stream at least
    document_id = None
    while edit and edit not in seen and len(seen) < _EDITS_MAX:
        seen.add(edit)
        atom = _record_at(document, edit, _USER_EDIT)
        if atom is None or atom[2] - atom[1] < 20:
            break
        start = atom[1]
        offset_last_edit, offset_directory, doc_ref = struct.unpack_from("<III", document, start + 8)
        if document_id is None:
            document_id = doc_ref
        directory = None if offset_directory in directories else _record_at(document, offset_directory, _PERSIST_DIRECTORY)
        directories.add(offset_directory)
        if directory is not None:
            at, end = directory[1], directory[2]
            while at + 4 <= end:
                head = struct.unpack_from("<I", document, at)[0]
                first, count = head & 0xFFFFF, head >> 20
                at += 4
                for index in range(count):
                    if at + 4 > end or len(entries) >= entries_max:
                        break
                    entries.setdefault(first + index, struct.unpack_from("<I", document, at)[0])
                    at += 4
        edit = offset_last_edit
    if document_id is None:
        raise PptFormatError
    entries[-1] = document_id  # where read_ppt finds the document's id
    return entries


def _header(document: bytes, at: int) -> tuple[int, int, int, int] | None:
    """(version, instance, type, length) of the record header at `at`, or None when it does not fit."""
    if at < 0 or at + 8 > len(document):
        return None
    word, record_type, length = struct.unpack_from("<HHI", document, at)
    return word & 0xF, word >> 4, record_type, length


def _record_at(document: bytes, at: int, wanted: int) -> tuple[int, int, int] | None:
    """(type, body start, body end) of the record of type `wanted` at `at`, or None."""
    header = _header(document, at)
    if header is None or header[2] != wanted:
        return None
    end = at + 8 + header[3]
    return (wanted, at + 8, end) if end <= len(document) else None


class _Records:
    """The walks over records of one stream, with one budget of records for all of them."""

    def __init__(self, document: bytes) -> None:
        self._document = document
        self._walked = 0
        self.hidden = False  # whether the last container read by `slide_texts` is a hidden slide
        # characters decoded in all: slides of the list that name the same container decode its text once more each
        self._decoded = 0
        self.equations: dict[int, str] = {}  # object id → LaTeX of the equation objects (`equation_objects`)
        self._inflate_left = _INFLATED_MAX  # bytes the storages of the whole presentation may decompress to

    def _children(self, start: int, end: int, depth: int = 0):
        """(version, instance, type, body start, body end) of every record under the body from `start` to `end`, depth
        first, within the budget."""
        at = start
        while at + 8 <= end and self._walked < _RECORDS_MAX:
            self._walked += 1
            version, instance, record_type, length = _header(self._document, at)
            body, after = at + 8, at + 8 + length
            if after > end:
                break
            yield version, instance, record_type, body, after
            if version == 0xF and depth < _DEPTH_MAX:
                yield from self._children(body, after, depth + 1)
            at = after

    def slide_list(self, root: tuple[int, int, int]) -> list[tuple[int, list[tuple[int, str]]]]:
        """(persist id, texts kept in the list) of each slide of the document's list of slides (instance 0)."""
        slides: list[tuple[int, list[tuple[int, str]]]] = []
        for version, instance, record_type, body, end in self._children(root[1], root[2]):
            if record_type == _SLIDE_LIST and instance == 0:
                # one entry per TextHeaderAtom, empty when no text follows it (an empty placeholder): an OutlineTextRefAtom
                # counts the headers, so a placeholder without text moved every later reference by one
                for _, _, inner, start, stop in self._children(body, end):
                    if inner == _SLIDE_PERSIST and stop - start >= 4:
                        if len(slides) >= _SLIDES_MAX:
                            break
                        slides.append((struct.unpack_from("<I", self._document, start)[0], []))
                    elif inner == _TEXT_HEADER and stop - start >= 4 and slides:
                        slides[-1][1].append((struct.unpack_from("<I", self._document, start)[0], ""))
                    elif inner in (_TEXT_CHARS, _TEXT_BYTES) and slides and slides[-1][1] and not slides[-1][1][-1][1]:
                        slides[-1][1][-1] = (slides[-1][1][-1][0], self._text(inner, start, stop))
                break
        return slides

    def notes_list(self, root: tuple[int, int, int]) -> dict[int, int]:
        """slide id of a notes page → its persist id, from the document's list of notes (instance 2): a slide names its
        notes by that id (SlideAtom.notesIdRef)."""
        found: dict[int, int] = {}
        for _, instance, record_type, body, end in self._children(root[1], root[2]):
            if record_type == _SLIDE_LIST and instance == 2:
                for _, _, inner, start, stop in self._children(body, end):
                    if inner == _SLIDE_PERSIST and stop - start >= 16:
                        persist_id, _, _, slide_id = struct.unpack_from("<IIII", self._document, start)
                        found.setdefault(slide_id, persist_id)
                break
        return found

    def slide_texts(self, container: tuple[int, int, int], outline: list[tuple[int, str]]) -> tuple[list[tuple[int, str]], int | None]:
        """(text type, text) of the text boxes of a slide or notes container in their order, and the persist id of its
        notes. A text box that refers to the list of slides (OutlineTextRefAtom) takes that text."""
        texts: list[tuple[int, str]] = []
        notes_id = None
        used: set[int] = set()
        self.hidden = False
        for _, _, record_type, body, end in self._children(container[1], container[2]):
            if record_type == _SLIDE_INFO and end - body >= 12:
                # SSSlideInfoAtom: bit 0x4 of its flags hides the slide in the show
                self.hidden = bool(struct.unpack_from("<H", self._document, body + 10)[0] & 0x04)
            elif record_type == _SLIDE_ATOM and end - body >= 20:
                notes_id = struct.unpack_from("<I", self._document, body + 16)[0] or None
            elif record_type == _EX_OBJ_REF and end - body >= 4:
                latex = self.equations.get(struct.unpack_from("<I", self._document, body)[0])
                # charged against the bound on text: a reference is 12 bytes and its equation up to 20,000 characters
                if latex and self._emit(len(latex)):
                    texts.append((_EQUATION, f"${latex}$"))
            elif record_type == _CLIENT_TEXTBOX:
                kind = 4
                box: list[tuple[int, str]] = []
                fields = False
                for _, _, inner, start, stop in self._children(body, end):
                    if inner == _TEXT_HEADER and stop - start >= 4:
                        kind = struct.unpack_from("<I", self._document, start)[0]
                    elif inner in (_TEXT_CHARS, _TEXT_BYTES):
                        box.append((kind, self._text(inner, start, stop)))
                    elif inner == _OUTLINE_TEXT_REF and stop - start >= 4:
                        index = struct.unpack_from("<I", self._document, start)[0]
                        # each entry of the list once: a thousand boxes naming one long text wrote it a thousand times
                        if index < len(outline) and index not in used and self._emit(len(outline[index][1])):
                            used.add(index)
                            box.append(outline[index])
                    elif inner in _FIELDS:
                        fields = True
                # a box holding only fields (a slide number, a date: the character `*` beside the field's atom) is page
                # furniture, as in PPTX (`pptx._holds_only_fields`)
                if not (fields and all(not text.replace("*", "").strip() for _, text in box)):
                    texts.extend(box)
        return texts, notes_id

    def _emit(self, count: int) -> bool:
        """Charge `count` characters taken again from the list of slides against the bound on text."""
        if self._decoded + count > _CHARS_MAX:
            return False
        self._decoded += count
        return True

    def equation_objects(self, root: tuple[int, int, int], persist: dict[int, int]) -> dict[int, str]:
        """object id → LaTeX of each embedded OLE object of the document whose ProgID is an equation's (ExObjList →
        ExEmbed → ExOleObjAtom, its storage found through the persist directory, decompressed when stored so)."""
        found: dict[int, str] = {}
        by_storage: dict[int, str | None] = {}  # several objects may name one storage: it is read once
        for _, _, record_type, body, end in self._children(root[1], root[2]):
            if record_type != _EX_OBJ_LIST:
                continue
            for _, _, kind, start, stop in self._children(body, end):
                if kind != _EX_EMBED:
                    continue
                atom, prog_id = None, None
                for _, instance, inner, first, last in self._children(start, stop):
                    if inner == _EX_OLE_OBJ and last - first >= 20:
                        atom = struct.unpack_from("<IIIII", self._document, first)
                    elif inner == _CSTRING and instance == 2:
                        prog_id = self._document[first:last].decode("utf-16-le", "replace")
                if atom is None or not is_equation(prog_id) or atom[2] in found:
                    continue
                if atom[4] not in by_storage:
                    container = self._storage(persist.get(atom[4], -1))
                    by_storage[atom[4]] = ole_equation_latex(container) if container else None
                latex = by_storage[atom[4]]
                if latex:
                    found[atom[2]] = latex
            break
        return found

    def _storage(self, at: int) -> bytes | None:
        """The compound file kept by an ExOleObjStg record: as it is (instance 0), or decompressed (instance 1: its size,
        then zlib), at most `_STORAGE_MAX` bytes."""
        header = _header(self._document, at)
        if header is None or header[2] != _OLE_STORAGE or at + 8 + header[3] > len(self._document):
            return None
        body = self._document[at + 8:at + 8 + header[3]]
        if header[1] != 1:
            return body
        if len(body) < 4 or struct.unpack_from("<I", body, 0)[0] > min(_STORAGE_MAX, self._inflate_left):
            return None
        try:
            container = zlib.decompressobj().decompress(body[4:], min(_STORAGE_MAX, self._inflate_left))
        except zlib.error:
            return None
        self._inflate_left -= len(container)
        return container

    def _text(self, record_type: int, start: int, end: int) -> str:
        raw = self._document[start:min(end, start + max(0, _CHARS_MAX - self._decoded))]
        self._decoded += len(raw)
        text = raw.decode("utf-16-le", "replace") if record_type == _TEXT_CHARS else raw.decode("cp1252", "replace")
        return text.replace("\r", "\n").replace("\x0b", "\n")
