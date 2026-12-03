"""PowerPoint 97-2003 read in Python when LibreOffice is not installed (`legacy.extract_ppt_natively`, `_ppt_binary`)."""

import struct

import pytest

from opendockit import ConvertOptions, convert
from opendockit.exceptions import UnsupportedFormatError
from opendockit.extractors import legacy
from opendockit.extractors._ppt_binary import read_ppt
from tests.builder import ole_container, ppt_bytes


@pytest.fixture(autouse=True)
def _no_libreoffice(monkeypatch):
    monkeypatch.setattr(legacy, "find_soffice", lambda: None)
    monkeypatch.setattr(legacy, "_run_soffice", lambda *args: pytest.fail("LibreOffice must not be started"))


_DECK = [("Goals", [(1, "Ship by April\rKeep sessions stable")], "Mention the review."),
         ("Plan", [(4, "Free text box")], None)]


class TestPresentations:
    def test_titles_bullets_text_boxes_and_notes_as_in_pptx(self):
        result = convert(ppt_bytes(_DECK), "deck.ppt")

        assert result.text == ("## Slide 1: Goals\n\n- Ship by April\n- Keep sessions stable\n\n"
                               "> Speaker notes: Mention the review.\n\n## Slide 2: Plan\n\nFree text box")
        assert result.warnings == [legacy.NATIVE_PPT_WARNING]

    def test_text_kept_in_the_list_of_slides(self):
        """Text boxes that refer to the list of slides (OutlineTextRefAtom) take the text kept there."""
        assert convert(ppt_bytes(_DECK, outline=True), "deck.ppt").text == convert(ppt_bytes(_DECK), "deck.ppt").text

    def test_notes_left_out_on_request(self):
        text = convert(ppt_bytes(_DECK), "deck.ppt", ConvertOptions(include_speaker_notes=False)).text

        assert "Speaker notes" not in text

    def test_notes_in_a_text_box_of_their_own_are_notes(self):
        """A notes page whose text sits in a box that is not the notes body (a government deck kept its lecture there)."""
        data = ppt_bytes([("One", [], "Lecture text.")]).replace(struct.pack("<HHI", 0, 0x0F9F, 4) + struct.pack("<I", 2),
                                                                 struct.pack("<HHI", 0, 0x0F9F, 4) + struct.pack("<I", 4))

        assert convert(data, "deck.ppt").text.endswith("> Speaker notes: Lecture text.")

    def test_marks_of_the_text_are_escaped(self):
        text = convert(ppt_bytes([("T", [(4, "# not a heading\r> not a quote")], None)]), "deck.ppt").text

        assert text.endswith("\\# not a heading\n\n\\> not a quote")


class TestDamagedPresentations:
    def test_not_a_presentation_gets_the_old_advice(self):
        with pytest.raises(UnsupportedFormatError, match="LibreOffice"):
            convert(ole_container({"PowerPoint Document": b"\x00" * 40, "Current User": b"\x00" * 40}), "deck.ppt")

    def test_an_edit_chain_that_loops_ends(self):
        """A UserEditAtom whose previous edit is itself is read once."""
        assert convert(ppt_bytes(_DECK, edit_loop=True), "deck.ppt").text == convert(ppt_bytes(_DECK), "deck.ppt").text

    def test_one_slide_listed_again_and_again_decodes_no_more_than_the_bound(self, monkeypatch):
        """A list of slides that names one large slide 2,000 times decodes at most `_CHARS_MAX` bytes of text in all."""
        from opendockit.extractors import _ppt_binary

        monkeypatch.setattr(_ppt_binary, "_CHARS_MAX", 1_000_000)
        slides = read_ppt(*ppt_bytes([("T", [(4, "x" * 100_000)], None)], listed=[0] * 2000, streams=True))

        assert len(slides) == 2000
        assert sum(len(text) for slide in slides for _, text in slide.texts) <= 1_000_000


class TestWhatTheReviewFound:
    def test_an_empty_placeholder_in_the_list_keeps_the_later_references_in_place(self):
        """An OutlineTextRefAtom counts the TextHeaderAtoms of the list: an empty placeholder (a header with no text) moved
        every later reference by one, and the last one fell out of the list."""
        deck = [("Sextupole", [(1, None), (8, "Opposite generic")], None)]

        assert convert(ppt_bytes(deck, outline=True), "deck.ppt").text == "## Slide 1: Sextupole\n\n- Opposite generic"

    def test_text_boxes_naming_one_entry_again_and_again_write_it_once(self):
        slides = read_ppt(*ppt_bytes([("T", [(4, "x" * 10_000)], None)], outline=True, references=500, streams=True))

        assert sum(len(text) for slide in slides for _, text in slide.texts) == 10_000

    def test_slide_number_boxes_are_not_text_or_notes(self):
        """The slide-number field is the character `*` beside its atom: it ended every notes page as `> Speaker notes: *`."""
        text = convert(ppt_bytes([("One", [(4, "Body")], None), ("Two", [], "Real notes.")], numbered=True), "deck.ppt").text

        assert text == "## Slide 1: One\n\nBody\n\n## Slide 2: Two\n\n> Speaker notes: Real notes."

    def test_a_hidden_slide_is_marked_as_in_pptx(self):
        text = convert(ppt_bytes(_DECK, hidden=frozenset({1})), "deck.ppt").text

        assert "## Slide 2: Plan (hidden)" in text and "## Slide 1: Goals\n" in text

    def test_edits_naming_one_directory_read_it_once(self, monkeypatch):
        from opendockit.extractors import _ppt_binary

        read = []
        original = _ppt_binary._record_at

        def counting(document, at, wanted):
            if wanted == _ppt_binary._PERSIST_DIRECTORY:
                read.append(at)
            return original(document, at, wanted)

        monkeypatch.setattr(_ppt_binary, "_record_at", counting)
        slides = read_ppt(*ppt_bytes(_DECK, edits=200, streams=True))

        assert len(slides) == 2 and len(read) == 1


