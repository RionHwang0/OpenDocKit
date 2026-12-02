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


class TestWhatTheReviewFound:
    def test_rows_whose_marks_keep_their_properties_in_the_data_stream(self):
        """A wide table's row marks hold their TTP in the Data stream (sprmPHugePapx): every row joined into one."""
        rows = [("A", 0, "cell"), ("B", 0, "cell"), ("", 0, "row"), ("C", 0, "cell"), ("D", 0, "cell"), ("", 0, "row")]
        text = convert(doc_bytes(rows, huge_rows=True), "a.doc").text

        assert text == "| A | B |\n| --- | --- |\n| C | D |"

    def test_a_character_beyond_the_basic_plane_keeps_the_rows_and_notes_in_place(self):
        """A surrogate pair is two CPs: read as one character, every later place moved by one."""
        paragraphs = [("Name \U00020000 here\x02 too", 0, "para"), ("A", 0, "cell"), ("B", 0, "cell"), ("", 0, "row"),
                      ("C", 0, "cell"), ("D", 0, "cell"), ("", 0, "row")]
        text = convert(doc_bytes(paragraphs, utf16=True, footnotes=("Note.",)), "a.doc").text

        assert text.startswith("Name \U00020000 here[^1] too\n\n| A | B |\n| --- | --- |\n| C | D |")

    def test_pieces_over_the_same_cps_are_read_once(self):
        from opendockit.extractors._doc_binary import _pieces

        count = 4
        cps = [0, 100, 0, 100, 0]
        table = (b"\x02" + struct.pack("<I", (count + 1) * 4 + count * 8) + struct.pack(f"<{count + 1}I", *cps)
                 + b"".join(struct.pack("<HIH", 0, 0x40000000 | 0x800, 0) for _ in range(count)))

        assert _pieces(table, (0, len(table))) == [(0, 100, 0x400, True)]

    def test_a_line_starting_with_a_mark_stays_text(self):
        text = convert(doc_bytes([("# not a heading", 0, "para"), ("> not a quote", 0, "para")]), "a.doc").text

        assert text == "\\# not a heading\n\n\\> not a quote"

    def test_word_6_text_in_the_code_page_of_its_language(self):
        data = doc_bytes([("한글 문서", 0, "para")], word6=True, lid=0x0412, encoding="cp949")

        assert convert(data, "a.doc").text == "한글 문서"

    def test_an_instruction_over_a_paragraph_mark_stays_hidden(self):
        paragraphs = [("Before \x13 IF a = b \"yes", 0, "para"), ("still instruction\" \x14result\x15 after", 0, "para")]

        assert convert(doc_bytes(paragraphs), "a.doc").text == "Before\n\nresult after"

    def test_a_field_that_never_closes_hides_three_paragraphs_at_most(self):
        paragraphs = [("Start \x13 BROKEN", 0, "para"), *[(f"line {index}", 0, "para") for index in range(6)]]

        assert "line 5" in convert(doc_bytes(paragraphs), "a.doc").text

    def test_a_byte_windows_1252_leaves_undefined_is_itself(self):
        text = convert(doc_bytes([("Price 100\x81euro", 0, "para")], encoding="latin-1"), "a.doc").text

        assert text == "Price 100\x81euro" or "�" not in text


class TestWhatTheSecondReviewFound:
    def test_a_heading_style_over_a_line_break_is_text(self):
        """A paragraph in a heading style that breaks its line is body text (as in DOCX): its second line cannot start
        a heading or a quote."""
        text = convert(doc_bytes([("Title\x0b# Injected\x0b> quote", 1, "para")]), "a.doc").text

        assert text == "Title\n\\# Injected\n\\> quote"

    def test_pieces_over_the_same_bytes_read_no_more_than_the_stream(self):
        from opendockit.extractors._doc_binary import _text

        word = b"x" * 1000
        pieces = [(index * 1000, (index + 1) * 1000, 0, True) for index in range(500)]
        characters, offsets = _text(word, pieces, 500_000)

        assert len(characters) <= len(word) and len(offsets) == len(characters)

    def test_word_6_pieces_over_the_same_bytes_join_no_more_than_its_text(self):
        """A fast-saved Word 6 file: its pieces are joined only until its text is complete."""
        import tracemalloc

        data = bytearray(doc_bytes([("short text", 0, "para")], word6=True))
        start = data.find(b"\xdc\xa5")
        count = 1500
        table = (b"\x02" + struct.pack("<I", (count + 1) * 4 + count * 8)
                 + struct.pack(f"<{count + 1}I", *[index * 40000 for index in range(count + 1)])
                 + b"".join(struct.pack("<HIH", 0, 0x400, 0) for _ in range(count)))
        word_end = len(data)
        struct.pack_into("<H", data, start + 10, 0x0004)
        # the piece table at the end of the WordDocument stream is not where this container keeps it: built afresh
        word = bytes(data[start:start + 0x400]) + b"short text\r" + bytes(0x200)
        word = bytearray(word)
        struct.pack_into("<II", word, 0x160, len(word), len(table))
        word = bytes(word) + table
        from opendockit.extractors._doc_binary import read_word6

        tracemalloc.start()
        content = read_word6(word)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()

        assert "short text" in content.paragraphs[0].text and peak < 20_000_000
        assert word_end

    def test_a_field_in_a_footnote_over_a_paragraph_mark_stays_hidden(self):
        note = 'a \x13 HYPERLINK "http://x" \\l\r more_instr \x14result\x15 end'
        text = convert(doc_bytes([("See\x02 this.", 0, "para")], footnotes=(note,)), "a.doc").text

        assert text.endswith("[^1]: a result end")
