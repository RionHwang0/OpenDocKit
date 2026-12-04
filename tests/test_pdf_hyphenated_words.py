"""Words a line break divided with a hyphen (`_pdf_paragraphs._hyphenated_word`): joined where the document itself writes
the word a second time, and left as the page has them where it does not."""

from io import BytesIO

import pytest
from reportlab.pdfgen import canvas

from opendockit import ConvertOptions, convert


_PLAIN = ConvertOptions(page_markers=False)


def _text(*lines: str, link: tuple[float, float, float, float, str] | None = None) -> str:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.setFont("Helvetica", 10)
    for index, line in enumerate(lines):
        pdf.drawString(72, 760 - 14 * index, line)
    if link:
        pdf.linkURL(link[4], link[:4])
    pdf.save()
    return convert(buffer.getvalue(), "a.pdf", _PLAIN).text


class TestDividedWords:
    def test_a_word_the_document_writes_whole_elsewhere_is_joined(self):
        text = _text("The committee asked how the implemen-",
                     "tation of the plan would be paid for and",
                     "when the implementation would start.")

        assert text == ("The committee asked how the implementation of the plan would be paid for and\n"
                        "when the implementation would start.")

    def test_a_compound_the_document_writes_with_its_hyphen_keeps_it(self):
        text = _text("The fund is meant for the long-",
                     "term care of the harbour, and every",
                     "long-term plan is read by the board.")

        assert text.startswith("The fund is meant for the long-term care of the harbour, and every\n")

    @pytest.mark.parametrize(("above", "below"), [
        ("The report describes the inter-", "nal rules of the harbour board."),  # written nowhere else
        ("The talks were held by the Anglo-", "Saxon league in spring."),  # a capital starts a name
        ("The price rose in the years 2010-", "2015 and fell after that."),  # no word
        ("He gave the answer, which was no -", "more than a word, to the board."),  # a dash set apart
    ])
    def test_what_the_document_does_not_prove_stays_as_the_page_has_it(self, above, below):
        assert _text(above, below, "The board met again in the autumn.").startswith(f"{above}\n{below}")

    def test_a_word_written_both_ways_stays_as_the_page_has_it(self):
        text = _text("The curve is non-", "linear in the first test, nonlinear", "in the second and non-linear in the third.")

        assert text.startswith("The curve is non-\nlinear in the first test")

    def test_the_half_of_another_divided_word_proves_nothing(self):
        """'inter-' at the end of one line is no word 'inter' that a second 'in-' / 'ter' could be joined to."""
        text = _text("The board wrote down its inter-", "nal rules, and the clerk wrote in-", "ter alia the dates of each sitting.")

        assert "in-\nter alia" in text

    def test_the_last_part_of_a_longer_compound_is_joined_to_its_rest(self):
        text = _text("The shop sells mass-pro-", "duced cloth, which is produced", "in the mills of the north.")

        assert text.startswith("The shop sells mass-produced cloth, which is produced\n")

    def test_a_heading_over_two_lines_is_joined_too(self):
        buffer = BytesIO()
        pdf = canvas.Canvas(buffer)
        pdf.setFont("Helvetica-Bold", 20)
        pdf.drawString(72, 760, "Plan for the implemen-")
        pdf.drawString(72, 736, "tation of the reform")
        pdf.setFont("Helvetica", 10)
        for index in range(6):
            pdf.drawString(72, 690 - 14 * index, "The implementation is described in the lines of this page, one after another.")
        pdf.save()

        assert convert(buffer.getvalue(), "a.pdf", _PLAIN).text.startswith("# Plan for the implementation of the reform\n")


class TestLinksOfAJoinedLine:
    def test_a_link_on_the_line_whose_hyphen_went_is_still_written(self):
        text = _text("See the harbour site for the implemen-",
                     "tation of the plan; the implementation",
                     "starts in spring.", link=(72, 756, 105, 770, "https://example.org/harbour"))

        assert "](https://example.org/harbour)" in text
        assert "implementation of the plan" in text
