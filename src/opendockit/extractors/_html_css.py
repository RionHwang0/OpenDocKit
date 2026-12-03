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
from bs4.element import CData, NavigableString

from opendockit.extractors._html_base import (
    _COMPUTED_VALUE,
    _IMPORTANT,
    _KNOWN_VALUES,
    _STYLE_DECLARATION,
    _is_main_content,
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
# A string of a style sheet: what stands in it is no rule (`content: "{"`, `[title='}']`)
_STRING = re.compile(r""""(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'""", re.DOTALL)
# `\:` and `\3A ` in a name of a selector: the character it stands for (`.md\:block` is the class `md:block`)
_ESCAPE = re.compile(r"\\(?:([0-9a-fA-F]{1,6})[ \t\n\r\f]?|(.))", re.DOTALL)
# Where an escaped ASCII character of a name is kept while its selector is taken apart, so that it is not read as a mark
# of the selector: the private-use characters from this one on
_ESCAPED_BASE = 0xE800
_ALL = re.compile(r"(?:^|;)\s*all\s*:", re.IGNORECASE)
# A pseudo-element or pseudo-class of one browser: the others drop the whole rule
_VENDOR_PSEUDO = re.compile(r"::?-")
_STYLE_TYPES = {"", "text/css"}
_MEDIA_OF_A_SCREEN = {"", "all", "screen"}
_PAGE_ROOTS = {"html", "body", "head"}
# The elements that hold the main content of a page, with those of a `role` that says so (`_is_main_content`)
_CONTENT_NAMES = {"h1", "main", "article"}
# How deep `@media` and the like are read inside one another, and how many times an element is held against a rule on
# one page. Past either nothing is hidden by a rule: the page is read as it was before rules were. Real pages stay under
# a hundredth of the second (`tests/test_html_style_rules.py::TestLimits`).
_NESTING_MAX = 4
_MATCHES_MAX = 2_000_000
# A class beside the one that hides which says the element is shown after all, by a rule this page may keep in a style
# sheet of its own file, which is not read: `d-none d-md-block`, `hidden md:flex`, `hidden md:table-cell`, `md:!block`,
# `veil reveal-md-inline`, `hide show-for-large`, `uk-hidden uk-visible@m`. A value of `display` counts as the last part
# of a name with parts before it (`grid_6` is a column); the other words stand alone between the marks that join the
# parts of a name.
_SHOWN_BY_CLASS = re.compile(
    r"[-_:@!](?:inline-)?(?:block|flex|grid|table(?:-[a-z-]+)?|contents|list-item|flow-root|inline)$"
    r"|(?:^|[-_:@!])(?:show|shown|visible|reveal)(?:[-_:@]|$)", re.IGNORECASE)
# A class a script takes off when the page has loaded (`ng-cloak`, `v-cloak`, `x-cloak`): what it hides is on the page
_CLOAK = re.compile(r"(?:^|[-_])cloak$", re.IGNORECASE)

# (what the selector asks of its last element: name, classes, id), specificity, order in the page, `!important`
_Rule = tuple[tuple[str, frozenset[str], str], tuple[int, int, int], int, bool]


def hide_by_style_rules(soup: BeautifulSoup) -> None:
    """Give each element a rule of a `<style>` element hides (module docstring) the inline `display:none` of that rule.

    Not hidden: html, body and head; an element whose inline style sets `display` itself (it wins over a rule); an
    element that holds the main content (main, article or the h1) or half the text of the page or more — a page whose
    body waits for a script to show it, and read without it nothing was left; an element one of whose other classes
    says it is shown (`_SHOWN_BY_CLASS`) or is taken off by a script (`_CLOAK`). What stands inside a hidden element goes
    with it and is not looked at.
    (Pinned by: test_html_style_rules.py)"""
    # One walk of the page for its style elements and for the elements a rule could name: a search for each cost as much
    # again
    styles: list[Tag] = []
    named: list[Tag] = []
    content: list[Tag] = []
    for tag in soup.descendants:
        attrs = getattr(tag, "attrs", None)
        if attrs is None:
            continue
        name = tag.name
        if name == "style":
            styles.append(tag)
            continue
        if name in _CONTENT_NAMES or (attrs and "role" in attrs and _is_main_content(tag)):
            content.append(tag)
        if attrs and ("class" in attrs or "id" in attrs) and name not in _PAGE_ROOTS:
            named.append(tag)
    if not styles or len(styles) > _STYLES_MAX:
        return
    sheets = [sheet for sheet in map(_sheet, styles) if sheet is not None]
    if sum(len(css) for css, _ in sheets) > _CSS_CHARS_MAX or not any(_NONE.search(css) for css, hides in sheets if hides):
        return
    rules = _display_rules(sheets)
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
    found: list[tuple[Tag, _Rule, frozenset[str]]] = []
    for tag in named:
        attrs = tag.attrs
        own = attrs.get("class")
        ident = attrs.get("id")
        if own and not isinstance(own, list):
            own = str(own).split()
        candidates: list[_Rule] = []
        if ident and ident in by_id:
            candidates += by_id[ident]
        if own:
            left -= len(own)
            for name in own:
                if name in by_class:
                    candidates += by_class[name]
        if not candidates:
            continue
        names = frozenset(own or ())
        left -= len(candidates) + len(showing)
        if left < 0:
            return
        rule = _winning(tag, names, candidates)
        if rule is not None and not _shown_again(tag, names, rule, showing):
            found.append((tag, rule, names))
    if not found:
        return
    sizes, holders, page = _measured(soup, {id(tag) for tag, _, _ in found}, content)
    hidden: set[int] = set()
    inside: dict[int, bool] = {}
    for tag, rule, names in found:
        if _inside(tag, hidden, inside):
            continue
        style = str(tag.get("style", ""))
        if style and "display" in _style_properties(style):
            continue
        if any(_CLOAK.search(name) or (_SHOWN_BY_CLASS.search(name) and name not in rule[0][1]) for name in names):
            continue
        if (page and 2 * sizes.get(id(tag), 0) >= page) or id(tag) in holders or _is_main_content(tag):
            continue
        hidden.add(id(tag))
        tag["style"] = f"{style};display:none" if style.strip() else "display:none"


def _sheet(style: Tag) -> tuple[str, bool] | None:
    """(the text of a style element, whether its rules may hide), or None for one that is no style sheet. The rules of a
    sheet for another medium (`media="print"`) or for a page without scripts (inside `<noscript>`) do not hold on a screen:
    they hide nothing, and what they show counts as shown, as a rule inside `@media` does."""
    if str(style.get("type") or "").strip().lower() not in _STYLE_TYPES:
        return None
    hides = str(style.get("media") or "").strip().lower() in _MEDIA_OF_A_SCREEN
    for parent in style.parents:
        if parent.name == "template":
            return None
        if parent.name == "noscript":
            hides = False
    return style.get_text(), hides


def _inside(tag: Tag, hidden: set[int], inside: dict[int, bool]) -> bool:
    """Whether `tag` stands inside an element of `hidden`. What is found on the way up is kept in `inside` for the elements
    passed, so that a page is climbed once however deep it is."""
    path: list[int] = []
    answer = False
    node = tag.parent
    while node is not None:
        key = id(node)
        known = inside.get(key)
        if known is not None:
            answer = known
            break
        if key in hidden:
            answer = True
            break
        path.append(key)
        node = node.parent
    for key in path:
        inside[key] = answer
    return answer


def _measured(soup: BeautifulSoup, found: set[int], content: list[Tag]) -> tuple[dict[int, int], set[int], int]:
    """(the characters of text under each element of `found`, those of them that hold one of `content` — the main, article
    and h1 elements of the page —, the characters of text of the body). One pass over the strings of the page and one climb from each: measuring
    every element by itself read a page of elements one inside another once for each of them."""
    nearest: dict[int, Tag | None] = {}

    def holder(node: Tag | None) -> Tag | None:
        path: list[int] = []
        answer = None
        while node is not None:
            key = id(node)
            if key in nearest:
                answer = nearest[key]
                break
            if key in found:
                answer = node
                break
            path.append(key)
            node = node.parent
        for key in path:
            nearest[key] = answer
        return answer

    own: dict[int, int] = {}
    tags: dict[int, Tag] = {}
    page = 0
    body = soup.body
    if body is not None:
        for string in body.descendants:
            if type(string) is not NavigableString and type(string) is not CData:
                continue
            length = len("".join(string.split()))
            if not length:
                continue
            page += length
            above = holder(string.parent)
            if above is not None:
                own[id(above)] = own.get(id(above), 0) + length
                tags[id(above)] = above
    holders: set[int] = set()
    for element in content:
        above = holder(element.parent)
        while above is not None and id(above) not in holders:
            holders.add(id(above))
            above = holder(above.parent)
    # The text of an element is its own and that of the found elements inside it: handed up from the innermost
    sizes: dict[int, int] = {}
    pending = list(tags.values())
    order: list[Tag] = []
    seen: set[int] = set()
    while pending:
        tag = pending.pop()
        if id(tag) in seen:
            continue
        seen.add(id(tag))
        order.append(tag)
        above = holder(tag.parent)
        if above is not None:
            pending.append(above)
    children: dict[int, list[int]] = {}
    for tag in order:
        above = holder(tag.parent)
        if above is not None:
            children.setdefault(id(above), []).append(id(tag))

    def total(key: int) -> int:
        stack = [(key, False)]
        while stack:
            current, done = stack.pop()
            if current in sizes:
                continue
            if done:
                sizes[current] = own.get(current, 0) + sum(sizes[child] for child in children.get(current, ()))
            else:
                stack.append((current, True))
                stack.extend((child, False) for child in children.get(current, ()) if child not in sizes)
        return sizes[key]

    for tag in order:
        total(id(tag))
    return sizes, holders, page


def _display_of(body: str) -> tuple[str, bool] | None:
    """(the value of `display` a block of declarations sets, whether by an `!important` declaration), as a browser reads
    it: the last valid declaration wins unless an earlier one is `!important` and it is not; an invalid one is dropped,
    `!important` or not. A block that sets `all` sets `display` too: to something that is not `none`."""
    found: tuple[str, bool] | None = None
    for declaration in body.split(";"):
        match = _STYLE_DECLARATION.match(declaration)
        if match is None:
            continue
        name = match.group(1).lower()
        if name == "all":
            word = "revert"
        elif name != "display":
            continue
        value = match.group(2)
        marked = _IMPORTANT.search(value)
        if marked is not None:
            value = value[:marked.start()]
        elif found is not None and found[1]:
            continue
        if name == "display":
            words = value.split(None, 1)
            word = words[0].lower() if words else ""
            if word not in _KNOWN_VALUES["display"] and not _COMPUTED_VALUE.match(word):
                continue
        found = (word, marked is not None)
    return found


def _display_rules(sheets: list[tuple[str, bool]]) -> tuple[list[_Rule], list[_Rule]] | None:
    """(the rules that hide one element by its class or id at the top of a style sheet that may hide, the rules anywhere
    that set `display` to something else), each as `_Rule` and one for each thing asked of an element (the one that wins).
    None when the style sheets are past what is read (`_RULES_MAX`, `_DISPLAY_SELECTORS_MAX`,
    `_DISPLAY_SELECTOR_CHARS_MAX`, `_NESTING_MAX`)."""
    hiding: dict[tuple[str, frozenset[str], str], _Rule] = {}
    showing: dict[tuple[str, frozenset[str], str], _Rule] = {}
    order = 0
    selectors_left, chars_left = _DISPLAY_SELECTORS_MAX, _DISPLAY_SELECTOR_CHARS_MAX
    for css, hides in sheets:
        if "/*" in css:
            css = _COMMENT.sub("", css)
        if '"' in css or "'" in css:
            css = _STRING.sub('""', css)
        for prelude, body, sure in _blocks(css):
            if prelude is None:
                return None
            order += 1
            if order > _RULES_MAX:
                return None
            if "display" not in body and _DISPLAY.search(body) is None and _ALL.search(body) is None:
                continue
            display = _display_of(body)
            if display is None:
                continue
            value, important = display
            selectors = prelude.split(",")
            selectors_left -= len(selectors)
            chars_left -= len(prelude)
            if selectors_left < 0 or chars_left < 0:
                return None
            selectors = [_unescaped(selector.strip()) for selector in selectors]
            # A browser drops the whole rule for one selector it cannot read: an empty one, one of another browser
            hides_here = (value == "none" and hides and sure
                          and all(selector and _VENDOR_PSEUDO.search(selector) is None for selector in selectors))
            for selector in selectors:
                if not selector:
                    continue
                if value == "none":
                    match = _ONE_ELEMENT.match(selector) if hides_here else None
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


def _unescaped(selector: str) -> str:
    """A selector with each escape of a name as the character it stands for, an ASCII one kept apart (`_ESCAPED_BASE`) so
    that it is not read as a mark of the selector; `_asked` puts it back."""
    if "\\" not in selector:
        return selector

    def character(match: re.Match[str]) -> str:
        code = int(match.group(1), 16) if match.group(1) else ord(match.group(2))
        if code < 0x80:
            return chr(_ESCAPED_BASE + code)
        return chr(code) if code <= 0xFFFF and not 0xD800 <= code <= 0xDFFF else "\ufffd"

    return _ESCAPE.sub(character, selector)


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
    names = [(kind, _put_back(value)) for kind, value in _NAME.findall(compound)]
    return (name.lower(), frozenset(value for kind, value in names if kind == "."),
            next((value for kind, value in names if kind == "#"), ""))


def _put_back(name: str) -> str:
    if all(not _ESCAPED_BASE <= ord(character) < _ESCAPED_BASE + 0x80 for character in name):
        return name
    return "".join(chr(ord(character) - _ESCAPED_BASE) if _ESCAPED_BASE <= ord(character) < _ESCAPED_BASE + 0x80 else character
                   for character in name)


def _specificity(plain: str, others: int) -> tuple[int, int, int]:
    """(ids, classes and attributes and pseudo-classes, element names) of a selector, as a browser weighs it — near
    enough: `plain` is the selector without its `[…]` and `:pseudo(…)` parts (`_plain`), each of which counts as a class."""
    names = _NAME.findall(plain)
    ids = sum(1 for kind, _ in names if kind == "#")
    elements = len(_ELEMENT_NAME.findall(_NAME.sub(" ", plain)))
    return ids, len(names) - ids + others, elements


def _blocks(css: str):
    """(what stands before a `{`, what stands in the block, whether the rule is sure to hold) for each rule of a style
    sheet. A rule inside another block — `@media`, `@supports`, a rule nested in a rule — is not sure to hold, and neither
    is one after a `;` that ends nothing (a browser drops it). A block with blocks in it is read for the rules inside it
    only. (None, "", False) when blocks stand deeper inside one another than is read (`_NESTING_MAX`)."""
    pending = [(css, 0)]
    while pending:
        text, level = pending.pop()
        at = 0
        while True:
            opening = text.find("{", at)
            if opening < 0:
                break
            prelude = text[at:opening]
            prelude = prelude[prelude.rfind("}") + 1:]
            sure = level == 0
            if ";" in prelude:
                # `@import url(a.css); .a { … }` is a statement and a rule; `color: red; .a { … }` is a mistake
                before, _, prelude = prelude.rpartition(";")
                sure = sure and before.lstrip().startswith("@")
            prelude = prelude.strip()
            closing = text.find("}", opening + 1)
            inner = text.find("{", opening + 1)
            if closing >= 0 and not 0 <= inner < closing:
                if not prelude.startswith("@"):
                    yield prelude, text[opening + 1:closing], sure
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
            if level >= _NESTING_MAX:
                yield None, "", False
                return
            pending.append((text[opening + 1:place - 1], level + 1))
            at = place


def _matches(tag: Tag, names: frozenset[str], asked: tuple[str, frozenset[str], str]) -> bool:
    name, classes, ident = asked
    if name and name != tag.name:
        return False
    if ident and tag.attrs.get("id") != ident:
        return False
    return classes <= names


def _winning(tag: Tag, names: frozenset[str], hiding: list[_Rule]) -> _Rule | None:
    """The rule among `hiding` that hides `tag` and wins over the others that do: `!important`, then the weight of its
    selector, then the last one written."""
    best = None
    for rule in hiding:
        if _matches(tag, names, rule[0]) and (best is None or _weight(rule) > _weight(best)):
            best = rule
    return best


def _shown_again(tag: Tag, names: frozenset[str], hidden: _Rule, showing: list[_Rule]) -> bool:
    """Whether a rule that sets `display` to something else could win over the rule that hides `tag`: its selector ends at
    an element like `tag` (what stands before it — `.js .panel`, `.tabs.open > .pane` — is taken to hold, and so is its
    `@media`), and it is `!important`, or weighs more, or weighs the same and comes later."""
    return any(_weight(rule) > _weight(hidden) and _matches(tag, names, rule[0]) for rule in showing)
