"""The rules of a `<style>` element that hide elements by their class or id (`_html_css.hide_by_style_rules`).

Every document is built in memory.
"""

import pytest

from opendockit import convert
from opendockit.extractors import _html_css


_TEXT = "<p>The page says what it has to say in a line that is long enough.</p>"


def _page(css: str, body: str, head: str = "") -> bytes:
    return f"<html><head>{head}<style>{css}</style></head><body>{_TEXT}{body}</body></html>".encode()


def _text(css: str, body: str, head: str = "") -> str:
    return convert(_page(css, body, head), "a.html").text


_SEEN = "The page says what it has to say in a line that is long enough."


class TestHiddenByARule:
    @pytest.mark.parametrize(("css", "element"), [
        (".hidden { display: none }", '<a class="hidden" href="http://x.example/">link farm</a>'),
        (".hidden{display:none!important}", '<div class="note hidden">link farm</div>'),
        ("#notice { color: red; display: none; }", '<div id="notice">link farm</div>'),
        ("div.trap { display:none }", '<div class="trap">link farm</div>'),
        (".a.b { display: none }", '<p class="b c a">link farm</p>'),
        ("p#one.a { display: none }", '<p id="one" class="a">link farm</p>'),
        (".x, .hidden , .y { display: none }", '<p class="hidden">link farm</p>'),
        ("/* .hidden { display: block } */ .hidden { DISPLAY : NONE }", '<p class="hidden">link farm</p>'),
        ("@font-face { font-family: a; src: url(a) } .hidden { display: none }", '<p class="hidden">link farm</p>'),
        ("@media screen { .other { display: block } } .hidden { display: none }", '<p class="hidden">link farm</p>'),
        (".hidden { display: block; display: none }", '<p class="hidden">link farm</p>'),
    ])
    def test_element_is_removed(self, css, element):
        assert _text(css, element) == _SEEN

    def test_rule_of_a_style_element_in_the_body_counts(self):
        html = f"<html><body>{_TEXT}<p class='seo'>link farm</p><style>.seo{{display:none}}</style></body></html>"

        assert convert(html.encode(), "a.html").text == _SEEN

    def test_what_stands_inside_goes_with_it(self):
        body = '<div class="modal"><h2>Privacy</h2><p>statement</p><ul><li>one</li></ul></div><p>End</p>'

        assert _text(".modal { display: none }", body) == f"{_SEEN}\n\nEnd"

    def test_folded_answer_hidden_by_a_rule_is_kept_as_one_hidden_inline_is(self):
        body = '<h3>Question?</h3><div class="answer">The answer.</div>'

        assert _text(".answer { display: none }", body) == f"{_SEEN}\n\n### Question?\n\nThe answer."


