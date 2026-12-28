from pathlib import Path

from desensitize_tool.constants import AI_KEEP_PLACEHOLDER_PROMPT, SOURCE_MANUAL
from desensitize_tool.engine import ScanOptions
from desensitize_tool.mapping import load_mapping
from desensitize_tool.pipeline import desensitize_source, restore_source, scan_source
from tests.fakes import FAKE_AMOUNT_1, FAKE_MANUAL, FAKE_ORG_SHORT, FAKE_PERSON, FAKE_PHONE


def test_plaintext_closed_loop_with_manual_fix(tmp_path: Path):
    text = (
        f"{FAKE_ORG_SHORT}请{FAKE_PERSON}于本周反馈，电话{FAKE_PHONE}，"
        f"金额{FAKE_AMOUNT_1}。另有{FAKE_MANUAL}需要内部掌握。"
    )
    options = ScanOptions(
        dictionaries=[("机构名", FAKE_ORG_SHORT), ("人名", FAKE_PERSON)],
        extra_words=[],
    )
    hits, _ = scan_source(kind="text", path=None, pasted_text=text, options=options)
    originals = {hit.original for hit in hits}
    assert FAKE_ORG_SHORT in originals
    assert FAKE_PERSON in originals
    assert FAKE_PHONE in originals
    assert FAKE_AMOUNT_1 in originals
    assert FAKE_MANUAL not in originals

    options.extra_words = [("其他敏感词", FAKE_MANUAL)]
    hits, _ = scan_source(kind="text", path=None, pasted_text=text, options=options)
    manual_hits = [hit for hit in hits if hit.original == FAKE_MANUAL]
    assert manual_hits and manual_hits[0].source == SOURCE_MANUAL

    # 人工取消手机号，模拟误判
    for hit in hits:
        if hit.original == FAKE_PHONE:
            hit.selected = False

    result = desensitize_source(
        kind="text",
        path=None,
        pasted_text=text,
        hits=hits,
        output_dir=tmp_path,
        mapping_dir=tmp_path,
    )
    assert result.mapping_path and result.mapping_path.exists()
    assert "勿外传" in result.mapping_path.name
    masked = result.preview_text
    assert FAKE_ORG_SHORT not in masked
    assert FAKE_PERSON not in masked
    assert FAKE_MANUAL not in masked
    assert FAKE_PHONE in masked
    assert "【机构_01】" in masked
    assert AI_KEEP_PLACEHOLDER_PROMPT

    mapping = load_mapping(result.mapping_path)
    restored = restore_source(
        kind="text",
        path=None,
        pasted_text=masked,
        mapping_payload=mapping,
        output_dir=tmp_path,
    )
    assert FAKE_ORG_SHORT in restored.preview_text
    assert FAKE_PERSON in restored.preview_text
    assert FAKE_MANUAL in restored.preview_text
    assert restored.restore_report is not None
    assert restored.restore_report.missing_placeholders == []
