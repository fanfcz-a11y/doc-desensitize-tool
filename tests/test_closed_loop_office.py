from pathlib import Path

from docx import Document
from openpyxl import load_workbook

from desensitize_tool.engine import ScanOptions
from desensitize_tool.mapping import load_mapping
from desensitize_tool.pipeline import desensitize_source, restore_source, scan_source
from desensitize_tool.word_io import docx_contains_cross_run_word, extract_docx_texts, paragraph_runs, paragraph_text
from tests.fakes import (
    FAKE_AMOUNT_1,
    FAKE_AMOUNT_2,
    FAKE_AMOUNT_3,
    FAKE_BANK,
    FAKE_CLAUSE,
    FAKE_EMAIL,
    FAKE_ID,
    FAKE_MANUAL,
    FAKE_ORG_LONG,
    FAKE_ORG_MID,
    FAKE_ORG_SHORT,
    FAKE_PERCENT_1,
    FAKE_PERSON,
    FAKE_PERSON_2,
    FAKE_PHONE,
    FAKE_SUFFIX_ORG,
    FAKE_YEAR,
    build_sample_docx,
    build_sample_xlsx,
)


def _options() -> ScanOptions:
    return ScanOptions(
        dictionaries=[
            ("机构名", FAKE_ORG_LONG),
            ("机构名", FAKE_ORG_MID),
            ("机构名", FAKE_ORG_SHORT),
            ("人名", FAKE_PERSON),
            ("人名", FAKE_PERSON_2),
            ("其他敏感词", "青城专项资金池"),
        ]
    )


