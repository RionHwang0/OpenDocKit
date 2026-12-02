"""The text drawn in a WMF or EMF picture, given as the placeholder text of a picture that cannot be decoded
(`_metafile`, `converter._drawn_text`)."""

import io
import zipfile

import pytest

from opendockit import ConvertOptions, convert
from opendockit.extractors._metafile import metafile_text
from tests import builder
from tests.builder import emf_bytes, wmf_bytes


class TestEmf:
    def test_texts_in_drawing_order(self):
        assert metafile_text(emf_bytes([("Revenue", 0, 0), ("2023", 0, 100), ("2024", 200, 100)])) == "Revenue 2023 2024"

    def test_a_word_drawn_in_pieces_is_one_word(self):
        """A piece that begins where the one before it on the line ends (its advances) is joined to it; one with a space
        at that end is not."""
        pieces = [("Sa", 100, 50, "Arial", 0, [10, 10]), ("les ", 120, 50, "Arial", 0, [10, 10, 10, 10]),
                  ("up", 160, 50, "Arial", 0, [10, 10])]

        assert metafile_text(emf_bytes(pieces)) == "Sales up"

    def test_fonts_of_pictures_and_glyph_indices_are_no_text(self):
        texts = [("Plan", 0, 0), ("nnnn", 0, 50, "Wingdings", 2), ("\x05\x06", 0, 80, "Arial", 0, None, True), ("Do", 0, 90)]

        assert metafile_text(emf_bytes(texts)) == "Plan Do"

    def test_symbol_font_characters_are_read_through_its_encoding(self):
        """Text in the Symbol font is its codes, often moved to U+F020-U+F0FF: `m` and U+F06D are both μ."""
        assert metafile_text(emf_bytes([("m", 0, 0, "Symbol", 2), ("\uf06d", 0, 50, "Symbol", 2)])) == "μ μ"

    def test_a_character_drawn_in_two_halves_is_whole(self):
        texts = [("file", 0, 0), ("\ud83d", 40, 0), ("\udd96", 400, 0), (".msg", 500, 0)]

        assert metafile_text(emf_bytes(texts)) == "file \U0001f596 .msg"

    def test_ansi_text_is_read_in_the_code_page_of_its_font(self):
        assert metafile_text(emf_bytes([("caf\xe9", 0, 0)], unicode=False)) == "caf\xe9"


class TestWmf:
    def test_code_page_of_the_font(self):
        texts = [("총매출".encode("cp949"), 0, 0, "Gulim", 129), ("Итог".encode("cp1251"), 0, 50, "Arial", 204)]

        assert metafile_text(wmf_bytes(texts)) == "총매출 Итог"

    def test_default_character_set_is_told_by_the_face_or_guessed(self):
        """lfCharSet 1 is the code page of the system that drew it: a face such as Microsoft YaHei names it, otherwise the
        bytes are guessed (`decode_text`). Read as Windows-1252, a Chinese file name came out `ÐÂ½¨ÎÄ±¾ÎÄµµ`."""
        named = wmf_bytes([("新建文本文档".encode("gbk"), 0, 0, "Microsoft YaHei UI", 1)])
        guessed = wmf_bytes([("매출 보고서 2024년 1분기 실적과 전망".encode("cp949"), 0, 0, "Arial", 1)])

        assert metafile_text(named) == "新建文本文档"
        assert metafile_text(guessed) == "매출 보고서 2024년 1분기 실적과 전망"

    def test_text_out_and_a_file_without_the_placeable_header(self):
        assert metafile_text(wmf_bytes([(b"Total", 0, 0, "Arial", 0)], placeable=False, extended=False)) == "Total"

    def test_a_picture_font_draws_no_text(self):
        assert metafile_text(wmf_bytes([(b"n", 0, 0, "Wingdings", 2), (b"Risk", 0, 50, "Arial", 0)])) == "Risk"


class TestDamagedMetafiles:
    @pytest.mark.parametrize("data", [b"", b"\x01\x00\x00\x00" + bytes(36) + b" EMF", b"\xd7\xcd\xc6\x9a" + bytes(10),
                                      builder.png_bytes()])
    def test_what_is_not_a_readable_metafile_gives_no_text(self, data):
        assert metafile_text(data) == ""

    def test_a_cut_file_gives_what_was_read(self):
        data = emf_bytes([("First", 0, 0), ("Second", 0, 50)])

        assert metafile_text(data[:-60]) == "First"

    def test_text_is_bounded(self):
        data = emf_bytes([("word " * 300, 0, index * 50) for index in range(20)])

        assert len(metafile_text(data)) <= 2000


