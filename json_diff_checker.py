"""JSON Diff Checker — Compare two JSON inputs with color-coded side-by-side results."""

import json
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import filedialog, messagebox
from typing import Any


@dataclass
class DiffResult:
    added: list = field(default_factory=list)       # (path, value)
    removed: list = field(default_factory=list)     # (path, value)
    changed: list = field(default_factory=list)     # (path, old_val, new_val)
    unchanged: list = field(default_factory=list)   # (path, value)

    def merge(self, other: "DiffResult") -> "DiffResult":
        return DiffResult(
            added=self.added + other.added,
            removed=self.removed + other.removed,
            changed=self.changed + other.changed,
            unchanged=self.unchanged + other.unchanged,
        )

    def diff_count(self) -> int:
        return len(self.added) + len(self.removed) + len(self.changed)


def deep_diff(obj1: Any, obj2: Any, path: str = "root") -> DiffResult:
    """Recursively compare two JSON-compatible objects, order-independently."""
    result = DiffResult()

    if type(obj1) != type(obj2):
        result.changed.append((path, obj1, obj2))
        return result

    if isinstance(obj1, dict):
        keys1 = set(obj1.keys())
        keys2 = set(obj2.keys())
        for key in keys1 - keys2:
            result.removed.append((f"{path}.{key}", obj1[key]))
        for key in keys2 - keys1:
            result.added.append((f"{path}.{key}", obj2[key]))
        for key in keys1 & keys2:
            child = deep_diff(obj1[key], obj2[key], f"{path}.{key}")
            result = result.merge(child)

    elif isinstance(obj1, list):
        result = _diff_lists(obj1, obj2, path)

    else:
        if obj1 == obj2:
            result.unchanged.append((path, obj1))
        else:
            result.changed.append((path, obj1, obj2))

    return result


def _diff_lists(list1: list, list2: list, path: str) -> DiffResult:
    """Order-independent list comparison."""
    # Primitive lists: set-based comparison
    if all(isinstance(x, (str, int, float, bool, type(None))) for x in list1 + list2):
        return _diff_primitive_lists(list1, list2, path)

    # Object/mixed lists: greedy best-match
    return _diff_object_lists(list1, list2, path)


def _diff_primitive_lists(list1: list, list2: list, path: str) -> DiffResult:
    result = DiffResult()
    # Use counters for duplicates
    from collections import Counter
    c1 = Counter(json.dumps(v, sort_keys=True) for v in list1)
    c2 = Counter(json.dumps(v, sort_keys=True) for v in list2)
    all_keys = set(c1.keys()) | set(c2.keys())
    for key in all_keys:
        val = json.loads(key)
        common = min(c1.get(key, 0), c2.get(key, 0))
        for _ in range(common):
            result.unchanged.append((f"{path}[]", val))
        for _ in range(c1.get(key, 0) - common):
            result.removed.append((f"{path}[]", val))
        for _ in range(c2.get(key, 0) - common):
            result.added.append((f"{path}[]", val))
    return result


def _diff_object_lists(list1: list, list2: list, path: str) -> DiffResult:
    result = DiffResult()
    used2 = set()

    for i, item1 in enumerate(list1):
        best_j = None
        best_diff = None
        best_count = float("inf")
        for j, item2 in enumerate(list2):
            if j in used2:
                continue
            d = deep_diff(item1, item2, f"{path}[{i}]")
            if d.diff_count() < best_count:
                best_count = d.diff_count()
                best_diff = d
                best_j = j
                if best_count == 0:
                    break
        if best_j is not None and best_count < _total_leaf_count(item1):
            used2.add(best_j)
            result = result.merge(best_diff)
        else:
            result.removed.append((f"{path}[{i}]", item1))

    for j, item2 in enumerate(list2):
        if j not in used2:
            result.added.append((f"{path}[{j}]", item2))

    return result


def _total_leaf_count(obj: Any) -> int:
    """Count total leaf nodes for match threshold."""
    if isinstance(obj, dict):
        return max(1, sum(_total_leaf_count(v) for v in obj.values()))
    if isinstance(obj, list):
        return max(1, sum(_total_leaf_count(v) for v in obj))
    return 1


# ── UI ────────────────────────────────────────────────────────────────────────


