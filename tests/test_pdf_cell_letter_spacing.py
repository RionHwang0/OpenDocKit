"""Letter-spaced and spread lines in the cells of a ruled table (`_pdf_cell_text._closed_up`), on cells given as characters.

Each character is (text, left) on one line; a third number is its top. Characters are 10pt wide and tall.
"""
import pytest

from opendockit.extractors._pdf_cell_text import _SPELLED_OUT, _closed_up, _line_closed_up


def _chars(*chars: tuple) -> list[dict]:
    return [{"text": char[0], "x0": char[1], "x1": char[1] + 10, "top": char[2] if len(char) > 2 else 100.0,
             "bottom": (char[2] if len(char) > 2 else 100.0) + 10, "doctop": char[2] if len(char) > 2 else 100.0,
             "size": 10.0, "upright": True, "height": 10.0, "width": 10.0, "fontname": "F", "object_type": "char",
             "matrix": (1, 0, 0, 1, char[1], 0)} for char in chars]


def _spread(text: str, step: float, top: float = 100.0, left: float = 50.0) -> list[tuple]:
    return [(letter, left + index * step, top) for index, letter in enumerate(text)]


def _plain(chars: list[dict]) -> str:
    from pdfplumber.utils import extract_text

    return extract_text(chars, x_tolerance_ratio=0.1)


class TestSpreadLines:
    @pytest.mark.parametrize(("text", "step"), [("채용담당부서", 16.3), ("マーケティング特論", 16.4), ("その他の農具", 35.0), ("議第１号", 15.5),
                                                ("담당자", 22.0), ("（消費者行動理論）", 19.0)])
    def test_a_line_spread_over_its_cell_is_closed_up(self, text, step):
        chars = _chars(*_spread(text, step))

        assert " " in _plain(chars) and _closed_up(chars, _plain(chars)) == text

    def test_the_lines_of_a_cell_are_closed_up_each_by_itself(self):
        chars = _chars(*_spread("채용담당", 16), *_spread("전화번호", 24, top=115), *_spread("인사부 소속", 10, top=130))

        assert _closed_up(chars, _plain(chars)) == "채용담당\n전화번호\n인사부 소속"

    @pytest.mark.parametrize(("text", "step"), [("ABCD", 18.0), ("0100101", 20.0), ("abcdef", 16.0), ("가A나B다C", 18.0),
                                                ("ABCD", 13.0), ("010010100101", 13.0), ("12345", 12.5), ("OXOXO", 13.0),
                                                ("○○○○", 13.0), ("★★★☆☆", 13.0), ("√√√√", 12.0), ("ⅠⅡⅢⅣ", 13.0)])
    def test_latin_letters_and_digits_at_even_gaps_are_items(self, text, step):
        """The counts of twelve months in one cell of a real report stood at even gaps: items, not a word. Nor are they a
        word under half a size apart, where the rule of the body lines would close them up."""
        chars = _chars(*_spread(text, step))

        assert _line_closed_up(chars) is None and _closed_up(chars, _plain(chars)) == _plain(chars)

    def test_two_characters_are_left_apart(self):
        chars = _chars(*_spread("구분", 30))

        assert _closed_up(chars, _plain(chars)) == "구 분"

    @pytest.mark.parametrize(("step", "closed"), [(15.0, False), (15.25, False), (14.75, False), (15.4, True), (14.6, True), (20.0, True)])
    def test_a_gap_of_half_a_size_is_a_space_that_was_typed(self, step, closed):
        """Hangul writes no glyph for a space: syllables typed a space apart stand half a size apart, and stay apart as
        they do in the HWPX of the same document."""
        assert (_line_closed_up(_chars(*_spread("기관장님", step))) == "기관장님") is closed

    def test_gaps_of_two_widths_are_words(self):
        chars = _chars(("월", 50), ("화", 70), ("수", 100), ("목", 120), ("금", 160))

        assert _line_closed_up(chars) is None

    def test_a_gap_of_more_than_four_sizes_is_no_spread(self):
        assert _line_closed_up(_chars(*_spread("기관장", 49))) == "기관장" and _line_closed_up(_chars(*_spread("기관장", 51))) is None

    def test_characters_a_word_gap_apart_or_less_are_left(self):
        assert _line_closed_up(_chars(*_spread("기관장님", 10.8))) is None

    def test_a_space_character_among_them_keeps_the_line(self):
        chars = _chars(("기", 50), ("관", 66), (" ", 78), ("장", 82), ("님", 98))

        assert _line_closed_up(chars) is None

    def test_a_tenth_of_the_gap_is_one_width(self):
        even = _chars(("기", 50), ("관", 80), ("장", 112), ("님", 142))      # gaps 20, 22, 20
        uneven = _chars(("기", 50), ("관", 80), ("장", 114), ("님", 144))    # gaps 20, 24, 20

        assert _line_closed_up(even) == "기관장님" and _line_closed_up(uneven) is None

    def test_a_third_of_other_characters_at_most(self):
        assert _line_closed_up(_chars(*_spread("제1조2", 18))) is None and _line_closed_up(_chars(*_spread("제12조항", 18))) is None
        assert _line_closed_up(_chars(*_spread("제1조항", 18))) == "제1조항"


