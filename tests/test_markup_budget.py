"""The budget of tags a document may have trees built from (`_xml.markup_budget`): markup without text is counted by neither
`max_chars` nor, in any useful way, `max_uncompressed_bytes`."""

from io import BytesIO
import zipfile

import pytest

from opendockit import ConvertOptions, convert
from opendockit.exceptions import DocumentTooLargeError
from opendockit.extractors import _package, _xml
from opendockit.extractors._xml import charge_markup, markup_budget, markup_left, markup_tags, tags_allowed
from tests import builder
from tests.test_converter import _epub_bytes, _odt_bytes
from tests.test_zip_limits import _MAIN_PARTS, _peak


MB = 1 << 20
_SMALL = ConvertOptions()


@pytest.fixture(autouse=True)
def budget_of_65536_tags(monkeypatch):
    """A sixteenth of the real budget, so that the documents of these tests stay small. python-docx's own styles are 24,000."""
    monkeypatch.setattr(_xml, "_FEWEST_TAGS", 65_536)
    monkeypatch.setattr(_xml, "_BYTES_PER_TAG", 1 << 40)

_TOO_MUCH = "The document has too much markup to convert."


def _with_part(data: bytes, name: str, content: bytes) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(BytesIO(data)) as source, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for other in source.namelist():
            if other != name:
                target.writestr(other, source.read(other))
        target.writestr(name, content)
    return buffer.getvalue()


def _padded(data: bytes, name: str, filler: bytes) -> bytes:
    """The document with `filler` put before the end tag of the root element of part `name`."""
    with zipfile.ZipFile(BytesIO(data)) as archive:
        part = archive.read(name)
    end = part.rindex(b"</")
    return _with_part(data, name, part[:end] + filler + part[end:])


class TestMarkupWithoutText:
    """A million empty elements are 4 MB of a part and a few KB of a file; as a tree with the readers' objects on it they
    took 150 MB to 1 GB and up to 70 s, and a document may hold seventy times as many within `max_uncompressed_bytes`."""

    @pytest.mark.parametrize(("build", "member", "filename"), _MAIN_PARTS[:2] + _MAIN_PARTS[3:])
    def test_document_over_the_budget_is_refused(self, build, member, filename):
        data = _padded(build(), member, b"<x/>" * 100_000)

        with pytest.raises(DocumentTooLargeError) as raised:
            convert(data, filename, _SMALL)

        assert str(raised.value) == _TOO_MUCH

    def test_budget_is_a_million_tags_and_grows_with_a_larger_decompression_limit(self, monkeypatch):
        """Not smaller under a lower limit: the tags of an ordinary document do not shrink with the bytes a service allows."""
        monkeypatch.undo()

        assert tags_allowed(ConvertOptions().max_uncompressed_bytes) == 1_024_000
        assert tags_allowed(8 * MB) == 1_000_000
        assert tags_allowed(4096 * MB) == 8_388_608

    @pytest.mark.parametrize(("build", "member", "filename"), _MAIN_PARTS[:2] + _MAIN_PARTS[3:])
    def test_document_within_the_budget_reads_as_it_did(self, build, member, filename):
        data = _padded(build(), member, b"<x/>" * 10_000)

        assert convert(data, filename).text == convert(build(), filename).text

    def test_tags_of_all_parts_count_together(self):
        book = _epub_bytes()
        with zipfile.ZipFile(BytesIO(book)) as archive:
            package = archive.read("c.opf").replace(b"</manifest>", b'<item id="b" href="b.xhtml" media-type="application/xhtml+xml"/></manifest>')
            package = package.replace(b"</spine>", b'<itemref idref="b"/></spine>')
        chapter = b'<html xmlns="http://www.w3.org/1999/xhtml"><body><p>text</p>' + b"<br/>" * 40_000 + b"</body></html>"
        one = _with_part(_with_part(book, "c.opf", package), "a.xhtml", chapter)
        two = _with_part(one, "b.xhtml", chapter)

        convert(one, "a.epub", _SMALL)
        with pytest.raises(DocumentTooLargeError, match=_TOO_MUCH):
            convert(two, "a.epub", _SMALL)

    def test_chapter_read_as_html_is_counted_too(self):
        chapter = b"<html><body>" + b"<p>" * 100_000  # not well-formed: the HTML parser reads it
        data = _with_part(_epub_bytes(), "a.xhtml", chapter)

        with pytest.raises(DocumentTooLargeError, match=_TOO_MUCH):
            convert(data, "a.epub", _SMALL)

    def test_workbook_has_no_budget(self):
        """Its sheets are streamed, and the chart of a long column has more tags than a text document: a known accepted gap."""
        data = _padded(builder.xlsx_bytes(), "xl/worksheets/sheet1.xml", b"<x/>" * 100_000)

        assert convert(data, "a.xlsx").text == convert(builder.xlsx_bytes(), "a.xlsx").text

    def test_nothing_is_counted_outside_a_conversion(self):
        charge_markup(b"<x/>" * 5_000_000)

        assert markup_left() is None

    def test_budget_ends_with_the_conversion(self):
        with markup_budget(10):
            charge_markup(b"<a><b/></a>")
            assert markup_left() == 7
            with pytest.raises(DocumentTooLargeError, match=_TOO_MUCH):
                charge_markup("<x>" * 8)
        assert markup_left() is None


