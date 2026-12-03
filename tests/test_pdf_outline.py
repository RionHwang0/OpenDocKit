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
        _mark_outline_headings(lines, [(2, _squeezed("Restrictions on Land Ownership by Foreigners"), None, 0)])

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


def _page_of_lines(items: list[tuple[float, str, float, str]], outline: list[tuple[str, int, float | None]]) -> bytes:
    """A page drawing each (y from the top, text, size, font), with outline entries (title, depth, top it points at or
    None for the top of the page)."""
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    for y, text, size, font in items:
        pdf.setFont(font, size)
        pdf.drawString(72, 842 - y, text)
    for index, (title, depth, top) in enumerate(outline):
        key = f"k{index}"
        if top is None:
            pdf.bookmarkPage(key)
        else:
            pdf.bookmarkPage(key, fit="XYZ", left=0, top=842 - top, zoom=0)
        pdf.addOutlineEntry(title, key, level=depth)
    pdf.save()
    return buffer.getvalue()


def _body(top: float, lines: int = 3) -> list[tuple[float, str, float, str]]:
    return [(top + 12 * index, _BODY, 10, "Helvetica") for index in range(lines)]


class TestWhichPlaceOfATitle:
    def test_a_word_that_ends_a_paragraph_is_no_title(self):
        """'left for the / discussion.': the place goes on with a sentence; the heading under it is the title."""
        items = [*_body(60), (96, "The open questions of the method are left for the", 10, "Helvetica"),
                 (108, "discussion.", 10, "Helvetica"), (130, "Discussion", 12, "Helvetica-Bold"), *_body(150)]
        text = convert(_page_of_lines(items, [("Discussion", 0, None)]), "a.pdf").sections[0].text

        assert "left for the\ndiscussion." in text
        assert "# Discussion\n" in text

    def test_a_running_head_with_the_title_of_its_section_is_no_heading(self):
        """Small print over the page holds the title of its section: the larger heading below is the title."""
        items = [(30, "1.2 METHODS", 8, "Helvetica"), *_body(60), (110, "1.2 Methods", 14, "Helvetica-Bold"), *_body(130)]
        text = convert(_page_of_lines(items, [("1.2 Methods", 0, None)]), "a.pdf").sections[0].text

        assert "\n# 1.2 Methods\n" in text and "# 1.2 METHODS" not in text

    def test_the_place_nearest_the_destination_is_taken(self):
        """A lead-in names the parts in the body's letters; the entries point at the headings further down."""
        items = [(60, "In this part:", 10, "Helvetica"), (72, "Background", 10, "Helvetica"), *_body(96),
                 (150, "Background", 10, "Helvetica"), *_body(170)]
        text = convert(_page_of_lines(items, [("Background", 0, 140.0)]), "a.pdf").sections[0].text

        assert "In this part:\nBackground\n" in text
        assert "# Background\n\n" + _BODY in text

    def test_two_titles_of_one_depth_side_by_side_stay_two(self):
        items = [(60, "1.1 Purpose", 10, "Helvetica"), (74, "1.2 Scope", 10, "Helvetica"), *_body(96)]
        text = convert(_page_of_lines(items, [("1.1 Purpose", 0, None), ("1.2 Scope", 0, None)]), "a.pdf").sections[0].text

        assert text.startswith("# 1.1 Purpose\n\n# 1.2 Scope\n\n")


class TestNumberedTitles:
    """The outline gives a section's title without its number, the page sets the number before it."""

    def test_a_title_after_its_number_is_a_heading(self):
        items = [(60, "2.6. Statistical Analysis", 10, "Helvetica"), *_body(80), (130, "III.3.3 Fundación de la Sidra", 10,
                 "Helvetica"), *_body(150)]
        outline = [("Statistical Analysis", 0, None), ("Fundación de la Sidra", 1, None)]
        text = convert(_page_of_lines(items, outline), "a.pdf").sections[0].text

        assert text.startswith("# 2.6. Statistical Analysis\n\n")
        assert "\n## III.3.3 Fundación de la Sidra\n" in text

    def test_a_word_before_the_title_is_no_number(self):
        """'A Study of Rivers' is no number and its title: the article belongs to the sentence."""
        items = [(60, "A Study of Rivers", 10, "Helvetica"), *_body(80)]
        text = convert(_page_of_lines(items, [("Study of Rivers", 0, None)]), "a.pdf").sections[0].text

        assert "#" not in text

    def test_a_number_with_no_title_after_it_is_not_joined_to_the_title_under_it(self):
        """'45 %' over 'Results': the figure is no section number, and the heading is the title alone."""
        items = [*_body(60), (100, "45 %", 10, "Helvetica"), (114, "Results", 10, "Helvetica"), *_body(130)]
        text = convert(_page_of_lines(items, [("Results", 0, None)]), "a.pdf").sections[0].text

        assert "# Results\n" in text
        assert "# 45" not in text

    def test_a_numbered_list_naming_the_sections_does_not_take_the_title_of_its_heading(self):
        """A lead-in lists '1. Background', '2. Methods'; the heading 'Background' further down holds the title, even
        when the entry points at the top of the page, nearer the list."""
        items = [(60, "This part covers:", 10, "Helvetica"), (74, "1. Background", 10, "Helvetica"),
                 (88, "2. Methods", 10, "Helvetica"), *_body(110), (160, "Background", 10, "Helvetica"), *_body(180)]
        for top in (None, 0.0):
            text = convert(_page_of_lines(items, [("Background", 0, top)]), "a.pdf").sections[0].text

            assert "\n# Background\n" in text
            assert "# 1. Background" not in text

    @pytest.mark.parametrize("line", ["1) Introduction", "(2) Introduction", "Ⅱ. Introduction", "B.1 Introduction",
                                      "가. Introduction", "C) Introduction", "12.3.4 Introduction"])
    def test_the_kinds_of_section_numbers(self, line):
        from opendockit.extractors._pdf_outline import _SECTION_NUMBER

        number = _SECTION_NUMBER.match(line)
        assert number is not None and line[number.end():] == "Introduction"

    @pytest.mark.parametrize("line", ["45 % of all", "A Study of Rivers", "I Love Rivers", "2023 Annual Report",
                                      "3 – Results", "1.Introduction"])
    def test_what_is_no_section_number(self, line):
        from opendockit.extractors._pdf_outline import _SECTION_NUMBER

        assert _SECTION_NUMBER.match(line) is None


