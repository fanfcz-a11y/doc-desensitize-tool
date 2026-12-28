"""类别、占位符与默认规则常量。"""

from __future__ import annotations

APP_VERSION = "1.0.0"

CATEGORY_ORG = "机构名"
CATEGORY_PERSON = "人名"
CATEGORY_OTHER = "其他敏感词"
CATEGORY_AMOUNT = "金额"
CATEGORY_PERCENT = "百分比"
CATEGORY_ID = "身份证号"
CATEGORY_PHONE = "手机号"
CATEGORY_BANK = "银行卡号"
CATEGORY_EMAIL = "邮箱"
CATEGORY_NUMBER = "具体数值"
CATEGORY_DATE = "日期"

DICT_CATEGORIES = (CATEGORY_ORG, CATEGORY_PERSON, CATEGORY_OTHER)

PLACEHOLDER_PREFIX = {
    CATEGORY_ORG: "机构",
    CATEGORY_PERSON: "人员",
    CATEGORY_OTHER: "敏感词",
    CATEGORY_AMOUNT: "金额",
    CATEGORY_PERCENT: "比例",
    CATEGORY_ID: "身份证",
    CATEGORY_PHONE: "手机",
    CATEGORY_BANK: "银行卡",
    CATEGORY_EMAIL: "邮箱",
    CATEGORY_NUMBER: "数值",
    CATEGORY_DATE: "日期",
}

SOURCE_DICT = "词表"
SOURCE_RULE = "规则"
SOURCE_SUFFIX = "机构后缀候选"
SOURCE_MANUAL = "临时补词"

ORG_SUFFIXES = (
    "委员会",
    "办公室",
    "总行",
    "分行",
    "支行",
    "公司",
    "中心",
    "部门",
    "学院",
    "处",
    "科",
    "局",
    "厅",
    "所",
)

AI_KEEP_PLACEHOLDER_PROMPT = (
    "请在润色或分析时保持文中所有形如【机构_01】【人员_01】【金额_01】【比例_01】的占位符原样不动，"
    "不要增加、删除、翻译、改写、拆分或合并这些【...】占位符。"
)

DEFAULT_RULE_FLAGS = {
    "amount": True,
    "percent": True,
    "id_card": True,
    "phone": True,
    "bank_card": True,
    "email": True,
    "number": False,
    "date": False,
    "suffix_candidates": True,
}
