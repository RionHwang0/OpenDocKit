"""The references of a fresh benchmark round (`benchmarks/fresh_truth.py`): written from a structure tree as Poppler
prints it, and used only when they can be trusted without asking a converter."""

from collections import Counter
from pathlib import Path
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "benchmarks"))
import fresh_truth


LISTING = """Document
  H1 (block)
    "Annual report"
  P (block)
    "First paragraph "
    "of the report."
  Figure ["a chart"]
    "words inside the picture"
  L (block)
    LI (block)
      Lbl (block)
        "1."
      LBody (block)
        "First item"
  Table (block):
     /BBox [0 0 612 792]
    THead
      TR
        TH:
             /ColSpan 2
            "Income & costs"
    TBody
      TR
        TD
          P (block)
            "2024"
        TD
          "12"
      TR
      TR
        TD:
             /RowSpan 1
            "2025"
        TD
          Link (inline)
            Object 12 0
            "15"
  H2 (block)
    "Notes"
"""


def reference(listing: str = LISTING) -> fresh_truth.Reference:
    return fresh_truth.Reference(fresh_truth.parse(listing))


class TestReference:
    def test_headings_paragraphs_lists_and_tables_in_the_order_of_the_tree(self):
        assert reference().markdown == (
            "# Annual report\n\nFirst paragraph of the report.\n\n1. First item\n\n"
            '<table>\n<tr><th colspan="2">Income &amp; costs</th></tr>\n<tr><td>2024</td><td>12</td></tr>\n'
            "<tr><td>2025</td><td>15</td></tr>\n</table>\n\n## Notes\n"
        )

    def test_counts_what_the_draw_asks_for(self):
        made = reference()
        assert (made.headings, made.tables, made.ragged_tables) == (2, 1, 0)

    def test_a_picture_gives_no_text(self):
        assert "inside the picture" not in reference().markdown

    def test_rows_of_different_widths_are_no_grid(self):
        ragged = 'Table\n  TR\n    TD\n      "a"\n    TD\n      "b"\n  TR\n    TD\n      "c"\n'
        made = reference(ragged)
        assert (made.tables, made.ragged_tables) == (0, 1)
        assert "<table>" not in made.markdown

    def test_a_merged_cell_fills_the_rows_under_it(self):
        merged = ('Table\n  TR\n    TD:\n         /RowSpan 2\n        "a"\n    TD\n      "b"\n  TR\n    TD\n      "c"\n')
        made = reference(merged)
        assert (made.tables, made.ragged_tables) == (1, 0)
        assert '<td rowspan="2">a</td>' in made.markdown

    def test_one_column_is_paragraphs(self):
        made = reference('Table\n  TR\n    TD\n      "a"\n  TR\n    TD\n      "b"\n')
        assert (made.tables, made.ragged_tables, made.markdown) == (0, 0, "a\n\nb\n")

    def test_text_over_lines_and_no_tree(self):
        assert reference('P\n  "first\n  second"\n').markdown == "first second\n"
        assert fresh_truth.parse("") is None


class TestProblems:
    def words(self, text: str) -> Counter:
        return Counter(text.lower().split())

    def long(self) -> str:
        return "P\n" + "".join(f'  "word{number}"\n' for number in range(60))

    def test_a_tree_that_holds_the_page_is_trusted(self):
        made = reference(self.long())
        assert fresh_truth.problems(made, self.words(" ".join(f"word{number}" for number in range(60)))) == []

    @pytest.mark.parametrize(("page", "problem"), [
        (" ".join(f"word{number}" for number in range(120)), "tree lacks text of the pages"),
        (" ".join(f"word{number}" for number in range(30)), "tree holds text the pages lack"),
    ])
    def test_tree_and_page_must_hold_the_same_text(self, page, problem):
        assert problem in fresh_truth.problems(reference(self.long()), self.words(page))

    def test_few_words_headings_throughout_and_ragged_tables(self):
        assert "few words" in fresh_truth.problems(reference(), self.words("annual report"))
        headings = "".join(f'H1\n  "word{number}"\n' for number in range(60))
        assert "headings throughout" in fresh_truth.problems(reference(headings), self.words(" ".join(f"word{n}" for n in range(60))))
        assert "pages not read" in fresh_truth.problems(reference(self.long()), None)