def _pptx_with_picture(picture: bytes, *, alt: str = "") -> bytes:
    """The slide of `builder.pptx_with_image` with its picture's bytes replaced by `picture` (the converter tells a picture
    by its bytes, not by the name of its part) and, given `alt`, its alt text."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(builder.pptx_with_image())) as source, zipfile.ZipFile(buffer, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "ppt/media/image1.png":
                content = picture
            elif name == "ppt/slides/slide1.xml" and alt:
                content = content.replace(b'descr="image.png"', f'descr="{alt}"'.encode())
            target.writestr(name, content)
    return buffer.getvalue()


class TestInDocuments:
    @pytest.mark.parametrize("decode_images", [True, False])
    def test_a_metafile_is_written_with_its_text(self, decode_images):
        data = _pptx_with_picture(wmf_bytes([(b"Membership 2011", 0, 0, "Arial", 0)]))

        text = convert(data, "a.pptx", ConvertOptions(decode_images=decode_images)).text

        assert "[Image: Membership 2011]" in text

    def test_the_authors_alt_text_comes_first(self):
        data = _pptx_with_picture(emf_bytes([("0 10 20", 0, 0)]), alt="Sales by region")

        assert "[Image: Sales by region]" in convert(data, "a.pptx").text


class TestWhatTheReviewFound:
    def test_a_freed_slot_of_the_object_table_is_taken_again(self):
        """Objects take the lowest free slot (kept in a heap: searching the table was quadratic, 126 s for 38 KB)."""
        import struct

        def record(function: int, body: bytes) -> bytes:
            return struct.pack("<IH", (6 + len(body)) // 2, function) + body

        logfont = struct.pack("<hhhhhBBBBBBBB", -20, 0, 0, 0, 400, 0, 0, 0, 204, 0, 0, 0, 0) + b"Arial\x00"
        records = (record(0x02FA, bytes(10)) + record(0x02FA, bytes(10)) + record(0x01F0, struct.pack("<H", 0))
                   + record(0x02FB, logfont) + record(0x012D, struct.pack("<H", 0))
                   + record(0x0A32, struct.pack("<hhhH", 0, 0, 4, 0) + "Итог".encode("cp1251")) + struct.pack("<IH", 3, 0))
        data = struct.pack("<HHHIHIH", 1, 9, 0x0300, (18 + len(records)) // 2, 3, 64, 0) + records

        assert metafile_text(data) == "Итог"

    def test_short_text_of_an_unknown_code_page_is_left_out(self):
        """A guess from a few bytes is no guess: `Итого` in the default character set came out as CJK."""
        assert metafile_text(wmf_bytes([("Итого".encode("cp1251"), 0, 0, "Arial", 1), (b"2024", 0, 50, "Arial", 1)])) == "2024"

    def test_a_font_named_in_its_own_language_names_its_code_page(self):
        assert metafile_text(wmf_bytes([("销售额".encode("gbk"), 0, 0, "宋体".encode("gbk").decode("latin-1"), 1)])) == "销售额"

    def test_a_shadow_is_written_once(self):
        texts = [("Fully public", 0, 0), ("Fully public", 24, 23), ("Cooperatives", 0, 200), ("Cooperatives", 24, 223)]

        assert metafile_text(emf_bytes(texts)) == "Fully public Cooperatives"

    def test_rotated_letters_drawn_one_by_one_are_one_word(self):
        letters = [(char, 30, 300 - 11 * index, "Arial", 0, [0], False, 900) for index, char in enumerate("Rate")]

        assert metafile_text(emf_bytes(letters)) == "Rate"

    def test_advances_and_rises_of_eto_pdy(self):
        pieces = [("Sa", 100, 50, "Arial", 0, [10, 0, 10, 0], False, 0, 0x2000), ("les", 120, 50, "Arial", 0, [10, 10, 10])]

        assert metafile_text(emf_bytes(pieces)) == "Sales"
