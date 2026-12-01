"""Tables without rules whose rows stand apart by more than a line (`_pdf_record_tables.py`): slides saved as PDF set
their tables so, the cells wrapped over several lines and the row header at the middle of its row."""

from io import BytesIO

import pytest

from opendockit import ConvertOptions, convert


_PLAIN = ConvertOptions(page_markers=False)
_HEADER = ["Service Stage", "Function Name", "Explanation", "Expected Benefit"]
_ROWS = [
    ["1. Project creation", "Project creation and management",
     "Select a document type to run project creation automatically, with the recommended model set and endpoint",
     "The person in charge goes from project creation to deployment quickly"],
    ["2. Data labelling", "Data storage management",
     "Upload raw data, view it and manage it: search by image metadata, sort, filter and tag the images",
     "Raw data for the pack is managed in one place"],
    ["3. Pipeline deployment", "Pipeline and endpoint creation",
     "Choose a detector, a recogniser or a parser to make a pipeline, then connect pipelines to endpoints",
     "A foundation to implement, manage and upgrade a model of their own"],
    ["4. Monitoring", "Project monitoring", "Monitoring of deployed pipelines and endpoints, with notices of important issues",
     "Important indicators for each project at a glance"],
]
_LEFTS, _WIDTHS = (40.0, 150.0, 260.0, 470.0), (100.0, 100.0, 200.0, 200.0)


def _slide(rows: list[list[str]], *, leading: float = 10.0, row_gap: float = 20.0, middle: bool = False,
           mark: str | None = None, lefts: tuple[float, ...] = _LEFTS, widths: tuple[float, ...] = _WIDTHS,
           header: list[str] = _HEADER, note: str | None = None) -> bytes:
    """A landscape page with a title, the header row and `rows` set column by column with their cells wrapped to
    `widths`, `row_gap` points of white between two rows; with `middle`, the first cell of a row stands at the middle of
    its row; `mark` is drawn alone between the first two rows."""
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(720, 405))
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(40, 360, "Key functions by main service flow")
    top = 320.0
    for number, row in enumerate([header, *rows]):
        size = 8
        cells = [simpleSplit(cell, "Helvetica", size, width) for cell, width in zip(row, widths, strict=True)]
        lines = max(len(cell) for cell in cells)
        for column, (left, cell) in enumerate(zip(lefts, cells, strict=True)):
            pdf.setFont("Helvetica-Bold" if number == 0 else "Helvetica", size)
            start = top - (lines - len(cell)) * leading / 2 if middle and column == 0 else top
            for index, text in enumerate(cell):
                pdf.drawString(left, start - leading * index, text)
        top -= leading * lines + row_gap
        if mark and number == 1:
            pdf.setFont("Helvetica", 6)
            pdf.drawString(360, top + row_gap / 2, mark)
    if note:
        pdf.setFont("Helvetica", 7)
        pdf.drawString(lefts[0], top + row_gap - 14, note)
    pdf.setFont("Helvetica", 7)
    pdf.drawString(660, 20, "upstage")
    pdf.save()
    return buffer.getvalue()


class TestRowsApartByWhite:
    def test_each_row_is_one_row_with_its_wrapped_cells(self):
        text = convert(_slide(_ROWS), "a.pdf", _PLAIN).text

        assert "| Service Stage | Function Name | Explanation | Expected Benefit |" in text
        for row in _ROWS:
            assert "| " + " | ".join(row) + " |" in text

    def test_a_row_header_at_the_middle_of_its_row_joins_it(self):
        text = convert(_slide(_ROWS, middle=True), "a.pdf", _PLAIN).text

        for row in _ROWS:
            assert "| " + " | ".join(row) + " |" in text

    def test_a_mark_between_two_rows_is_no_row(self):
        """A number drawn alone between two rows joins the nearer row's cell; it makes no row of its own."""
        text = convert(_slide(_ROWS, mark="3"), "a.pdf", _PLAIN).text

        assert "| 2. Data labelling | Data storage management | 3 Upload raw data" in text
        assert text.count("\n| ") == len(_ROWS) + 2  # the header, the rule under it and the rows