class TestLetterSpacedLines:
    def test_a_line_with_widened_character_spacing_keeps_its_word_gaps(self):
        """Spacing under half the size with one wider gap: the rule of the body lines, asked of the line alone."""
        chars = _chars(("채", 50), ("용", 63.8), ("담", 77.6), ("당", 91.4), ("부", 113.6), ("서", 127.4))

        assert _closed_up(chars, _plain(chars)) == "채용담당 부서"

    def test_latin_text_with_widened_spacing_is_closed_up(self):
        chars = _chars(*_spread("SEMANA", 13.0))

        assert _plain(chars) == "S E M A N A" and _closed_up(chars, _plain(chars)) == "SEMANA"

    def test_fewer_than_six_letters_of_a_script_with_spaces_are_items(self):
        chars = _chars(*_spread("TOTAL", 13.0))

        assert _closed_up(chars, _plain(chars)) == "T O T A L"

    def test_a_line_is_asked_alone(self):
        """A short line beside a letter-spaced one has no spacing of its own to be closed up by."""
        chars = _chars(*_spread("SEMANA", 13.0), *_spread("AB", 13.0, top=115))

        assert _closed_up(chars, _plain(chars)) == "SEMANA\nA B"

    def test_a_typed_space_is_left_by_the_rule_of_the_body_lines_too(self):
        """Seven syllables typed a space apart, one gap wider: half a size is a typed space whichever rule asks."""
        chars = _chars(("채", 50), ("용", 64.9), ("담", 79.8), ("당", 94.7), ("부", 125), ("서", 139.9))

        assert _closed_up(chars, _plain(chars)) == _plain(chars)

    def test_characters_that_are_not_upright_are_left(self):
        chars = _chars(*_spread("채용담당부서", 16.3))
        chars[2]["upright"] = False

        assert _line_closed_up(chars) is None

    def test_a_space_at_a_height_of_its_own_is_no_line(self):
        chars = _chars(*_spread("채용담당", 16.3), (" ", 60, 130.0))

        assert _closed_up(chars, "채 용 담 당") == "채용담당"

    def test_a_line_that_is_not_spaced_keeps_its_word_gaps_as_the_cell_reads_them(self):
        """Beside a line that is closed up, another is read as before: a gap of a fifth of the size is a space there."""
        chars = _chars(*_spread("채용담당부서", 16.3), ("인", 50, 115), ("사", 60, 115), ("부", 72, 115), ("장", 82, 115))

        assert _closed_up(chars, _plain(chars)) == "채용담당부서\n인사 부장"

    def test_the_characters_are_joined_from_left_to_right(self):
        chars = _chars(*reversed(_spread("채용담당", 16.3)))

        assert _line_closed_up(chars) == "채용담당"

    def test_three_tenths_of_a_point_is_one_width(self):
        """Small print: gaps of 2.2, 2.45 and 2.2 points at 4pt differ by more than a tenth and by less than 0.3pt."""
        chars = _chars(("기", 50), ("관", 56.2), ("장", 62.65), ("님", 68.85))
        for char in chars:
            char["size"], char["x1"] = 4.0, char["x0"] + 4.0

        assert _line_closed_up(chars) == "기관장님"

    def test_a_digit_among_the_letters_makes_them_items(self):
        chars = _chars(*_spread("SEMANA1", 13.0))

        assert _closed_up(chars, _plain(chars)) == "S E M A N A 1"

    def test_characters_a_point_or_two_higher_are_of_the_line(self):
        chars = _chars(*_spread("채용담당부서", 16.3))
        chars[1]["top"] += 1.5
        chars[4]["top"] -= 1.0

        assert _closed_up(chars, "채 용 담 당 부 서") == "채용담당부서"

    def test_text_without_spacing_is_returned_as_it_was(self):
        chars = _chars(*_spread("합계", 10), ("1", 80), ("2", 110), ("3", 140))
        text = _plain(chars)

        assert _closed_up(chars, text) is text


