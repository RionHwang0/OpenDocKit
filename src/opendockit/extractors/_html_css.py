"""The rules of the `<style>` elements of a page that hide elements: `.hidden { display: none }`.

A page hides most of what it hides with a class, not with an inline style: the link farm of a hacked page, the trap field
of a form, the cookie notice, the dialog of the privacy statement, the notice for old browsers. Read without the rules,
all of it was body text. Only what is sure is taken: a rule whose selector is one element by its class or id (`.a`,
`div.a.b`, `#c`), outside any `@media` or other block, that sets `display: none` — and that no other rule of the page
could undo for that element (`_shown_again`). Such an element is given the inline `display:none` the rule gives it in a
browser, before anything else looks at what is hidden: a folded answer is then kept as one hidden inline is, and an
element is removed as one hidden inline is (`_html_dom._drop_hidden`).
"""

import re

from bs4 import BeautifulSoup, Tag

from opendockit.extractors._html_base import (
    _is_main_content,
    _read_style_properties,
    _solid_length,
    _style_properties,
)


# What is read of the style elements of a page: so many elements, so much text, so many rules, and of the rules that set
# `display` so many selectors and so much text of selectors. Past any of them no rule hides anything: the page is read as
# it was before rules were. Each is several times the most among 2,300 pages of the web (212 elements, 1.0 MB, 8,488
# rules, 1,163 selectors, 78,710 characters)
# (Pinned by: test_html_style_rules.py::TestLimits).
_STYLES_MAX = 2_000
_CSS_CHARS_MAX = 4_000_000
_RULES_MAX = 50_000
_DISPLAY_SELECTORS_MAX = 10_000
_DISPLAY_SELECTOR_CHARS_MAX = 400_000
# Names and values of a style sheet are read whatever their case
_NONE = re.compile("none", re.IGNORECASE)
_DISPLAY = re.compile("display", re.IGNORECASE)
_COMMENT = re.compile(r"/\*.*?(?:\*/|$)", re.DOTALL)
# One element by its name, classes and id, and nothing else: `div.a.b`, `.a`, `p#c`
_ONE_ELEMENT = re.compile(r"([a-zA-Z][a-zA-Z0-9]*)?((?:[.#]-?[_a-zA-Z\u00a0-\uffff][-_a-zA-Z0-9\u00a0-\uffff]*)+)$")
_NAME = re.compile(r"([.#])(-?[_a-zA-Z\u00a0-\uffff][-_a-zA-Z0-9\u00a0-\uffff]*)")
_ELEMENT_NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9]*")
_COMBINATORS = frozenset(" \t\n\r\f>+~")
# A part of a selector that is not a name, a class or an id: `[…]` (one never closed takes the rest) or `:pseudo`
_OTHER_PART = re.compile(r"\[[^\]]*(?:\]|$)|::?[-\w]*")
_DISPLAY_IMPORTANT = re.compile(r"(?:^|;)\s*display\s*:[^;]*!\s*important", re.IGNORECASE)
_BLOCKS_READ = ("@media", "@supports", "@layer", "@container", "@document", "@scope")
_PAGE_ROOTS = {"html", "body", "head"}
# How deep `@media` and the like are read inside one another, and how many times an element is held against a rule on
# one page. Past either nothing is hidden by a rule: the page is read as it was before rules were. Real pages stay under
# a hundredth of the second (`tests/test_html_style_rules.py::TestLimits`).
_NESTING_MAX = 4
_MATCHES_MAX = 2_000_000
# A class beside the one that hides which says the element is shown after all, by a rule this page may keep in a style
# sheet of its own file, which is not read: `d-none d-md-block`, `hidden md:flex`, `veil reveal-md-inline`,
# `hide show-for-large`, `uk-hidden uk-visible@m`. A value of `display` counts as the last part of a name with parts
# before it (`grid_6` is a column); the other words stand alone between the marks that join the parts of a name.
_SHOWN_BY_CLASS = re.compile(
    r"[-_:@](?:block|inline|flex|grid|table)$|(?:^|[-_:@])(?:show|shown|visible|reveal)(?:[-_:@]|$)", re.IGNORECASE)
# A class a script takes off when the page has loaded (`ng-cloak`, `v-cloak`, `x-cloak`): what it hides is on the page
_CLOAK = re.compile(r"(?:^|[-_])cloak$", re.IGNORECASE)

# (what the selector asks of its last element: name, classes, id), specificity, order in the page, `!important`
_Rule = tuple[tuple[str, frozenset[str], str], tuple[int, int, int], int, bool]


