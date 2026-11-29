"""Which space characters of a page lie under a letter (`_without_unadvanced_spaces`), on pages given as characters.

Each character is (text, left, width) on one line, in the order of the page's characters; a fourth number is its top.
"""
import math

import pytest

from opendockit.extractors import _pdf_table_filters
from opendockit.extractors._pdf_table_filters import _without_unadvanced_spaces


class _Page:
    def __init__(self, chars: list[dict]) -> None:
        self.chars = chars

    def filter(self, keep) -> "_Page":
        return _Page([char for char in self.chars if keep(char)])


def _page(*chars: tuple) -> _Page:
    return _Page([{"object_type": "char", "text": char[0], "x0": char[1], "x1": char[1] + char[2],
                   "top": char[3] if len(char) > 3 else 100.0} for char in chars])


def _text(*chars: tuple) -> str:
    """The characters left, in the order of their left edge (as the text of a cell is laid), letters first where two start
    at one place."""
    page = _without_unadvanced_spaces(_page(*chars))
    return "".join(char["text"] for char in sorted(page.chars, key=lambda char: (char["x0"], char["text"].isspace())))


NUMBER = (("1", 50, 5), ("3", 55, 5), (".", 60, 2), ("1", 62, 5))


class TestThePadOfANumber:
    def test_the_last_space_at_the_first_digit_is_under_it(self):
        assert _text(*NUMBER, (" ", 44, 2), (" ", 46, 2), (" ", 48, 2), (" ", 50, 2)) == "   13.1"

    def test_the_last_space_inside_the_first_digit_is_under_it(self):
        assert _text(*NUMBER, (" ", 45, 2), (" ", 47, 2), (" ", 49, 2), (" ", 51, 2)) == "   13.1"

    def test_the_last_space_set_a_little_after_the_one_before_it(self):
        """The last space of a real pad started 0.1 to 0.6pt after the end of the one before it."""
        assert _text(*NUMBER, (" ", 46, 2), (" ", 48, 2), (" ", 51.5, 2)) == "  13.1"

    def test_a_space_far_after_the_space_before_it_is_no_run(self):
        """Two spaces between the words of a line set tight, drawn after its letters: each stands alone."""
        assert _text(("a", 40, 5), ("b", 47, 5), ("c", 52.5, 5), (" ", 45, 2.5), (" ", 53, 2.5)) == "a bc "

    def test_a_single_space_inside_a_letter_stays(self):
        assert _text(*NUMBER, (" ", 51, 2)) == "1 3.1"

    def test_a_letter_that_ends_where_the_space_starts_does_not_cover_it(self):
        assert _text(("a", 43.5, 1.52), ("b", 47, 5), (" ", 43, 2), (" ", 45, 2)) == " a b"

    def test_a_space_that_starts_left_of_the_space_before_it_is_no_run(self):
        """It is looked up as a space of its own: at the place of the digit, under it."""
        assert _text(*NUMBER, (" ", 53, 2), (" ", 50, 2)) == "1 3.1"

    def test_a_letter_drawn_before_one_to_its_left(self):
        """The letters of a line are looked up by their place, in whatever order they were drawn."""
        assert _text(("x", 80, 5), ("9", 70, 5), *NUMBER, (" ", 48, 2), (" ", 50, 2)) == " 13.19x"

    def test_a_space_of_the_line_above_is_no_run(self):
        assert _text(*NUMBER, (" ", 49, 2, 88.0), (" ", 51, 2)) == " 1 3.1"


