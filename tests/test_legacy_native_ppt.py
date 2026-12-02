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
