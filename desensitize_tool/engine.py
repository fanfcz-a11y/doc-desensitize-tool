"""扫描、占位符分配、脱敏与还原核心。"""

from __future__ import annotations

from dataclasses import dataclass, field

from desensitize_tool.constants import (
    DEFAULT_RULE_FLAGS,
    PLACEHOLDER_PREFIX,
    SOURCE_DICT,
    SOURCE_MANUAL,
    SOURCE_RULE,
    SOURCE_SUFFIX,
)
from desensitize_tool.mapping import RestoreReport, restore_text
from desensitize_tool.rules import (
    RawMatch,
    find_rule_matches,
    find_suffix_matches,
    find_whitelist_spans,
    overlaps_whitelist,
)


@dataclass
class ScanHit:
    category: str
    original: str
    placeholder: str
    count: int
    contexts: list[str]
    source: str
    selected: bool = True


@dataclass
class ScanOptions:
    flags: dict[str, bool] = field(default_factory=lambda: dict(DEFAULT_RULE_FLAGS))
    dictionaries: list[tuple[str, str]] = field(default_factory=list)
    whitelist: list[str] = field(default_factory=list)
    extra_words: list[tuple[str, str]] = field(default_factory=list)
    unchecked: set[tuple[str, str]] = field(default_factory=set)


def _context_snippet(text: str, start: int, end: int, radius: int = 12) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    snippet = text[left:right].replace("\n", " ")
    prefix = "…" if left > 0 else ""
    suffix = "…" if right < len(text) else ""
    return f"{prefix}{snippet}{suffix}"


def _find_dict_matches(text: str, entries: list[tuple[str, str]], source: str) -> list[RawMatch]:
    matches: list[RawMatch] = []
    for category, word in entries:
        if not word:
            continue
        start = 0
        while True:
            index = text.find(word, start)
            if index < 0:
                break
            matches.append(RawMatch(index, index + len(word), word, category, source))
            start = index + 1
    return matches


def collect_raw_matches(text: str, options: ScanOptions) -> list[RawMatch]:
    matches: list[RawMatch] = []
    matches.extend(_find_dict_matches(text, options.dictionaries, SOURCE_DICT))
    matches.extend(_find_dict_matches(text, options.extra_words, SOURCE_MANUAL))
    matches.extend(find_rule_matches(text, options.flags))
    if options.flags.get("suffix_candidates", True):
        dict_words = {word for _, word in options.dictionaries} | {word for _, word in options.extra_words}
        for item in find_suffix_matches(text):
            if item.text in dict_words:
                continue
            matches.append(item)
    spans = find_whitelist_spans(text, options.whitelist)
    filtered: list[RawMatch] = []
    for item in matches:
        if overlaps_whitelist(item.start, item.end, spans):
            continue
        filtered.append(item)
    return filtered


def select_non_overlapping(matches: list[RawMatch]) -> list[RawMatch]:
    ordered = sorted(matches, key=lambda item: (-(item.end - item.start), item.start, item.text))
    chosen: list[RawMatch] = []
    occupied: list[tuple[int, int]] = []
    for item in ordered:
        if any(item.start < end and item.end > start for start, end in occupied):
            continue
        chosen.append(item)
        occupied.append((item.start, item.end))
    chosen.sort(key=lambda item: item.start)
    return chosen


def _source_priority(source: str) -> int:
    return {
        SOURCE_MANUAL: 0,
        SOURCE_DICT: 1,
        SOURCE_RULE: 2,
        SOURCE_SUFFIX: 3,
    }.get(source, 9)


def scan_texts(texts: list[str], options: ScanOptions) -> list[ScanHit]:
    grouped: dict[tuple[str, str], dict] = {}
    appearance_order: list[tuple[str, str]] = []

    for text in texts:
        selected = select_non_overlapping(collect_raw_matches(text, options))
        for item in selected:
            key = (item.category, item.text)
            if key not in grouped:
                grouped[key] = {
                    "category": item.category,
                    "original": item.text,
                    "count": 0,
                    "contexts": [],
                    "source": item.source,
                }
                appearance_order.append(key)
            bucket = grouped[key]
            bucket["count"] += 1
            if len(bucket["contexts"]) < 3:
                snippet = _context_snippet(text, item.start, item.end)
                if snippet not in bucket["contexts"]:
                    bucket["contexts"].append(snippet)
            if _source_priority(item.source) < _source_priority(bucket["source"]):
                bucket["source"] = item.source

    counters: dict[str, int] = {}
    hits: list[ScanHit] = []
    original_to_placeholder: dict[str, str] = {}
    for key in appearance_order:
        bucket = grouped[key]
        original = bucket["original"]
        category = bucket["category"]
        if original in original_to_placeholder:
            placeholder = original_to_placeholder[original]
        else:
            prefix = PLACEHOLDER_PREFIX.get(category, "敏感词")
            counters[prefix] = counters.get(prefix, 0) + 1
            placeholder = f"【{prefix}_{counters[prefix]:02d}】"
            original_to_placeholder[original] = placeholder
        source = bucket["source"]
        default_selected = source != SOURCE_SUFFIX
        if (category, original) in options.unchecked:
            default_selected = False
        hits.append(
            ScanHit(
                category=category,
                original=original,
                placeholder=placeholder,
                count=bucket["count"],
                contexts=bucket["contexts"],
                source=source,
                selected=default_selected,
            )
        )
    return hits


def selected_mapping(hits: list[ScanHit]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    counters: dict[str, int] = {}
    for hit in hits:
        if not hit.selected:
            continue
        if hit.original in mapping:
            hit.placeholder = mapping[hit.original]
            continue
        prefix = PLACEHOLDER_PREFIX.get(hit.category, "敏感词")
        counters[prefix] = counters.get(prefix, 0) + 1
        placeholder = f"【{prefix}_{counters[prefix]:02d}】"
        mapping[hit.original] = placeholder
        hit.placeholder = placeholder
    return mapping


def apply_mapping_to_text(text: str, original_to_placeholder: dict[str, str]) -> str:
    if not original_to_placeholder:
        return text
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
    result = text
    for start, end, placeholder in chosen:
        result = result[:start] + placeholder + result[end:]
    return result


def desensitize_texts(texts: list[str], hits: list[ScanHit]) -> tuple[list[str], dict[str, str]]:
    mapping = selected_mapping(hits)
    return [apply_mapping_to_text(text, mapping) for text in texts], mapping


def restore_plain(text: str, mapping_payload: dict) -> tuple[str, RestoreReport]:
    return restore_text(text, mapping_payload)