class TestTheLineOfALetter:
    @pytest.mark.parametrize(("top", "text"), [(100.9, "13.1"), (99.1, "13.1"), (101.2, "1 3.1"), (98.8, "1 3.1"),
                                               (100.5, "13.1"), (99.5, "13.1"), (101.0, "13.1")])
    def test_a_letter_within_a_point_of_the_space_is_of_its_line(self, top, text):
        assert _text(*NUMBER, (" ", 50, 2, top)) == text

    def test_tops_on_two_sides_of_a_whole_number(self):
        letter, space = ("1", 50, 5, 1.5), (" ", 50, 2, 0.5)

        assert _text(letter, space) == "1" and _text(("1", 50, 5, 2.5), (" ", 50, 2, 1.5)) == "1"

    @pytest.mark.parametrize("offset", [0.04, -0.04])
    def test_the_place_of_a_letter_is_its_start_within_a_twentieth_of_a_point(self, offset):
        assert _text(*NUMBER, (" ", 50 + offset, 2)) == "13.1"
        assert _text(*NUMBER, (" ", 50 - 0.09, 2)).replace(" ", "") == "13.1" and " " in _text(*NUMBER, (" ", 50 - 0.09, 2))


class TestSpacesAtWork:
    def test_a_mark_without_an_advance_then_a_space_and_the_next_word(self):
        """`word`, a raised `1` set where the space starts, then the space and `next` right after it: main read `word1 next`."""
        assert _text(("d", 40, 5), ("1", 45, 3), (" ", 45, 2.5), ("n", 47.5, 5)) == "d1 n"

    def test_a_space_without_an_advance_at_the_next_letter_is_under_it(self):
        """Thai text is drawn with a space of no width before the vowel of a syllable: `ด า` in every word of real tables.
        Nothing can be seen between the two letters."""
        assert _text(("ด", 40, 5), (" ", 45, 0), ("า", 45, 4)) == "ดา"

    def test_a_space_the_next_letter_does_not_stand_after_is_looked_up(self):
        assert _text(("ด", 40, 5), (" ", 45, 2.5), ("า", 45, 4)) == "ดา"


class TestSpacesOfRunningText:
    def test_they_are_not_looked_up(self, monkeypatch):
        monkeypatch.setattr(_pdf_table_filters, "bisect_right", None)  # what a lookup calls
        page = _page(("a", 40, 5), (" ", 45, 2.5), ("b", 47.5, 5), (" ", 52.5, 2.5), ("c", 55, 5), (" ", 60, 2.5))

        assert _without_unadvanced_spaces(page) is page

    def test_nor_where_the_letters_are_set_tight_or_their_boxes_are_wide(self, monkeypatch):
        """A letter that ends after the space starts but starts left of it: tightened spacing, common in Korean documents."""
        monkeypatch.setattr(_pdf_table_filters, "bisect_right", None)
        page = _page(("a", 40, 6), (" ", 45, 2.5), ("b", 47, 6), (" ", 52, 2.5), ("c", 54, 6))

        assert _without_unadvanced_spaces(page) is page

    def test_the_first_space_of_a_line_is_looked_up(self):
        assert _text((" ", 50, 2), ("1", 50, 5, 100.0), ("x", 20, 5, 130.0)) == "x1"


class TestBounds:
    def test_a_space_looks_at_a_bounded_number_of_letters(self, monkeypatch):
        """Letters of a line a little over a point lower stand in the same bucket and are passed over: the letter of
        the space's own line is found after them only within the bound."""
        others = [("x", 49.96 + index * 0.001, 5, 100.99) for index in range(8)]
        chars = (*others, ("1", 50, 5, 100.9), (" ", 50, 2, 99.95))
        assert _text(*chars).count(" ") == 0
        monkeypatch.setattr(_pdf_table_filters, "_SPACE_LETTERS_SEEN", 4)
        assert _text(*chars).count(" ") == 1

    @pytest.mark.parametrize("field", ["x0", "top"])
    def test_characters_without_a_place_are_passed_over(self, field):
        chars = [*NUMBER, (" ", 48, 2), (" ", 50, 2), ("?", 50, 5), (" ", 50, 2)]
        page = _page(*chars)
        page.chars[-2][field] = math.nan
        page.chars[-1][field] = math.inf

        left = _without_unadvanced_spaces(page).chars

        assert len(left) == len(chars) - 1
