"""Price lists without rules (a menu, a fee schedule, a list of services): items down the left, each with its price or
prices on its own line far to the right, and lines of description under an item. Read line by line the prices came
apart from their items, one column after the text; read as a table each price stays with its item.

Runs after the other searches for tables, on the lines they left: a statement or a table of figures they read is not
looked at again.
"""

from dataclasses import replace
import re
from statistics import median

from opendockit.extractors._pdf_model import _Line, _original_lines_of, _Page, _Table
from opendockit.markdown import render_table


# One amount: a currency sign or code and a number, or a number with decimals ('£11.95', '€ 6,50', '$40.50', '12.00')
_AMOUNT = r"(?:[$€£¥₩]\s?\d[\d,.']*|\d[\d,.']*\s?(?:€|EUR|USD|GBP|CHF|kr)|\d{1,3}(?:[.,]\d{3})*[.,]\d{2})"
_PRICES = re.compile(rf"\s*{_AMOUNT}(?:\s+{_AMOUNT}){{0,3}}\s*")
_ONE = re.compile(_AMOUNT)
_WORD = re.compile(r"[^\W\d_]{2}")
# Rows of a list at least, the share of its prices that hold a currency sign or decimals at least (a column of page
# numbers or years is no price list), and how far apart the edges of a column may be (points)
_ROWS_MIN = 3
_PRICED_SHARE = 0.6
_EDGE = 3.0
# Lines of description under an item at most, and how far below the line above each starts at most (line heights)
_DESCRIPTION_LINES_MAX = 4
_DESCRIPTION_GAP = 1.5
# A header over the prices stands this many line heights above the first item at most
_HEADER_REACH = 2.5
# How far apart the pieces of an item may stand (line heights)
_PIECE_GAP = 3.0
# Words of an item line at most: an item names a thing, it is no paragraph
_ITEM_WORDS_MAX = 12


def _extract_price_lists(page: _Page) -> None:
    """Make tables of the price lists of the page and take their lines out of the body flow (Pinned by:
    test_pdf_price_lists.py)."""
    if page.simple or len(page.lines) < _ROWS_MIN * 2:
        return
    lines = sorted(page.lines, key=lambda line: (line.top, line.x0))
    rows = []
    pieces: dict[int, list[_Line]] = {}
    for value in lines:
        if not _PRICES.fullmatch(value.text):
            continue
        middle = (value.top + value.bottom) / 2
        beside = [line for line in lines if line is not value and line.x1 < value.x0 - value.height
                  and line.top <= middle <= line.bottom and not _PRICES.fullmatch(line.text)]
        if beside:
            # the text right before the prices, and the pieces of the row that go on to its left ('6.' before 'pokój')
            chain = [max(beside, key=lambda line: line.x1)]
            for line in sorted(beside, key=lambda line: -line.x1):
                if line is not chain[-1] and chain[-1].x0 - line.x1 <= chain[-1].height * _PIECE_GAP and line.x1 <= chain[-1].x0 + 1:
                    chain.append(line)
            chain.reverse()
            item = chain[-1] if len(chain) == 1 else replace(chain[-1], x0=chain[0].x0, text=" ".join(line.text for line in chain),
                                                              top=min(line.top for line in chain), bottom=max(line.bottom for line in chain))
            pieces[id(item)] = chain
            rows.append((item, value))
    groups: dict[tuple[float, float], list[tuple[_Line, _Line]]] = {}
    for item, value in rows:
        key = next((key for key in groups if abs(key[0] - item.x0) <= _EDGE and abs(key[1] - value.x1) <= _EDGE),
                   (item.x0, value.x1))
        groups.setdefault(key, []).append((item, value))
    taken: set[int] = set()
    order = {id(value): index for index, (_, value) in enumerate(sorted(rows, key=lambda row: row[1].top))}
    for group in groups.values():
        group = sorted(group, key=lambda row: row[0].top)
        # the rows of a list follow each other: a priced row of another column between two of them makes a statement of
        # several levels ('Income' over 'Event Registration' over 'Total Income'), which the other searches read
        places = [order[id(value)] for _, value in group]
        if places[-1] - places[0] != len(places) - 1:
            continue
        table, used = _price_table(group, lines, taken, pieces)
        if table is not None:
            page.tables.append(table)
            taken.update(id(original) for line in used for original in _original_lines_of(line))
    if taken:
        page.lines = [line for line in page.lines if id(line) not in taken]


