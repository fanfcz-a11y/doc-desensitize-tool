"""Excel 读写：保留样式，默认跳过公式单元格。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell

from desensitize_tool.engine import apply_mapping_to_text
from desensitize_tool.mapping import RestoreReport, inspect_placeholders, restore_text


@dataclass
class FormulaSkipReport:
    skipped_count: int = 0
    details: list[str] = field(default_factory=list)

    def summary(self) -> str:
        if self.skipped_count == 0:
            return "未跳过公式单元格。"
        lines = [f"已跳过 {self.skipped_count} 个公式单元格，未改动公式。"]
        lines.extend(f"  - {item}" for item in self.details[:50])
        if len(self.details) > 50:
            lines.append(f"  - ……其余 {len(self.details) - 50} 项省略")
        return "\n".join(lines)


def _is_formula_cell(cell) -> bool:
    if isinstance(cell, MergedCell):
        return False
    if cell.data_type == "f":
        return True
    value = cell.value
    return isinstance(value, str) and value.startswith("=")


def iter_value_cells(workbook):
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell, MergedCell):
                    continue
                yield sheet, cell


def extract_xlsx_texts(path: Path) -> tuple[list[str], FormulaSkipReport]:
    workbook = load_workbook(path, data_only=False)
    texts: list[str] = []
    report = FormulaSkipReport()
    try:
        for sheet, cell in iter_value_cells(workbook):
            if _is_formula_cell(cell):
                report.skipped_count += 1
                report.details.append(f"{sheet.title}!{cell.coordinate}")
                continue
            if isinstance(cell.value, str) and cell.value:
                texts.append(cell.value)
    finally:
        workbook.close()
    return texts, report


def apply_mapping_to_xlsx(
    source: Path,
    destination: Path,
    original_to_placeholder: dict[str, str],
) -> FormulaSkipReport:
    workbook = load_workbook(source, data_only=False)
    report = FormulaSkipReport()
    try:
        for sheet, cell in iter_value_cells(workbook):
            if _is_formula_cell(cell):
                report.skipped_count += 1
                report.details.append(f"{sheet.title}!{cell.coordinate}")
                continue
            if isinstance(cell.value, str) and cell.value:
                cell.value = apply_mapping_to_text(cell.value, original_to_placeholder)
        workbook.save(destination)
    finally:
        workbook.close()
    return report


def restore_xlsx(source: Path, destination: Path, mapping_payload: dict) -> tuple[FormulaSkipReport, RestoreReport]:
    placeholder_to_original = mapping_payload.get("placeholder_to_original") or {}
    reverse = {placeholder: original for placeholder, original in placeholder_to_original.items()}
    workbook = load_workbook(source, data_only=False)
    skip_report = FormulaSkipReport()
    before_texts: list[str] = []
    try:
        for sheet, cell in iter_value_cells(workbook):
            if _is_formula_cell(cell):
                skip_report.skipped_count += 1
                skip_report.details.append(f"{sheet.title}!{cell.coordinate}")
                continue
            if isinstance(cell.value, str) and cell.value:
                before_texts.append(cell.value)
                cell.value = apply_mapping_to_text(cell.value, reverse)
        workbook.save(destination)
    finally:
        workbook.close()

    _, restore_report = restore_text("\n".join(before_texts), mapping_payload)
    after_texts, _ = extract_xlsx_texts(destination)
    leftover = inspect_placeholders("\n".join(after_texts), mapping_payload)
    restore_report.unknown_placeholders = leftover.unknown_placeholders
    restore_report.damaged_placeholders = leftover.damaged_placeholders
    restore_report.leftover_mapped = [
        item for item in placeholder_to_original if item in "\n".join(after_texts)
    ]
    return skip_report, restore_report
