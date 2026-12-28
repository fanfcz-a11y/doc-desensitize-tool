"""全部为虚构样例，不含真实人员或单位数据。"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from lxml import etree
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from desensitize_tool.validators import id18_checksum, make_luhn_number


FAKE_ORG_LONG = "华清示范银行四川省分行营业部"
FAKE_ORG_MID = "华清示范银行四川省分行"
FAKE_ORG_SHORT = "华清示范银行"
FAKE_PERSON = "张明远"
FAKE_PERSON_2 = "李秋白"
FAKE_OTHER = "青城专项资金池"
FAKE_SUFFIX_ORG = "锦城示范培训中心"
FAKE_AMOUNT_1 = "1,250.5万元"
FAKE_AMOUNT_2 = "3.2亿元"
FAKE_AMOUNT_3 = "人民币8000元"
FAKE_PERCENT_1 = "12.5%"
FAKE_PERCENT_2 = "+3.4个百分点"
FAKE_PHONE = "13900001111"
FAKE_EMAIL = "zhang.mingyuan@example-demo.local"
FAKE_YEAR = "2026年"
FAKE_CLAUSE = "第一条"
FAKE_SERIAL = "一、"
FAKE_DOCNO = "示范发〔2026〕12号"
FAKE_ID = "11010119900101123" + id18_checksum("11010119900101123")
FAKE_BANK = make_luhn_number("622202000000000", 19)
FAKE_MANUAL = "内部口径代号青岚"


def _split_paragraph_runs(paragraph, pieces: list[tuple[str, dict]]) -> None:
    paragraph.clear()
    for text, style in pieces:
        run = paragraph.add_run(text)
        if style.get("bold"):
            run.bold = True
        if style.get("size"):
            run.font.size = Pt(style["size"])
        if style.get("color"):
            run.font.color.rgb = RGBColor.from_string(style["color"])
        if style.get("name"):
            run.font.name = style["name"]
            run._element.rPr.rFonts.set(qn("w:eastAsia"), style["name"])


def _force_cross_run_split(paragraph, word: str) -> None:
    """把完整词拆到多个 run 中，模拟 Word 跨 run 拆词。"""
    full = paragraph.text
    if word not in full:
        raise AssertionError(f"段落中找不到待拆词：{word}")
    prefix, suffix = full.split(word, 1)
    mid = len(word) // 2
    pieces = [prefix, word[:mid], word[mid:], suffix]
    # 清空现有 run
    for child in list(paragraph._p):
        if child.tag == qn("w:r"):
            paragraph._p.remove(child)
    for index, piece in enumerate(pieces):
        if piece == "":
            continue
        run = paragraph.add_run(piece)
        run.bold = True
        run.font.size = Pt(12)
        run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
        run.font.name = "宋体"
        rpr = run._element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = etree.SubElement(rpr, qn("w:rFonts"))
        rfonts.set(qn("w:eastAsia"), "宋体")
        if index == 2:
            run.italic = True


def build_sample_docx(path: Path) -> Path:
    document = Document()
    section = document.sections[0]
    section.header.paragraphs[0].text = f"内部资料 {FAKE_ORG_SHORT} {FAKE_YEAR}"
    section.footer.paragraphs[0].text = f"联系人 {FAKE_PERSON} 电话 {FAKE_PHONE}"

    title = document.add_paragraph()
    _split_paragraph_runs(
        title,
        [(f"{FAKE_ORG_LONG}关于资金安排的说明", {"bold": True, "size": 16, "name": "黑体", "color": "000000"})],
    )

    body = document.add_paragraph()
    body.add_run("根据")
    body.add_run(FAKE_CLAUSE)
    body.add_run(f"，{FAKE_ORG_MID}拟安排")
    body.add_run(FAKE_AMOUNT_1)
    body.add_run(f"，同比{FAKE_PERCENT_1}。")

    split_para = document.add_paragraph()
    split_para.add_run(f"请{FAKE_PERSON}同志会同{FAKE_ORG_SHORT}尽快反馈。")
    _force_cross_run_split(split_para, FAKE_PERSON)

    document.add_paragraph(
        f"{FAKE_SERIAL}项目规模{FAKE_AMOUNT_2}，已拨付{FAKE_AMOUNT_3}，进度{FAKE_PERCENT_2}。"
    )
    document.add_paragraph(
        f"经办人身份证号{FAKE_ID}，银行卡号{FAKE_BANK}，邮箱{FAKE_EMAIL}。"
    )
    document.add_paragraph(f"同时商请{FAKE_SUFFIX_ORG}协助培训，文号{FAKE_DOCNO}。")
    document.add_paragraph(f"另涉{FAKE_OTHER}，内部掌握{FAKE_MANUAL}，请勿外传。")

    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "单位"
    table.cell(0, 1).text = "金额"
    table.cell(1, 0).text = FAKE_ORG_LONG
    table.cell(1, 1).text = FAKE_AMOUNT_1
    nested = table.cell(1, 0).add_table(rows=1, cols=1)
    nested.cell(0, 0).text = f"嵌套说明：联系人{FAKE_PERSON_2}"

    path = Path(path)
    document.save(path)
    return path


def build_sample_xlsx(path: Path) -> Path:
    workbook = Workbook()
    sheet1 = workbook.active
    sheet1.title = "汇总"
    sheet2 = workbook.create_sheet("明细")

    header_font = Font(name="微软雅黑", size=12, bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1F4E79")
    thin = Border(
        left=Side(style="thin", color="000000"),
        right=Side(style="thin", color="000000"),
        top=Side(style="thin", color="000000"),
        bottom=Side(style="thin", color="000000"),
    )
    body_font = Font(name="宋体", size=11, color="1F4E79")
    body_fill = PatternFill("solid", fgColor="FFF2CC")
    align = Alignment(horizontal="center", vertical="center", wrap_text=True)

    sheet1["A1"] = "单位"
    sheet1["B1"] = "金额"
    sheet1["C1"] = "合计"
    for cell in (sheet1["A1"], sheet1["B1"], sheet1["C1"]):
        cell.font = header_font
        cell.fill = header_fill
        cell.border = thin
        cell.alignment = align

    sheet1["A2"] = FAKE_ORG_LONG
    sheet1["B2"] = 1250.5
    sheet1["B2"].number_format = '#,##0.0"万元"'
    sheet1["C2"] = "=SUM(B2:B3)"
    sheet1["A3"] = FAKE_ORG_MID
    sheet1["B3"] = 800
    sheet1["A4"] = f"联系人{FAKE_PERSON}，电话{FAKE_PHONE}，邮箱{FAKE_EMAIL}"
    sheet1["B4"] = f"比例{FAKE_PERCENT_1}，拨付{FAKE_AMOUNT_3}"
    for coord in ("A2", "B2", "A3", "B3", "A4", "B4", "C2"):
        sheet1[coord].font = body_font
        sheet1[coord].fill = body_fill
        sheet1[coord].border = thin
        sheet1[coord].alignment = align

    sheet2["A1"] = "事项"
    sheet2["B1"] = "说明"
    sheet2["A2"] = FAKE_PERSON_2
    sheet2["B2"] = f"{FAKE_YEAR}{FAKE_CLAUSE}安排{FAKE_AMOUNT_2}，身份证{FAKE_ID}"
    sheet2["A3"] = "公式校验"
    sheet2["B3"] = "=COUNTA(A2:B2)"
    for coord in ("A1", "B1", "A2", "B2", "A3", "B3"):
        sheet2[coord].font = body_font
        sheet2[coord].border = thin
        sheet2[coord].alignment = align

    path = Path(path)
    workbook.save(path)
    return path
