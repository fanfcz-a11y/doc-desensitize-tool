# 文稿脱敏与还原工具

Windows 纯离线桌面工具，面向日常办公：先把 Word、Excel 或纯文本里的敏感信息换成统一占位符，再把文稿交给外部 AI 润色或分析，最后用本地映射表一键还原并核对。

当前版本：**v1.0.0**

## 主要特点

- 纯本地运行，不联网、不调用云端接口、不加载大模型
- 支持 `.docx`、`.xlsx` 和直接粘贴纯文本
- 脱敏、还原都另存为新文件，绝不覆盖原文
- 同一敏感项全文使用同一个占位符，例如 `【机构_01】`、`【金额_01】`
- 提供扫描预览、人工勾选、临时补词、映射表导出、还原核对
- 词表和白名单保存在程序目录，下次打开可继续使用

## 普通用户怎么用

1. 打开 GitHub Release，下载 `文稿脱敏与还原工具-v1.0.0-win-x64-绿色版.zip`
2. 解压到任意文件夹
3. 双击 `文稿脱敏与还原工具.exe`
4. 按 `docs/使用说明.md` 完成：脱敏 → 发给 AI → 还原核对

Windows 11 ARM64 电脑：如果 Release 提供了 `win-arm64` 压缩包，请优先使用；否则也可运行 x64 绿色版（系统兼容运行）。

## 开发与自测

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python run_app.py
```

Windows 打包：

```powershell
pwsh packaging/build_windows.ps1 -Version 1.0.0 -Arch x64
```

## 技术说明

- 语言与界面：Python 3.12 + tkinter，Windows 下启用高 DPI 感知，中文使用微软雅黑
- 文档处理：`python-docx`、`openpyxl`
- 打包：PyInstaller 绿色目录版，解压即用
- 配置目录：优先写在程序同目录的 `配置数据`；若该目录不可写，则回退到 `%LOCALAPPDATA%\文稿脱敏与还原工具`

## 仓库结构

- `desensitize_tool/`：核心引擎、Word/Excel 处理与中文界面
- `tests/`：虚构样例与闭环自动化测试
- `docs/使用说明.md`：给非技术用户的逐步说明
- `.github/workflows/`：CI 测试打包与 Release 发布
