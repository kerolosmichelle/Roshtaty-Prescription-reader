"""عقد الـ JSON (القسم 5)."""

import pytest

from app.contract import ContractError, Medicine, Reading, coerce_reading, dump_contract, extract_block, parse_reading

GOOD = """RX_BEGIN
{"medicines":[{"name":"Augmentin","strength":"1 gm","form":"Tab","dose":"1 tablet","frequency":"1-0-1","duration":"7 days"}],"unclear":[],"notes":"after food"}
RX_END"""


def test_parses_clean_block():
    reading = parse_reading(GOOD)
    assert reading.medicines[0].name == "Augmentin"
    assert reading.notes == "after food"


def test_ignores_text_around_block():
    raw = "Sure! Here is the result:\n```json\n" + GOOD + "\n```\nHope it helps."
    assert extract_block(raw).startswith("{")
    assert parse_reading(raw).medicines[0].frequency == "1-0-1"


def test_missing_block_fails():
    with pytest.raises(ContractError):
        parse_reading("I cannot read this image.")


def test_invalid_json_fails():
    with pytest.raises(ContractError):
        parse_reading("RX_BEGIN\n{not json}\nRX_END")


def test_missing_key_fails():
    raw = 'RX_BEGIN\n{"medicines":[{"name":"X"}],"unclear":[],"notes":""}\nRX_END'
    with pytest.raises(ContractError):
        parse_reading(raw)


def test_null_value_fails():
    raw = (
        'RX_BEGIN\n{"medicines":[{"name":"X","strength":null,"form":"","dose":"",'
        '"frequency":"","duration":""}],"unclear":[],"notes":""}\nRX_END'
    )
    with pytest.raises(ContractError):
        parse_reading(raw)


def test_extra_keys_are_stripped_and_logged():
    raw = (
        'RX_BEGIN\n{"medicines":[{"name":"X","strength":"","form":"","dose":"","frequency":"",'
        '"duration":"","confidence":"high"}],"unclear":[],"notes":"","model":"x"}\nRX_END'
    )
    reading = parse_reading(raw)
    assert reading.stripped_keys == ["medicines[0].confidence", "model"]
    assert reading.medicines[0].name == "X"


def test_dump_roundtrip():
    reading = Reading(medicines=[Medicine(name="Panadol")], unclear=["x?"], notes="n")
    assert parse_reading(dump_contract(reading)).medicines[0].name == "Panadol"


def test_coerce_reading_from_plain_dict():
    reading = coerce_reading({"medicines": [{"name": "Panadol"}], "unclear": [], "notes": ""})
    assert reading.medicines[0].name == "Panadol"
