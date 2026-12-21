"""Wuthering Waves Rotation Forge. A local editor, capture window and export tool."""
import csv
from datetime import datetime
import os
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from listener import Listener, NAMES
from rotation import ROOT, TEAMS, load, windows
from studio import Workspace, calibrate, retime, timings
from schemes import KINDS, edit, move, rebuild, save_scheme
from dialogs import team_form, action_form, mapping_form, choice
from ui_kit import BG, PANEL, SURFACE, LINE, TEXT, DIM, MINT, GOLD, COLORS, TITLE, button, frame, label, tree, theme, font

ERRORS = (ValueError, OSError, csv.Error)


def storage():
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else ROOT
    folder = base / "RotationForgeData"
    try:
        folder.mkdir(exist_ok=True)
        import tempfile
        with tempfile.TemporaryFile(dir=folder):
            pass
    except OSError:
        folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "RotationForgeData"
        folder.mkdir(exist_ok=True)
    return folder


class Editor:
    def __init__(self, root, home):
        self.root, self.ws = root, Workspace(home)
        self.lastlog = self.last_export = None
        self.current = None
        self.capture = None
        self.scroll_job = self.drag = self.drop = None
        self.proposal = None
        theme(root)
        root.configure(bg=BG)
        root.title(TITLE + "  ·  1.1.0")
        root.geometry(f"{min(1190, root.winfo_screenwidth()-30)}x{min(805, root.winfo_screenheight()-90)}")
        root.minsize(1000, 660)
        if (ROOT / "forge.ico").exists():
            root.iconbitmap(default=str(ROOT / "forge.ico"))
        root.protocol("WM_DELETE_WINDOW", self.close)
        top = frame(root, BG)
        top.pack(fill="x", padx=23, pady=(15, 12))
        mark = tk.Canvas(top, width=43, height=40, highlightthickness=0, bg=BG)
        mark.pack(side="left", padx=(0, 9))
        for n, height in enumerate((6, 13, 22, 36, 21, 11, 17)):
            x = 4 + n*5
            mark.create_line(x, 20-height/2, x, 20+height/2, fill=MINT, width=3, capstyle="round")
        label(top, "Rotation Forge", 25, TEXT, True).pack(side="left")
        label(top, "1.1", 13, MINT, True).pack(side="left", padx=9, pady=(5, 0))
        self.export_button = button(top, "导出 TXT", self.export, True)
        self.export_button.pack(side="right")
        button(top, "导入日志校准", self.pick).pack(side="right", padx=9)
        button(top, "HID 输入测试", self.listen).pack(side="right")
        button(top, "导入方案", self.import_document).pack(side="right", padx=9)
        button(top, "保存方案", self.save_document).pack(side="right")
        strip = frame(root, BG)
        strip.pack(fill="x", padx=23, pady=(0, 10))
        self.picker = choice(strip, [], 25)
        self.picker.pack(side="left", padx=(0, 8))
        self.picker.bind("<<ComboboxSelected>>", lambda _: self.switch(self.keys[self.picker.current()]))
        self.new_button = button(strip, "＋ 新建", lambda: self.form("team", True), compact=True)
        self.new_button.pack(side="left")
        button(strip, "阵容与起手", lambda: self.form("team"), compact=True).pack(side="left", padx=6)
        button(strip, "按键映射", lambda: self.form("keys"), compact=True).pack(side="left")
        self.remove_plan = button(strip, "移除方案", self.forget, compact=True)
        self.remove_plan.pack(side="left", padx=6)
        self.mode = button(strip, "", self.toggle, compact=True)
        self.mode.pack(side="right")
        self.duration = label(strip, "", 15, TEXT, True)
        self.duration.pack(side="right", padx=10)
        self.track = tk.Canvas(root, bg=PANEL, highlightthickness=0, height=123)
        self.track.pack(fill="x", padx=23)
        self.track.bind("<Configure>", lambda _: self.timeline())
        self.track.bind("<Button-1>", self.hit)
        root.bind("<Configure>", self.resize)
        foot = frame(root, BG)
        foot.pack(side="bottom", fill="x", padx=23, pady=9)
        button(foot, "打开数据目录", self.open_home, compact=True).pack(side="right")
        self.last_button = button(foot, "校准最近记录", self.recent, compact=True)
        self.last_button.pack(side="right", padx=8)
        self.last_button.configure(state="disabled")
        self.notice = label(foot, "", 13, DIM)
        self.notice.pack(side="left", fill="x", expand=True)
        core = frame(root, BG)
        core.pack(fill="both", expand=True, padx=23, pady=(12, 0))
        right = frame(core, width=288)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)
        side = frame(right)
        side.pack(fill="both", expand=True, padx=16, pady=12)
        self.tag = label(side, "", 13, MINT, True)
        self.tag.pack(fill="x")
        self.desc = label(side, "", 18, TEXT, True, wraplength=255, justify="left")
        self.desc.pack(fill="x", pady=(5, 3))
        self.hint = label(side, "", 13, DIM, wraplength=255, justify="left", height=2)
        self.hint.pack(fill="x")
        self.hold = self.spin(side, "按压时长", 0, 10000)
        self.wait = self.spin(side, "释放后等待", 0, 30000)
        button(side, "应用时间    ↵", self.apply, True, True).pack(fill="x", pady=(9, 7))
        row = frame(side)
        row.pack(fill="x")
        self.back = button(row, "撤销", self.undo, compact=True)
        self.back.pack(side="left", fill="x", expand=True)
        button(row, "还原本行", self.restore_one, compact=True).pack(side="left", padx=5, fill="x", expand=True)
        self.reset_button = button(row, "还原模板", self.reset, compact=True)
        self.reset_button.pack(side="left", fill="x", expand=True)
        self.audit = button(side, "", self.show_windows, compact=True)
        self.audit.pack(fill="x", pady=(12, 5))
        label(side, "先在设备上按 Stop 停止输出。\nEsc 只停止本地记录。", 13, GOLD,
              justify="left").pack(fill="x", pady=(4, 0))
        pane = frame(core)
        pane.pack(fill="both", expand=True)
        tools = frame(pane)
        tools.pack(fill="x", pady=(5,6), padx=6)
        self.add_button = button(tools, "＋ 添加动作", lambda: self.form("action", True), True, True)
        self.add_button.pack(side="left")
        self.row_buttons = []
        for text, cmd in [("编辑", lambda: self.form("action")), ("删除", self.delete_row),
                          ("↑ 上移", lambda: self.shift(-1)), ("↓ 下移", lambda: self.shift(1))]:
            b = button(tools, text, cmd, compact=True)
            b.pack(side="left", padx=(6,0))
            self.row_buttons.append(b)
        label(tools, "按住行拖拽排序", 13, DIM).pack(side="right", padx=9)
        grid = frame(pane)
        grid.pack(fill="both", expand=True)
        self.table = tree(grid, [
            ("id", "编号", 54, "center", False), ("actor", "角色", 68, "center", False),
            ("label", "动作", 165, "w", True), ("key", "实际输入", 92, "center", False),
            ("start", "起点 ms", 82, "center", True), ("hold", "按压 ms", 74, "center", True),
            ("wait", "等待 ms", 74, "center", True)])
        self.table.bind("<<TreeviewSelect>>", self.selected)
        self.table.bind("<Double-1>", self.focus_field)
        self.indicator = frame(self.table, MINT)
        self.table.bind("<ButtonPress-1>", self.drag_begin)
        self.table.bind("<B1-Motion>", self.drag_motion)
        self.table.bind("<ButtonRelease-1>", self.drag_end)
        self.table.bind("<Escape>", self.cancel_drag)
        self.table.bind("<Delete>", lambda _: self.delete_row())
        self.table.bind("<Alt-Up>", lambda _: self.shift(-1))
        self.table.bind("<Alt-Down>", lambda _: self.shift(1))
        root.bind("<Control-s>", lambda _: self.save_document())
        root.bind("<Control-e>", lambda _: self.export())
        root.bind("<Control-z>", lambda _: self.undo())
        self.redraw()
        self.tell("默认时序待实测。Ctrl+S 保存方案，Ctrl+E 导出 TXT。")
        if self.ws.warning:
            messagebox.showwarning("设置", self.ws.warning, parent=root)


    def plan_list(self):
        self.keys = list(self.ws.plans)
        self.picker.configure(values=[
            ("内置" if k in TEAMS else "自建 " + k[5:]) + "   /   " + self.ws.plans[k].name
            for k in self.keys])
        self.picker.current(self.keys.index(self.ws.team))
        custom = self.ws.team not in TEAMS
        self.remove_plan.configure(state="normal" if custom else "disabled")
        self.reset_button.configure(text="清空动作" if custom else "还原模板")

    def form(self, kind, flag=False):
        if not self.apply() or (kind == "action" and not flag and not self.current):
            return
        if kind == "team":
            return team_form(self, flag)
        if kind == "keys":
            return mapping_form(self)
        return action_form(self, flag)

    def save_document(self, path=None):
        if not self.apply():
            return
        try:
            if path is None:
                folder = self.ws.home / "plans"
                folder.mkdir(parents=True, exist_ok=True)
                path = filedialog.asksaveasfilename(parent=self.root, initialdir=folder,
                    initialfile=f"{self.ws.team}_{datetime.now():%Y%m%d_%H%M%S}.wwrf.json",
                    filetypes=[("输出轴方案", "*.wwrf.json")], defaultextension=".wwrf.json",
                    title="保存输出轴方案")
            if path:
                path = Path(path)
                if path.resolve() == self.ws.file.resolve() or path.suffix.lower() != ".json":
                    raise ValueError("请选择独立的 .wwrf.json 方案文件。")
                save_scheme(self.ws.plan, path)
                self.tell("已保存方案    /    " + path.name)
                return path
        except ERRORS as err:
            messagebox.showerror("保存失败", str(err), parent=self.root)

    def import_document(self, path=None):
        if not self.apply():
            return
        if path is None:
            path = filedialog.askopenfilename(parent=self.root, title="导入独立方案副本",
                    filetypes=[("输出轴方案", "*.wwrf.json *.json")])
        if not path:
            return
        try:
            self.ws.import_scheme(path)
            self.current = None
            self.redraw()
            self.tell("已导入为新方案。请核对起手角色、实际按键和时间。")
        except ERRORS as err:
            messagebox.showerror("导入失败", str(err), parent=self.root)

    def forget(self):
        if self.ws.team in TEAMS or not self.apply():
            return
        if messagebox.askyesno("移除本地方案", f"从本地方案列表移除「{self.ws.plan.name}」？\n"
                               "此操作无法撤销。单独保存的 JSON 文件会保留。", parent=self.root):
            self.change(self.ws.remove_current, "已移除本地方案。")

    def delete_row(self):
        if not self.current or not self.apply():
            return
        p = self.ws.plan
        i = p.items.index(self.action)
        try:
            updated = edit(p, i)
            self.ws.commit(updated)
            self.redraw(updated.items[min(i, len(updated.items)-1)].id if updated.items else None)
            self.tell("已删除动作，可撤销。")
        except ERRORS as err:
            self.tell(str(err), True)

    def shift(self, delta):
        if self.current and self.apply():
            p = self.ws.plan
            i = p.items.index(self.action)
            if 0 <= i + delta < len(p.items):
                self.change(lambda: self.ws.commit(move(p, i, i+delta)), "动作已移动，时间和在场角色已更新。")

    def drag_begin(self, event):
        self.cancel_drag()
        aid = self.table.identify_row(event.y)
        if not aid or self.table.identify_region(event.x, event.y) != "cell":
            return
        if not self.apply(next_id=aid):
            return "break"
        self.table.focus_set()
        self.table.selection_set(aid)
        self.table.focus(aid)
        self.drag = (aid, event.y)
        return "break"

    def drag_motion(self, event):
        if not self.drag:
            return "break"
        if abs(event.y-self.drag[1]) < 5 and self.drop is None:
            return "break"
        self.pointer_y = event.y
        self.locate_drop()
        return "break"

    def locate_drop(self):
        if self.scroll_job is not None:
            self.root.after_cancel(self.scroll_job)
            self.scroll_job = None
        if not self.drag:
            return
        y, t = self.pointer_y, self.table
        height = t.winfo_height()
        step = -1 if y < 40 else 1 if y > height-12 else 0
        if step:
            t.yview_scroll(step, "units")
            self.scroll_job = self.root.after(105, self.locate_drop)
        visible = [(a.id, t.bbox(a.id)) for a in self.ws.plan.items if t.bbox(a.id)]
        if not visible:
            return
        aid, box = min(visible, key=lambda r: abs(y-(r[1][1]+r[1][3]/2)))
        after = y >= box[1]+box[3]/2
        self.drop = t.index(aid)+int(after)
        self.indicator.place(x=0, y=min(height-3, box[1]+box[3]*int(after)-1), relwidth=1, height=3)
        t.configure(cursor="fleur")

    def cancel_drag(self, _=None):
        if self.scroll_job is not None:
            self.root.after_cancel(self.scroll_job)
        self.scroll_job = self.drag = self.drop = None
        self.indicator.place_forget()
        self.table.configure(cursor="")

    def drag_end(self, event):
        drag, drop = self.drag, self.drop
        self.cancel_drag()
        if drag and drop is not None and 0 <= event.x <= self.table.winfo_width():
            old = self.table.index(drag[0])
            target = drop - int(drop > old)
            if self.current == drag[0] and old != target:
                self.shift(target-old)
        if drag:
            return "break"

    def spin(self, parent, text, low, high):
        row = frame(parent)
        row.pack(fill="x", pady=(8, 0))
        label(row, text, 14).pack(side="left")
        label(row, "ms", 13, DIM).pack(side="right", padx=(8, 0))
        entry = tk.Spinbox(row, from_=low, to=high, increment=5, width=8, justify="right",
                           font=font(18, True, True), bg=BG, fg=TEXT, buttonbackground=SURFACE,
                           insertbackground=MINT, relief="flat", highlightthickness=1,
                           highlightbackground=LINE, highlightcolor=MINT, disabledbackground=PANEL,
                           disabledforeground=DIM)
        entry.pack(side="right", ipady=4)
        entry.bind("<Return>", lambda _: self.apply())
        entry.bind("<Escape>", lambda _: self.populate())
        return entry

    def tell(self, text, error=False):
        blocked = self.ws.plan.blocked
        if blocked and not error:
            text, error = blocked, True
        self.notice.configure(text=text, fg=GOLD if error else DIM)

    @property
    def action(self):
        return next((a for a in self.ws.plan.items if a.id == self.current), None)

    def redraw(self, target=None):
        p = self.ws.plan
        self.cancel_drag()
        target = target or self.current
        if target not in {a.id for a in p.items}:
            target = p.items[0].id if p.items else None
        self.current = target
        self.plan_list()
        self.duration.configure(text=f"{p.opening} 号起手    /    {len(p.items)} 行    /    {p.duration/1000:.3f} s")
        self.mode.configure(text="模式 · 纯键盘" if p.keyboard else "模式 · 键鼠", fg=MINT)
        self.back.configure(state="normal" if self.ws.history[self.ws.team] else "disabled")
        for b in self.row_buttons:
            b.configure(state="normal" if target else "disabled")
        default = timings(load(p.team)) if p.team in TEAMS else {}
        self.table.delete(*self.table.get_children())
        for i, a in enumerate(p.items):
            key = "+".join(NAMES.get(k, k.upper()) for k in a.keys) or "—"
            mark = "  *" if a.id in default and default[a.id] != (a.hold, a.wait) else ""
            tag = f"lane{p.roster.index(a.actor)}-{i%2}"
            self.table.tag_configure(tag, background=PANEL if i%2 == 0 else "#162536",
                                     foreground=COLORS[p.roster.index(a.actor)])
            self.table.insert("", "end", iid=a.id, tags=(tag,),
                values=(a.id, a.actor, a.label+mark, key, a.start, a.hold if a.keys else "—", a.wait))
        if target:
            self.table.selection_set(target)
            self.table.focus(target)
            self.table.see(target)
            self.root.after_idle(self.ensure_visible)
        checks = list(windows(p))
        count = sum(gap is None or not 0 < gap < limit for _, _, gap, limit, _ in checks)
        self.audit.configure(text=f"增益窗口核对    ·    {count} 项需复查" if checks else "自定义流程  ·  查看输入顺序",
                             fg=GOLD if count else MINT)
        self.populate()

    def ensure_visible(self):
        if self.current and self.table.winfo_exists() and self.table.exists(self.current):
            self.table.see(self.current)

    def resize(self, event):
        if event.widget == self.root and event.height > 1:
            height = 70 if event.height < 735 else 123
            if int(self.track["height"]) != height:
                self.track.configure(height=height)
                self.root.after_idle(self.ensure_visible)

    def populate(self):
        a = self.action
        if a is None:
            self.tag.configure(text="空白时间轴")
            self.desc.configure(text="添加第一个动作")
            self.hint.configure(text=f"当前由 {self.ws.plan.first} 起手。")
            for entry in (self.hold, self.wait):
                entry.configure(state="normal")
                entry.delete(0, "end")
                entry.configure(state="disabled")
            self.timeline()
            return
        self.tag.configure(text=f"{a.id}    /    {a.actor}    /    {KINDS[a.kind]}")
        self.desc.configure(text=a.label if len(a.label) <= 14 else a.label[:13]+"…")
        self.hint.configure(text=a.check if len(a.check) <= 34 else a.check[:33]+"…")
        for entry, value in ((self.hold, a.hold), (self.wait, a.wait)):
            entry.configure(state="normal")
            entry.delete(0, "end")
            entry.insert(0, str(value))
        if not a.keys:
            self.hold.configure(state="disabled")
        self.timeline()

    def timeline(self):
        c, p = self.track, self.ws.plan
        c.delete("all")
        width = c.winfo_width()
        if width < 200:
            return
        tiny = c.winfo_height() < 100
        base, step, bar = (22, 19, 4) if tiny else (44, 28, 6)
        if not p.items:
            c.create_text(width//2, c.winfo_height()//2, text="  ·  ".join(p.roster)+"     /     点击「添加动作」开始编排", fill=MINT, font=font(16, True))
            return
        def x(ms):
            return 100 + (width-127)*ms/p.duration
        def write(px, py, txt, color=DIM, anchor="w"):
            c.create_text(px, py, text=txt, anchor=anchor, font=font(13), fill=color)
        interval = next((k for k in [1000, 2000, 5000, 10000, 15000, 30000] if p.duration/k <= 10), 30000)
        for ms in range(0, p.duration, interval):
            if not tiny and x(ms) < width-95:
                write(x(ms), 16, f"{ms//1000}s")
            c.create_line(x(ms), 10 if tiny else 31, x(ms), 66 if tiny else 109, fill=LINE)
        if not tiny:
            write(width-20, 16, f"{p.duration/1000:.2f}s", TEXT, "e")
        for i, name in enumerate(p.roster):
            y = base+i*step
            write(14, y, name if len(name)<=5 else name[:4]+"…", COLORS[i])
            c.create_line(100, y, width-27, y, fill=LINE, width=2)
        for a in p.items:
            i = p.roster.index(a.actor)
            y = base+i*step
            left = x(a.start)
            end = max(left+4, x(a.end if a.keys else a.start+a.wait))
            c.create_rectangle(left, y-bar, end, y+bar, fill=COLORS[i] if a.keys else LINE, outline="")
            if a.id == self.current:
                c.create_rectangle(left-3, y-bar-3, end+3, y+bar+3, outline=TEXT, width=2)
        if not tiny:
            write(18, 16, "时间轴", TEXT)

    def hit(self, event):
        p = self.ws.plan
        lane = round((event.y-22)/19) if self.track.winfo_height() < 100 else round((event.y-44)/28)
        if not 0 <= lane < 3 or event.x < 95:
            return
        point = (event.x-100)*p.duration/(self.track.winfo_width()-127)
        rows = [a for a in p.items if a.actor == p.roster[lane]]
        if not rows:
            return
        a = min(rows, key=lambda v: max(0, v.start-point, point-(v.end if v.keys else v.start+v.wait)))
        self.table.selection_set(a.id)
        self.table.see(a.id)

    def focus_field(self, event):
        if not self.current:
            return
        col = self.table.identify_column(event.x)
        widget = self.wait if col == "#7" or not self.action.keys else self.hold
        widget.focus_set()
        widget.selection_range(0, "end")

    def selected(self, _):
        selection = self.table.selection()
        if selection and selection[0] != self.current:
            if not self.apply(next_id=selection[0]):
                self.table.selection_set(self.current)
            self.table.see(self.current)

    def apply(self, next_id=None):
        if not self.current:
            return True
        try:
            a = self.action
            h, w = self.hold.get().strip(), self.wait.get().strip()
            if not all(s.isascii() and s.isdecimal() and len(s) <= 5 for s in (h, w)):
                raise ValueError("请填写非负整数毫秒。")
            if (int(h), int(w)) != (a.hold, a.wait):
                self.ws.commit(retime(self.ws.plan, {a.id: (int(h), int(w))}))
                self.redraw(next_id)
                self.tell(f"{a.id} 已保存    /    星号表示修改过的动作。")
            elif next_id:
                self.current = next_id
                self.populate()
            else:
                self.populate()
            return True
        except ERRORS as err:
            self.tell(str(err), True)
            return False

    def change(self, fn, msg):
        try:
            fn()
            self.redraw()
            self.tell(msg)
        except ERRORS as err:
            self.tell(str(err), True)

    def switch(self, team):
        if not self.apply():
            self.plan_list()
            return
        if team != self.ws.team:
            try:
                self.ws.switch(team)
                self.current = None
                self.redraw()
                self.tell("已切换方案，编辑内容自动保存在本机。")
            except ERRORS as err:
                self.tell(str(err), True)

    def toggle(self):
        if self.apply():
            p = self.ws.plan
            self.change(lambda: self.ws.commit(retime(p, timings(p), keyboard=not p.keyboard)),
                        "已切换输入模式，测试时请使用新导出的 TXT。")

    def undo(self):
        self.change(self.ws.undo, "已撤销上次修改。")

    def restore_one(self):
        a, p = self.action, self.ws.plan
        if not a:
            return
        defaults = timings(load(p.team)) if p.team in TEAMS else {}
        if a.id not in defaults or a.kind != next(x for x in load(p.team).items if x.id == a.id).kind:
            self.populate()
            self.tell("这行没有同类型模板，已取消尚未应用的时间。")
            return
        self.change(lambda: self.ws.commit(retime(p, {a.id: defaults[a.id]})), "已恢复本行模板时间。")

    def reset(self):
        p = self.ws.plan
        initial = load(p.team, keyboard=p.keyboard) if self.ws.team in TEAMS else rebuild(p, items=())
        self.change(lambda: self.ws.commit(initial), "已重置当前方案，可撤销。")

    def show_windows(self):
        if not self.apply():
            return
        lines = [f"{name}   {pair}\n{gap} / {limit} ms    {status}" for name, pair, gap, limit, status in windows(self.ws.plan)]
        if not lines:
            p = self.ws.plan
            order = " → ".join([p.first]+[a.actor for a in p.items if a.kind == "swap"])
            messagebox.showinfo("自定义流程", f"出场顺序\n{order[:180]}\n\n动作结构已自定义，未套用内置增益时间。", parent=self.root)
            return
        messagebox.showinfo("增益窗口核对", "\n\n".join(lines) + "\n\n仅比较计划按键间隔和参考时长，实际覆盖待实测。", parent=self.root)

    def open_home(self):
        try:
            os.startfile(self.ws.home)
        except (OSError, AttributeError):
            messagebox.showinfo("数据目录", str(self.ws.home), parent=self.root)

    def export(self):
        if self.apply():
            try:
                self.last_export = self.ws.export()
                self.tell("已导出并回读校验    /    exports\\" + self.last_export.name)
                return self.last_export
            except ERRORS as err:
                messagebox.showerror("导出失败", str(err), parent=self.root)

    def listen(self, synthetic=False):
        if not self.apply():
            return
        if self.ws.plan.blocked:
            self.tell(self.ws.plan.blocked, True)
            return
        win = tk.Toplevel(self.root)
        win.transient(self.root)
        self.capture = cap = Listener(win, self.ws.plan, self.ws.home / "logs", synthetic=synthetic)
        win.grab_set()
        def closed(event):
            if event.widget == win and cap.path:
                self.lastlog = cap.path / "events.csv"
                self.last_button.configure(state="normal")
                self.tell(f"已保存 {cap.count} 次按压。可预览最近记录并校准。")
        win.bind("<Destroy>", closed, add="+")
        cap.pad.focus_set()
        return cap

    def recent(self):
        if self.lastlog and self.apply():
            self.preview(self.lastlog)

    def pick(self):
        if not self.apply():
            return
        path = filedialog.askopenfilename(title="选择 events.csv、comparison.csv 或 summary.json",
                    parent=self.root, filetypes=[("HID 记录", "*.csv *.json")])
        if path:
            self.preview(Path(path))

    def preview(self, path):
        if self.ws.plan.blocked:
            self.tell(self.ws.plan.blocked, True)
            return
        try:
            fit = calibrate(self.ws.plan, path)
        except ERRORS as err:
            messagebox.showerror("无法校准", str(err), parent=self.root)
            return
        win = self.dialog = tk.Toplevel(self.root)
        win.title("校准预览   /   " + path.name)
        win.transient(self.root)
        win.configure(bg=BG)
        win.geometry(f"930x{min(640,win.winfo_screenheight()-80)}")
        win.minsize(900, 505)
        win.grab_set()
        box = frame(win, BG)
        box.pack(fill="both", expand=True, padx=22, pady=18)
        heading = label(box, "", 19, TEXT, True)
        heading.pack(fill="x")
        modes = frame(box, BG)
        modes.pack(fill="x", pady=(12, 8))
        desc = label(box, "", 13, DIM)
        desc.pack(fill="x")
        label(box, "首个输入前与末尾的等待保留原值。彩色行会改变，应用后可撤销。", 13, GOLD).pack(fill="x", pady=(2, 10))
        buttons = frame(box, BG)
        buttons.pack(side="bottom", fill="x", pady=(12, 0))
        body = frame(box)
        body.pack(fill="both", expand=True)
        view = tree(body, [(str(i), name, size, "w" if i == 1 else "center", i == 1)
            for i, (name, size) in enumerate(zip(
            ("编号", "动作", "原按压", "实测按压", "新按压", "原等待", "实测间隔", "新等待"),
            (58, 210, 87, 91, 85, 87, 91, 85)))])
        view.tag_configure("changed", foreground=MINT)
        view.tag_configure("same", foreground=DIM)
        def approve():
            if self.ws.plan != self.proposal.base:
                self.tell("时间轴已改变，请重新导入。", True)
                win.destroy()
                return
            try:
                self.ws.commit(self.proposal.candidate)
            except ERRORS as err:
                messagebox.showerror("保存失败", str(err), parent=win)
                return
            win.destroy()
            self.redraw()
            self.tell("已应用校准，可撤销。请导出新 TXT 后重新实测。")
        self.accept_button = accept = button(buttons, "应用校准", approve, True)
        accept.pack(side="right")
        button(buttons, "取消", win.destroy).pack(side="right", padx=10)
        details = label(buttons, "", 14, DIM)
        details.pack(side="left")
        def fill(proposal, compensate):
            self.proposal = proposal
            heading.configure(text=f"{proposal.source}    /    {proposal.base.title}    /    毫秒", font=font(16 if len(proposal.base.title) > 22 else 19, True))
            desc.configure(text="反向补偿只适用于同一 TXT 的稳定设备误差。新值 = 原值 × 2 − 实测值。" if compensate
                           else "采用实测节奏，按压取按下至松开的时长，等待取松开至下一次按下的间隔。")
            count = 0
            view.delete(*view.get_children())
            for row in proposal.rows:
                changed = row[2] != row[4] or row[5] != row[7]
                count += changed
                view.insert("", "end", values=row, tags=("changed" if changed else "same",))
            details.configure(text=f"{count} 行变化   ·   {proposal.base.duration} → {proposal.candidate.duration} ms"
                              f"   ·   忽略 {proposal.repeats} 次按键重复")
            accept.configure(state="normal" if count else "disabled")
            adopt.configure(fg=TEXT if compensate else MINT)
            adjust.configure(fg=MINT if compensate else TEXT)
        def reverse():
            try:
                fill(calibrate(self.ws.plan, path, compensate=True), True)
            except ERRORS as err:
                messagebox.showerror("无法反向补偿", str(err), parent=win)
        adopt = button(modes, "采用实测节奏", lambda: fill(fit, False), compact=True)
        adopt.pack(side="left")
        adjust = button(modes, "反向补偿误差", reverse, compact=True)
        adjust.pack(side="left", padx=8)
        fill(fit, False)
        win.bind("<Escape>", lambda _: win.destroy())
        return win

    def close(self):
        if self.capture and self.capture.root.winfo_exists():
            self.capture.close()
            if self.capture.root.winfo_exists():
                return
        if self.apply() or messagebox.askyesno("尚未保存", "当前输入无法保存。放弃本次编辑并退出吗？", parent=self.root):
            self.root.destroy()


def main():
    root = tk.Tk()
    try:
        if sys.argv[1:] == ["--self-test"]:
            from desktop_check import check
            check(root, Editor)
            return
        Editor(root, storage())
        root.mainloop()
    except Exception as exc:
        if sys.argv[1:] == ["--self-test"]:
            raise
        messagebox.showerror(TITLE, str(exc))
        raise


if __name__ == "__main__":
    main()