def hide_by_style_rules(soup: BeautifulSoup) -> None:
    """Give each element a rule of a `<style>` element hides (module docstring) the inline `display:none` of that rule.

    Not hidden: html, body and head; an element whose inline style sets `display` itself (it wins over a rule); an
    element that holds the main content (main, article or the h1) or half the text of the page or more — a page whose
    body waits for a script to show it, and read without it nothing was left; an element one of whose other classes
    says it is shown (`_SHOWN_BY_CLASS`) or is taken off by a script (`_CLOAK`).
    (Pinned by: test_html_style_rules.py)"""
    # One walk of the page for its style elements and for the elements a rule could name: a search for each cost as much
    # again
    styles: list[Tag] = []
    named: list[Tag] = []
    for tag in soup.descendants:
        attrs = getattr(tag, "attrs", None)
        if attrs is None:
            continue
        if tag.name == "style":
            styles.append(tag)
        elif attrs and ("class" in attrs or "id" in attrs) and tag.name not in _PAGE_ROOTS:
            named.append(tag)
    if not styles or len(styles) > _STYLES_MAX:
        return
    css = "".join(style.get_text() for style in styles)
    if len(css) > _CSS_CHARS_MAX or _NONE.search(css) is None:
        return
    rules = _display_rules(css)
    if rules is None or not rules[0]:
        return
    hiding, showing = rules
    by_class: dict[str, list[_Rule]] = {}
    by_id: dict[str, list[_Rule]] = {}
    for rule in hiding:
        (_, names, ident), *_ = rule
        if ident:
            by_id.setdefault(ident, []).append(rule)
        else:
            by_class.setdefault(min(names), []).append(rule)
    left = _MATCHES_MAX
    found: list[tuple[Tag, _Rule]] = []
    for tag in named:
        attrs = tag.attrs
        own = attrs.get("class")
        ident = attrs.get("id")
        candidates: list[_Rule] = []
        if ident and ident in by_id:
            candidates += by_id[ident]
        if own:
            for name in (own if isinstance(own, list) else str(own).split()):
                if name in by_class:
                    candidates += by_class[name]
        if not candidates:
            continue
        left -= len(candidates) + len(showing)
        if left < 0:
            return
        rule = _winning(tag, candidates)
        if rule is not None and not _shown_again(tag, rule, showing):
            found.append((tag, rule))
    if not found:
        return
    body = soup.body
    page = _solid_length(body) if body is not None else 0
    for tag, rule in found:
        style = str(tag.get("style", ""))
        if style and "display" in _style_properties(style):
            continue
        own = tag.attrs.get("class") or ()
        if any(_CLOAK.search(name) or (_SHOWN_BY_CLASS.search(name) and name not in rule[0][1])
               for name in (own if isinstance(own, list) else str(own).split())):
            continue
        if (page and 2 * _solid_length(tag) >= page) or _is_main_content(tag) or tag.find(_holds_the_content) is not None:
            continue
        tag["style"] = f"{style};display:none" if style.strip() else "display:none"


def _holds_the_content(tag: Tag) -> bool:
    return tag.name == "h1" or _is_main_content(tag)


def _display_rules(css: str) -> tuple[list[_Rule], list[_Rule]] | None:
    """(the rules that hide one element by its class or id at the top of the style sheet, the rules anywhere in it that
    set `display` to something else), each as `_Rule` and one for each thing asked of an element (the one that wins).
    None when the style sheet is past what is read (`_RULES_MAX`, `_DISPLAY_SELECTORS_MAX`,
    `_DISPLAY_SELECTOR_CHARS_MAX`, `_NESTING_MAX`)."""
    if "/*" in css:
        css = _COMMENT.sub("", css)
    hiding: dict[tuple[str, frozenset[str], str], _Rule] = {}
    showing: dict[tuple[str, frozenset[str], str], _Rule] = {}
    order = 0
    selectors_left, chars_left = _DISPLAY_SELECTORS_MAX, _DISPLAY_SELECTOR_CHARS_MAX
    for prelude, body, nested in _blocks(css):
        if prelude is None:
            return None
        order += 1
        if order > _RULES_MAX:
            return None
        if "display" not in body and _DISPLAY.search(body) is None:
            continue
        value = _read_style_properties(body).get("display")
        if value is None:
            continue
        important = _DISPLAY_IMPORTANT.search(body) is not None
        selectors = prelude.split(",")
        selectors_left -= len(selectors)
        chars_left -= len(prelude)
        if selectors_left < 0 or chars_left < 0:
            return None
        for selector in selectors:
            selector = selector.strip()
            if not selector:
                continue
            if value == "none":
                match = None if nested else _ONE_ELEMENT.match(selector)
                if match is None:
                    continue
                asked = _asked(match.group(1) or "", match.group(2))
                rule = (asked, _specificity(match.group(), 0), order, important)
                kept = hiding
            else:
                plain, others = _plain(selector)
                last = _last_element(plain)
                name = _ELEMENT_NAME.match(last)
                asked = _asked(name.group() if name else "", last)
                rule = (asked, _specificity(plain, others), order, important)
                kept = showing
            before = kept.get(asked)
            if before is None or _weight(rule) > _weight(before):
                kept[asked] = rule
    return list(hiding.values()), list(showing.values())


