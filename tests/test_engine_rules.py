from desensitize_tool.constants import SOURCE_SUFFIX
from desensitize_tool.engine import ScanOptions, apply_mapping_to_text, scan_texts, selected_mapping
from desensitize_tool.validators import is_valid_id18, luhn_ok
from tests.fakes import (
    FAKE_AMOUNT_1,
    FAKE_AMOUNT_2,
    FAKE_AMOUNT_3,
    FAKE_BANK,
    FAKE_CLAUSE,
    FAKE_DOCNO,
    FAKE_EMAIL,
    FAKE_ID,
    FAKE_ORG_LONG,
    FAKE_ORG_MID,
    FAKE_ORG_SHORT,
    FAKE_PERCENT_1,
    FAKE_PERCENT_2,
    FAKE_PHONE,
    FAKE_SERIAL,
    FAKE_SUFFIX_ORG,
    FAKE_YEAR,
)


def test_fake_identifiers_are_well_formed():
    assert is_valid_id18(FAKE_ID)
    assert luhn_ok(FAKE_BANK)


def test_rules_and_whitelist_and_longest_match():
    text = (
        f"{FAKE_ORG_LONG}与{FAKE_ORG_MID}、{FAKE_ORG_SHORT}共同研究。"
        f"安排{FAKE_AMOUNT_1}、{FAKE_AMOUNT_2}、{FAKE_AMOUNT_3}，"
        f"同比{FAKE_PERCENT_1}，环比{FAKE_PERCENT_2}。"
        f"身份证{FAKE_ID}，手机{FAKE_PHONE}，卡号{FAKE_BANK}，邮箱{FAKE_EMAIL}。"
        f"{FAKE_YEAR}{FAKE_CLAUSE}，{FAKE_SERIAL}继续推进。文号{FAKE_DOCNO}。"
        f"另请{FAKE_SUFFIX_ORG}支持。"
    )
    options = ScanOptions(
        dictionaries=[
            ("机构名", FAKE_ORG_LONG),
            ("机构名", FAKE_ORG_MID),
            ("机构名", FAKE_ORG_SHORT),
        ]
    )
    hits = scan_texts([text], options)
    originals = {hit.original: hit for hit in hits}

    assert FAKE_ORG_LONG in originals
    assert FAKE_AMOUNT_1 in originals
    assert FAKE_AMOUNT_2 in originals
    assert FAKE_AMOUNT_3 in originals
    assert FAKE_PERCENT_1 in originals
    assert FAKE_PERCENT_2 in originals
    assert FAKE_ID in originals
    assert FAKE_PHONE in originals
    assert FAKE_BANK in originals
    assert FAKE_EMAIL in originals
    assert FAKE_YEAR not in originals
    assert FAKE_CLAUSE not in originals
    assert "2026" not in originals

    suffix_hits = [hit for hit in hits if hit.source == SOURCE_SUFFIX]
    assert any(FAKE_SUFFIX_ORG in hit.original or hit.original.endswith("中心") for hit in suffix_hits)
    assert all(hit.selected is False for hit in suffix_hits)

    mapping = selected_mapping(hits)
    masked = apply_mapping_to_text(text, mapping)
    assert FAKE_ORG_LONG not in masked
    assert "【机构_01】" in masked
    assert FAKE_YEAR in masked
    assert FAKE_CLAUSE in masked
    assert FAKE_AMOUNT_1 not in masked
    assert "万元" not in masked
    assert "亿元" not in masked


def test_number_and_date_are_off_by_default():
    text = "会议于2026年3月8日召开，涉及人数35人。"
    hits = scan_texts([text], ScanOptions())
    originals = {hit.original for hit in hits}
    assert "2026年3月8日" not in originals
    assert "35" not in originals

    options = ScanOptions(flags={"number": True, "date": True, "amount": True, "percent": True,
                                 "id_card": True, "phone": True, "bank_card": True, "email": True,
                                 "suffix_candidates": False})
    hits_on = scan_texts([text], options)
    originals_on = {hit.original for hit in hits_on}
    assert "2026年3月8日" in originals_on
    assert "35" in originals_on