class TestWhichCellsAreLookedAt:
    @pytest.mark.parametrize(("text", "asked"), [("채 용 담 당", True), ("a b c", True), ("구 분", False), ("Total due 12", False),
                                                 ("인사부 소속", False), ("가 나\n다 라", False), ("It is a big table", False),
                                                 ("the x y z axes", True)])
    def test_only_a_text_with_three_characters_set_apart(self, text, asked):
        assert (_SPELLED_OUT.search(text) is not None) is asked


class TestInADocument:
    def test_the_labels_of_a_ruled_table_spread_over_their_cells(self):
        """The first column of a Korean form: each label spread to the width of its cell, a character at a time."""
        from io import BytesIO

        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.pdfgen import canvas

        from opendockit import convert

        pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"))
        buffer = BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=(420, 300))
        for index in range(4):
            pdf.line(40, 240 - index * 24, 380, 240 - index * 24)
        for x in (40, 160, 380):
            pdf.line(x, 240, x, 168)
        pdf.setFont("HYSMyeongJo-Medium", 10)
        for row, (label, value) in enumerate([("기관장", "고영태"), ("대표전화", "042-600-8000"), ("채용담당부서", "인사부")]):
            step = 100 / len(label)
            for index, letter in enumerate(label):
                pdf.drawString(48 + index * step, 224 - row * 24, letter)
            pdf.drawString(170, 224 - row * 24, value)
        pdf.save()

        text = convert(buffer.getvalue(), "a.pdf").text

        assert "| 기관장 | 고영태 |" in text and "| 대표전화 | 042-600-8000 |" in text and "| 채용담당부서 | 인사부 |" in text

    def test_a_cell_without_words_of_one_character_is_not_asked(self, monkeypatch):
        """Only a cell whose text has three words of one character in a row is looked at line by line."""
        from io import BytesIO

        from reportlab.pdfgen import canvas

        from opendockit import convert
        from opendockit.extractors import _pdf_cell_text

        asked = []
        monkeypatch.setattr(_pdf_cell_text, "_closed_up", lambda chars, text: asked.append(text) or text)
        buffer = BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=(420, 300))
        for index in range(3):
            pdf.line(40, 240 - index * 24, 380, 240 - index * 24)
        for x in (40, 160, 380):
            pdf.line(x, 240, x, 192)
        pdf.setFont("Helvetica", 10)
        for row, (label, value) in enumerate([("Name", "It is a big table"), ("Axes", "x y z")]):
            pdf.drawString(48, 224 - row * 24, label)
            pdf.drawString(170, 224 - row * 24, value)
        pdf.save()

        assert "| Name | It is a big table |" in convert(buffer.getvalue(), "a.pdf").text and asked == ["x y z"]
