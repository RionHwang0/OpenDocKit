"""Price lists without rules (`_pdf_price_lists`): items down the left, each with its prices far to the right on its own
line, lines of description under an item."""

from io import BytesIO

from opendockit import ConvertOptions, convert


_PLAIN = ConvertOptions(page_markers=False)


def _menu(items: list[tuple[str, list[str], list[str]]], *, header: list[str] | None = None, title: str = "MAIN COURSES",
          description_size: float = 9.0, item_font: str = "Helvetica-Bold") -> bytes:
    """A page with `title` and each (item, descriptions, prices): the item at 12pt, its descriptions under it, its prices
    right-aligned at 420 and 500."""
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawString(72, 780, title)
    y = 730.0
    if header:
        pdf.setFont("Helvetica", 9)
        for right, text in zip((420, 500), header, strict=False):
            pdf.drawRightString(right, y, text)
        y -= 18
    for item, notes, prices in items:
        pdf.setFont(item_font, 12)
        pdf.drawString(72, y, item)
        pdf.setFont("Helvetica", 10)
        for right, price in zip((420, 500), prices, strict=False):
            pdf.drawRightString(right, y, price)
        y -= 15
        pdf.setFont("Helvetica", description_size)
        for note in notes:
            pdf.drawString(72, y, note)
            y -= 12
        y -= 10
    pdf.save()
    return buffer.getvalue()


_DISHES = [("Scampi", ["lightly breaded, golden fried", "served with minted peas"], ["£11.95"]),
           ("Haddock fillet", ["deep fried in a crispy breadcrumb"], ["£11.25"]),
           ("Fillet of seabass", ["grilled with lemon and capers"], ["£14.95"]),
           ("Vegetable lasagne", ["served with garlic bread"], ["£10.95"])]


class TestPriceLists:
    def test_each_price_stays_with_its_item_and_its_description(self):
        text = convert(_menu(_DISHES), "a.pdf", _PLAIN).text

        assert "| Scampi<br>lightly breaded, golden fried<br>served with minted peas | £11.95 |" in text
        assert "| Vegetable lasagne<br>served with garlic bread | £10.95 |" in text

    def test_two_prices_under_their_header(self):
        wines = [(name, [], prices) for name, prices in (("Brut Imperial NV", ["£19", "£115"]), ("Rose Imperial NV", ["£27", "£140"]),
                                                         ("Blanc de Blancs NV", ["£27", "£160"]))]
        text = convert(_menu(wines, header=["Glass", "Bottle"], title="CHAMPAGNE"), "a.pdf", _PLAIN).text

        assert "| Brut Imperial NV | £19 | £115 |" in text
        assert "| --- | --- | --- |" in text and "| Glass | Bottle |" in text


class TestWhatStaysText:
    def test_a_line_like_the_items_without_a_price_is_no_description(self):
        """A section title or an item with no price under the last priced item stays out of its cell."""
        items = [*_DISHES, ("DESSERTS", [], [])]
        text = convert(_menu(items), "a.pdf", _PLAIN).text

        assert "| Vegetable lasagne<br>served with garlic bread | £10.95 |" in text and "<br>DESSERTS" not in text

    def test_an_item_without_a_price_between_others_leaves_the_list_as_text(self):
        """The first line of a name whose price stands at its last line looks like an item with no price."""
        items = [_DISHES[0], ("Pension Fund and Voluntary", [], []), *_DISHES[1:]]
        text = convert(_menu(items, description_size=12, item_font="Helvetica-Bold"), "a.pdf", _PLAIN).text

        assert "| --- |" not in text

    def test_the_scale_of_a_chart_is_no_price_list(self):
        items = [(name, [], [price]) for name, price in (("Securitized", "$3.0"), ("Pensions", "$2.0"), ("Finance", "$1.0"))]

        assert "| --- |" not in convert(_menu(items), "a.pdf", _PLAIN).text

    def test_a_unit_down_a_column_is_no_item(self):
        items = [("ACRES", [], [price]) for price in ("0.14", "0.92", "1.37")]

        assert "| --- |" not in convert(_menu(items), "a.pdf", _PLAIN).text

    def test_page_numbers_are_no_prices(self):
        """A contents page sets its page numbers far to the right: numbers with no currency and no decimals."""
        items = [(name, [], [page]) for name, page in (("Introduction", "3"), ("Methods", "7"), ("Results", "12"), ("Discussion", "19"))]

        assert "| --- |" not in convert(_menu(items), "a.pdf", _PLAIN).text