def _cells(rows: list[list[str]], *, widths: tuple[int, ...] = (800, 500, 500), height: int = 200) -> list[tuple]:
    """The cells of a table of `rows`, each (left, top, right, bottom, text), column widths `widths`."""
    lefts = [sum(widths[:column]) + 240 for column in range(len(widths) + 1)]
    return [(lefts[column], 1100 + height * row, lefts[column + 1], 1100 + height * (row + 1), text)
            for row, cells in enumerate(rows) for column, text in enumerate(cells)]


class TestTables:
    """A table is a group of shapes whose cells PowerPoint keeps from the last to the first, each with nothing but its
    place to say which row and column it is in (`_ppt_binary._Records._table`)."""

    _ROWS = [["", "Visitors", "Tide range"], ["Log mean TC", "0.19", "-0.43"], ["Log mean EC", "0.25", "-0.34"]]

    def test_the_cells_are_set_on_the_rows_and_columns_their_places_make(self):
        """Read as text boxes in their order, the table of a survey was '-0.34', '0.25', 'Log mean EC', … one under another."""
        deck = [("Month long survey", [(4, "Before the table")], None)]
        text = convert(ppt_bytes(deck, tables={0: _cells(self._ROWS)}), "deck.ppt").text

        assert ("| | Visitors | Tide range |\n| --- | --- | --- |\n"
                "| Log mean TC | 0.19 | -0.43 |\n| Log mean EC | 0.25 | -0.34 |") in text
        assert text.count("0.25") == 1
        assert text.index("Before the table") < text.index("Visitors")

    def test_a_cell_over_two_columns_and_one_over_two_rows_span_them(self):
        cells = [(240, 1100, 1840, 1300, "Counts by beach"),
                 (240, 1300, 1040, 1700, "Santa Monica"), (1040, 1300, 1840, 1500, "17"), (1040, 1500, 1840, 1700, "21")]
        text = convert(ppt_bytes([("Beaches", [], None)], tables={0: cells}), "deck.ppt").text

        assert ('<tr><th colspan="2">Counts by beach</th></tr>\n<tr><td rowspan="2">Santa Monica</td><td>17</td></tr>\n'
                "<tr><td>21</td></tr>") in text

    def test_edges_a_unit_or_two_apart_are_one_edge(self):
        cells = _cells(self._ROWS)
        cells[4] = (cells[4][0] + 2, cells[4][1] - 1, cells[4][2], cells[4][3], cells[4][4])
        text = convert(ppt_bytes([("Survey", [], None)], tables={0: cells}), "deck.ppt").text

        assert "| Log mean TC | 0.19 | -0.43 |" in text

    def test_the_lines_of_a_cell_stay_in_it_and_a_shape_without_text_is_no_cell(self):
        cells = [*_cells([["Tier", "Steps"], ["One", "Survey\rSampling"]], widths=(500, 900)), (240, 1100, 1640, 1105, None)]
        text = convert(ppt_bytes([("Tiers", [], None)], tables={0: cells}), "deck.ppt").text

        assert "| One | Survey<br>Sampling |" in text

    def test_a_group_that_is_no_table_gives_its_texts_in_their_order(self):
        text = convert(ppt_bytes([("Survey", [], None)], tables={0: _cells(self._ROWS)}, table_flag=0), "deck.ppt").text

        assert "|" not in text
        assert text.index("-0.34") < text.index("Visitors")

    def test_the_warning_names_tables_among_what_is_kept(self):
        warning = convert(ppt_bytes([("Survey", [], None)], tables={0: _cells(self._ROWS)}), "deck.ppt").warnings[0]

        assert "titles, tables and speaker notes" in warning and "pictures, charts and formatting are not" in warning

    def test_the_cells_past_the_bound_are_left_out(self, monkeypatch):
        from opendockit.extractors import _ppt_binary

        monkeypatch.setattr(_ppt_binary, "_CELLS_MAX", 6)
        text = convert(ppt_bytes([("Survey", [], None)], tables={0: _cells(self._ROWS)}), "deck.ppt").text

        assert "Log mean EC" in text and "Visitors" not in text  # the cells are kept from the last to the first