class TestWhatIsLeftAlone:
    def test_a_table_of_two_rows_under_its_header_is_left(self):
        """Two rows are as often the boxes of a diagram as a table: three rows under the header at least."""
        text = convert(_slide(_ROWS[:2]), "a.pdf", _PLAIN).text

        assert "| --- " not in text

    def test_a_first_row_of_labels_is_no_header(self):
        """'Hank Smith:' over the lines of a transcript: a header names its column, it does not end with a colon."""
        text = convert(_slide(_ROWS, header=["Stage:", "Name:", "Explanation:", "Benefit:"]), "a.pdf", _PLAIN).text

        assert "| --- " not in text

    def test_a_note_under_the_table_stays_text(self):
        """A line in one column under the last row ('Source: …') ends the table; it is not part of its last cell."""
        text = convert(_slide(_ROWS, note="Source: internal survey, 2025"), "a.pdf", _PLAIN).text

        assert "| " + " | ".join(_ROWS[-1]) + " |" in text
        assert "\n\nSource: internal survey, 2025" in text

    def test_lists_side_by_side_under_titles_are_no_table(self):
        """Three titled columns of bulleted items whose items happen to start together: lists, not a table."""
        items = [["• Library opens later", "• Pool closed for repair", "• New bus line to the park"],
                 ["• Book club meets on Monday", "• Swimming lessons for children", "• Timetable changes in May"],
                 ["• Reading hour for the young", "• The sauna stays open", "• Tickets cost less at night"]]
        text = convert(_slide(items, header=["Library", "Sports", "Transport", "Notes"][:3], lefts=_LEFTS[:3],
                              widths=_WIDTHS[:3]), "a.pdf", _PLAIN).text

        assert "| --- " not in text

    def test_two_of_three_columns_starting_together_make_no_row(self):
        """Paragraphs under three titles: where two columns start a paragraph at one height and the third goes on with its
        own, that is no row of a table. With three columns a row starts in all of them; with four, in three."""
        from opendockit.extractors._pdf_model import _Line
        from opendockit.extractors._pdf_record_tables import _rows_start_together

        def row(tops: list[float]) -> list[_Line]:
            return [_Line(top=top, bottom=top + 8, x0=40.0 + 230 * column, x1=200.0 + 230 * column, text="words", size=8.0)
                    for column, top in enumerate(tops)]

        bounds = [220.0, 450.0]
        assert _rows_start_together([row([100.0, 100.0, 100.0])], bounds, 3)
        assert not _rows_start_together([row([100.0, 100.0, 114.0])], bounds, 3)
        assert _rows_start_together([row([100.0, 100.0, 100.0, 120.0])], [*bounds, 680.0], 4)

    def test_running_text_beside_a_schedule_is_no_column(self):
        """A paragraph set beside the rows of a schedule goes on from row to row: no row border ends a cell in it."""
        sentence = ("so come on foot, by bicycle or by public transport, we look forward to seeing many of you there "
                    "on the day and at the party afterwards")
        words = sentence.split()
        rows = [[row[0], row[1], row[2], " ".join(words[index * 6:index * 6 + 6])]
                for index, row in enumerate(_ROWS)]
        text = convert(_slide(rows, widths=(100.0, 100.0, 200.0, 90.0)), "a.pdf", _PLAIN).text

        assert "| --- " not in text

    def test_columns_of_prose_are_no_table(self):
        """Three columns of prose: their paragraphs do not end together, so no band of white crosses them all."""
        prose = [
            "It is a truth universally acknowledged, that a single man in possession of a good fortune, must be in want "
            "of a wife. However little known the feelings or views of such a man may be on his first entering a "
            "neighbourhood, this truth is so well fixed in the minds of the surrounding families.",
            "Call me Ishmael. Some years ago, never mind how long precisely, having little or no money in my purse, and "
            "nothing particular to interest me on shore, I thought I would sail about a little and see the watery part.",
            "It was the best of times, it was the worst of times, it was the age of wisdom, it was the age of "
            "foolishness, it was the epoch of belief, it was the epoch of incredulity, it was the season of Light.",
        ]
        text = convert(_columns_of_prose(prose), "a.pdf", _PLAIN).text

        assert "| --- " not in text

    def test_a_column_the_search_cannot_see_leaves_the_whole_block(self):
        """Two columns set closer than a character: their lines would be read in turn inside one cell. The block is left
        whole; a table made of its lower rows under a wrapped line taken for a header was worse."""
        rows = [[cell, "Side note number one that wraps"] for cell in ["Alpha", "Beta", "Gamma"]]
        lefts, widths = (40.0, 150.0, 260.0, 300.0), (100.0, 100.0, 38.0, 200.0)
        text = convert(_slide([[*row[:1], "Function", "Wide cell text", row[1]] for row in rows], lefts=lefts, widths=widths),
                       "a.pdf", _PLAIN).text

        assert "| --- " not in text


def _columns_of_prose(paragraphs: list[str]) -> bytes:
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(720, 405))
    pdf.setFont("Helvetica", 9)
    for left, paragraph in zip((40.0, 270.0, 500.0), paragraphs, strict=True):
        top = 360.0
        for index, line in enumerate(simpleSplit(paragraph * 2, "Helvetica", 9, 200)):
            pdf.drawString(left, top - 11 * index, line)
    pdf.save()
    return buffer.getvalue()


class TestLongPages:
    @pytest.mark.timing
    def test_a_long_page_of_prose_with_short_lines_between_takes_linear_time(self):
        """Three columns of prose with a short line between each two rows: every row was tried as a start, each running
        to the end of the page (1,493 lines: 1.2 seconds in this search alone)."""
        import time

        from opendockit.extractors._pdf_model import _Line
        from opendockit.extractors._pdf_record_tables import _extract_record_tables

        class Page:
            simple = False

        lines, top = [], 20.0
        for row in range(370):
            for left in (40.0, 270.0, 500.0):
                lines.append(_Line(top=top, bottom=top + 8, x0=left, x1=left + 200, text="words of a paragraph " * 3, size=8.0))
            top += 10
            if row % 2:
                lines.append(_Line(top=top, bottom=top + 8, x0=40.0, x1=52.0, text=str(row), size=8.0))
                top += 10
        page = Page()
        page.lines, page.tables = lines, []

        started = time.perf_counter()
        _extract_record_tables(page)

        assert time.perf_counter() - started < 0.5
