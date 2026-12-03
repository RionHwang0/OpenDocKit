"""What a PDF marks as no part of its content (`/Artifact`: the header and the footer of a page, its number) is a repeated
line on two pages already, wherever it stands on them (`_pdf_margins._marked_keys`)."""

from io import BytesIO

import pytest
from reportlab.pdfgen import canvas

from opendockit import ConvertOptions, convert


_OPTIONS = ConvertOptions(page_markers=False)
_HEADER = "/Artifact <</Type /Pagination /Subtype /Header>> BDC"
_FOOTER = "/Artifact <</Type /Pagination /Subtype /Footer>> BDC"
_TITLE = ["Opinion of the Standing Committee", "on the bill to amend article 103", "of the Harbour Workers Act"]


def _marked(pdf: canvas.Canvas, x: float, y: float, text: str, mark: str | None = _HEADER, size: float = 10) -> None:
    """One line inside a marked-content sequence `mark`, or outside any with None."""
    pdf.setFont("Helvetica", size)
    if mark:
        pdf._code.append(mark)
    pdf.drawString(x, y, text)
    if mark:
        pdf._code.append("EMC")


def _body(pdf: canvas.Canvas, page: int, lines: int = 12, top: float = 600) -> None:
    pdf.setFont("Helvetica", 10)
    for line in range(lines):
        pdf.drawString(72, top - 14 * line, f"Sentence {page * lines + line + 1} of the text says what the committee found that day.")


def _document(draw, pages: int = 2, options: ConvertOptions = _OPTIONS, **body) -> str:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    for page in range(pages):
        draw(pdf, page)
        _body(pdf, page, **body)
        pdf.showPage()
    pdf.save()
    return convert(buffer.getvalue(), "a.pdf", options).text


def _title_over_each_page(mark: str | None = _HEADER):
    """The title of the document in the header of each page, four lines deep: below the margin and more rows than the
    two at the edge of a page."""
    def draw(pdf, page):
        _marked(pdf, 72, 760, "Harbour Assembly", mark)
        for index, line in enumerate(_TITLE):
            _marked(pdf, 72, 720 - 14 * index, line, mark)
    return draw


class TestMarkedHeaders:
    def test_a_header_below_the_margin_goes_from_the_second_page(self):
        """The title of a decree over each of its ten pages, four lines deep, stood between the two halves of the sentence
        that runs from one page to the next."""
        text = _document(_title_over_each_page(), pages=3)

        assert text.count("on the bill to amend article 103") == 1
        assert "found that day.\n\nSentence 13 of the text" in text

    def test_two_pages_are_enough(self):
        text = _document(_title_over_each_page())

        assert text.count("Opinion of the Standing Committee") == text.count("Harbour Assembly") == 1

    def test_the_same_lines_without_the_mark_stay(self):
        """Two pages prove nothing by themselves: it is the mark that says the lines are no part of the content."""
        text = _document(_title_over_each_page(None))

        assert text.count("on the bill to amend article 103") == 2

    def test_a_marked_line_on_one_page_alone_stays_where_it_is(self):
        def draw(pdf, page):
            if page == 0:
                _marked(pdf, 72, 720, "Minutes of the ninth sitting")

        text = _document(draw)

        assert text.startswith("Minutes of the ninth sitting\n\nSentence 1 ")

    @pytest.mark.parametrize("mark", ["/Artifact BMC", "/Artifact <</Type /Pagination>> BDC", _FOOTER])
    def test_an_artifact_of_any_kind_counts(self, mark):
        def draw(pdf, page):
            _marked(pdf, 72, 700, "Digitally signed under decree 82 of the year", mark)

        assert _document(draw, pages=3).count("Digitally signed under decree 82") == 1

    def test_a_sequence_inside_an_artifact_is_part_of_it(self):
        """`/Artifact BDC … /Span <</ActualText …>> BDC … EMC … EMC`: the tag of the span took the place of the artifact's."""
        def draw(pdf, page):
            pdf.setFont("Helvetica", 10)
            pdf._code.append(_HEADER)
            pdf._code.append("/Span <</Lang (en)>> BDC")
            pdf.drawString(72, 700, "Quarterly bulletin of the harbour")
            pdf._code.append("EMC")
            pdf._code.append("EMC")

        assert _document(draw, pages=3).count("Quarterly bulletin of the harbour") == 1

    def test_the_count_of_the_pages_goes_with_the_footer(self):
        def draw(pdf, page):
            _marked(pdf, 72, 150, f"Form 242-052 Work status, page {page + 1} of 2", _FOOTER)

        text = _document(draw)

        assert "page 1 of 2" not in text and "page 2 of 2" not in text
        assert text.count("Form 242-052 Work status") == 1

    def test_every_copy_stays_when_repeated_lines_are_kept(self):
        text = _document(_title_over_each_page(), options=ConvertOptions(page_markers=False, remove_repeated_page_lines=False))

        assert text.count("on the bill to amend article 103") == 2


