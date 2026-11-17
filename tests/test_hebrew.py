from shoresh.hebrew import base_letter, same_letter, split_root_cell, strip_nikud


def test_strip_nikud():
    assert strip_nikud("שָׁמַרְתִּי") == "שמרתי"
    assert strip_nikud("הִסְתַּדֵּר") == "הסתדר"


def test_base_letter():
    assert base_letter("שָׁ") == "ש"
    assert base_letter("ם") == "מ"
    assert base_letter("") == ""


def test_same_letter_ignores_dots_and_final_forms():
    assert same_letter("שׁ", "ש")
    assert same_letter("שׂ", "שׁ")
    assert same_letter("ם", "מ")
    assert not same_letter("ס", "ש")


def test_split_root_cell():
    assert split_root_cell("שָׁ") == ("שָׁ", "")
    assert split_root_cell("כּוֹ") == ("כּ", "וֹ")
    assert split_root_cell("סְתַּ") == ("סְ", "תַּ")
    assert split_root_cell("") == ("", "")
