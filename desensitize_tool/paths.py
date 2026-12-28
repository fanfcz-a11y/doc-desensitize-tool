"""程序目录与配置持久化路径。"""

from __future__ import annotations

import os
import sys
from pathlib import Path


DATA_DIR_NAME = "配置数据"
FALLBACK_APP_DIR_NAME = "文稿脱敏与还原工具"


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _can_write(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def fallback_data_root() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / FALLBACK_APP_DIR_NAME
    return Path.home() / f".{FALLBACK_APP_DIR_NAME}"


def data_dir() -> Path:
    preferred = app_dir() / DATA_DIR_NAME
    if _can_write(preferred):
        return preferred
    fallback = fallback_data_root() / DATA_DIR_NAME
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def unique_output_path(desired: Path, source: Path | None = None) -> Path:
    """生成不覆盖已有文件、且绝不等于源文件的输出路径。"""
    desired = Path(desired)
    source_resolved = Path(source).resolve() if source else None

    def conflicts(path: Path) -> bool:
        if path.exists():
            return True
        if source_resolved is not None and path.resolve() == source_resolved:
            return True
        return False

    if not conflicts(desired):
        return desired

    stem = desired.stem
    suffix = desired.suffix
    parent = desired.parent
    index = 2
    while True:
        candidate = parent / f"{stem}_{index}{suffix}"
        if not conflicts(candidate):
            return candidate
        index += 1
