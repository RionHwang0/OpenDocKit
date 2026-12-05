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
TOO_MUCH_MARKUP = "The document has too much markup to convert."
# What is left of the conversion's budget of tags, and whether the document was counted whole before it was opened
_markup_left: ContextVar[list[int] | None] = ContextVar("markup_left", default=None)
_COUNTED_WHOLE = 1
# The encodings a part may state for its `<` to be counted as the byte 0x3C: ASCII and what extends it, with no other way
# to write the character, and UTF-16 and UTF-32, where the byte is there beside zeros. An escape encoding (ISO-2022, HZ)
# writes `<` as itself and only counts too many. UTF-7 writes it as `+ADw-` as well, and libxml2 reads that.
_PLAIN_ENCODING = re.compile(
    rb"utf-?8|utf-?16(?:[bl]e)?|utf-?32(?:[bl]e)?|ucs-?[24]|iso-10646-ucs-[24]|us-ascii|ascii|iso-?8859-\d+|latin-?\d+|"
    rb"windows-\d+|cp\d+|ks_c_5601-1987|euc-kr|euc-jp|shift[_-]jis|sjis|gb2312|gbk|gb18030|big5|koi8-[ru]|iso-2022-(?:jp|kr)|hz-gb-2312",
    re.IGNORECASE)
_STATED_ENCODING = re.compile(rb"""(?:encoding|charset)\s*=\s*["']?\s*([A-Za-z0-9._:\-]+)""")
_EBCDIC_START = b"\x4c\x6f\xa7\x94"  # `<?xm` in EBCDIC, which libxml2 looks for
_HEAD_BYTES = 1024


def tags_allowed(max_uncompressed_bytes: int) -> int:
    """The budget of tags for a conversion with this decompression limit."""
    return max(_FEWEST_TAGS, max_uncompressed_bytes // _BYTES_PER_TAG)


@contextmanager
def markup_budget(tags: int | None) -> Iterator[None]:
    """Give the parts read inside this block (one conversion, `converter._converted`) one budget of tags that trees may be
    built from (`charge_markup`).

    `max_chars` counts text and `max_uncompressed_bytes` counts bytes; neither counts what a parser builds. A million
    tags with no text between them are 4 MB of a part and a few KB of a file, and cost 150 MB to 1 GB of memory and up
    to 70 s once they are a tree with the objects the readers hang on it: a `content.xml` of 120 MB of `<text:s/>` (a
    0.23 MB file) took 3.6 GB, a DOCX of 9 million empty paragraphs passed 2 GB in a second. The budget makes that a
    `DocumentTooLargeError` before the tree is built (Pinned by: test_markup_budget.py). None is no budget (a workbook,
    `converter._converted`)."""
    token = _markup_left.set(None if tags is None else [max(tags, 0), 0])
    try:
        yield
    finally:
        _markup_left.reset(token)


def markup_tags(head: bytes, size: int, count: int) -> int:
    """What a part of `size` bytes that starts with `head` and holds `count` bytes 0x3C costs the budget: the count, or the
    whole size when the part states an encoding in which `<` need not be that byte."""
    start = head.lstrip(b"\xef\xbb\xbf\xff\xfe\x00 \t\r\n")
    if start.startswith(_EBCDIC_START):
        return size
    stated = _STATED_ENCODING.search(head.replace(b"\x00", b""))
    if stated is not None and _PLAIN_ENCODING.fullmatch(stated.group(1)) is None:
        return size
    return count


def charge_markup(data: bytes | str) -> None:
    """Take the tags of a part that is about to be parsed off the conversion's budget; `DocumentTooLargeError` when it is
    spent. Nothing outside a conversion, and nothing for a document counted whole before it was opened
    (`_package.charge_package_markup`)."""
    left = _markup_left.get()
    if left is None or left[_COUNTED_WHOLE]:
        return
    if isinstance(data, str):
        tags = data.count("<")
    else:
        tags = markup_tags(bytes(data[:_HEAD_BYTES]), len(data), data.count(b"<"))
    spend_markup(tags)


def spend_markup(tags: int) -> None:
    left = _markup_left.get()
    if left is None:
        return
    left[0] -= tags
    if left[0] < 0:
        raise DocumentTooLargeError(TOO_MUCH_MARKUP)


def markup_left() -> int | None:
    """Tags left of the conversion's budget; None outside a conversion or once the document was counted whole."""
    left = _markup_left.get()
    return None if left is None or left[_COUNTED_WHOLE] else left[0]


def markup_counted_whole() -> None:
    left = _markup_left.get()
    if left is not None:
        left[_COUNTED_WHOLE] = 1
