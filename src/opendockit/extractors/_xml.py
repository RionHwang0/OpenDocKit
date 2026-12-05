"""XML parsers of lxml, one for each thread, and a string dictionary of its own for each thread that converts."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
import re
import threading

from lxml import etree

from opendockit.exceptions import DocumentTooLargeError


def thread_parser(**options: bool) -> Callable[[], etree.XMLParser]:
    """A function that gives the calling thread its own parser with these options, made on its first call there.

    lxml gives a thread that has no string dictionary yet the one of the parser it first parses with, which for a parser kept
    by a module is the dictionary of the thread that used it last: threads converting at once were left sharing one, which
    libxml2 does not allow, and names in their parses came out wrong (`own_dictionary`). A parser for each thread keeps the
    parsers of this library out of that (7 of 200 runs of eight threads converting different formats failed with the one
    `_package` parser; none of 300) (Pinned by: test_converter.py::TestXmlParsersPerThread)."""
    local = threading.local()

    def parser() -> etree.XMLParser:
        try:
            return local.parser
        except AttributeError:
            local.parser = etree.XMLParser(**options)
            return local.parser

    return parser


_OWNED = threading.local()


def own_dictionary() -> None:
    """Make sure the calling thread has a string dictionary of lxml of its own: its first parse goes through a parser made for
    it. Called before each conversion (`converter._converted`).

    A thread whose first parse went through a parser a library keeps for every thread (python-pptx, python-docx, openpyxl)
    took the dictionary of the thread that used that parser last, and kept it: two threads converting at once then added names
    to one dictionary, which libxml2 does not allow. A valid DOCX or XLSX came out as corrupted, a DOCX or HWPX with other
    text, or the process stopped on a bad access (a pool whose threads first converted a PPTX: 18 of 150 runs; four of five
    runs of six threads parsing after one crashed). Known accepted gap: such a parser still hands dictionaries on, so a thread
    that parsed through one before it first converts keeps the dictionary it took, and a thread outside the library whose first
    parse goes through one can take a converting thread's (Pinned by: test_converter.py::TestXmlParsersPerThread::
    test_threads_converting_after_a_shared_parser_keep_their_own_dictionaries)."""
    if not getattr(_OWNED, "done", False):
        etree.fromstring(b"<x/>", etree.XMLParser())
        _OWNED.done = True


# The tags a document may have trees built from (`markup_budget`, `tags_allowed`): a million, and with a decompression limit
# above the default one for every 512 bytes of it (1,024,000 with the default, 500 MB). Not fewer under a lower limit: what a
# tag costs does not depend on the bytes allowed, and the styles python-docx writes into every document are 24,000 tags.
# The largest of 2,956 real DOCX, PPTX, HWPX, OpenDocument and EPUB files has 658,000 in all its parts.
_FEWEST_TAGS = 1_000_000
_BYTES_PER_TAG = 512
# Attributes and entity references are nodes of a tree too, and no `<` introduces them: 200,000 elements of 52 attributes
# each (a 0.3 MB file) took 2.6 GB, three million references to an empty entity 500 to 740 MB. They have a budget of
# their own, this many for each tag allowed, counted as the bytes `=` and `&`. Real documents have 0.6 to 2.8 `=` for
# each `<` (HWPX the most: 810,000 in the largest) and next to no `&`.
_OTHERS_PER_TAG = 4
TOO_MUCH_MARKUP = "The document has too much markup to convert."
# What is left of the conversion's budgets (tags, attributes and references), whether the document was counted whole
# before it was opened, and what was left before that count (`recount_whole`)
_markup_left: ContextVar[list[int] | None] = ContextVar("markup_left", default=None)
_TAGS, _OTHERS, _COUNTED_WHOLE, _TAGS_BEFORE, _OTHERS_BEFORE = range(5)
# The encodings a part may state for its `<`, `=` and `&` to be counted as their ASCII bytes: ASCII and what extends it,
# with no other way to write the characters, and UTF-16 and UTF-32, where the bytes are there beside zeros. An escape
# encoding (ISO-2022, HZ) writes them as themselves and only counts too many. UTF-7 writes `<` as `+ADw-` as well, and
# libxml2 reads that; an EBCDIC code page (cp037, IBM500) has it at another byte. Named one by one for that reason.
_PLAIN_ENCODING = re.compile(
    rb"utf-?8|utf-?16(?:[bl]e)?|utf-?32(?:[bl]e)?|ucs-?[24]|iso-10646-ucs-[24]|us-ascii|ascii|iso[-_]?8859[-_]\d+(?:-i)?|latin-?\d+|l\d|"
    rb"windows-(?:125[0-8]|874|31j|932|936|949|950)|cp(?:437|85[0257]|86[0-69]|874|932|936|949|950|125[0-8]|1361)|"
    rb"ibm(?:437|85[0257]|86[0-69])|macintosh|ks_c_5601-1987|euc-kr|uhc|johab|euc-jp|shift[_-]jis|sjis|ms_kanji|csshiftjis|"
    rb"gb2312|gbk|gb18030|euc-cn|big5(?:-hkscs)?|euc-tw|tis-620|koi8-(?:ru?|u)|iso-2022-(?:jp|kr)|hz-gb-2312",
    re.IGNORECASE)
_STATED_ENCODING = re.compile(rb"""encoding\s*=\s*["']\s*([^"'\s]*)""")
_EBCDIC_START = b"\x4c\x6f\xa7\x94"  # `<?xm` in EBCDIC, which libxml2 looks for
_BLANK = b"\xef\xbb\xbf\xff\xfe\x00 \t\r\n"  # byte order marks, the zeros of UTF-16 and UTF-32, white space
# Where the XML declaration of a part is looked for. White space is allowed inside one, as much as its writer likes: a
# declaration that does not end in here is taken for one that hides its encoding.
HEAD_BYTES = 4096


def tags_allowed(max_uncompressed_bytes: int) -> int:
    """The budget of tags for a conversion with this decompression limit."""
    return max(_FEWEST_TAGS, max_uncompressed_bytes // _BYTES_PER_TAG)


@contextmanager
def markup_budget(tags: int | None) -> Iterator[None]:
    """Give the parts read inside this block (one conversion, `converter._converted`) one budget of tags that trees may be
    built from, and one of attributes and entity references (`charge_markup`).

    `max_chars` counts text and `max_uncompressed_bytes` counts bytes; neither counts what a parser builds. A million
    tags with no text between them are 4 MB of a part and a few KB of a file, and cost 150 MB to 1 GB of memory and up
    to 70 s once they are a tree with the objects the readers hang on it: a `content.xml` of 120 MB of `<text:s/>` (a
    0.23 MB file) took 3.6 GB, a DOCX of 9 million empty paragraphs passed 2 GB in a second. The budget makes that a
    `DocumentTooLargeError` before the tree is built (Pinned by: test_markup_budget.py). None is no budget (a workbook,
    `converter._converted`)."""
    if tags is None:
        token = _markup_left.set(None)
    else:
        tags = max(tags, 0)
        token = _markup_left.set([tags, tags * _OTHERS_PER_TAG, 0, tags, tags * _OTHERS_PER_TAG])
    try:
        yield
    finally:
        _markup_left.reset(token)


def is_plain(head: bytes) -> bool:
    """Whether the `<`, `=` and `&` of a part that starts with `head` are those bytes: False when it starts as EBCDIC, or
    its XML declaration states an encoding outside `_PLAIN_ENCODING` or does not end within `head`. The encoding is read
    from the declaration only (`encoding="application/x-tex"` of an element further on is not one)."""
    start = head.lstrip(_BLANK)
    if start.startswith(_EBCDIC_START):
        return False
    start = start.replace(b"\x00", b"")
    if not start.startswith(b"<?xml"):
        return True
    end = start.find(b"?>")
    if end < 0:
        return False
    stated = _STATED_ENCODING.search(start, 0, end)
    return stated is None or _PLAIN_ENCODING.fullmatch(stated.group(1)) is not None


def charge_markup(data: bytes | str, *, counted_whole: bool = False) -> None:
    """Take the tags, attributes and entity references of a part that is about to be parsed off the conversion's budgets;
    `DocumentTooLargeError` when one is spent. A part in an encoding that hides them (`is_plain`) costs its size. Nothing
    outside a conversion. Nothing either for a document counted whole before it was opened
    (`_package.charge_package_markup`), unless `counted_whole` says this is content that count could not see: text
    decoded out of a part, as the HTML of a MIME-encoded `afchunk.mht` is."""
    left = _markup_left.get()
    if left is None or bool(left[_COUNTED_WHOLE]) != counted_whole:
        return
    if isinstance(data, str):
        spend_markup(data.count("<"), data.count("=") + data.count("&"))
    elif is_plain(bytes(data[:HEAD_BYTES])):
        spend_markup(data.count(b"<"), data.count(b"=") + data.count(b"&"))
    else:
        spend_markup(len(data), len(data))


def spend_markup(tags: int, others: int) -> None:
    left = _markup_left.get()
    if left is None:
        return
    left[_TAGS] -= tags
    left[_OTHERS] -= others
    if left[_TAGS] < 0 or left[_OTHERS] < 0:
        raise DocumentTooLargeError(TOO_MUCH_MARKUP)


def markup_left() -> tuple[int, int] | None:
    """What is left of the conversion's budgets (tags; attributes and references); None outside a conversion."""
    left = _markup_left.get()
    return None if left is None else (left[_TAGS], left[_OTHERS])


def recount_whole() -> bool:
    """Start the count of a package that is about to be opened: the budgets go back to what they were before the last
    such count, so that a package opened again from a copy (the Transitional copy of a Strict document, a repaired
    package) is charged for the copy, which is what is parsed, and not for both. False outside a conversion."""
    left = _markup_left.get()
    if left is None:
        return False
    if left[_COUNTED_WHOLE]:
        left[_TAGS], left[_OTHERS] = left[_TAGS_BEFORE], left[_OTHERS_BEFORE]
    else:
        left[_TAGS_BEFORE], left[_OTHERS_BEFORE] = left[_TAGS], left[_OTHERS]
        left[_COUNTED_WHOLE] = 1
    return True
