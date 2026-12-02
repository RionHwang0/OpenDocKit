"""Headings of a PDF from its outline (`_pdf_outline`): a line whose text is the title of an outline entry pointing at its
page is a heading at the entry's depth."""

from io import BytesIO

import pytest

from opendockit import convert

_BODY = "The body text goes on here for a while, as the text of a report does, with no heading in it."


def _outlined(entries: list[tuple[str, int, bool]], extra: list[str] = ()) -> bytes:
    """A page with each (title, depth, in outline) drawn as a plain line at the body size over three lines of body; the
    titles marked in outline are its entries."""
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.setFont("Helvetica", 10)
    y = 780.0
    for title, depth, listed in entries:
        if listed:
            pdf.bookmarkPage(title)
            pdf.addOutlineEntry(title, title, level=depth)
        pdf.drawString(72, y, title)
        y -= 14
        for _ in range(3):
            pdf.drawString(72, y, _BODY)
            y -= 12
        y -= 10
    for line in extra:
        pdf.drawString(72, y, line)
        y -= 12
    pdf.save()
    return buffer.getvalue()


class TestOutlineHeadings:
    def test_the_titles_of_the_outline_are_headings_at_their_depth(self):
        text = convert(_outlined([("Scope of the work", 0, True), ("Materials", 1, True)]), "a.pdf").sections[0].text

        assert text.startswith("# Scope of the work\n\nThe body text")
        assert "\n## Materials\n\nThe body text" in text

    def test_a_line_that_is_no_title_of_the_outline_stays_body_text(self):
        text = convert(_outlined([("Scope of the work", 0, True), ("Materials", 1, False)]), "a.pdf").sections[0].text

        assert "# Materials" not in text.replace("## ", "# ")

    def test_a_title_the_page_does_not_hold_marks_nothing(self):
        from reportlab.pdfgen import canvas

        buffer = BytesIO()
        pdf = canvas.Canvas(buffer)
        pdf.setFont("Helvetica", 10)
        pdf.bookmarkPage("a")
        pdf.addOutlineEntry("Chapter One: The Beginning", "a", level=0)
        pdf.drawString(72, 780, "Scope of the work")
        pdf.drawString(72, 766, _BODY)
        pdf.save()

        assert "#" not in convert(buffer.getvalue(), "a.pdf").sections[0].text


class TestOutlineMatching:
    def test_a_title_wrapped_over_two_lines_is_one_heading(self):
        from opendockit.extractors._pdf_model import _Line
        from opendockit.extractors._pdf_outline import _mark_outline_headings, _squeezed

        lines = [_Line(top=10, bottom=20, x0=0, x1=100, text="Restrictions on Land Ownership", size=10),
                 _Line(top=22, bottom=32, x0=0, x1=100, text="by Foreigners", size=10),
                 _Line(top=40, bottom=50, x0=0, x1=300, text=_BODY, size=10)]
        _mark_outline_headings(lines, [(2, _squeezed("Restrictions on Land Ownership by Foreigners"))])

        assert [line.outline_level for line in lines] == [2, 2, 0]


def _raw(objects: dict[int, bytes]) -> bytes:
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


def _page_objects(outlines: bytes, names: bytes = b"") -> dict[int, bytes]:
    content = b"BT /F1 10 Tf 72 780 Td (Scope of the work) Tj 0 -14 Td (" + _BODY.encode() + b") Tj ET"
    return {1: b"<< /Type /Catalog /Pages 2 0 R /Outlines 7 0 R " + names + b">>",
            2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            5: b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream", 7: outlines}


class TestOutlinesOfHostileFiles:
    @pytest.mark.timing
    def test_an_outline_that_points_back_at_itself_ends(self):
        """An entry whose `/Next` is itself: pdfminer's walk never ends; each entry is read once."""
        import time

        objects = _page_objects(b"<< /Type /Outlines /First 8 0 R /Last 8 0 R >>")
        objects[8] = b"<< /Title (Scope of the work) /Dest [3 0 R /XYZ 0 800 0] /Next 8 0 R /First 8 0 R /Last 8 0 R >>"
        started = time.perf_counter()
        text = convert(_raw(objects), "a.pdf").sections[0].text

        assert time.perf_counter() - started < 5
        assert text.startswith("# Scope of the work")

    def test_a_named_destination_is_followed(self):
        objects = _page_objects(b"<< /Type /Outlines /First 8 0 R /Last 8 0 R >>", b"/Names << /Dests 9 0 R >> ")
        objects[8] = b"<< /Title (Scope of the work) /Dest (scope) >>"
        objects[9] = b"<< /Names [(scope) [3 0 R /XYZ 0 800 0]] >>"

        assert convert(_raw(objects), "a.pdf").sections[0].text.startswith("# Scope of the work")
