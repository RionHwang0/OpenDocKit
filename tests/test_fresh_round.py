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
    "First para"
    "graph "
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
  H2 "a title" <id7> r2 (block)
    "Notes"
  P (block)
    "before"
    Span (inline)
      "inside"
    "after"
  H3 ["an alternate
  text"]
    "Last"
"""


def reference(listing: str = LISTING) -> fresh_truth.Reference:
    return fresh_truth.Reference(fresh_truth.parse(listing))


class TestReference:
    def test_headings_paragraphs_lists_and_tables_in_the_order_of_the_tree(self):
        assert reference().markdown == (
            "# Annual report\n\nFirst paragraph of the report.\n\n1. First item\n\n"
            '<table>\n<tr><th colspan="2">Income &amp; costs</th></tr>\n<tr><td>2024</td><td>12</td></tr>\n'
            "<tr><td>2025</td><td>15</td></tr>\n</table>\n\n## Notes\n\nbefore inside after\n\n### Last\n"
        )

    def test_counts_what_the_draw_asks_for(self):
        made = reference()
        assert (made.headings, made.tables, made.ragged_tables) == (3, 1, 0)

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
        assert reference('P\n  "he said "no"\nand left"\nP\n  "next"\n').markdown == 'he said "no" and left\n\nnext\n'
        assert fresh_truth.parse("") is None

    def test_one_or_two_headings_are_no_outline(self):
        made = reference('H1\n  "Title"\nP\n  "text"\n')
        assert (made.headings, made.markdown) == (0, "Title\n\ntext\n")

    def test_one_row_of_cells_is_a_table(self):
        assert reference('Table\n  TR\n    TD\n      "a"\n    TD\n      "b"\n').tables == 1

    def test_a_tree_too_deep_and_a_cell_too_wide(self):
        assert fresh_truth.parse("".join(" " * (2 * depth) + "Div\n" for depth in range(400))) is None
        wide = 'Table\n' + '  TR\n' + '    TD:\n         /RowSpan 100000\n         /ColSpan 100000\n        "a"\n' * 12
        assert reference(wide).tables == 0


class TestProblems:
    def long(self, count: int = 100) -> str:
        return "P\n" + "".join(f'  "word{number} "\n' for number in range(count))

    def page(self, count: int = 100) -> Counter:
        return fresh_truth.letters(" ".join(f"word{number}" for number in range(count)))

    def test_a_tree_that_holds_the_page_is_trusted(self):
        assert fresh_truth.problems(reference(self.long()), self.page()) == []

    def test_a_script_without_spaces_is_counted_by_its_letters(self):
        text = "\ud55c\uad6d\uc5b4\ubb38\uc7a5" * 80
        broken_by_lines = "\n".join(text[start:start + 37] for start in range(0, len(text), 37))
        assert fresh_truth.problems(reference(f'P\n  "{text}"\n'), fresh_truth.letters(broken_by_lines)) == []

    @pytest.mark.parametrize(("count", "problem"), [(200, "tree lacks text of the pages"), (50, "tree holds text the pages lack")])
    def test_tree_and_page_must_hold_the_same_text(self, count, problem):
        assert problem in fresh_truth.problems(reference(self.long()), self.page(count))

    def test_little_text_headings_throughout_bullets_and_unread_pages(self):
        assert "little text" in fresh_truth.problems(reference(), fresh_truth.letters("annual report"))
        headings = "".join(f'H1\n  "word{number}"\n' for number in range(100))
        assert "headings throughout" in fresh_truth.problems(reference(headings), self.page())
        bullets = self.long() + "".join(f'H2\n  "\u2022 item {number}"\n' for number in range(3))
        assert "list items tagged as headings" in fresh_truth.problems(reference(bullets), self.page())
        assert "pages not read" in fresh_truth.problems(reference(self.long()), None)