def _weight(rule: _Rule) -> tuple[bool, tuple[int, int, int], int]:
    return rule[3], rule[1], rule[2]


def _plain(selector: str) -> tuple[str, int]:
    """(a selector without its `[…]`, `:pseudo` and `:pseudo(…)` parts, how many of them it had). One pass: a part that is
    never closed takes the rest."""
    if "[" not in selector and ":" not in selector:
        return selector, 0
    pieces: list[str] = []
    others = 0
    at = 0
    size = len(selector)
    while True:
        part = _OTHER_PART.search(selector, at)
        if part is None:
            pieces.append(selector[at:])
            break
        pieces.append(selector[at:part.start()])
        others += 1
        at = part.end()
        if selector.startswith("(", at) and selector[part.start()] == ":":
            depth = 0
            while at < size:
                character = selector[at]
                at += 1
                if character == "(":
                    depth += 1
                elif character == ")":
                    depth -= 1
                    if not depth:
                        break
    return "".join(pieces), others


def _last_element(plain: str) -> str:
    """What a selector asks of the element it ends at: what follows its last combinator."""
    for position in range(len(plain) - 1, -1, -1):
        if plain[position] in _COMBINATORS:
            return plain[position + 1:]
    return plain


def _asked(name: str, compound: str) -> tuple[str, frozenset[str], str]:
    names = _NAME.findall(compound)
    return (name.lower(), frozenset(value for kind, value in names if kind == "."),
            next((value for kind, value in names if kind == "#"), ""))


def _specificity(plain: str, others: int) -> tuple[int, int, int]:
    """(ids, classes and attributes and pseudo-classes, element names) of a selector, as a browser weighs it — near
    enough: `plain` is the selector without its `[…]` and `:pseudo(…)` parts (`_plain`), each of which counts as a class."""
    names = _NAME.findall(plain)
    ids = sum(1 for kind, _ in names if kind == "#")
    elements = len(_ELEMENT_NAME.findall(_NAME.sub(" ", plain)))
    return ids, len(names) - ids + others, elements


def _blocks(css: str):
    """(what stands before a `{`, what stands in the block, whether the block is inside another) for each rule of a style
    sheet, the rules inside `@media` and the like after it; `@font-face`, `@keyframes` and other blocks are passed.
    (None, "", True) when such blocks stand deeper inside one another than is read (`_NESTING_MAX`)."""
    pending = [(css, 0)]
    while pending:
        text, level = pending.pop()
        at = 0
        while True:
            opening = text.find("{", at)
            if opening < 0:
                break
            prelude = text[at:opening]
            prelude = prelude[max(prelude.rfind(";"), prelude.rfind("}")) + 1:].strip()
            closing = text.find("}", opening + 1)
            inner = text.find("{", opening + 1)
            if closing >= 0 and not 0 <= inner < closing:
                if not prelude.startswith("@"):
                    yield prelude, text[opening + 1:closing], level > 0
                at = closing + 1
                continue
            # A block with blocks in it (or one never closed): where it ends
            depth, place = 1, opening + 1
            while depth:
                following = text.find("}", place)
                if following < 0:
                    place = len(text) + 1
                    break
                depth += text.count("{", place, following) - 1
                place = following + 1
            if prelude[:12].lower().startswith(_BLOCKS_READ):
                if level >= _NESTING_MAX:
                    yield None, "", True
                    return
                pending.append((text[opening + 1:place - 1], level + 1))
            at = place


def _matches(tag: Tag, asked: tuple[str, frozenset[str], str]) -> bool:
    name, classes, ident = asked
    if name and name != tag.name:
        return False
    if ident and tag.attrs.get("id") != ident:
        return False
    if classes:
        own = tag.attrs.get("class") or ()
        return classes.issubset(own if isinstance(own, list) else str(own).split())
    return True


def _winning(tag: Tag, hiding: list[_Rule]) -> _Rule | None:
    """The rule among `hiding` that hides `tag` and wins over the others that do: `!important`, then the weight of its
    selector, then the last one written."""
    best = None
    for rule in hiding:
        if _matches(tag, rule[0]) and (best is None or (rule[3], rule[1], rule[2]) > (best[3], best[1], best[2])):
            best = rule
    return best


def _shown_again(tag: Tag, hidden: _Rule, showing: list[_Rule]) -> bool:
    """Whether a rule that sets `display` to something else could win over the rule that hides `tag`: its selector ends at
    an element like `tag` (what stands before it — `.js .panel`, `.tabs.open > .pane` — is taken to hold, and so is its
    `@media`), and it is `!important`, or weighs more, or weighs the same and comes later."""
    for rule in showing:
        if (rule[3], rule[1], rule[2]) > (hidden[3], hidden[1], hidden[2]) and _matches(tag, rule[0]):
            return True
    return False
