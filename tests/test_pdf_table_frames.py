"""Boxes drawn on a page that the table search finds and that are no tables."""

from opendockit import convert
from tests.test_pdf import _korean_pdf


_SENTENCES = [
    "The harbour authority counted every berth along the northern quay in the spring of the year.",
    "Its clerks wrote the name of each vessel into the register and the sum that its master paid.",
    "A storm in the autumn broke the outer mole and the works went on until the following summer.",
    "The council voted the money for the repair after a long debate about who should bear the cost.",
    "Since then the register has been kept in the same hand and the same ink on the same paper.",
    "Visitors may read it in the hall of the authority on the mornings of the first week of a month.",
    "No page has been lost, and the oldest entry is that of a brig from the far side of the sound.",
    "The last entry of every year is signed by the master of the harbour and by two of the clerks.",
]


class TestBorderThroughRunningText:
    """A coloured band down the side of a page with a white box for the text laid over most of it: the side of the band
    under the white box is seen by nobody, and with the frame around the text it made the page a table of two columns."""

    @staticmethod
    def _framed_page(pdf, lines: list[str], *, hidden_edge: bool = True) -> None:
        if hidden_edge:
            pdf.setFillColorRGB(0.6, 0.76, 0.84)
            pdf.rect(437, 40, 122, 760, stroke=0, fill=1)  # the band, whose left side lies under the white box
        pdf.setFillColorRGB(1, 1, 1)
        pdf.rect(36, 55, 506, 730, stroke=0, fill=1)
        pdf.setFillColorRGB(0, 0.4, 0.6)
        for x, y, width, height in ((36, 55, 2, 730), (540, 55, 2, 730), (36, 55, 506, 2), (36, 783, 506, 2), (36, 765, 506, 2)):
            pdf.rect(x, y, width, height, stroke=0, fill=1)
        pdf.setFillColorRGB(0, 0, 0)
        pdf.drawString(44, 771, "Bulletin of the harbour")
        for index, line in enumerate(lines):
            pdf.drawString(44, 740 - index * 16, line)

    def test_lines_that_read_on_over_a_hidden_edge_are_not_cut_into_two_cells(self):
        text = convert(_korean_pdf(lambda pdf, index: self._framed_page(pdf, _SENTENCES)), "a.pdf").text

        assert "| --- |" not in text and "<table" not in text
        assert all(sentence in " ".join(text.split()) for sentence in _SENTENCES)

    def test_table_whose_cells_keep_their_padding_stays_a_table(self):
        """The same frame with a real border: a name in the left column and a sum in the right one on every row."""
        rows = [(f"Berth {index + 1} of the northern quay", f"{index + 3},450") for index in range(8)]

        def draw(pdf, index):
            pdf.grid([36, 437, 542], [740 - row * 16 + 12 for row in range(9)])
            for row, (name, amount) in enumerate(rows):
                pdf.drawString(44, 740 - row * 16, name)
                pdf.drawString(445, 740 - row * 16, amount)

        text = convert(_korean_pdf(draw), "a.pdf").text

        assert "| Berth 1 of the northern quay | 3,450 |" in text and "| Berth 8 of the northern quay | 10,450 |" in text

    def test_table_with_a_cell_filled_to_its_border_on_a_few_rows_stays_a_table(self):
        """Text that runs over the border on fewer than half of the rows is a cell too full, not running text."""
        rows = [(f"Berth {index + 1}", "let") for index in range(10)]

        def draw(pdf, index):
            pdf.grid([36, 140, 542], [740 - row * 16 + 12 for row in range(11)])
            for row, (name, state) in enumerate(rows):
                pdf.drawString(44, 740 - row * 16, name if row > 2 else "Berth of the northern quay")
                pdf.drawString(141, 740 - row * 16, state)

        text = convert(_korean_pdf(draw), "a.pdf").text

        assert "| Berth 4 | let |" in text and "| Berth 10 | let |" in text
