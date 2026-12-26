"""Conversion of whole lines: tone changes, 得 and 地, erhua, tags and numbered tones."""
import pytest

from build_pinyin_subs import PinyinConverter, format_line


@pytest.mark.parametrize("hanzi, pinyin", [
    ("你好。", "nǐhǎo."),
    ("不对，不去，不来。", "bú duì, búqù, bù lái."),
    ("一个，一样，一起，一天", "yígè, yíyàng, yìqǐ, yìtiān"),
    ("第一，星期一", "dìyī, xīngqīyī"),
    ("我得走了。", "wǒ děi zǒu le."),
    ("小心地走", "xiǎoxīn de zǒu"),
    ("这儿，女儿", "zhèr, nǚ'ér"),
    ("嗯。", "en."),
    ("用Relic芯片", "yòng Relic xīnpiàn"),
])
def test_convert(converter, hanzi, pinyin):
    assert converter.convert(hanzi) == pinyin


def test_numbered_tones():
    assert PinyinConverter("numbers").convert("我得走，女儿不去") == "wo3 dei3 zou3, nv3 er2 bu2 qu4"


def test_tags_are_kept(converter):
    line = '<Rich color="Red">不对</>{name}'
    assert converter.convert(line) == '<Rich color="Red">bú duì</>{name}'


def test_kiroshi_tag(converter):
    tag = '<kiroshi l="ja-jp" o="はい" t="三只猫" b="" a=""/>'
    assert format_line(tag, "Three cats", "1", converter) == (
        '<kiroshi l="ja-jp" o="はい" t="sānzhī māo / Three cats" b="" a=""/>')
