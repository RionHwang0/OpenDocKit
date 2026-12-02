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
