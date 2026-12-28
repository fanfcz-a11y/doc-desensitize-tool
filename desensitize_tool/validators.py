"""身份证、银行卡等校验，降低误伤。"""

from __future__ import annotations

ID18_WEIGHTS = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
ID18_CHECK = "10X98765432"


def id18_checksum(body17: str) -> str:
    total = sum(int(body17[i]) * ID18_WEIGHTS[i] for i in range(17))
    return ID18_CHECK[total % 11]


def is_valid_id18(value: str) -> bool:
    text = value.strip().upper()
    if len(text) != 18 or not text[:17].isdigit() or text[17] not in "0123456789X":
        return False
    month = int(text[10:12])
    day = int(text[12:14])
    if month < 1 or month > 12 or day < 1 or day > 31:
        return False
    return id18_checksum(text[:17]) == text[17]


def is_valid_id15(value: str) -> bool:
    text = value.strip()
    if len(text) != 15 or not text.isdigit():
        return False
    month = int(text[8:10])
    day = int(text[10:12])
    return 1 <= month <= 12 and 1 <= day <= 31


def luhn_ok(number: str) -> bool:
    digits = [int(ch) for ch in number if ch.isdigit()]
    if len(digits) < 16:
        return False
    checksum = 0
    reverse = digits[::-1]
    for index, digit in enumerate(reverse):
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def make_luhn_number(prefix: str, length: int) -> str:
    body = (prefix + "0" * length)[: length - 1]
    for check in range(10):
        candidate = body + str(check)
        if luhn_ok(candidate):
            return candidate
    raise ValueError("无法生成 Luhn 校验号码")
