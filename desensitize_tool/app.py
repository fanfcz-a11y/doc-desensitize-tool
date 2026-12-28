"""中文桌面界面。"""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from desensitize_tool import APP_NAME, __version__
from desensitize_tool.constants import (
    AI_KEEP_PLACEHOLDER_PROMPT,
    CATEGORY_ORG,
    CATEGORY_OTHER,
    CATEGORY_PERSON,
    DEFAULT_RULE_FLAGS,
    DICT_CATEGORIES,
)
from desensitize_tool.engine import ScanHit, ScanOptions
from desensitize_tool.mapping import load_mapping, save_mapping
from desensitize_tool.paths import data_dir, unique_output_path
from desensitize_tool.pipeline import desensitize_source, detect_kind, restore_source, scan_source
from desensitize_tool.store import WordStore


RULE_LABELS = (
    ("amount", "金额"),
    ("percent", "百分比"),
    ("id_card", "身份证号"),
    ("phone", "手机号"),
    ("bank_card", "银行卡号"),
    ("email", "邮箱"),
    ("number", "具体数值（默认关闭）"),
    ("date", "日期（默认关闭）"),
    ("suffix_candidates", "机构后缀候选扫描"),
)


def enable_windows_dpi() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class DesensitizeApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME}  v{__version__}")
        self.geometry("1180x760")
        self.minsize(980, 640)
        self.store = WordStore()
        self.scan_hits: list[ScanHit] = []
        self.current_kind = "text"
        self.current_path: Path | None = None
        self.last_mapping_payload: dict | None = None
        self.last_mapping_path: Path | None = None
        self.rule_vars = {key: tk.BooleanVar(value=DEFAULT_RULE_FLAGS[key]) for key, _ in RULE_LABELS}
        self._build_style()
        self._build_ui()

    def _build_style(self) -> None:
        self.option_add("*Font", ("Microsoft YaHei UI", 10))
        style = ttk.Style(self)
        if sys.platform == "win32":
            try:
                style.theme_use("vista")
            except tk.TclError:
                pass
        style.configure("TNotebook.Tab", padding=(16, 8))
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 14, "bold"))
        style.configure("Hint.TLabel", foreground="#444444")

    def _build_ui(self) -> None:
        header = ttk.Frame(self, padding=(16, 12, 16, 4))
        header.pack(fill="x")
        ttk.Label(header, text=APP_NAME, style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="纯本地离线运行。脱敏和还原都会另存为新文件，不会覆盖原文。配置保存在："
            + str(data_dir()),
            style="Hint.TLabel",
            wraplength=1100,
        ).pack(anchor="w", pady=(4, 0))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=12, pady=8)
        self.tab_mask = ttk.Frame(notebook, padding=10)
        self.tab_restore = ttk.Frame(notebook, padding=10)
        self.tab_dict = ttk.Frame(notebook, padding=10)
        notebook.add(self.tab_mask, text="脱敏")
        notebook.add(self.tab_restore, text="还原")
        notebook.add(self.tab_dict, text="词表与白名单")
        self._build_mask_tab()
        self._build_restore_tab()
        self._build_dict_tab()

    def _build_mask_tab(self) -> None:
        top = ttk.LabelFrame(self.tab_mask, text="1. 选择文稿", padding=8)
        top.pack(fill="x")
        self.mask_path_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.mask_path_var).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Button(top, text="打开 Word / Excel", command=self._choose_mask_file).pack(side="left", padx=4)
        ttk.Button(top, text="改为使用下方粘贴文本", command=self._use_pasted_text).pack(side="left", padx=4)

        paste_frame = ttk.LabelFrame(self.tab_mask, text="或直接粘贴纯文本", padding=8)
        paste_frame.pack(fill="x", pady=(8, 0))
        self.mask_text = tk.Text(paste_frame, height=6, wrap="word")
        self.mask_text.pack(fill="x")

        rule_frame = ttk.LabelFrame(self.tab_mask, text="2. 勾选脱敏规则（具体数值和日期默认不勾选，避免误伤）", padding=8)
        rule_frame.pack(fill="x", pady=(8, 0))
        for index, (key, label) in enumerate(RULE_LABELS):
            ttk.Checkbutton(rule_frame, text=label, variable=self.rule_vars[key]).grid(
                row=index // 5, column=index % 5, sticky="w", padx=8, pady=2
            )

        action = ttk.Frame(self.tab_mask)
        action.pack(fill="x", pady=8)
        ttk.Button(action, text="扫描预览", command=self._scan_preview).pack(side="left")
        ttk.Button(action, text="全选", command=lambda: self._set_all_hits(True)).pack(side="left", padx=6)
        ttk.Button(action, text="反选", command=self._invert_hits).pack(side="left")
        ttk.Button(action, text="确认并执行脱敏", command=self._run_desensitize).pack(side="left", padx=12)
        ttk.Button(action, text="复制防改写提示词", command=self._copy_prompt).pack(side="left")

        manual = ttk.Frame(self.tab_mask)
        manual.pack(fill="x")
        ttk.Label(manual, text="临时补加漏词：").pack(side="left")
        self.manual_word_var = tk.StringVar()
        ttk.Entry(manual, textvariable=self.manual_word_var, width=28).pack(side="left", padx=4)
        self.manual_category_var = tk.StringVar(value=CATEGORY_OTHER)
        ttk.Combobox(
            manual,
            textvariable=self.manual_category_var,
            values=list(DICT_CATEGORIES),
            width=12,
            state="readonly",
        ).pack(side="left")
        ttk.Button(manual, text="加入本次并刷新预览", command=self._add_manual_word).pack(side="left", padx=6)
        self.manual_words: list[tuple[str, str]] = []

        preview = ttk.LabelFrame(self.tab_mask, text="3. 扫描预览（可取消误判后再脱敏）", padding=8)
        preview.pack(fill="both", expand=True, pady=(8, 0))
        columns = ("selected", "category", "original", "placeholder", "count", "source", "context")
        self.hit_tree = ttk.Treeview(preview, columns=columns, show="headings", height=10)
        headings = {
            "selected": "选用",
            "category": "类别",
            "original": "原文",
            "placeholder": "建议占位符",
            "count": "次数",
            "source": "来源",
            "context": "上下文",
        }
        widths = {"selected": 50, "category": 90, "original": 180, "placeholder": 110, "count": 50, "source": 110, "context": 360}
        for key in columns:
            self.hit_tree.heading(key, text=headings[key])
            self.hit_tree.column(key, width=widths[key], anchor="w")
        self.hit_tree.pack(fill="both", expand=True)
        self.hit_tree.bind("<Button-1>", self._toggle_hit)

        result = ttk.LabelFrame(self.tab_mask, text="4. 脱敏结果", padding=8)
        result.pack(fill="both", expand=True, pady=(8, 0))
        self.mask_result = tk.Text(result, height=6, wrap="word")
        self.mask_result.pack(fill="both", expand=True)

    def _build_restore_tab(self) -> None:
        map_frame = ttk.LabelFrame(self.tab_restore, text="1. 加载本地映射表（请勿外传）", padding=8)
        map_frame.pack(fill="x")
        self.mapping_path_var = tk.StringVar()
        ttk.Entry(map_frame, textvariable=self.mapping_path_var).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Button(map_frame, text="选择映射表 JSON", command=self._choose_mapping).pack(side="left")

        file_frame = ttk.LabelFrame(self.tab_restore, text="2. 导入 AI 处理后的 Word / Excel，或在下方粘贴纯文本", padding=8)
        file_frame.pack(fill="x", pady=(8, 0))
        self.restore_path_var = tk.StringVar()
        ttk.Entry(file_frame, textvariable=self.restore_path_var).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Button(file_frame, text="打开文件", command=self._choose_restore_file).pack(side="left")

        paste = ttk.LabelFrame(self.tab_restore, text="粘贴 AI 润色后的纯文本", padding=8)
        paste.pack(fill="both", expand=True, pady=(8, 0))
        self.restore_text = tk.Text(paste, height=8, wrap="word")
        self.restore_text.pack(fill="both", expand=True)

        action = ttk.Frame(self.tab_restore)
        action.pack(fill="x", pady=8)
        ttk.Button(action, text="一键还原", command=self._run_restore).pack(side="left")
        ttk.Button(action, text="复制还原结果", command=self._copy_restore_result).pack(side="left", padx=8)

        result = ttk.LabelFrame(self.tab_restore, text="3. 还原结果与核对清单", padding=8)
        result.pack(fill="both", expand=True)
        self.restore_result = tk.Text(result, height=10, wrap="word")
        self.restore_result.pack(fill="both", expand=True)

    def _build_dict_tab(self) -> None:
        notebook = ttk.Notebook(self.tab_dict)
        notebook.pack(fill="both", expand=True)
        self.dict_lists: dict[str, tk.Listbox] = {}
        for category in list(DICT_CATEGORIES) + ["白名单"]:
            frame = ttk.Frame(notebook, padding=8)
            notebook.add(frame, text=category)
            listbox = tk.Listbox(frame, height=18)
            listbox.pack(side="left", fill="both", expand=True)
            self.dict_lists[category] = listbox
            side = ttk.Frame(frame)
            side.pack(side="left", fill="y", padx=10)
            entry_var = tk.StringVar()
            ttk.Entry(side, textvariable=entry_var, width=28).pack(anchor="w")
            ttk.Button(side, text="添加", command=lambda c=category, v=entry_var: self._dict_add(c, v)).pack(
                fill="x", pady=4
            )
            ttk.Button(side, text="删除所选", command=lambda c=category: self._dict_remove(c)).pack(fill="x", pady=4)
            ttk.Button(side, text="从 TXT 导入", command=lambda c=category: self._dict_import_txt(c)).pack(
                fill="x", pady=4
            )
            ttk.Button(side, text="从 Excel 导入（多列）", command=lambda c=category: self._dict_import_xlsx(c, False)).pack(
                fill="x", pady=4
            )
            ttk.Button(side, text="从 Excel 导入（仅首列）", command=lambda c=category: self._dict_import_xlsx(c, True)).pack(
                fill="x", pady=4
            )
        self._refresh_dict_lists()
        hint = (
            "说明：内置白名单已保护年份（如 2026年）、条款序号（如 第一、二、）和常见文号。"
            "自定义白名单会一并本地保存，下次启动自动加载。"
        )
        ttk.Label(self.tab_dict, text=hint, style="Hint.TLabel", wraplength=1080).pack(anchor="w", pady=8)

    def _refresh_dict_lists(self) -> None:
        for category, listbox in self.dict_lists.items():
            listbox.delete(0, "end")
            words = self.store.whitelist if category == "白名单" else self.store.dictionaries.get(category, [])
            for word in words:
                listbox.insert("end", word)

    def _dict_add(self, category: str, var: tk.StringVar) -> None:
        word = var.get().strip()
        if not word:
            return
        if category == "白名单":
            self.store.add_whitelist(word)
        else:
            self.store.add_word(category, word)
        var.set("")
        self._refresh_dict_lists()

    def _dict_remove(self, category: str) -> None:
        listbox = self.dict_lists[category]
        selection = listbox.curselection()
        if not selection:
            return
        word = listbox.get(selection[0])
        if category == "白名单":
            self.store.remove_whitelist(word)
        else:
            self.store.remove_word(category, word)
        self._refresh_dict_lists()

    def _dict_import_txt(self, category: str) -> None:
        path = filedialog.askopenfilename(title="选择 TXT 词表", filetypes=[("文本文件", "*.txt"), ("全部文件", "*.*")])
        if not path:
            return
        added = self.store.import_txt(category, Path(path))
        self._refresh_dict_lists()
        messagebox.showinfo("导入完成", f"新增 {added} 条。")

    def _dict_import_xlsx(self, category: str, first_column_only: bool) -> None:
        path = filedialog.askopenfilename(title="选择 Excel 词表", filetypes=[("Excel 文件", "*.xlsx")])
        if not path:
            return
        added = self.store.import_xlsx(category, Path(path), first_column_only=first_column_only)
        self._refresh_dict_lists()
        messagebox.showinfo("导入完成", f"新增 {added} 条。")

    def _choose_mask_file(self) -> None:
        path = filedialog.askopenfilename(
            title="选择要脱敏的文件",
            filetypes=[("Word / Excel", "*.docx *.xlsx"), ("Word", "*.docx"), ("Excel", "*.xlsx")],
        )
        if path:
            self.mask_path_var.set(path)
            self.current_path = Path(path)
            self.current_kind = detect_kind(self.current_path)

    def _use_pasted_text(self) -> None:
        self.mask_path_var.set("")
        self.current_path = None
        self.current_kind = "text"

    def _current_options(self) -> ScanOptions:
        flags = {key: var.get() for key, var in self.rule_vars.items()}
        return ScanOptions(
            flags=flags,
            dictionaries=self.store.all_dict_entries(),
            whitelist=list(self.store.whitelist),
            extra_words=list(self.manual_words),
        )

    def _resolve_mask_source(self) -> tuple[str, Path | None, str | None]:
        path_text = self.mask_path_var.get().strip()
        pasted = self.mask_text.get("1.0", "end-1c")
        if path_text:
            path = Path(path_text)
            return detect_kind(path), path, None
        if pasted.strip():
            return "text", None, pasted
        raise ValueError("请先选择 Word / Excel 文件，或粘贴纯文本。")

    def _scan_preview(self) -> None:
        try:
            kind, path, pasted = self._resolve_mask_source()
            hits, formula_report = scan_source(kind=kind, path=path, pasted_text=pasted, options=self._current_options())
        except Exception as exc:
            messagebox.showerror("扫描失败", str(exc))
            return
        self.current_kind = kind
        self.current_path = path
        self.scan_hits = hits
        self._render_hits()
        note = f"共扫描到 {len(hits)} 项。"
        if formula_report:
            note += " " + formula_report.summary().splitlines()[0]
        self.mask_result.delete("1.0", "end")
        self.mask_result.insert("1.0", note + "\n请核对预览列表，取消误判后再执行脱敏。")

    def _render_hits(self) -> None:
        self.hit_tree.delete(*self.hit_tree.get_children())
        for index, hit in enumerate(self.scan_hits):
            self.hit_tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    "☑" if hit.selected else "☐",
                    hit.category,
                    hit.original,
                    hit.placeholder,
                    hit.count,
                    hit.source,
                    " | ".join(hit.contexts),
                ),
            )

    def _toggle_hit(self, event) -> None:
        item = self.hit_tree.identify_row(event.y)
        column = self.hit_tree.identify_column(event.x)
        if not item or column != "#1":
            return
        index = int(item)
        self.scan_hits[index].selected = not self.scan_hits[index].selected
        self._render_hits()

    def _set_all_hits(self, selected: bool) -> None:
        for hit in self.scan_hits:
            hit.selected = selected
        self._render_hits()

    def _invert_hits(self) -> None:
        for hit in self.scan_hits:
            hit.selected = not hit.selected
        self._render_hits()

    def _add_manual_word(self) -> None:
        word = self.manual_word_var.get().strip()
        category = self.manual_category_var.get()
        if not word:
            return
        self.manual_words.append((category, word))
        self.manual_word_var.set("")
        self._scan_preview()

    def _run_desensitize(self) -> None:
        if not self.scan_hits:
            self._scan_preview()
            if not self.scan_hits:
                return
        try:
            kind, path, pasted = self._resolve_mask_source()
            output_dir = path.parent if path else data_dir()
            result = desensitize_source(
                kind=kind,
                path=path,
                pasted_text=pasted,
                hits=self.scan_hits,
                output_dir=output_dir,
                mapping_dir=output_dir,
            )
        except Exception as exc:
            messagebox.showerror("脱敏失败", str(exc))
            return
        self.last_mapping_payload = result.mapping_payload
        self.last_mapping_path = result.mapping_path
        self.mask_result.delete("1.0", "end")
        lines = ["脱敏完成。原文件未被覆盖。"]
        if result.output_path:
            lines.append(f"新文件：{result.output_path}")
        if result.mapping_path:
            lines.append(f"映射表（勿外传）：{result.mapping_path}")
        lines.extend(result.extra_notes)
        lines.append("")
        lines.append("防改写提示词：")
        lines.append(AI_KEEP_PLACEHOLDER_PROMPT)
        if kind == "text":
            lines.append("")
            lines.append(result.preview_text)
        self.mask_result.insert("1.0", "\n".join(lines))
        if kind == "text" and result.mapping_payload:
            if messagebox.askyesno("保存映射表", "纯文本脱敏已完成。是否另外保存一份映射表 JSON？"):
                save_path = filedialog.asksaveasfilename(
                    title="保存映射表",
                    defaultextension=".json",
                    initialfile="纯文本_映射表_勿外传.json",
                    filetypes=[("JSON", "*.json")],
                )
                if save_path:
                    save_mapping(unique_output_path(Path(save_path)), result.mapping_payload)
        messagebox.showinfo("脱敏完成", "已另存为新文件，并导出本地映射表。请妥善保管映射表，不要发给外部 AI。")

    def _copy_prompt(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(AI_KEEP_PLACEHOLDER_PROMPT)
        messagebox.showinfo("已复制", "防改写提示词已复制到剪贴板。")

    def _choose_mapping(self) -> None:
        path = filedialog.askopenfilename(title="选择映射表", filetypes=[("JSON", "*.json")])
        if path:
            self.mapping_path_var.set(path)

    def _choose_restore_file(self) -> None:
        path = filedialog.askopenfilename(
            title="选择要还原的文件",
            filetypes=[("Word / Excel / 文本", "*.docx *.xlsx *.txt"), ("全部文件", "*.*")],
        )
        if path:
            self.restore_path_var.set(path)

    def _run_restore(self) -> None:
        mapping_path = self.mapping_path_var.get().strip()
        if not mapping_path:
            messagebox.showerror("缺少映射表", "请先加载脱敏时导出的映射表 JSON。")
            return
        try:
            mapping_payload = load_mapping(Path(mapping_path))
            path_text = self.restore_path_var.get().strip()
            pasted = self.restore_text.get("1.0", "end-1c")
            if path_text:
                path = Path(path_text)
                kind = detect_kind(path)
                result = restore_source(
                    kind=kind,
                    path=path,
                    pasted_text=None,
                    mapping_payload=mapping_payload,
                    output_dir=path.parent,
                )
            elif pasted.strip():
                result = restore_source(
                    kind="text",
                    path=None,
                    pasted_text=pasted,
                    mapping_payload=mapping_payload,
                    output_dir=data_dir(),
                )
            else:
                raise ValueError("请粘贴 AI 处理后的文本，或导入修改后的 Word / Excel。")
        except Exception as exc:
            messagebox.showerror("还原失败", str(exc))
            return
        self.restore_result.delete("1.0", "end")
        lines = ["还原完成。原文件未被覆盖。"]
        if result.output_path:
            lines.append(f"新文件：{result.output_path}")
        lines.extend(result.extra_notes)
        lines.append("")
        lines.append("【还原核对清单】")
        if result.restore_report:
            lines.extend(result.restore_report.summary_lines())
        lines.append("")
        lines.append(result.preview_text)
        self.restore_result.insert("1.0", "\n".join(lines))

    def _copy_restore_result(self) -> None:
        text = self.restore_result.get("1.0", "end-1c")
        self.clipboard_clear()
        self.clipboard_append(text)
        messagebox.showinfo("已复制", "还原结果已复制到剪贴板。")


def main() -> None:
    enable_windows_dpi()
    app = DesensitizeApp()
    app.mainloop()
