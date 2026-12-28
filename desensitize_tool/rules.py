"""内置识别规则与白名单模式。"""

from __future__ import annotations

import re
from dataclasses import dataclass

from desensitize_tool.constants import (
    CATEGORY_AMOUNT,
    CATEGORY_BANK,
    CATEGORY_DATE,
    CATEGORY_EMAIL,
    CATEGORY_ID,
    CATEGORY_NUMBER,
    CATEGORY_PERCENT,
    CATEGORY_PHONE,
    ORG_SUFFIXES,
)
from desensitize_tool.validators import is_valid_id15, is_valid_id18, luhn_ok


AMOUNT_RE = re.compile(
    r"(?:人民币|RMB|￥|¥)?\s*"
    r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"\s*(?:万|亿|千|百万|千万)?\s*元"
)
PERCENT_RE = re.compile(r"[+-]?\d+(?:\.\d+)?\s*(?:%|％|个百分点)")
ID_RE = re.compile(r"(?<!\d)(?:\d{17}[\dXx]|\d{15})(?!\d)")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
BANK_RE = re.compile(r"(?<!\d)(?:\d[ -]?){15,18}\d(?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
DATE_RE = re.compile(
    r"(?:\d{4}年\d{1,2}月\d{1,2}日|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}月\d{1,2}日)"
)
NUMBER_RE = re.compile(r"(?<![\d.])\d+(?:\.\d+)?(?![\d.])")

_SUFFIX_ALT = "|".join(sorted(ORG_SUFFIXES, key=len, reverse=True))
SUFFIX_RE = re.compile(rf"[\u4e00-\u9fffA-Za-z0-9（）()]{{2,40}}(?:{_SUFFIX_ALT})")

BUILTIN_WHITELIST_RES = (
    re.compile(r"(?:19|20)\d{2}年(?!\d{1,2}月)"),
    re.compile(r"第[一二三四五六七八九十百千零〇两\d]+[条款项章节]?"),
    re.compile(r"[一二三四五六七八九十]+、"),
    re.compile(r"[（(][一二三四五六七八九十\d]+[）)]"),
    re.compile(r"[\u4e00-\u9fff]{1,12}[〔\[](?:19|20)\d{2}[〕\]]\s*\d+号"),
    re.compile(r"[〔\[](?:19|20)\d{2}[〕\]]\s*\d+号"),
)


@dataclass(frozen=True)
class RawMatch:
    start: int
    end: int
    text: str
    category: str
    source: str


def _digit_boundaries_ok(text: str, start: int, end: int) -> bool:
    if start > 0 and text[start - 1].isdigit():
        return False
    if end < len(text) and text[end].isdigit():
        return False
    return True


def find_rule_matches(text: str, flags: dict[str, bool]) -> list[RawMatch]:
    from desensitize_tool.constants import SOURCE_RULE

    matches: list[RawMatch] = []

    if flags.get("amount", True):
        for match in AMOUNT_RE.finditer(text):
            matches.append(RawMatch(match.start(), match.end(), match.group(), CATEGORY_AMOUNT, SOURCE_RULE))

    if flags.get("percent", True):
        for match in PERCENT_RE.finditer(text):
            matches.append(RawMatch(match.start(), match.end(), match.group(), CATEGORY_PERCENT, SOURCE_RULE))

    if flags.get("id_card", True):
        for match in ID_RE.finditer(text):
            value = match.group()
            if len(value) == 18 and is_valid_id18(value):
                matches.append(RawMatch(match.start(), match.end(), value, CATEGORY_ID, SOURCE_RULE))
            elif len(value) == 15 and is_valid_id15(value):
                matches.append(RawMatch(match.start(), match.end(), value, CATEGORY_ID, SOURCE_RULE))

    if flags.get("phone", True):
        for match in PHONE_RE.finditer(text):
            matches.append(RawMatch(match.start(), match.end(), match.group(), CATEGORY_PHONE, SOURCE_RULE))

    if flags.get("bank_card", True):
        for match in BANK_RE.finditer(text):
            raw = match.group()
            digits = re.sub(r"[ -]", "", raw)
            if 16 <= len(digits) <= 19 and luhn_ok(digits) and _digit_boundaries_ok(text, match.start(), match.end()):
                if len(digits) == 18 and is_valid_id18(digits):
                    continue
                matches.append(RawMatch(match.start(), match.end(), raw, CATEGORY_BANK, SOURCE_RULE))

    if flags.get("email", True):
        for match in EMAIL_RE.finditer(text):
            matches.append(RawMatch(match.start(), match.end(), match.group(), CATEGORY_EMAIL, SOURCE_RULE))

    occupied = [(item.start, item.end) for item in matches]

    def overlaps(start: int, end: int) -> bool:
        return any(start < other_end and end > other_start for other_start, other_end in occupied)

    if flags.get("date", False):
        for match in DATE_RE.finditer(text):
            if not overlaps(match.start(), match.end()):
                matches.append(RawMatch(match.start(), match.end(), match.group(), CATEGORY_DATE, SOURCE_RULE))
                occupied.append((match.start(), match.end()))

    if flags.get("number", False):
        for match in NUMBER_RE.finditer(text):
            if not overlaps(match.start(), match.end()):
                matches.append(RawMatch(match.start(), match.end(), match.group(), CATEGORY_NUMBER, SOURCE_RULE))
                occupied.append((match.start(), match.end()))

    return matches


_CLAUSE_SPLIT_RE = re.compile(r"[，。；：、,.!？?\s（）()《》\"“”‘’]+")
_SUFFIX_STOP_CHARS = set("与和及并同的了在请将把对向从到给为")
_SUFFIX_LEAD_WORDS = ("同时商请", "商请", "报送", "会同", "根据", "以及", "或者", "关于", "联系", "请")


def find_suffix_matches(text: str) -> list[RawMatch]:
    from desensitize_tool.constants import CATEGORY_ORG, SOURCE_SUFFIX

    matches: list[RawMatch] = []
    cursor = 0
    clauses: list[tuple[int, str]] = []
    for piece in _CLAUSE_SPLIT_RE.split(text):
        if not piece:
            continue
        index = text.find(piece, cursor)
        if index < 0:
            continue
        clauses.append((index, piece))
        cursor = index + len(piece)

    for base, clause in clauses:
        for match in SUFFIX_RE.finditer(clause):
            raw = match.group()
            value = raw
            local_start = match.start()
            for lead in _SUFFIX_LEAD_WORDS:
                if value.startswith(lead) and len(value) - len(lead) >= 3:
                    value = value[len(lead) :]
                    local_start += len(lead)
                    break
            while value and value[0] in _SUFFIX_STOP_CHARS:
                value = value[1:]
                local_start += 1
            if len(value) < 3:
                continue
            if any(ch in _SUFFIX_STOP_CHARS for ch in value[:-1]):
                # 截到最后一个停用字之后，避免把两个机构粘成一条
                cut = max(value.rfind(ch) for ch in _SUFFIX_STOP_CHARS)
                if cut >= 0 and len(value) - cut - 1 >= 3:
                    local_start += cut + 1
                    value = value[cut + 1 :]
            start = base + local_start
            matches.append(RawMatch(start, start + len(value), value, CATEGORY_ORG, SOURCE_SUFFIX))
    return matches


def find_whitelist_spans(text: str, custom_words: list[str]) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for pattern in BUILTIN_WHITELIST_RES:
        for match in pattern.finditer(text):
            spans.append((match.start(), match.end()))
    for word in custom_words:
        if not word:
            continue
        start = 0
        while True:
            index = text.find(word, start)
            if index < 0:
                break
            spans.append((index, index + len(word)))
            start = index + 1
    return spans


def overlaps_whitelist(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(start < span_end and end > span_start for span_start, span_end in spans)