class TestWrittenOnce:
    def test_the_header_of_the_first_page_is_written_whole_as_one_paragraph(self):
        """Its words are those of the text ('the committee', 'the bill'): kept by its new words alone, a title of three lines
        lost the middle one."""
        def draw(pdf, page):
            _title_over_each_page()(pdf, page)
            pdf.setFont("Helvetica", 10)
            pdf.drawString(72, 640, "The standing committee read the opinion on the bill and the harbour assembly heard it.")

        text = _document(draw)

        assert text.startswith("Harbour Assembly\n\n" + "\n".join(_TITLE) + "\n\n")
        assert _document(draw, pages=6).startswith("Harbour Assembly\n\n" + "\n".join(_TITLE) + "\n\n")  # top rows go by place too

    def test_a_running_head_that_starts_on_a_later_page_is_kept_by_its_new_words(self):
        """The head of the second page would stand between two lines of a sentence: what the text already says goes
        (`test_pdf.py::TestRepeatedLineKeptOnce`)."""
        def draw(pdf, page):
            if page:
                _marked(pdf, 72, 720, "Sentence of the text")

        text = _document(draw, pages=3)

        assert "Sentence of the text" not in text
        assert "found that day.\n\nSentence 13 of the text" in text

    def test_a_footer_is_kept_by_its_new_words(self):
        def draw(pdf, page):
            _marked(pdf, 72, 150, "Harbour Authority Press", _FOOTER)

        text = _document(draw)

        assert text.count("Harbour Authority Press") == 1
        assert text.index("Sentence 12 of the text") < text.index("Harbour Authority Press") < text.index("Sentence 13 of the text")


class TestPagesNotBelieved:
    def test_a_document_marked_as_a_whole_keeps_every_line(self):
        """A program that tags nothing wraps the content of each page in one artifact: the labels of a form that stand on
        both pages are no headers."""
        def draw(pdf, page):
            pdf._code.append("/Artifact BMC")
            pdf.setFont("Helvetica", 10)
            pdf.drawString(72, 700, "Name of the applicant and of the vessel")
            pdf.drawString(72, 680, f"Entry {page + 1} was signed at the harbour office")
            pdf._code.append("EMC")

        text = _document(draw, lines=0)

        assert text.count("Name of the applicant and of the vessel") == 2

    def test_a_cover_of_little_but_its_letterhead_keeps_it_and_the_next_page_does_not_write_it_again(self):
        def draw(pdf, page):
            for index, line in enumerate(["Harbour Audit Partners", "51 Quay Road, Grenoble", "Telephone 04 76 90 80 80"]):
                _marked(pdf, 72, 760 - 14 * index, line)

        buffer = BytesIO()
        pdf = canvas.Canvas(buffer)
        draw(pdf, 0)
        pdf.setFont("Helvetica", 10)
        pdf.drawString(72, 500, "Special report")
        pdf.showPage()
        for page in (1, 2):
            draw(pdf, page)
            _body(pdf, page)
            pdf.showPage()
        pdf.save()
        text = convert(buffer.getvalue(), "a.pdf", _OPTIONS).text

        assert text.count("51 Quay Road, Grenoble") == 1
        assert text.index("51 Quay Road, Grenoble") < text.index("Special report")


class TestTheLimitCountsNoMarkedLine:
    def test_a_document_under_the_limit_is_not_stopped_for_headers_that_go(self):
        """`exceeded` is 'the characters of the whole conversion are over the limit': the header of each page, which goes
        from all but the first, is not counted while the pages are read (`pdf._countable_chars`)."""
        whole = _document(_title_over_each_page(), pages=6)
        size = len(whole)

        def result(limit):
            buffer = BytesIO()
            pdf = canvas.Canvas(buffer)
            for page in range(6):
                _title_over_each_page()(pdf, page)
                _body(pdf, page)
                pdf.showPage()
            pdf.save()
            return convert(buffer.getvalue(), "a.pdf", ConvertOptions(page_markers=False, max_chars=limit))

        assert not result(size).exceeded
        assert result(size).text == whole
        assert result(size - 1).exceeded
