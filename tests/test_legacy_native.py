"""Word 97-2003 read in Python when LibreOffice is not installed (`legacy.extract_doc_natively`, `_doc_binary`)."""

import struct

import pytest

from opendockit import convert
from opendockit.exceptions import UnsupportedFormatError
from opendockit.extractors import legacy
from tests.builder import doc_bytes, ole_container


@pytest.fixture(autouse=True)
def _no_libreoffice(monkeypatch):
    monkeypatch.setattr(legacy, "find_soffice", lambda: None)
    monkeypatch.setattr(legacy, "_run_soffice", lambda *args: pytest.fail("LibreOffice must not be started"))


_REPORT = [("Annual report", 1, "para"), ("The figures\x02 of the year.", 0, "para"), ("Results", 2, "para"),
           ("Region", 0, "cell"), ("Sales", 0, "cell"), ("", 0, "row"), ("North", 0, "cell"), ("150", 0, "cell"), ("", 0, "row"),
           ("After the table.", 0, "para")]


class TestWordDocuments:
    def test_headings_paragraphs_tables_and_notes(self):
        result = convert(doc_bytes(_REPORT, footnotes=("Audited figures.",)), "report.doc")

        assert result.text == ("# Annual report\n\nThe figures[^1] of the year.\n\n## Results\n\n| Region | Sales |\n"
                               "| --- | --- |\n| North | 150 |\n\nAfter the table.\n\n[^1]: Audited figures.")
        assert result.warnings == [legacy.NATIVE_WARNING]

    def test_a_field_is_shown_by_its_result(self):
        text = convert(doc_bytes([("Page \x13 PAGE \\* MERGEFORMAT \x143\x15 of the report", 0, "para")]), "a.doc").text

        assert text == "Page 3 of the report"

    def test_a_field_without_a_result_shows_nothing(self):
        text = convert(doc_bytes([("Before\x13 TC \"entry\" \x15 after", 0, "para")]), "a.doc").text

        assert text == "Before after"

    def test_marks_of_pictures_go_and_line_breaks_stay(self):
        text = convert(doc_bytes([("A picture \x01here\x0bnext line", 0, "para")]), "a.doc").text

        assert text == "A picture here\nnext line"

    def test_a_cell_of_several_paragraphs_is_one_cell(self):
        rows = [("First line", 0, "in"), ("second line", 0, "cell"), ("Other", 0, "cell"), ("", 0, "row")]
        text = convert(doc_bytes(rows), "a.doc").text

        assert "| First line<br>second line | Other |" in text

    def test_word_6_text(self):
        text = convert(doc_bytes([("Plain old text", 0, "para"), ("Second", 0, "para")], word6=True), "a.doc").text

        assert text == "Plain old text\n\nSecond"

    def test_libreoffice_is_used_when_it_is_installed(self, monkeypatch):
        monkeypatch.setattr(legacy, "find_soffice", lambda: "/usr/bin/soffice")
        monkeypatch.setattr(legacy, "_run_soffice", lambda *args: (_ for _ in ()).throw(legacy.ProgramNotStarted()))

        with pytest.raises(UnsupportedFormatError, match="could not be started|LibreOffice"):
            convert(doc_bytes(_REPORT), "a.doc")


class TestHostileDocuments:
    def test_a_file_the_reader_cannot_read_gets_the_install_advice(self):
        data = ole_container({"WordDocument": b"\xec\xa5" + bytes(40), "1Table": b""})

        with pytest.raises(UnsupportedFormatError, match="save the file as DOCX"):
            convert(data, "a.doc")

    def test_a_negative_size_in_the_piece_table_ends(self):
        """A Prc entry of negative size walked back over the stream for ever."""
        data = bytearray(doc_bytes(_REPORT))
        good = doc_bytes(_REPORT)
        # put a Prc entry of size -3 before the piece table: the reader refuses the file instead of looping
        index = good.find(b"\x02\x10\x00\x00\x00")
        assert index > 0
        data[index:index + 3] = b"\x01\xfd\xff"
        with pytest.raises(UnsupportedFormatError):
            convert(bytes(data), "a.doc")

    @pytest.mark.timing
    def test_counts_far_beyond_the_streams_take_no_time(self):
        """A FIB that states millions of characters and a bin table of millions of pages reads what is there."""
        import time

        data = bytearray(doc_bytes(_REPORT))
        lw = 32 + 2 + 28 + 2
        start = data.find(b"\xec\xa5\xc1\x00")
        struct.pack_into("<i", data, start + lw + 12, 2_000_000_000)
        started = time.perf_counter()
        try:
            convert(bytes(data), "a.doc")
        except UnsupportedFormatError:
            pass

        assert time.perf_counter() - started < 5