class TestTitlesInAColumn:
    """A title over lines in a box beside the text: down the page the lines of the other column come between its own."""

    @staticmethod
    def _slide(step: float, size: float = 14, label: float | None = None) -> str:
        """'When to / do Risk / Transfer?' at the left, `step` apart, beside a column of body text, or beside one label
        drawn `label` up the page; the outline names the title."""
        from reportlab.pdfgen import canvas

        buffer = BytesIO()
        pdf = canvas.Canvas(buffer)
        for index, text in enumerate(["When to", "do Risk", "Transfer?"]):
            pdf.setFont("Helvetica-Bold", size)
            pdf.drawString(40 if label is None else 60, 700 - step * index, text)
        pdf.setFont("Helvetica", 10)
        if label is None:
            for index in range(20):
                pdf.drawString(200, 730 - 12 * index, "Each line of the right column is body text of a slide that goes on.")
        else:
            pdf.drawString(100, label, "Body text")
        pdf.bookmarkPage("k")
        pdf.addOutlineEntry("When to do Risk Transfer?", "k", level=0)
        pdf.save()
        return convert(buffer.getvalue(), "a.pdf").sections[0].text

    def test_a_title_over_lines_with_the_other_column_between_them_is_a_heading(self):
        assert self._slide(17).startswith("# When to do Risk Transfer?\n\nEach line")

    @pytest.mark.parametrize("step", [20, 24, 28])
    def test_the_lines_of_a_title_set_far_apart_are_one_heading(self, step):
        """Each line of the title was a heading of its own when the gap was wider than a paragraph's (review)."""
        text = self._slide(step, size=10)

        assert text.startswith("# When to do Risk Transfer?\n\n")
        assert text.count("#") == 1

    def test_a_title_read_with_other_text_between_its_lines_is_no_heading_in_pieces(self):
        """A label read between 'do Risk' and 'Transfer?': the title is no run of lines read in turn, and none of its
        pieces is a heading (review: '# When to do Risk' / 'Body text' / '# Transfer?')."""
        text = self._slide(17, size=10, label=690)

        assert "Body text" in text
        assert "#" not in text


class TestNameTreesOfHostileFiles:
    def test_a_name_tree_whose_nodes_share_their_kids_resolves_each_object_once(self):
        """Nodes that all share one array of 20,000 kids pointing back at them: every node pushed every kid again (about
        1 GB for a 600 KB file). Counted as the objects resolved, not as time: an old pdfminer parses each object slowly."""
        from io import BytesIO as Buffer

        import pdfplumber

        from opendockit.extractors import _pdf_outline

        objects = _page_objects(b"<< /First 8 0 R >>", b"/Names << /Dests 9 0 R >> ")
        objects[8] = b"<< /Title (Scope of the work) /Dest (scope) >>"
        objects[9] = b"<< /Kids 10 0 R >>"
        objects[10] = b"[" + b" ".join(b"%d 0 R" % (11 + index % 400) for index in range(20000)) + b"]"
        for index in range(400):
            objects[11 + index] = b"<< /Kids 10 0 R >>"
        resolved = []
        real = _pdf_outline.resolve1

        def counted(value):
            resolved.append(value)
            return real(value)

        with pdfplumber.open(Buffer(_raw(objects))) as pdf:
            _pdf_outline.resolve1 = counted
            try:
                _pdf_outline._outline_titles(pdf.doc, pdf.pages)
            finally:
                _pdf_outline.resolve1 = real

        assert len(resolved) < 2000
        assert sum(1 for value in resolved if getattr(value, "objid", None) == 10) == 1  # the shared array, once