def test_docx_closed_loop_with_layout_and_restore_audit(tmp_path: Path):
    source = build_sample_docx(tmp_path / "虚构公文样例.docx")
    assert docx_contains_cross_run_word(source, FAKE_PERSON)

    hits, _ = scan_source(kind="docx", path=source, pasted_text=None, options=_options())
    originals = {hit.original: hit for hit in hits}
    assert FAKE_ORG_LONG in originals
    assert FAKE_PERSON in originals
    assert FAKE_AMOUNT_1 in originals
    assert FAKE_AMOUNT_2 in originals
    assert FAKE_AMOUNT_3 in originals
    assert FAKE_PERCENT_1 in originals
    assert FAKE_ID in originals
    assert FAKE_PHONE in originals
    assert FAKE_BANK in originals
    assert FAKE_EMAIL in originals
    assert FAKE_YEAR not in originals
    assert FAKE_CLAUSE not in originals
    assert any(FAKE_SUFFIX_ORG in hit.original or hit.original.endswith("中心") for hit in hits)

    # 人工取消机构后缀候选误判，并临时补加漏词后重新扫描
    for hit in hits:
        if hit.source == "机构后缀候选":
            hit.selected = False
    options = _options()
    options.extra_words = [("其他敏感词", FAKE_MANUAL)]
    hits, _ = scan_source(kind="docx", path=source, pasted_text=None, options=options)
    assert any(hit.original == FAKE_MANUAL for hit in hits)
    for hit in hits:
        if hit.source == "机构后缀候选":
            hit.selected = False

    result = desensitize_source(
        kind="docx",
        path=source,
        pasted_text=None,
        hits=hits,
        output_dir=tmp_path,
        mapping_dir=tmp_path,
    )
    assert result.output_path and result.output_path.exists()
    assert result.output_path != source
    assert source.exists()
    assert result.mapping_path and result.mapping_path.exists()

    masked_texts = extract_docx_texts(result.output_path)
    masked_all = "\n".join(masked_texts)
    assert FAKE_ORG_LONG not in masked_all
    assert FAKE_ORG_MID not in masked_all
    assert FAKE_PERSON not in masked_all
    assert FAKE_AMOUNT_1 not in masked_all
    assert FAKE_PHONE not in masked_all
    assert FAKE_YEAR in masked_all
    assert FAKE_CLAUSE in masked_all
    assert "【机构_" in masked_all
    assert "【人员_" in masked_all
    assert "【金额_" in masked_all

    # 跨 run 替换后，人名不再残留
    document = Document(str(result.output_path))
    found_placeholder = False
    kept_format = False
    for paragraph in document.element.body.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        text = paragraph_text(paragraph)
        if "【人员_" in text:
            found_placeholder = True
            runs = paragraph_runs(paragraph)
            if any(run.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rPr") is not None for run in runs):
                kept_format = True
    assert found_placeholder
    assert kept_format

    # 页眉页脚也被处理
    header_footer = []
    for rel in document.part.rels.values():
        if "header" in rel.reltype or "footer" in rel.reltype:
            header_footer.append(rel.target_part.element.xml)
    joined_hf = "\n".join(header_footer)
    assert FAKE_ORG_SHORT not in joined_hf
    assert FAKE_PERSON not in joined_hf
    assert FAKE_PHONE not in joined_hf

    mapping = load_mapping(result.mapping_path)
    email_placeholder = mapping["original_to_placeholder"][FAKE_EMAIL]
    phone_placeholder = mapping["original_to_placeholder"][FAKE_PHONE]
    # 模拟 AI 润色：改写句子，删掉一个占位符，并破坏另一个占位符格式
    ai_doc = Document(str(result.output_path))
    deleted = False
    damaged = False
    for paragraph in ai_doc.paragraphs:
        text = paragraph.text
        if email_placeholder in text:
            paragraph.text = text.replace(email_placeholder, "联系邮箱") + "（已润色）"
            deleted = True
        elif phone_placeholder in text:
            paragraph.text = text.replace(phone_placeholder, phone_placeholder[:-1] + "]")
            damaged = True
    if not damaged:
        # 手机号在页脚，正文可能没有；改到页脚段落
        footer_para = ai_doc.sections[0].footer.paragraphs[0]
        if phone_placeholder in footer_para.text:
            footer_para.text = footer_para.text.replace(phone_placeholder, phone_placeholder[:-1] + "]")
            damaged = True
    assert deleted
    assert damaged
    ai_path = tmp_path / "虚构公文样例_AI润色.docx"
    ai_doc.save(ai_path)

    restored = restore_source(
        kind="docx",
        path=ai_path,
        pasted_text=None,
        mapping_payload=mapping,
        output_dir=tmp_path,
    )
    assert restored.output_path and restored.output_path.exists()
    assert restored.output_path != ai_path
    report = restored.restore_report
    assert report is not None
    assert email_placeholder in report.missing_placeholders
    assert report.damaged_placeholders or report.unknown_placeholders or report.missing_placeholders
    assert any(phone_placeholder[:4] in item or "手机" in item for item in (report.damaged_placeholders + report.unknown_placeholders + report.missing_placeholders))
    assert FAKE_MANUAL in "\n".join(extract_docx_texts(source))
    assert FAKE_MANUAL not in "\n".join(extract_docx_texts(result.output_path))

    restored_all = "\n".join(extract_docx_texts(restored.output_path))
    assert FAKE_PERSON in restored_all
    assert FAKE_ORG_LONG in restored_all
    assert FAKE_YEAR in restored_all


def test_xlsx_styles_and_formula_skip(tmp_path: Path):
    source = build_sample_xlsx(tmp_path / "虚构报表样例.xlsx")
    hits, formula_report = scan_source(kind="xlsx", path=source, pasted_text=None, options=_options())
    assert formula_report is not None
    assert formula_report.skipped_count >= 2
    originals = {hit.original for hit in hits}
    assert FAKE_ORG_LONG in originals
    assert FAKE_PERSON in originals
    assert FAKE_PHONE in originals
    assert FAKE_EMAIL in originals
    assert FAKE_AMOUNT_3 in originals
    assert FAKE_ID in originals

    result = desensitize_source(
        kind="xlsx",
        path=source,
        pasted_text=None,
        hits=hits,
        output_dir=tmp_path,
        mapping_dir=tmp_path,
    )
    assert result.formula_report is not None
    assert result.formula_report.skipped_count >= 2
    assert result.output_path and result.output_path != source

    workbook = load_workbook(result.output_path)
    sheet1 = workbook["汇总"]
    sheet2 = workbook["明细"]
    assert sheet1["C2"].value == "=SUM(B2:B3)"
    assert sheet2["B3"].value == "=COUNTA(A2:B2)"
    assert sheet1["A1"].font.bold is True
    assert sheet1["A1"].font.color.rgb in {"00FFFFFF", "FFFFFF"}
    assert sheet1["A2"].font.name == "宋体"
    assert sheet1["A2"].fill.fgColor.rgb in {"00FFF2CC", "FFF2CC"}
    assert sheet1["A2"].border.left.style == "thin"
    assert sheet1["B2"].number_format == '#,##0.0"万元"'
    assert FAKE_ORG_LONG not in str(sheet1["A2"].value)
    assert FAKE_PERSON not in str(sheet1["A4"].value)
    assert FAKE_YEAR in str(sheet2["B2"].value)
    workbook.close()

    mapping = load_mapping(result.mapping_path)
    restored = restore_source(
        kind="xlsx",
        path=result.output_path,
        pasted_text=None,
        mapping_payload=mapping,
        output_dir=tmp_path,
    )
    restored_wb = load_workbook(restored.output_path)
    assert FAKE_ORG_LONG in str(restored_wb["汇总"]["A2"].value)
    assert restored_wb["汇总"]["C2"].value == "=SUM(B2:B3)"
    restored_wb.close()


def test_output_never_overwrites_source(tmp_path: Path):
    source = build_sample_docx(tmp_path / "不可覆盖.docx")
    hits, _ = scan_source(kind="docx", path=source, pasted_text=None, options=_options())
    first = desensitize_source(kind="docx", path=source, pasted_text=None, hits=hits, output_dir=tmp_path)
    second = desensitize_source(kind="docx", path=source, pasted_text=None, hits=hits, output_dir=tmp_path)
    assert first.output_path != source
    assert second.output_path != first.output_path
    assert source.exists()
    assert first.output_path.exists()
    assert second.output_path.exists()
