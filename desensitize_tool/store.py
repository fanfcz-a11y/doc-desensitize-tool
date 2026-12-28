"""词表与白名单本地持久化。"""

from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

from desensitize_tool.constants import CATEGORY_ORG, CATEGORY_OTHER, CATEGORY_PERSON, DICT_CATEGORIES
from desensitize_tool.paths import data_dir


STORE_FILE = "词表与白名单.json"


def _empty_payload() -> dict:
    return {
        "version": "1.0.0",
        "dictionaries": {category: [] for category in DICT_CATEGORIES},
        "whitelist": [],
    }


class WordStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root else data_dir()
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / STORE_FILE
        self.dictionaries: dict[str, list[str]] = {category: [] for category in DICT_CATEGORIES}
        self.whitelist: list[str] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.save()
            return
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        dictionaries = payload.get("dictionaries") or {}
        for category in DICT_CATEGORIES:
            words = dictionaries.get(category) or []
            self.dictionaries[category] = _unique_keep_order([str(item).strip() for item in words if str(item).strip()])
        self.whitelist = _unique_keep_order(
            [str(item).strip() for item in (payload.get("whitelist") or []) if str(item).strip()]
        )

    def save(self) -> None:
        payload = {
            "version": "1.0.0",
            "dictionaries": self.dictionaries,
            "whitelist": self.whitelist,
        }
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def add_word(self, category: str, word: str) -> bool:
        word = word.strip()
        if category not in self.dictionaries or not word:
            return False
        if word in self.dictionaries[category]:
            return False
        self.dictionaries[category].append(word)
        self.save()
        return True

    def remove_word(self, category: str, word: str) -> bool:
        if category not in self.dictionaries or word not in self.dictionaries[category]:
            return False
        self.dictionaries[category].remove(word)
        self.save()
        return True

    def add_whitelist(self, word: str) -> bool:
        word = word.strip()
        if not word or word in self.whitelist:
            return False
        self.whitelist.append(word)
        self.save()
        return True

    def remove_whitelist(self, word: str) -> bool:
        if word not in self.whitelist:
            return False
        self.whitelist.remove(word)
        self.save()
        return True

    def all_dict_entries(self) -> list[tuple[str, str]]:
        entries: list[tuple[str, str]] = []
        for category in (CATEGORY_ORG, CATEGORY_PERSON, CATEGORY_OTHER):
            for word in self.dictionaries[category]:
                entries.append((category, word))
        return entries

    def import_txt(self, category: str, path: Path) -> int:
        text = Path(path).read_text(encoding="utf-8-sig")
        added = 0
        target_whitelist = category == "白名单"
        for line in text.splitlines():
            word = line.strip()
            if not word or word.startswith("#"):
                continue
            if target_whitelist:
                added += int(self.add_whitelist(word))
            else:
                added += int(self.add_word(category, word))
        return added

    def import_xlsx(self, category: str, path: Path, first_column_only: bool = False) -> int:
        workbook = load_workbook(path, data_only=True, read_only=True)
        added = 0
        header_tokens = {"机构名", "人名", "其他敏感词", "敏感词", "白名单", "词语", "名称", "词条"}
        try:
            for sheet in workbook.worksheets:
                for row_index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                    values = list(row)
                    if first_column_only:
                        values = values[:1]
                    for col_index, value in enumerate(values):
                        if value is None:
                            continue
                        word = str(value).strip()
                        if not word:
                            continue
                        if row_index == 1 and word in header_tokens:
                            continue
                        if category == "白名单":
                            added += int(self.add_whitelist(word))
                        else:
                            added += int(self.add_word(category, word))
        finally:
            workbook.close()
        return added


def _unique_keep_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
