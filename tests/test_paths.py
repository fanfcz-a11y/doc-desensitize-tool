from pathlib import Path

from desensitize_tool.paths import unique_output_path


def test_unique_output_path_never_overwrites(tmp_path: Path):
    source = tmp_path / "原文.docx"
    source.write_text("src", encoding="utf-8")
    desired = tmp_path / "原文.docx"
    first = unique_output_path(desired, source)
    assert first != source
    first.write_text("out", encoding="utf-8")
    second = unique_output_path(desired, source)
    assert second != first
    assert second != source
