"""Wuthering Waves Rotation Forge. A local editor, capture window and export tool."""
import csv
from datetime import datetime
import os
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from listener import Listener, NAMES
from rotation import ROOT, TEAMS, START, load, windows
from studio import Workspace, calibrate, retime, timings

BG, PANEL, SURFACE, LINE = "#0c1420", "#131f2e", "#1c2c40", "#293950"
TEXT, DIM, MINT, GOLD = "#f0f5fa", "#a6bbd0", "#6de5c6", "#ffcc85"
COLORS = (MINT, "#94b9ff", GOLD)
TITLE = "Wuthering Waves Rotation Forge"
KINDS = {"tap": "点按", "hold": "长按", "swap": "换人", "wait": "等待", "combo": "组合"}
ERRORS = (ValueError, OSError, csv.Error)


def font(size=14, heavy=False, mono=False):
    return ("Consolas" if mono else "Microsoft YaHei UI", -size, "bold" if heavy else "normal")


def frame(parent, color=PANEL, **kwargs):
    return tk.Frame(parent, bg=color, **kwargs)


def label(parent, text="", size=14, color=TEXT, heavy=False, **kwargs):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, font=font(size, heavy),
                    padx=0, pady=0, anchor="w", **kwargs)


def button(parent, text, cmd, primary=False, compact=False):
    normal, highlight = (MINT, "#92f4dd") if primary else (SURFACE, "#304861")
    fg = BG if primary else TEXT
    return tk.Button(parent, text=text, command=cmd, fg=fg, activeforeground=fg,
                     bg=normal, activebackground=highlight, relief="flat", borderwidth=0,
                     disabledforeground="#758798", highlightthickness=0, cursor="hand2",
                     padx=10 if compact else 16, pady=5 if compact else 8,
                     font=font(13 if compact else 14, True))


def tree(parent, specs):
    view = ttk.Treeview(parent, columns=[s[0] for s in specs], show="headings",
                        selectmode="browse", takefocus=True, height=5)
    bar = ttk.Scrollbar(parent, orient="vertical", command=view.yview)
    view.configure(yscrollcommand=bar.set)
    for key, title, width, anchor, stretch in specs:
        view.heading(key, text=title, anchor=anchor)
        view.column(key, width=width, minwidth=width, anchor=anchor, stretch=stretch)
    bar.pack(side="right", fill="y")
    view.pack(side="left", fill="both", expand=True)
    return view


