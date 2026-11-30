"""A cell of a ruled PDF table that covers several rows: its value repeated on the rows below, a long one written once
(`_pdf_cell_text._cell_rows`, `markdown.MERGED_REPEAT_MAX_CHARS`)."""
from io import BytesIO

import pytest
from reportlab.pdfgen import canvas

from opendockit import convert


ROW = 20


def _table(left_lines: list[tuple[float, str]], values: list[str], *, top: float = 700) -> bytes:
    """A table of two columns. The right one is ruled row by row and holds `values`; the left one is one cell over all
    the rows and holds `left_lines`, each (distance of its baseline from the top of the table, text)."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(595, 842))
    pdf.setFont("Helvetica", 9)
    pdf.drawString(40, top + 40, "Benefits of the plan for the calendar year, by kind of service.")
    bottom = top - ROW * len(values)
    pdf.rect(40, bottom, 400, top - bottom)
    pdf.line(240, top, 240, bottom)
    for index, value in enumerate(values):
        if index:
            pdf.line(240, top - ROW * index, 440, top - ROW * index)
        pdf.drawString(246, top - ROW * index - 14, value)
    for down, text in left_lines:
        pdf.drawString(46, top - down, text)
    pdf.save()
    return buffer.getvalue()


def _rows(data: bytes) -> list[str]:
    return [line for line in convert(data, "a.pdf").text.split("\n") if line.startswith("|") and "---" not in line]


VALUES = ["$0", "$200", "Not covered", "Subject to maximum", "Included"]
NOTE = ["The amounts of this table are those of the plan as it stood on the first day of the year, and a",
        "member who joined later is paid by the share of the year that was left on the day of joining,",
        "rounded down to a whole month and never under the amount of one month."]


class TestLongMergedValues:
    def test_a_paragraph_in_a_cell_over_several_rows_is_written_once(self):
        """A note of 280 characters beside five rows was written on each of them."""
        pdf = canvas.Canvas(buffer := BytesIO(), pagesize=(842, 595))
        pdf.setFont("Helvetica", 9)
        pdf.rect(40, 300, 760, 100)
        pdf.line(480, 400, 480, 300)
        for index, value in enumerate(VALUES):
            if index:
                pdf.line(480, 400 - ROW * index, 800, 400 - ROW * index)
            pdf.drawString(486, 400 - ROW * index - 14, value)
        for index, line in enumerate(NOTE):
            pdf.drawString(46, 386 - index * 11, line)
        pdf.save()

        text = convert(buffer.getvalue(), "a.pdf").text
        rows = [line for line in text.split("\n") if line.startswith("|") and "---" not in line]

        assert text.count("never under the amount of one month") == 1 and len(rows) == 5
        assert rows[0].startswith("| The amounts of this table") and rows[0].rstrip().endswith("| $0 |")
        assert [row.split("|")[1].strip() for row in rows[1:]] == [""] * 4

    def test_a_short_value_is_repeated_as_before(self):
        rows = _rows(_table([(54, "Vision plan")], VALUES))

        assert rows == [f"| Vision plan | {value} |" for value in VALUES]

    @pytest.mark.parametrize(("length", "copies"), [(100, 3), (101, 1)])
    def test_up_to_a_hundred_characters(self, length, copies):
        from types import SimpleNamespace

        from opendockit.extractors import _pdf_cell_text

        value = "x" * length
        cells = [(0, 0, 50, 30), (50, 0, 100, 10), (50, 10, 100, 20), (50, 20, 100, 30)]
        table = SimpleNamespace(cells=cells, page=SimpleNamespace(chars=[]),
                                rows=[SimpleNamespace(cells=[cells[0], cells[1]]), SimpleNamespace(cells=[None, cells[2]]),
                                      SimpleNamespace(cells=[None, cells[3]])],
                                columns=[SimpleNamespace(cells=[cells[0]]), SimpleNamespace(cells=cells[1:])])
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(_pdf_cell_text, "_extracted", lambda table: [[value, "a"], [None, "b"], [None, "c"]])
            patch.setattr(_pdf_cell_text, "_read_sideways_cells", lambda table, rows: None)
            patch.setattr(_pdf_cell_text, "_join_soft_wraps", lambda table, rows: None)
            rows = _pdf_cell_text._cell_rows(table)

        assert [row[0] for row in rows].count(value) == copies and [row[1] for row in rows] == ["a", "b", "c"]


class TestLabelsWithoutRowRules:
    """A column of labels without row rules is one cell over all the rows. Reading its lines as the labels of the rows was
    tried and not built: a name or an address of several lines in a merged cell stands line for line beside its rows in
    just the same way (docs/decisions/core.md)."""

    def test_the_labels_stay_one_value_written_once(self):
        labels = ["Deductibles for the calendar year", "Annual eye examination", "Lenses, each pair of them",
                  "Frames within the plan's allowance", "Lasik, once in a lifetime"]

        rows = _rows(_table([(14 + ROW * index, label) for index, label in enumerate(labels)], VALUES))

        assert len(rows) == 5 and all(label in rows[0] for label in labels)
        assert [row.split("|")[1].strip() for row in rows[1:]] == [""] * 4

    def test_a_short_stack_is_repeated(self):
        rows = _rows(_table([(14, "Vision"), (34, "plan"), (54, "A")], VALUES[:3]))

        assert len(rows) == 3 and all("Vision" in row and "plan" in row for row in rows)
