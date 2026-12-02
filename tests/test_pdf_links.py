"""Web links of a PDF (`_pdf_links`): the address of a link annotation written over the text it covers, the way every
other reader writes links (`ConvertOptions.keep_links`, docs/decisions/inline-formatting.md)."""

from io import BytesIO

from opendockit import ConvertOptions, convert


def _page(lines: list[tuple[float, str]], links: list[tuple[int, str, str]], size: float = 11.0) -> bytes:
    """A page drawing each (y from the top, text) at the left margin, with a link over the words `words` of line `index`
    for each (index, words, address)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setFont("Helvetica", size)
    for y, text in lines:
        pdf.drawString(72, A4[1] - y, text)
    for index, words, address in links:
        y, text = lines[index]
        start = text.index(words)
        x0 = 72 + pdf.stringWidth(text[:start], "Helvetica", size)
        x1 = x0 + pdf.stringWidth(words, "Helvetica", size)
        pdf.linkURL(address, (x0, A4[1] - y - 3, x1, A4[1] - y + size), relative=0)
    pdf.save()
    return buffer.getvalue()


_LINE = "Read the full report on our website before the meeting."


class TestLinks:
    def test_the_words_under_a_link_are_its_text(self):
        text = convert(_page([(100, _LINE)], [(0, "full report", "https://example.org/report")]), "a.pdf").sections[0].text

        assert text == "Read the [full report](https://example.org/report) on our website before the meeting."

    def test_links_are_left_out_when_asked(self):
        data = _page([(100, _LINE)], [(0, "full report", "https://example.org/report")])

        assert convert(data, "a.pdf", ConvertOptions(keep_links=False)).sections[0].text == _LINE

    def test_an_address_that_is_its_own_text_stays_bare(self):
        line = "See https://example.org/report for the figures."
        text = convert(_page([(100, line)], [(0, "https://example.org/report", "https://example.org/report")]), "a.pdf")

        assert text.sections[0].text == line

    def test_only_web_and_mail_addresses_are_kept(self):
        data = _page([(100, _LINE)], [(0, "full report", "javascript:alert(1)"), (0, "website", "file:///etc/passwd")])

        assert convert(data, "a.pdf").sections[0].text == _LINE

    def test_a_link_over_two_lines_is_written_on_each(self):
        """A link is closed at a line break and opened again after it, as every reader writes it (`_inline`)."""
        lines = [(100, "The figures are in the annual"), (113.5, "report of the board for the year.")]
        data = _page(lines, [(0, "annual", "https://example.org/a"), (1, "report", "https://example.org/a")])

        assert ("in the [annual](https://example.org/a)\n[report](https://example.org/a) of the board"
                in convert(data, "a.pdf").sections[0].text)

    def test_brackets_in_the_text_of_a_link_do_not_open_another(self):
        line = "Read [the report](https://evil.example) here."
        text = convert(_page([(100, line)], [(0, "[the report](https://evil.example)", "https://example.org/r")]), "a.pdf")

        assert "](https://example.org/r)" in text.sections[0].text
        assert "[[the report](https://evil.example)]" not in text.sections[0].text

    def test_an_address_set_on_the_page_is_no_link_text(self):
        """Its first line, cut by a line break, or the address with the full stop of its sentence: the address is there
        to read, and written as a link it would stand twice."""
        lines = [(100, "See www.example.org. for more, or https://example.org/reports/"), (113.5, "annual-2024.pdf today.")]
        links = [(0, "www.example.org.", "http://www.example.org"), (0, "https://example.org/reports/", "https://example.org/reports/annual-2024.pdf")]
        text = convert(_page(lines, links), "a.pdf").sections[0].text

        assert "](" not in text