class JsonDiffApp:
    BG_UNCHANGED = "#e6ffe6"
    BG_CHANGED = "#ffe6e6"
    BG_ADDED = "#ffffcc"
    BG_REMOVED = "#ffffcc"

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("JSON Diff Checker")
        root.geometry("1200x800")
        root.minsize(900, 600)

        self._build_input_panel()
        self._build_results_panel()

    # ── Input Panel ───────────────────────────────────────────────────────

    def _build_input_panel(self):
        top = tk.Frame(self.root)
        top.pack(fill=tk.X, padx=8, pady=(8, 0))

        tk.Label(top, text="JSON Diff Checker", font=("TkDefaultFont", 14, "bold")).pack(side=tk.LEFT)
        tk.Button(top, text="Compare", command=self._on_compare, padx=16).pack(side=tk.RIGHT)

        input_frame = tk.Frame(self.root)
        input_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)
        input_frame.columnconfigure(0, weight=1)
        input_frame.columnconfigure(1, weight=1)

        self.text1 = self._make_input_column(input_frame, "Input 1", 0)
        self.text2 = self._make_input_column(input_frame, "Input 2", 1)

    def _make_input_column(self, parent: tk.Frame, label: str, col: int) -> tk.Text:
        frame = tk.LabelFrame(parent, text=label)
        frame.grid(row=0, column=col, sticky="nsew", padx=4, pady=4)
        parent.rowconfigure(0, weight=1)

        btn = tk.Button(frame, text="Load File", command=lambda: self._load_file(text))
        btn.pack(anchor="w", padx=4, pady=2)

        text = tk.Text(frame, wrap=tk.NONE, width=50, height=12)
        sy = tk.Scrollbar(frame, orient=tk.VERTICAL, command=text.yview)
        sx = tk.Scrollbar(frame, orient=tk.HORIZONTAL, command=text.xview)
        text.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sy.pack(side=tk.RIGHT, fill=tk.Y)
        sx.pack(side=tk.BOTTOM, fill=tk.X)
        text.pack(fill=tk.BOTH, expand=True, padx=4, pady=2)
        return text

    def _load_file(self, text_widget: tk.Text):
        path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            text_widget.delete("1.0", tk.END)
            text_widget.insert("1.0", content)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load file:\n{e}")

    # ── Results Panel ─────────────────────────────────────────────────────

    def _build_results_panel(self):
        self.results_frame = tk.LabelFrame(self.root, text="Results")
        self.results_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self.results_frame.columnconfigure(0, weight=3)
        self.results_frame.columnconfigure(1, weight=2)
        self.results_frame.rowconfigure(0, weight=1)

        # Side-by-side view
        sbs_frame = tk.LabelFrame(self.results_frame, text="Side-by-Side")
        sbs_frame.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        sbs_frame.columnconfigure(0, weight=1)
        sbs_frame.columnconfigure(1, weight=1)
        sbs_frame.rowconfigure(0, weight=1)

        self.res_left = self._make_result_text(sbs_frame, 0)
        self.res_right = self._make_result_text(sbs_frame, 1)

        # Sync scrolling
        self._sync_scroll(self.res_left, self.res_right)

        # Summary view
        sum_frame = tk.LabelFrame(self.results_frame, text="Diff Summary")
        sum_frame.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)

        self.summary_text = tk.Text(sum_frame, wrap=tk.WORD, state=tk.DISABLED)
        sy = tk.Scrollbar(sum_frame, orient=tk.VERTICAL, command=self.summary_text.yview)
        self.summary_text.configure(yscrollcommand=sy.set)
        sy.pack(side=tk.RIGHT, fill=tk.Y)
        self.summary_text.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        for tag, color in [("added", self.BG_ADDED), ("removed", self.BG_REMOVED),
                           ("changed", self.BG_CHANGED), ("header", None)]:
            opts = {"font": ("TkDefaultFont", 10, "bold")} if tag == "header" else {"background": color}
            self.summary_text.tag_configure(tag, **opts)

    def _make_result_text(self, parent: tk.Frame, col: int) -> tk.Text:
        text = tk.Text(parent, wrap=tk.NONE, state=tk.DISABLED)
        text.grid(row=0, column=col, sticky="nsew", padx=2, pady=2)

        for tag, color in [("unchanged", self.BG_UNCHANGED), ("changed", self.BG_CHANGED),
                           ("added", self.BG_ADDED), ("removed", self.BG_REMOVED)]:
            text.tag_configure(tag, background=color)
        return text

    def _sync_scroll(self, t1: tk.Text, t2: tk.Text):
        def on_scroll(*args):
            t1.yview(*args)
            t2.yview(*args)

        sb = tk.Scrollbar(t1.master, orient=tk.VERTICAL, command=on_scroll)
        sb.grid(row=0, column=2, sticky="ns")

        self._syncing = False

        def sync_from_t1(*a):
            if not self._syncing:
                self._syncing = True
                sb.set(*a)
                t2.yview_moveto(a[0])
                self._syncing = False

        def sync_from_t2(*a):
            if not self._syncing:
                self._syncing = True
                sb.set(*a)
                t1.yview_moveto(a[0])
                self._syncing = False

        t1.configure(yscrollcommand=sync_from_t1)
        t2.configure(yscrollcommand=sync_from_t2)

    # ── Compare Logic ─────────────────────────────────────────────────────

    def _on_compare(self):
        raw1 = self.text1.get("1.0", tk.END).strip()
        raw2 = self.text2.get("1.0", tk.END).strip()

        if not raw1 or not raw2:
            messagebox.showwarning("Empty Input", "Please provide JSON in both input fields.")
            return

        try:
            obj1 = json.loads(raw1)
        except json.JSONDecodeError as e:
            messagebox.showerror("Invalid JSON", f"Input 1 has invalid JSON:\n{e}")
            return

        try:
            obj2 = json.loads(raw2)
        except json.JSONDecodeError as e:
            messagebox.showerror("Invalid JSON", f"Input 2 has invalid JSON:\n{e}")
            return

        diff = deep_diff(obj1, obj2)
        self._render_side_by_side(obj1, obj2, diff)
        self._render_summary(diff)

    # ── Rendering ─────────────────────────────────────────────────────────

    def _render_side_by_side(self, obj1: Any, obj2: Any, diff: DiffResult):
        """Render pretty-printed JSON with per-line color tags."""
        changed_paths = {p for p, _, _ in diff.changed}
        added_paths = {p for p, _ in diff.added}
        removed_paths = {p for p, _ in diff.removed}

        lines1 = json.dumps(obj1, indent=2, sort_keys=True).splitlines()
        lines2 = json.dumps(obj2, indent=2, sort_keys=True).splitlines()

        # Build path map for each line
        tags1 = self._compute_line_tags(obj1, lines1, changed_paths, removed_paths, added_paths, side="left")
        tags2 = self._compute_line_tags(obj2, lines2, changed_paths, added_paths, removed_paths, side="right")

        # Pad to equal length
        max_len = max(len(lines1), len(lines2))
        lines1 += [""] * (max_len - len(lines1))
        lines2 += [""] * (max_len - len(lines2))
        tags1 += ["unchanged"] * (max_len - len(tags1))
        tags2 += ["unchanged"] * (max_len - len(tags2))

        self._fill_text(self.res_left, lines1, tags1)
        self._fill_text(self.res_right, lines2, tags2)

    def _compute_line_tags(self, obj: Any, lines: list, changed: set, missing: set,
                           extra: set, side: str) -> list:
        """Map each pretty-printed line to a diff tag by tracking the JSON path."""
        tags = []
        path_stack = ["root"]
        key_stack: list[str | None] = []  # pending key from "key": on previous/current line

        for line in lines:
            stripped = line.strip().rstrip(",")
            tag = "unchanged"

            current_path = ".".join(path_stack)

            # Detect key: value lines
            if ":" in stripped and stripped.startswith('"'):
                colon_idx = stripped.index(":")
                key = stripped[1:colon_idx - 1]
                kpath = f"{current_path}.{key}"
                value_part = stripped[colon_idx + 1:].strip()

                if value_part in ("{", "["):
                    # Container start — push onto stack
                    path_stack.append(key)
                    key_stack.append(None)
                    kpath_check = f"{current_path}.{key}"
                else:
                    kpath_check = kpath

                if kpath_check in changed:
                    tag = "changed"
                elif kpath_check in missing:
                    tag = "removed" if side == "left" else "added"
                elif kpath_check in extra:
                    tag = "added" if side == "left" else "removed"

            elif stripped in ("}", "]", "},", "],"):
                if len(path_stack) > 1:
                    path_stack.pop()
                    if key_stack:
                        key_stack.pop()

            tags.append(tag)
        return tags

    def _fill_text(self, widget: tk.Text, lines: list, tags: list):
        widget.configure(state=tk.NORMAL)
        widget.delete("1.0", tk.END)
        for i, (line, tag) in enumerate(zip(lines, tags)):
            if i > 0:
                widget.insert(tk.END, "\n")
            start = widget.index(tk.END + "-1c")
            widget.insert(tk.END, line)
            end = widget.index(tk.END + "-1c")
            widget.tag_add(tag, start, end)
        widget.configure(state=tk.DISABLED)

    def _render_summary(self, diff: DiffResult):
        self.summary_text.configure(state=tk.NORMAL)
        self.summary_text.delete("1.0", tk.END)

        if diff.diff_count() == 0:
            self.summary_text.insert(tk.END, "No differences found!\n", "header")
            self.summary_text.configure(state=tk.DISABLED)
            return

        total = diff.diff_count()
        self.summary_text.insert(tk.END, f"Found {total} difference(s):\n\n", "header")

        if diff.added:
            self.summary_text.insert(tk.END, f"Added ({len(diff.added)}):\n", "header")
            for path, val in diff.added:
                preview = _short(val)
                self.summary_text.insert(tk.END, f"  + {path}: {preview}\n", "added")
            self.summary_text.insert(tk.END, "\n")

        if diff.removed:
            self.summary_text.insert(tk.END, f"Removed ({len(diff.removed)}):\n", "header")
            for path, val in diff.removed:
                preview = _short(val)
                self.summary_text.insert(tk.END, f"  - {path}: {preview}\n", "removed")
            self.summary_text.insert(tk.END, "\n")

        if diff.changed:
            self.summary_text.insert(tk.END, f"Changed ({len(diff.changed)}):\n", "header")
            for path, old, new in diff.changed:
                self.summary_text.insert(tk.END, f"  ~ {path}:\n", "changed")
                self.summary_text.insert(tk.END, f"      {_short(old)} → {_short(new)}\n", "changed")

        self.summary_text.configure(state=tk.DISABLED)


def _short(val: Any, max_len: int = 80) -> str:
    """Short string representation of a value."""
    s = json.dumps(val, sort_keys=True)
    if len(s) > max_len:
        return s[:max_len - 3] + "..."
    return s


def main():
    root = tk.Tk()
    JsonDiffApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