def _drawn(ops: list[tuple[str, float, float, float, str, bool]]) -> str:
    """A page drawing each (font, size, x, y, text, right-aligned at x)."""
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    for font, size, x, y, text, right in ops:
        pdf.setFont(font, size)
        (pdf.drawRightString if right else pdf.drawString)(x, y, text)
    pdf.save()
    return convert(buffer.getvalue(), "a.pdf", _PLAIN).text


def _rows(names: list[tuple[str, str]], y: float, font: str = "Helvetica", size: float = 12) -> list[tuple]:
    return [op for index, (name, price) in enumerate(names)
            for op in ((font, size, 72, y - index * 18, name, False), (font, size, 540, y - index * 18, price, True))]


class TestWhatTheReviewFound:
    def test_a_price_on_the_description_line_leaves_the_list_as_text(self):
        """The bold name over each description holds the item: the rows cannot be told apart, nothing moves."""
        ops = []
        for index, (name, note, price) in enumerate([("Scampi", "lightly breaded", "£11.95"), ("Haddock", "deep fried", "£11.25"),
                                                     ("Seabass", "grilled with lemon", "£14.95")]):
            y = 740 - index * 36
            ops += [("Helvetica-Bold", 12, 72, y, name, False), ("Helvetica-Oblique", 10, 72, y - 14, note, False),
                    ("Helvetica", 10, 540, y - 14, price, True)]

        assert "| --- |" not in _drawn(ops)

    def test_section_titles_part_the_list_and_stay_in_place(self):
        ops = [("Helvetica-Bold", 12, 72, 760, "STARTERS", False), *_rows([("Soup", "£5.50"), ("Prawns", "£7.25"), ("Mushrooms", "£6.00")], 740),
               ("Helvetica-Bold", 12, 72, 670, "MAINS", False), *_rows([("Fish", "£12.50"), ("Pie", "£13.95"), ("Risotto", "£11.00")], 650)]
        text = _drawn(ops)

        assert text.index("STARTERS") < text.index("| Soup |") < text.index("MAINS") < text.index("| Fish |")
        assert "<br>MAINS" not in text and "# STARTERS" in text and "# MAINS" in text

    def test_a_note_under_the_last_item_stays_text(self):
        ops = [*_rows([("Scampi", "£11.95"), ("Haddock", "£11.25"), ("Seabass", "£14.95")], 740),
               ("Helvetica-Oblique", 9, 72, 692, "All prices include VAT at the current rate.", False)]
        text = _drawn(ops)

        assert "| Seabass | £14.95 |" in text and "\n\nAll prices include VAT" in text

    def test_a_title_with_its_price_stays_one_line_over_the_list(self):
        ops = [("Helvetica-Bold", 20, 72, 780, "Set lunch", False), ("Helvetica-Bold", 20, 540, 780, "£25.00", True),
               *_rows([("Soup", "£5.50"), ("Pie", "£7.25"), ("Tart", "£6.00")], 740)]
        text = _drawn(ops)

        assert "# Set lunch £25.00" in text and "| Soup | £5.50 |" in text

    def test_the_first_line_of_the_next_name_is_no_description(self):
        """A line nearer the next item than the one above is the first line of its name: the list stays text."""
        ops = []
        y = 740.0
        for first, second, price in [("Chicken breast with a", "creamy sauce", "£12.50"), ("Slow roasted pork", "with cider", "£14.00"),
                                     ("Wild mushroom and", "truffle risotto", "£11.25")]:
            ops += [("Helvetica-Oblique", 10, 72, y, first, False)]
            y -= 13
            ops += [("Helvetica-Bold", 12, 72, y, second, False), ("Helvetica", 12, 540, y, price, True)]
            y -= 20

        assert "| --- |" not in _drawn(ops)

    def test_a_description_reaching_under_the_prices_stays_in_its_cell(self):
        """Below the price a description may run under the price column: it is still the item's."""
        ops = []
        for index, (name, price) in enumerate([("Scampi", "£11.95"), ("Haddock", "£11.25"), ("Seabass", "£14.95")]):
            y = 740 - index * 40
            ops += [("Helvetica-Bold", 12, 72, y, name, False), ("Helvetica", 12, 540, y, price, True),
                    ("Helvetica", 10, 72, y - 14, f"{name.lower()} " + "served with peas, chips and a wedge of lemon " * 2, False)]
        text = _drawn(ops)

        assert "| Seabass<br>seabass served with peas" in text and "\n\nseabass served" not in text
