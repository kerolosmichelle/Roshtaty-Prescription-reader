"""التحقق من قاعدة الأدوية (القسم 7)."""

from pathlib import Path

import pytest

from app.core.validate import (
    MedicineDB,
    check_strength_unit,
    display_name,
    parse_strength,
    validate_medicine,
)

DB_PATH = Path(__file__).resolve().parent.parent / "app" / "data" / "medicines.db"


@pytest.fixture(scope="module")
def db() -> MedicineDB:
    return MedicineDB(DB_PATH)


def test_database_has_both_layers(db):
    tiers = {product.tier for product in db.products}
    assert tiers == {"community", "eda"}
    assert db.size > 10


def test_exact_match_is_accepted(db):
    result = validate_medicine("Augmentin", "1 gm", "Tab", db)
    assert result["status"] == "in_db"
    assert result["match"]["kind"] == "exact"
    assert result["match"]["score"] >= 0.92


def test_normalisation_makes_messy_reading_match(db):
    result = validate_medicine("AUGMENTIN 1 GM TAB", "", "", db)
    assert result["status"] == "in_db"


def test_fuzzy_match_needs_review(db):
    result = validate_medicine("Sirdalud", "2 mg", "Tab", db)
    assert result["status"] == "in_db"
    fuzzy = validate_medicine("Panadoll", "", "", db)
    assert fuzzy["status"] in {"in_db", "review"}
    assert fuzzy["candidates"]


def test_unknown_name_is_not_replaced(db):
    result = validate_medicine("Xyzzycillin", "", "", db)
    assert result["status"] == "not_in_db"
    assert display_name("Xyzzycillin", result) == "Xyzzycillin"


def test_suggestions_only_when_similar_enough(db):
    result = validate_medicine("Panadolx", "", "", db)
    assert result["status"] in {"not_in_db", "review"}
    for candidate in result["candidates"]:
        assert candidate["score"] >= 0.70


def test_strength_bonus_raises_candidate(db):
    with_strength = validate_medicine("Augmentin", "1 gm", "Tab", db)
    without = validate_medicine("Augmentin", "", "", db)
    assert with_strength["match"]["score"] >= without["match"]["score"]


def test_form_mismatch_is_flagged_not_changed(db):
    result = validate_medicine("Augmentin", "1 gm", "Syr", db)
    assert result["form"]["ok"] is False
    assert result["status"] == "in_db"  # الاسم موجود، الشكل بس هو المختلف


def test_nonsense_strength_is_a_reading_error(db):
    zero = validate_medicine("Sirdalud", "0 mg", "Tab", db)
    assert zero["status"] == "reading_error"
    huge = validate_medicine("Sirdalud", "50000 mg", "Tab", db)
    assert huge["status"] == "reading_error"


def test_strength_unit_must_fit_form():
    assert check_strength_unit("500 mg", "Tab").ok
    assert not check_strength_unit("500 mg", "Creme").ok
    assert check_strength_unit("2 %", "Creme").ok


def test_parse_strength_handles_arabic_digits_and_units():
    parsed = parse_strength("٥٠٠ مجم")
    assert parsed.value == 500
    assert parse_strength("100 IU/ml").unit == "iu/ml"
    assert parse_strength("").value is None