class TestPackagesCountedBeforeTheyAreOpened:
    """python-docx and python-pptx parse every part when they open a package: its tags are counted first, from the archive."""

    @pytest.mark.parametrize(("build", "member", "filename"), _MAIN_PARTS[:2])
    def test_refused_without_the_part_in_memory(self, build, member, filename):
        data = _padded(build(), member, b"<x/>" * 1_500_000)  # 6 MB, 6 KB compressed
        outcome = []

        def run():
            with pytest.raises(DocumentTooLargeError) as raised:
                convert(data, filename)
            outcome.append(str(raised.value))

        peak = _peak(run)

        assert outcome == [_TOO_MUCH]
        assert peak < 4 * MB

    def test_small_document_is_not_read_to_be_counted(self, monkeypatch):
        """No more tags than bytes: the stated sizes of an ordinary document fit the budget, and counting costs nothing."""
        monkeypatch.undo()
        monkeypatch.setattr(_package, "_member_tags", lambda *_: pytest.fail("a part was read"))

        assert convert(builder.docx_bytes(), "a.docx").text
        assert convert(builder.pptx_bytes(), "a.pptx").text

    def test_picture_counts_nothing_whatever_bytes_it_holds(self):
        picture = b"\x89PNG\r\n\x1a\n" + b"<" * (3 * MB)
        data = _with_part(builder.docx_bytes(), "word/media/extra.png", picture)

        assert convert(data, "a.docx", _SMALL).text == convert(builder.docx_bytes(), "a.docx").text

    def test_markup_counts_whatever_its_name_says(self):
        """A library chooses the reader of a part by its content type, not by its name."""
        data = _with_part(builder.docx_bytes(), "word/media/extra.png", b"<a>" + b"<x/>" * 100_000 + b"</a>")

        with pytest.raises(DocumentTooLargeError, match=_TOO_MUCH):
            convert(data, "a.docx", _SMALL)

    def test_parts_are_counted_from_the_largest_until_the_rest_fits(self, monkeypatch):
        monkeypatch.undo()
        data = _padded(builder.docx_bytes(), "word/document.xml", b"<x/>" * 4_000 + b" " * (5 * MB // 4))
        read = []
        counted = _package._member_tags
        monkeypatch.setattr(_package, "_member_tags", lambda view, info: read.append(info.filename) or counted(view, info))

        convert(data, "a.docx")

        assert read == ["word/document.xml"]

    def test_part_is_counted_as_far_as_zipfile_cuts_it(self):
        info = zipfile.ZipInfo("x.xml")
        info.compress_type = zipfile.ZIP_STORED
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(info, b"<a>" + b"<x/>" * 1000 + b"</a>")
        data = buffer.getvalue()
        with zipfile.ZipFile(BytesIO(data)) as archive:
            stated = archive.getinfo("x.xml")
        stated.file_size = 3 + 4 * 10

        assert _package._member_tags(memoryview(data), stated) == 11  # `<a>` and ten of the thousand


class TestEncodingsThatHideTheTag:
    """The tags are counted as bytes 0x3C. UTF-7 writes `<` as `+ADw-` too, and libxml2 reads it: a part that states an
    encoding outside the plain ones costs its whole size."""

    @pytest.mark.parametrize("encoding", ["UTF-7", "utf-7", "IBM037", "SCSU", "x-unknown"])
    def test_part_in_another_encoding_costs_its_size(self, encoding):
        head = b'<?xml version="1.0" encoding="' + encoding.encode() + b'"?>'

        assert markup_tags(head, 5000, 1) == 5000

    @pytest.mark.parametrize("encoding", ["UTF-8", "utf-16", "UTF-16LE", "ISO-8859-1", "windows-1252", "EUC-KR", "ks_c_5601-1987",
                                          "Shift_JIS", "GB18030", "Big5", "us-ascii"])
    def test_plain_encoding_costs_its_tags(self, encoding):
        head = b'<?xml version="1.0" encoding="' + encoding.encode() + b'"?>'

        assert markup_tags(head, 5000, 7) == 7

    def test_declaration_in_utf16_is_read(self):
        data = '<?xml version="1.0" encoding="UTF-7"?><a/>'.encode("utf-16")

        assert markup_tags(data, len(data), 3) == len(data)

    def test_ebcdic_start_costs_its_size(self):
        assert markup_tags("<?xml version='1.0'?>".encode("cp037"), 5000, 0) == 5000

    def test_part_without_a_declaration_costs_its_tags(self):
        assert markup_tags(b"\xef\xbb\xbf<a><b/></a>", 5000, 3) == 3

    def test_utf7_part_is_refused_by_its_size(self):
        hidden = b'<?xml version="1.0" encoding="UTF-7"?><a>' + b"+ADw-x/+AD4-" * 100_000 + b"</a>"
        data = _with_part(_odt_bytes(), "styles.xml", hidden)
        assert hidden.count(b"<") < 10

        with pytest.raises(DocumentTooLargeError, match=_TOO_MUCH):
            convert(data, "a.odt", _SMALL)


class TestOnlyWhatIsParsedIsCounted:
    def test_chapters_after_the_character_limit_cost_nothing(self):
        """An EPUB stops reading chapters at `max_chars`: a long book is cut there, as it was, however many tags follow."""
        book = _epub_bytes()
        with zipfile.ZipFile(BytesIO(book)) as archive:
            package = archive.read("c.opf").replace(b"</manifest>", b'<item id="b" href="b.xhtml" media-type="application/xhtml+xml"/></manifest>')
            package = package.replace(b"</spine>", b'<itemref idref="b"/></spine>')
        first = b'<html xmlns="http://www.w3.org/1999/xhtml"><body><p>' + b"word " * 400 + b"</p></body></html>"
        rest = b'<html xmlns="http://www.w3.org/1999/xhtml"><body><p>more</p>' + b"<br/>" * 100_000 + b"</body></html>"
        data = _with_part(_with_part(_with_part(book, "c.opf", package), "a.xhtml", first), "b.xhtml", rest)

        result = convert(data, "a.epub", ConvertOptions(max_chars=500))

        assert result.exceeded
        assert "more" not in result.text
