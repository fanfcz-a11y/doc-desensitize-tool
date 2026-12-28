"""映射表读写与还原核对。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from desensitize_tool.constants import APP_VERSION


PLACEHOLDER_RE = re.compile(r"【[^【】\n]{1,40}】")
DAMAGED_PATTERNS = (
    re.compile(r"【[^【】\n]{1,40}(?!】)"),
    re.compile(r"(?<!【)[^【】\n]{0,20}(?:机构|人员|金额|比例|身份证|手机|银行卡|邮箱|敏感词|数值|日期)_\d{1,3}】"),
    re.compile(r"[\[［](?:机构|人员|金额|比例|身份证|手机|银行卡|邮箱|敏感词|数值|日期)_\d{1,3}[\]］]"),
    re.compile(r"【(?:机构|人员|金额|比例|身份证|手机|银行卡|邮箱|敏感词|数值|日期)[_＿]\d{1,3}[\]］]"),
)


@dataclass
class RestoreReport:
    missing_placeholders: list[str] = field(default_factory=list)
    unknown_placeholders: list[str] = field(default_factory=list)
    damaged_placeholders: list[str] = field(default_factory=list)
    leftover_mapped: list[str] = field(default_factory=list)
    restored_count: int = 0

    def has_issues(self) -> bool:
        return bool(
            self.missing_placeholders
            or self.unknown_placeholders
            or self.damaged_placeholders
            or self.leftover_mapped
        )

    def summary_lines(self) -> list[str]:
        lines: list[str] = []
        if self.missing_placeholders:
            lines.append("映射表中有、但文中缺失的占位符：")
            lines.extend(f"  - {item}" for item in self.missing_placeholders)
        if self.unknown_placeholders:
            lines.append("文中残留、映射表无法识别的占位符：")
            lines.extend(f"  - {item}" for item in self.unknown_placeholders)
        if self.damaged_placeholders:
            lines.append("疑似被删改或格式损坏的占位符：")
            lines.extend(f"  - {item}" for item in self.damaged_placeholders)
        if self.leftover_mapped:
            lines.append("还原后仍残留的已知占位符：")
            lines.extend(f"  - {item}" for item in self.leftover_mapped)
        if not lines:
            lines.append("核对通过：未发现缺失、残留或疑似被改写的占位符。")
        return lines


def build_mapping_payload(
    original_to_placeholder: dict[str, str],
    *,
    source_name: str,
    extra_meta: dict | None = None,
) -> dict:
    placeholder_to_original = {placeholder: original for original, placeholder in original_to_placeholder.items()}
    items = []
    for original, placeholder in original_to_placeholder.items():
        items.append({"placeholder": placeholder, "original": original})
    return {
        "version": APP_VERSION,
        "created_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "source": source_name,
        "placeholder_to_original": placeholder_to_original,
        "original_to_placeholder": original_to_placeholder,
        "items": items,
        "meta": extra_meta or {},
    }


def save_mapping(path: Path, payload: dict) -> Path:
    path = Path(path)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_mapping(path: Path) -> dict:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if "placeholder_to_original" not in payload and "items" in payload:
        payload["placeholder_to_original"] = {
            item["placeholder"]: item["original"] for item in payload["items"]
        }
    if "original_to_placeholder" not in payload:
        payload["original_to_placeholder"] = {
            original: placeholder
            for placeholder, original in payload.get("placeholder_to_original", {}).items()
        }
    return payload


def restore_text(text: str, mapping: dict) -> tuple[str, RestoreReport]:
    placeholder_to_original: dict[str, str] = mapping.get("placeholder_to_original") or {}
    report = inspect_placeholders(text, mapping)
    restored = text
    count = 0
    for placeholder in sorted(placeholder_to_original, key=len, reverse=True):
        original = placeholder_to_original[placeholder]
        occurrences = restored.count(placeholder)
        if occurrences:
            restored = restored.replace(placeholder, original)
            count += occurrences
    report.restored_count = count
    leftover = [item for item in placeholder_to_original if item in restored]
    report.leftover_mapped = leftover
    return restored, report


def inspect_placeholders(text: str, mapping: dict) -> RestoreReport:
    placeholder_to_original: dict[str, str] = mapping.get("placeholder_to_original") or {}
    found = PLACEHOLDER_RE.findall(text)
    found_set = set(found)
    report = RestoreReport()
    report.missing_placeholders = [item for item in placeholder_to_original if item not in text]
    report.unknown_placeholders = sorted({item for item in found_set if item not in placeholder_to_original})

    damaged: list[str] = []
    known = set(placeholder_to_original)
    for pattern in DAMAGED_PATTERNS:
        for match in pattern.finditer(text):
            snippet = match.group().strip()
            if not snippet:
                continue
            if snippet in known or snippet in found_set:
                continue
            if snippet not in damaged:
                damaged.append(snippet)
    report.damaged_placeholders = damaged
    return report
