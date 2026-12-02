"""Web links of a PDF (`_pdf_links`): the address of a link annotation written over the text it covers, the way every
other reader writes links (`ConvertOptions.keep_links`, docs/decisions/inline-formatting.md)."""

from io import BytesIO

import pytest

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

    def test_a_word_of_the_text_in_its_address_is_a_link(self):
        line = "Download the report or follow us on GitHub today."
        links = [(0, "report", "https://example.org/files/annual-report.pdf"), (0, "GitHub", "https://github.com/acme")]
        text = convert(_page([(100, line)], links), "a.pdf").sections[0].text

        assert text == ("Download the [report](https://example.org/files/annual-report.pdf) or follow us on "
                        "[GitHub](https://github.com/acme) today.")


class TestPlaces:
    def test_the_link_is_on_the_word_under_it_not_an_earlier_one(self):
        line = "The report and the report of the board."
        data = _page([(100, line)], [(0, "report of", "https://e.org/x")])
        text = convert(data, "a.pdf").sections[0].text

        assert text == "The report and the [report of](https://e.org/x) the board."

    def test_the_same_word_on_the_next_line_takes_the_link_of_that_line(self):
        lines = [(100, "The report is late and the"), (113.5, "report of the board is here.")]
        text = convert(_page(lines, [(1, "report", "https://e.org/x")]), "a.pdf").sections[0].text

        assert "The report is late and the\n[report](https://e.org/x) of the board" in text

    def test_links_listed_out_of_order_are_both_written(self):
        line = "See the guide and the appendix for details."
        links = [(0, "appendix", "https://e.org/b"), (0, "guide", "https://e.org/a")]
        text = convert(_page([(100, line)], links), "a.pdf").sections[0].text

        assert text == "See the [guide](https://e.org/a) and the [appendix](https://e.org/b) for details."

    def test_the_text_cannot_open_a_link_of_its_own(self):
        """The characters the inline marks are made of are taken out of the document's text first."""
        from opendockit.extractors._inline import resolve_inline
        from opendockit.extractors._pdf_links import _mark_links
        from opendockit.extractors._pdf_model import _Line

        line = _Line(top=0, bottom=10, x0=0, x1=100, text="Report and \x12click\x13javascript:alert(1)\x14 here", size=10,
                     links=(("Report", "https://example.org/r", 0),))
        written = resolve_inline(_mark_links(line.text, [line]), emphasis=False)

        assert written == "[Report](https://example.org/r) and clickjavascript:alert(1) here"


class TestHostileFiles:
    def _raw(self, annotation: bytes, extra: dict[int, bytes] | None = None) -> bytes:
        objects = {1: b"<< /Type /Catalog /Pages 2 0 R >>", 2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                   3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> "
                      b"/Contents 5 0 R /Annots [6 0 R] >>",
                   4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", 6: annotation, **(extra or {})}
        content = b"BT /F1 11 Tf 72 700 Td (Read the full report here.) Tj ET"
        objects[5] = b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream"
        out, offsets = bytearray(b"%PDF-1.7\n"), {}
        for number in sorted(objects):
            offsets[number] = len(out)
            out += b"%d 0 obj\n" % number + objects[number] + b"\nendobj\n"
        size = max(objects) + 1
        xref = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % size
        for number in range(1, size):
            out += (b"%010d 00000 n \n" % offsets[number]) if number in offsets else b"0000000000 65535 f \n"
        out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref)
        return bytes(out)

    @pytest.mark.timing
    def test_objects_that_point_twice_to_the_next_take_no_time(self):
        """An annotation key leading to objects that each point twice to the next: resolved all the way down (pdfplumber's
        `page.hyperlinks`), forty levels never ended."""
        import time

        extra = {20 + level: b"[%d 0 R %d 0 R]" % (21 + level, 21 + level) for level in range(40)}
        extra[60] = b"1"
        data = self._raw(b"<< /Type /Annot /Subtype /Link /Rect [72 695 200 712] /Foo 20 0 R "
                         b"/A << /S /URI /URI (https://example.org/) >> >>", extra)

        started = time.perf_counter()
        text = convert(data, "a.pdf").sections[0].text

        assert time.perf_counter() - started < 5
        assert "](https://example.org/)" in text

    @pytest.mark.timing
    def test_many_links_over_the_whole_page_take_linear_time(self):
        """Five hundred links each covering the whole page: every line looked at every character for each (two minutes)."""
        import time

        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas

        buffer = BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=A4)
        pdf.setFont("Helvetica", 5)
        for row in range(115):
            pdf.drawString(20, A4[1] - 20 - row * 7, "word " * 40)
        for index in range(500):
            pdf.linkURL(f"https://example.org/{index}", (0, 0, A4[0], A4[1]), relative=0)
        pdf.save()

        started = time.perf_counter()
        convert(buffer.getvalue(), "a.pdf")

        assert time.perf_counter() - started < 10
