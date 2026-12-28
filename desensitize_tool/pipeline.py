"""面向界面与测试的完整处理流程。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from desensitize_tool.constants import AI_KEEP_PLACEHOLDER_PROMPT
from desensitize_tool.engine import ScanHit, ScanOptions, desensitize_texts, restore_plain, scan_texts, selected_mapping
from desensitize_tool.excel_io import FormulaSkipReport, apply_mapping_to_xlsx, extract_xlsx_texts, restore_xlsx
from desensitize_tool.mapping import RestoreReport, build_mapping_payload, save_mapping
from desensitize_tool.paths import unique_output_path
from desensitize_tool.word_io import apply_mapping_to_docx, extract_docx_texts, restore_docx


@dataclass
class ProcessResult:
    output_path: Path | None = None
    mapping_path: Path | None = None
    mapping_payload: dict | None = None
    preview_text: str = ""
    formula_report: FormulaSkipReport | None = None
    restore_report: RestoreReport | None = None
    prompt: str = AI_KEEP_PLACEHOLDER_PROMPT
    extra_notes: list[str] = field(default_factory=list)


def detect_kind(path: Path | None, pasted_text: str | None = None) -> str:
    if pasted_text is not None and (path is None or str(path) == ""):
        return "text"
    if path is None:
        return "text"
    suffix = Path(path).suffix.lower()
    if suffix == ".docx":
        return "docx"
    if suffix == ".xlsx":
        return "xlsx"
    if suffix in {".txt", ".md"}:
        return "text"
    raise ValueError("仅支持 .docx、.xlsx 或纯文本。")


def collect_source_texts(kind: str, path: Path | None, pasted_text: str | None) -> tuple[list[str], FormulaSkipReport | None]:
    if kind == "text":
        text = pasted_text if pasted_text is not None else Path(path).read_text(encoding="utf-8")
        return [text], None
    if kind == "docx":
        return extract_docx_texts(Path(path)), None
    if kind == "xlsx":
        texts, report = extract_xlsx_texts(Path(path))
        return texts, report
    raise ValueError(f"未知类型：{kind}")


def scan_source(
    *,
    kind: str,
    path: Path | None,
    pasted_text: str | None,
    options: ScanOptions,
) -> tuple[list[ScanHit], FormulaSkipReport | None]:
    texts, formula_report = collect_source_texts(kind, path, pasted_text)
    return scan_texts(texts, options), formula_report


def _mapping_filename(source_name: str) -> str:
    stem = Path(source_name).stem or "纯文本"
    return f"{stem}_映射表_勿外传.json"


def desensitize_source(
    *,
    kind: str,
    path: Path | None,
    pasted_text: str | None,
    hits: list[ScanHit],
    output_dir: Path | None = None,
    mapping_dir: Path | None = None,
) -> ProcessResult:
    result = ProcessResult()
    source_name = Path(path).name if path else "纯文本.txt"
    mapping = selected_mapping(hits)

    if kind == "text":
        original = pasted_text if pasted_text is not None else Path(path).read_text(encoding="utf-8")
        new_texts, mapping = desensitize_texts([original], hits)
        result.preview_text = new_texts[0]
        if output_dir is not None:
            desired = Path(output_dir) / f"{Path(source_name).stem}_已脱敏.txt"
            out = unique_output_path(desired, Path(path) if path else None)
            out.write_text(result.preview_text, encoding="utf-8")
            result.output_path = out
            mapping_dir = mapping_dir or output_dir
    elif kind == "docx":
        source = Path(path)
        target_dir = Path(output_dir) if output_dir else source.parent
        desired = target_dir / f"{source.stem}_已脱敏.docx"
        out = unique_output_path(desired, source)
        apply_mapping_to_docx(source, out, mapping)
        result.output_path = out
        result.preview_text = "\n".join(extract_docx_texts(out))
        mapping_dir = mapping_dir or target_dir
    elif kind == "xlsx":
        source = Path(path)
        target_dir = Path(output_dir) if output_dir else source.parent
        desired = target_dir / f"{source.stem}_已脱敏.xlsx"
        out = unique_output_path(desired, source)
        result.formula_report = apply_mapping_to_xlsx(source, out, mapping)
        result.output_path = out
        texts, _ = extract_xlsx_texts(out)
        result.preview_text = "\n".join(texts)
        mapping_dir = mapping_dir or target_dir
    else:
        raise ValueError(f"未知类型：{kind}")

    payload = build_mapping_payload(
        mapping,
        source_name=source_name,
        extra_meta={"kind": kind, "selected_count": len(mapping)},
    )
    result.mapping_payload = payload
    if mapping_dir is not None:
        mapping_path = unique_output_path(Path(mapping_dir) / _mapping_filename(source_name))
        save_mapping(mapping_path, payload)
        result.mapping_path = mapping_path
    if result.formula_report:
        result.extra_notes.append(result.formula_report.summary())
    return result


def restore_source(
    *,
    kind: str,
    path: Path | None,
    pasted_text: str | None,
    mapping_payload: dict,
    output_dir: Path | None = None,
) -> ProcessResult:
    result = ProcessResult(mapping_payload=mapping_payload)
    if kind == "text":
        original = pasted_text if pasted_text is not None else Path(path).read_text(encoding="utf-8")
        restored, report = restore_plain(original, mapping_payload)
        result.preview_text = restored
        result.restore_report = report
        if output_dir is not None:
            source_name = Path(path).stem if path else "纯文本"
            desired = Path(output_dir) / f"{source_name}_已还原.txt"
            out = unique_output_path(desired, Path(path) if path else None)
            out.write_text(restored, encoding="utf-8")
            result.output_path = out
    elif kind == "docx":
        source = Path(path)
        target_dir = Path(output_dir) if output_dir else source.parent
        desired = target_dir / f"{source.stem}_已还原.docx"
        out = unique_output_path(desired, source)
        preview, report = restore_docx(source, out, mapping_payload)
        result.output_path = out
        result.preview_text = preview
        result.restore_report = report
    elif kind == "xlsx":
        source = Path(path)
        target_dir = Path(output_dir) if output_dir else source.parent
        desired = target_dir / f"{source.stem}_已还原.xlsx"
        out = unique_output_path(desired, source)
        formula_report, report = restore_xlsx(source, out, mapping_payload)
        result.output_path = out
        result.formula_report = formula_report
        result.restore_report = report
        texts, _ = extract_xlsx_texts(out)
        result.preview_text = "\n".join(texts)
        result.extra_notes.append(formula_report.summary())
    else:
        raise ValueError(f"未知类型：{kind}")
    return result
