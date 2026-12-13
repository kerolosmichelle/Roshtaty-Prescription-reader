"""التطبيع (القسم 6 و7)."""

from app.core.normalize import (
    field_key,
    fold_arabic,
    is_prefix_family,
    name_key,
    normalize_form,
    similarity,
)


def test_latin_key_strips_pack_and_dose_words():
    assert name_key("Augmentin 1 gm Tab") == "AUGMENTIN"
    assert name_key("PANADOL 500MG 20 TAB") == "PANADOL"
    assert name_key("Ventolin Inhaler") == "VENTOLIN"


def test_arabic_key_folds_letters():
    assert fold_arabic("أحمد إبراهيم آدم") == "احمد ابراهيم ادم"
    assert name_key("أوجمنتين ١ جم") == "اوجمنتين"
    assert name_key("بانادول ٥٠٠ مجم") == "بانادول"


def test_arabic_definite_article_is_dropped_from_long_names():
    assert name_key("الفولتارين") == "فولتارين"


def test_field_key_normalises_spacing_and_digits():
    assert field_key(" 1 - 0 - 1 ") == "1-0-1"
    assert field_key("٥٠٠ MG") == "500 mg"


def test_similarity_and_prefix_family():
    assert similarity("Sirdalud", "Sirdalud 2mg") == 1.0
    assert similarity("Panadol", "Panadol Advance") < 0.85
    assert is_prefix_family("Panadol", "Panadol Advance")
    assert not is_prefix_family("Pan", "Panadol")


def test_form_mapping_is_closed_list():
    assert normalize_form("tab") == "Tab"
    assert normalize_form("Emulgel") == "Oint"
    assert normalize_form("شراب") == "Syr"
    assert normalize_form("something else") == ""