def _price_table(group: list[tuple[_Line, _Line]], lines: list[_Line], taken: set[int],
                 pieces: dict[int, list[_Line]]) -> tuple[_Table | None, list[_Line]]:
    if len(group) < _ROWS_MIN or any(id(line) in taken for item, value in group for line in (*pieces[id(item)], value)):
        return None, []
    prices = [price for _, value in group for price in _ONE.findall(value.text)]
    if sum(1 for price in prices if re.search(r"[$€£¥₩]|EUR|USD|GBP|CHF|kr|[.,]\d{2}$", price)) < len(prices) * _PRICED_SHARE:
        return None, []
    items = [item.text.strip() for item, _ in group]
    # the items are things, named in words and mostly by different names: not a unit repeated down a column ('ACRES'),
    # not formulas ('= 1.68')
    if sum(1 for text in items if _WORD.search(text)) < len(items) or len(set(items)) < len(items) * 0.7:
        return None, []
    if _ticks(prices):
        return None, []
    counts = [len(_ONE.findall(value.text)) for _, value in group]
    width = max(set(counts), key=counts.count)
    if counts.count(width) < len(counts) * 0.7 or any(len(item.text.split()) > _ITEM_WORDS_MAX for item, _ in group):
        return None, []
    height = median(item.height for item, _ in group)
    left, value_left = group[0][0].x0, min(value.x0 for _, value in group)
    gaps = [below[0].top - above[0].bottom for above, below in zip(group, group[1:], strict=False)]
    if gaps and max(gaps) > max(median(gaps) * 3, height * 6):
        return None, []  # two lists, or a list and a later one: each is found on its own (`_ROWS_MIN`)

    def under(item: _Line, until: float) -> list[_Line]:
        return [line for line in lines if item.top + 1 < line.top < until - 1 and id(line) not in taken
                and abs(line.x0 - left) <= height and line.x1 < value_left and not _PRICES.fullmatch(line.text)]

    def description(item: _Line, until: float) -> list[_Line]:
        """The lines under an item that describe it: set apart from the items (smaller, or in another weight or
        slant), right under it and each under the one before."""
        found, bottom = [], item.bottom
        for line in under(item, until):
            if not _set_apart(line, item) or line.top - bottom > height * _DESCRIPTION_GAP:
                break
            found.append(line)
            bottom = line.bottom
            if len(found) >= _DESCRIPTION_LINES_MAX:
                break
        return found

    # A line like the items with no price between two of them is an item without a price, or the first line of a name
    # whose price stands at its last: the list is no list of priced items, and is left to the text
    for (item, _), (after, _) in zip(group, group[1:], strict=False):
        if any(not _set_apart(line, item) for line in under(item, after.top)):
            return None, []

    grid, used = [], []
    for index, (item, value) in enumerate(group):
        until = group[index + 1][0].top if index + 1 < len(group) else item.bottom + height * (_DESCRIPTION_GAP + 1) * _DESCRIPTION_LINES_MAX
        notes = description(item, until)
        cell = "\n".join([item.text, *(line.text for line in notes)])
        amounts = _ONE.findall(value.text)
        grid.append([cell, *amounts, *[""] * (width - len(amounts))][:width + 1])
        used += [*pieces[id(item)], value, *notes]
    header = _header(group, lines, width, height, taken)
    if header is not None:
        cells, header_lines = header
        grid.insert(0, cells)
        used += header_lines
    taken_lines = {id(line) for line in used}
    return _Table(top=min(line.top for line in used), bottom=max(line.bottom for line in used),
                  x0=min(line.x0 for line in used), x1=max(line.x1 for line in used),
                  text=render_table(grid), rows=grid, spans=()), [line for line in lines if id(line) in taken_lines]


def _set_apart(line: _Line, item: _Line) -> bool:
    """Whether a line is set apart from an item line: smaller, or in another weight or slant."""
    return line.size < item.size - 0.3 or line.bold != item.bold or line.italic != item.italic


def _ticks(prices: list[str]) -> bool:
    """Whether the numbers step evenly up or down (the scale of a chart, '$2.0', '$1.0', '$0.0'): no prices."""
    numbers = []
    for price in prices:
        digits = re.sub(r"[^\d.,]", "", price).replace(",", ".")
        try:
            numbers.append(float(digits if digits.count(".") <= 1 else digits.replace(".", "", digits.count(".") - 1)))
        except ValueError:
            return False
    steps = {round(b - a, 6) for a, b in zip(numbers, numbers[1:], strict=False)}
    return len(numbers) >= 3 and len(steps) == 1 and 0 not in steps


def _header(group: list[tuple[_Line, _Line]], lines: list[_Line], width: int, height: float,
            taken: set[int]) -> tuple[list[str], list[_Line]] | None:
    """The header over the prices: short pieces right above the first item, as many as its prices, over the price column
    (the name of the list on the item side, at the same height, goes with them)."""
    first, value = group[0]
    above = [line for line in lines if id(line) not in taken and first.top - height * _HEADER_REACH <= line.top < first.top - 1]
    if not above:
        return None
    left = min(value.x0 for _, value in group) - height * 2
    right = max(value.x1 for _, value in group) + height
    over = [line for line in above if left <= (line.x0 + line.x1) / 2 <= right and not _PRICES.fullmatch(line.text)]
    words = " ".join(line.text for line in sorted(over, key=lambda line: line.x0)).split()
    if len(words) != width or any(len(word) > 12 or not re.search(r"[^\W\d_]", word) for word in words):
        return None
    name = [line for line in above if abs(line.x0 - first.x0) <= height and line.x1 < value.x0]
    return [name[-1].text if name else "", *words], over + name[-1:]
