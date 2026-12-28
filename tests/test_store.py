from pathlib import Path

from openpyxl import Workbook

from desensitize_tool.store import WordStore


def test_dictionary_and_whitelist_persist(tmp_path: Path):
    store = WordStore(tmp_path)
    assert store.add_word("机构名", "华清示范银行四川省分行")
    assert store.add_word("人名", "张明远")
    assert store.add_word("其他敏感词", "青城专项资金池")
    assert store.add_whitelist("内部参阅")
    store.save()

    reloaded = WordStore(tmp_path)
    assert "华清示范银行四川省分行" in reloaded.dictionaries["机构名"]
    assert "张明远" in reloaded.dictionaries["人名"]
    assert "青城专项资金池" in reloaded.dictionaries["其他敏感词"]
    assert "内部参阅" in reloaded.whitelist

    reloaded.remove_word("人名", "张明远")
    reloaded.remove_whitelist("内部参阅")
    again = WordStore(tmp_path)
    assert "张明远" not in again.dictionaries["人名"]
    assert "内部参阅" not in again.whitelist


def test_import_txt_and_xlsx(tmp_path: Path):
    store = WordStore(tmp_path / "store")
    txt = tmp_path / "orgs.txt"
    txt.write_text("华清示范银行\n# 注释行\n华清示范银行四川省分行\n", encoding="utf-8")
    assert store.import_txt("机构名", txt) == 2

    xlsx = tmp_path / "names.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet["A1"] = "人名"
    sheet["B1"] = "备注"
    sheet["A2"] = "张明远"
    sheet["B2"] = "李秋白"
    sheet["A3"] = "王澄川"
    workbook.save(xlsx)

    added_multi = store.import_xlsx("人名", xlsx, first_column_only=False)
    assert added_multi >= 3
    assert "张明远" in store.dictionaries["人名"]
    assert "李秋白" in store.dictionaries["人名"]

    store2 = WordStore(tmp_path / "store2")
    added_first = store2.import_xlsx("人名", xlsx, first_column_only=True)
    assert added_first == 2
    assert "李秋白" not in store2.dictionaries["人名"]

    whitelist_txt = tmp_path / "white.txt"
    whitelist_txt.write_text("内部参阅\n不得外传\n", encoding="utf-8")
    assert store.import_txt("白名单", whitelist_txt) == 2
    reloaded = WordStore(tmp_path / "store")
    assert "内部参阅" in reloaded.whitelist
