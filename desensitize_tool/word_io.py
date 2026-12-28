"""Word 文档读写：覆盖正文、表格、页眉页脚，并处理跨 run 拆词。"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

from desensitize_tool.mapping import inspect_placeholders, restore_text


W_T = qn("w:t")
W_R = qn("w:r")
W_P = qn("w:p")
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def _iter_related_roots(document: Document):
    yield document.element
    seen: set[int] = set()
    for rel in document.part.rels.values():
        reltype = getattr(rel, "reltype", "")
        if "header" not in reltype and "footer" not in reltype:
            continue
        part = rel.target_part
        marker = id(part)
        if marker in seen:
            continue
        seen.add(marker)
        yield part.element


def iter_paragraphs(document: Document):
    # 必须持有元素引用。lxml 代理对象被回收后 id 会复用，不能用 id() 去重。
    seen: set = set()
    kept: list = []
    for root in _iter_related_roots(document):
        kept.append(root)
        for paragraph in root.iter(W_P):
            if paragraph in seen:
                continue
            seen.add(paragraph)
            kept.append(paragraph)
            yield paragraph


def _run_text_nodes(run) -> list:
    return [node for node in run if node.tag == W_T]


def get_run_text(run) -> str:
    return "".join(node.text or "" for node in _run_text_nodes(run))


def set_run_text(run, text: str) -> None:
    nodes = _run_text_nodes(run)
    if not nodes:
        node = etree.SubElement(run, W_T)
        nodes = [node]
    nodes[0].text = text
    if text[:1].isspace() or text[-1:].isspace():
        nodes[0].set(XML_SPACE, "preserve")
    for extra in nodes[1:]:
        extra.text = ""


def paragraph_runs(paragraph) -> list:
    return [run for run in paragraph.iter(W_R)]


def paragraph_text(paragraph) -> str:
    return "".join(get_run_text(run) for run in paragraph_runs(paragraph))


def extract_docx_texts(path: Path) -> list[str]:
    document = Document(str(path))
    texts = []
    for paragraph in iter_paragraphs(document):
        text = paragraph_text(paragraph)
        if text:
            texts.append(text)
    return texts


def _replace_span_in_runs(runs: list, start: int, end: int, replacement: str) -> None:
    positions: list[tuple[int, int, int]] = []
    cursor = 0
    for index, run in enumerate(runs):
        text = get_run_text(run)
        positions.append((index, cursor, cursor + len(text)))
        cursor += len(text)

    first = None
    last = None
    for index, run_start, run_end in positions:
        if run_end <= start or run_start >= end:
            continue
        if first is None:
            first = index
        last = index
    if first is None or last is None:
        return

    for index, run_start, run_end in positions:
        if index < first or index > last:
            continue
        text = get_run_text(runs[index])
        local_start = max(0, start - run_start)
        local_end = min(len(text), end - run_start)
        prefix = text[:local_start]
        suffix = text[local_end:]
        if index == first and index == last:
            set_run_text(runs[index], prefix + replacement + suffix)
        elif index == first:
            set_run_text(runs[index], prefix + replacement)
        elif index == last:
            set_run_text(runs[index], suffix)
        else:
            set_run_text(runs[index], "")


def replace_paragraph_text(paragraph, original_to_placeholder: dict[str, str]) -> None:
    runs = paragraph_runs(paragraph)
    if not runs:
        return
    text = "".join(get_run_text(run) for run in runs)
    if not text:
        return
    matches: list[tuple[int, int, str]] = []
    for original, placeholder in original_to_placeholder.items():
        if not original:
            continue
        start = 0
        while True:
            index = text.find(original, start)
            if index < 0:
                break
            matches.append((index, index + len(original), placeholder))
            start = index + 1
    matches.sort(key=lambda item: (-(item[1] - item[0]), item[0]))
    chosen: list[tuple[int, int, str]] = []
    occupied: list[tuple[int, int]] = []
    for start, end, placeholder in matches:
        if any(start < other_end and end > other_start for other_start, other_end in occupied):
            continue
        chosen.append((start, end, placeholder))
        occupied.append((start, end))
    chosen.sort(key=lambda item: item[0], reverse=True)
    for start, end, placeholder in chosen:
        current_runs = paragraph_runs(paragraph)
        _replace_span_in_runs(current_runs, start, end, placeholder)


def apply_mapping_to_docx(source: Path, destination: Path, original_to_placeholder: dict[str, str]) -> None:
    document = Document(str(source))
    for paragraph in iter_paragraphs(document):
        replace_paragraph_text(paragraph, original_to_placeholder)
    document.save(str(destination))


def restore_docx(source: Path, destination: Path, mapping_payload: dict) -> tuple[str, object]:
    placeholder_to_original = mapping_payload.get("placeholder_to_original") or {}
    reverse = {placeholder: original for placeholder, original in placeholder_to_original.items()}
    document = Document(str(source))
    texts_before = []
    for paragraph in iter_paragraphs(document):
        text = paragraph_text(paragraph)
        if text:
            texts_before.append(text)
        replace_paragraph_text(paragraph, reverse)
    document.save(str(destination))
    combined = "\n".join(texts_before)
    restored_preview, report = restore_text(combined, mapping_payload)
    # 以还原后的全文再核对一次残留
    restored_texts = extract_docx_texts(destination)
    leftover_report = inspect_placeholders("\n".join(restored_texts), mapping_payload)
    report.unknown_placeholders = leftover_report.unknown_placeholders
    report.damaged_placeholders = leftover_report.damaged_placeholders
    report.leftover_mapped = [item for item in placeholder_to_original if item in "\n".join(restored_texts)]
    return restored_preview, report


def docx_contains_cross_run_word(path: Path, word: str) -> bool:
    document = Document(str(path))
    for paragraph in iter_paragraphs(document):
        runs = paragraph_runs(paragraph)
        joined = "".join(get_run_text(run) for run in runs)
        if word not in joined:
            continue
        if any(word in get_run_text(run) for run in runs):
            continue
        return True
    return False