class TestNotHidden:
    @pytest.mark.parametrize(("css", "element"), [
        # not one element by its class or id
        ("p { display: none }", "<p>kept text</p>"),
        (".js .panel { display: none }", '<div class="js"><p class="panel">kept text</p></div>'),
        (".panel:not(.open) { display: none }", '<p class="panel">kept text</p>'),
        (".panel[data-x] { display: none }", '<p class="panel" data-x="1">kept text</p>'),
        (".list > .item { display: none }", '<div class="list"><p class="item">kept text</p></div>'),
        ("* { display: none }", "<p>kept text</p>"),
        # inside a block that may not hold
        ("@media print { .panel { display: none } }", '<p class="panel">kept text</p>'),
        ("@media (max-width: 600px) { .panel { display: none } }", '<p class="panel">kept text</p>'),
        ("@supports (display: grid) { .panel { display: none } }", '<p class="panel">kept text</p>'),
        # another hiding, or none at all
        (".panel { visibility: hidden }", '<p class="panel">kept text</p>'),
        (".panel { display: nonesuch }", '<p class="panel">kept text</p>'),
        (".panel { display: none; display: block }", '<p class="panel">kept text</p>'),
        (".panel { display: block !important; display: none }", '<p class="panel">kept text</p>'),
        (".panel { -webkit-display: none }", '<p class="panel">kept text</p>'),
        # the element is another
        ("div.panel { display: none }", '<p class="panel">kept text</p>'),
        (".a.b { display: none }", '<p class="a">kept text</p>'),
        ("#one { display: none }", '<p id="two">kept text</p>'),
        (".Panel { display: none }", '<p class="panel">kept text</p>'),
    ])
    def test_element_stays(self, css, element):
        assert _text(css, element) == f"{_SEEN}\n\nkept text"

    @pytest.mark.parametrize("css", [
        ".tab { display: none } .tab.active { display: block }",
        ".tab { display: none } .tabs.open > .tab { display: block }",
        ".tab { display: none } .js .tab { display: block }",
        ".tab { display: none } .tab:target { display: block }",
        ".tab { display: none } p.tab { display: block }",
        ".tab { display: none } .tab { display: block }",
        ".tab { display: none } @media (min-width: 600px) { .tab { display: block } }",
        ".tab { display: none } p { display: block !important }",
        "#only { display: block } .tab { display: none }",
        ".tab { display: none !important } .wide .tab { display: flex !important }",
    ])
    def test_a_rule_that_could_show_it_again_keeps_it(self, css):
        assert _text(css, '<p id="only" class="tab active">kept text</p>') == f"{_SEEN}\n\nkept text"

    @pytest.mark.parametrize("css", [
        ".tab { display: block } .tab { display: none }",
        "p { display: block } .tab { display: none }",
        ".other { display: block } .tab { display: none }",
        ".tab.open { display: block } .tab { display: none }",
        "div.tab { display: block !important } .tab { display: none }",
        ".tab { display: none !important } .wide .tab { display: flex }",
        "#another { display: block } .tab { display: none }",
    ])
    def test_a_rule_that_cannot_win_does_not_keep_it(self, css):
        assert _text(css, '<p id="only" class="tab">link farm</p>') == _SEEN

    def test_inline_display_wins_over_the_rule(self):
        assert _text(".tab { display: none }", '<p class="tab" style="display:block">kept text</p>') == f"{_SEEN}\n\nkept text"

    @pytest.mark.parametrize("classes", ["d-none d-md-block", "hidden md:flex", "veil reveal-md-inline",
                                         "hide show-for-large", "uk-hidden uk-visible@m", "d-none d-lg-inline-block"])
    def test_a_class_that_shows_it_in_a_style_sheet_not_read_keeps_it(self, classes):
        css = ".d-none, .hidden, .veil, .hide, .uk-hidden { display: none !important }"

        assert _text(css, f'<p class="{classes}">kept text</p>') == f"{_SEEN}\n\nkept text"

    @pytest.mark.parametrize("classes", ["hidden grid_6", "hidden blockquote", "hidden showcase", "hidden table"])
    def test_a_class_that_only_looks_like_one_does_not(self, classes):
        assert _text(".hidden { display: none }", f'<p class="{classes}">link farm</p>') == _SEEN

    @pytest.mark.parametrize("name", ["ng-cloak", "v-cloak", "x-cloak"])
    def test_what_a_script_uncloaks_when_the_page_has_loaded_is_kept(self, name):
        assert _text(f".{name} {{ display: none !important }}", f'<p class="{name}">kept text</p>') == f"{_SEEN}\n\nkept text"

    def test_page_roots_are_not_hidden(self):
        html = ('<html class="no-js"><head><style>.no-js, .loading { display: none }</style></head>'
                f'<body class="loading">{_TEXT}</body></html>')

        assert convert(html.encode(), "a.html").text == _SEEN

    def test_element_holding_half_the_text_of_the_page_is_kept(self):
        body = '<div class="app"><p>' + "The body waits for a script to show it. " * 5 + "</p></div>"

        assert "The body waits" in _text(".app { display: none }", body)

    @pytest.mark.parametrize("body", ['<div class="app"><h1>Title</h1></div>', '<div class="app"><main><p>Main</p></main></div>',
                                      '<article class="app"><p>Main</p></article>', '<div class="app" role="main"><p>Main</p></div>'])
    def test_element_holding_the_main_content_is_kept(self, body):
        text = _text(".app { display: none }", body + "<p>" + "More text of the page after it. " * 5 + "</p>")

        assert "Title" in text or "Main" in text

    def test_page_without_a_hiding_rule_is_read_as_before(self):
        assert _text("p { color: red }", '<p class="hidden">kept text</p>') == f"{_SEEN}\n\nkept text"