def theme(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                    font=font(14), rowheight=33, borderwidth=0, relief="flat")
    style.map("Treeview", background=[("selected", "#23504f")], foreground=[("selected", "#ffffff")])
    style.configure("Treeview.Heading", background=SURFACE, foreground=DIM,
                    borderwidth=0, padding=(4, 8), font=font(13, True), relief="flat")
    style.map("Treeview.Heading", background=[("active", SURFACE)])
    style.configure("Vertical.TScrollbar", background="#405269", troughcolor=PANEL,
                    arrowcolor=DIM, bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL)
    style.map("Vertical.TScrollbar", background=[("active", "#54708e")])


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
        self.tabs = {}
        self.proposal = None
        theme(root)
        root.configure(bg=BG)
        root.title(TITLE + "  ·  1.0.0")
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
        label(top, "鸣潮   /   HID 实验台", 14, DIM).pack(side="left", padx=16, pady=(6, 0))
        self.export_button = button(top, "导出 TXT", self.export, True)
        self.export_button.pack(side="right")
        button(top, "导入日志校准", self.pick).pack(side="right", padx=9)
        button(top, "HID 输入测试", self.listen).pack(side="right")
        strip = frame(root, BG)
        strip.pack(fill="x", padx=23, pady=(0, 10))
        for team, roster in TEAMS.items():
            b = button(strip, "  ·  ".join(roster), lambda t=team: self.switch(t))
            b.pack(side="left", padx=(0, 7))
            self.tabs[team] = b
        self.mode = button(strip, "", self.toggle, compact=True)
        self.mode.pack(side="right")
        self.duration = label(strip, "", 15, TEXT, True)
        self.duration.pack(side="right", padx=18)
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
        button(row, "还原全队", self.reset, compact=True).pack(side="left", fill="x", expand=True)
        self.audit = button(side, "", self.show_windows, compact=True)
        self.audit.pack(fill="x", pady=(12, 5))
        label(side, "先在设备上按 Stop 停止输出。\nEsc 只停止本地记录。", 13, GOLD,
              justify="left").pack(fill="x", pady=(4, 0))
        pane = frame(core)
        pane.pack(fill="both", expand=True)
        self.table = tree(pane, [
            ("id", "编号", 54, "center", False), ("actor", "角色", 68, "center", False),
            ("label", "动作", 192, "w", True), ("key", "输入", 65, "center", False),
            ("start", "起点 ms", 82, "center", True), ("hold", "按压 ms", 74, "center", True),
            ("wait", "等待 ms", 74, "center", True)])
        self.table.bind("<<TreeviewSelect>>", self.selected)
        self.table.bind("<Double-1>", self.focus_field)
        root.bind("<Control-s>", lambda _: self.export())
        root.bind("<Control-z>", lambda _: self.undo())
        self.redraw()
        self.tell("选择一行动作调整时间。所有默认时序待实测，导出只写入本地文件。")
        if self.ws.warning:
            messagebox.showwarning("设置", self.ws.warning, parent=root)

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
        self.notice.configure(text=text, fg=GOLD if error else DIM)

    @property
    def action(self):
        return next(a for a in self.ws.plan.items if a.id == self.current)

    def redraw(self, target=None):
        p = self.ws.plan
        target = target or self.current or p.items[0].id
        self.current = target
        for t, b in self.tabs.items():
            b.configure(fg=MINT if p.team == t else DIM, bg="#18403e" if p.team == t else SURFACE)
        self.duration.configure(text=f"{START[p.team]}起手    /    {len(p.items)} 行    /    {p.duration/1000:.3f} s")
        self.mode.configure(text="输入    纯键盘  J / K" if p.keyboard else "输入    键盘 + 鼠标", fg=MINT)
        self.back.configure(state="normal" if self.ws.history[p.team] else "disabled")
        default = timings(load(p.team))
        self.table.delete(*self.table.get_children())
        for i, a in enumerate(p.items):
            key = "+".join(NAMES.get(k, k.upper()) for k in a.keys) or "—"
            mark = "  *" if default[a.id] != (a.hold, a.wait) else ""
            tag = f"{a.actor}{i%2}"
            self.table.tag_configure(tag, background=PANEL if i%2 == 0 else "#162536",
                                     foreground=COLORS[TEAMS[p.team].index(a.actor)])
            self.table.insert("", "end", iid=a.id, tags=(tag,),
                values=(a.id, a.actor, a.label+mark, key, a.start, a.hold if a.keys else "—", a.wait))
        self.table.selection_set(target)
        self.table.focus(target)
        self.table.see(target)
        self.root.after_idle(self.ensure_visible)
        count = sum(gap is None or not 0 < gap < limit for _, _, gap, limit, _ in windows(p))
        self.audit.configure(text=f"增益窗口核对    ·    {count} 项需复查", fg=GOLD if count else MINT)
        self.populate()

    def ensure_visible(self):
        if self.table.winfo_exists() and self.table.exists(self.current):
            self.table.see(self.current)

    def resize(self, event):
        if event.widget == self.root and event.height > 1:
            height = 70 if event.height < 735 else 123
            if int(self.track["height"]) != height:
                self.track.configure(height=height)
                self.root.after_idle(self.ensure_visible)

    def populate(self):
        a = self.action
        self.tag.configure(text=f"{a.id}    /    {a.actor}    /    {KINDS[a.kind]}")
        self.desc.configure(text=a.label)
        self.hint.configure(text=a.check)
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
        if width < 200 or not self.current:
            return
        tiny = c.winfo_height() < 100
        base, step, bar = (22, 19, 4) if tiny else (44, 28, 6)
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
        for i, name in enumerate(TEAMS[p.team]):
            y = base+i*step
            write(18, y, name, COLORS[i])
            c.create_line(100, y, width-27, y, fill=LINE, width=2)
        for a in p.items:
            i = TEAMS[p.team].index(a.actor)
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
        rows = [a for a in p.items if a.actor == TEAMS[p.team][lane]]
        a = min(rows, key=lambda v: max(0, v.start-point, point-(v.end if v.keys else v.start+v.wait)))
        self.table.selection_set(a.id)
        self.table.see(a.id)

    def focus_field(self, event):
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
        if self.apply() and team != self.ws.team:
            try:
                self.ws.switch(team)
                self.redraw(self.ws.plan.items[0].id)
                self.tell("已切换阵容，每队独立保存参数。")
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
        a = self.action
        self.change(lambda: self.ws.commit(retime(self.ws.plan, {a.id: timings(load(self.ws.team))[a.id]})),
                    f"已恢复 {a.id} 默认时间。")

    def reset(self):
        self.change(lambda: self.ws.commit(load(self.ws.team, keyboard=self.ws.plan.keyboard)),
                    "已恢复全队默认时间，可撤销。")

    def show_windows(self):
        if not self.apply():
            return
        lines = [f"{name}   {pair}\n{gap} / {limit} ms    {status}" for name, pair, gap, limit, status in windows(self.ws.plan)]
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
            heading.configure(text=f"{proposal.source}    /    {proposal.base.title}    /    毫秒")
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