class TestSelectorsAreWeighedLikeABrowser:
    @pytest.mark.parametrize(("selector", "weight"), [
        (".a", (0, 1, 0)), ("p.a", (0, 1, 1)), ("#i.a", (1, 1, 0)), (".a .b > p", (0, 2, 1)),
        (".a:hover", (0, 2, 0)), (".a[href]", (0, 2, 0)), (".a:not(.b .c)", (0, 2, 0)), ("ul li a.b", (0, 1, 3)),
        (".a::before", (0, 2, 0)), (".a:is(", (0, 2, 0)), (".a[href", (0, 2, 0)),
    ])
    def test_weight(self, selector, weight):
        plain, others = _html_css._plain(selector)

        assert _html_css._specificity(plain, others) == weight

    @pytest.mark.parametrize(("selector", "last"), [(".a .b", ".b"), (".a>.b", ".b"), (".a + p.b", "p.b"), (".a~#c", "#c"),
                                                    (".b", ".b"), (".a .b:not(.c .d)", ".b"), (".a [x='a b'].b", ".b")])
    def test_last_element(self, selector, last):
        assert _html_css._last_element(_html_css._plain(selector)[0]) == last


class TestLimits:
    """Past what is read of the style elements nothing is hidden by a rule: the page is read as it was."""

    _HIDDEN = '<p class="hidden">kept text</p>'

    def test_under_the_limits_the_rule_hides(self):
        assert _text(".hidden{display:none}", self._HIDDEN) == _SEEN

    @pytest.mark.parametrize(("name", "css", "extra"), [
        ("_RULES_MAX", ".a{color:red}" * 4, ""),
        ("_DISPLAY_SELECTORS_MAX", ".a,.b,.c,.d{display:block}", ""),
        ("_DISPLAY_SELECTOR_CHARS_MAX", ".abcdefgh{display:block}", ""),
        ("_CSS_CHARS_MAX", ".a{color:red}", ""),
        ("_STYLES_MAX", "", "<style>.a{color:red}</style>" * 4),
        ("_MATCHES_MAX", "", "".join(f'<p class="hidden">kept {n}</p>' for n in range(4))),
    ])
    def test_past_a_limit_nothing_is_hidden(self, monkeypatch, name, css, extra):
        monkeypatch.setattr(_html_css, name, 3)
        if name == "_CSS_CHARS_MAX":
            monkeypatch.setattr(_html_css, name, 30)

        assert "kept text" in _text(".hidden{display:none}" + css, self._HIDDEN + extra)

    def test_blocks_deeper_than_is_read(self, monkeypatch):
        deep = "@media screen{" * 5 + ".x{display:block}" + "}" * 5

        assert "kept text" in _text(".hidden{display:none}" + deep, self._HIDDEN)
        assert _text(".hidden{display:none}" + "@media screen{" * 4 + ".x{display:block}" + "}" * 4, self._HIDDEN) == _SEEN

    @pytest.mark.parametrize("css", [
        "{" * 5000, "}" * 5000, "/*" * 5000, ".a{display:none}" + "[" * 5000 + "{display:block}",
        ".a{display:none} x" + ":is(" * 5000 + "{display:block}", ".a{display:none}" + ":" * 5000 + "{display:block}",
        ".hidden{display:none", "@media x{.a{display:none}", ".a{display:none}@media", ",,,{display:none}", "{display:none}",
        ".{display:none}", "#{display:none}", ".a.{display:none}", ".1a{display:none}",
    ])
    def test_broken_style_sheets_are_read(self, css):
        assert _SEEN in _text(css, '<p class="a">a</p>')
