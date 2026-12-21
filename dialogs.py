"""Modal editors. Callers receive immutable plans only after successful validation."""
import csv
import tkinter as tk
from tkinter import ttk

from rotation import KEYS
from schemes import COMMON, KINDS, action, blank, edit, lineup, new_id, rebuild
from ui_kit import BG, PANEL, LINE, TEXT, GOLD, DIM, MINT, label, frame, button, font

CAPTIONS = {"LEFTCLICK": "普攻 / 重击", "RIGHTCLICK": "闪避", "e": "共鸣技能", "q": "声骸",
            "r": "共鸣解放", "f": "谐度破坏", "SHIFT": "Shift", "SPACE": "跳跃"}


def choice(parent, values, width=13, *, free=False):
    return ttk.Combobox(parent, values=values, width=width, height=12,
                        font=font(14), state="normal" if free else "readonly")


def entry(parent, value="", width=25):
    var = tk.StringVar(parent, value=value)
    field = tk.Entry(parent, textvariable=var, font=font(15), relief="flat", bg=BG, fg=TEXT,
                     insertbackground=MINT, highlightbackground=LINE, highlightcolor=MINT,
                     disabledbackground=PANEL, disabledforeground=DIM, highlightthickness=1, width=width)
    field.variable = var
    return field


def field(parent, name, value):
    line = frame(parent)
    line.pack(fill="x", pady=5)
    label(line, name, 14, DIM, width=11).pack(side="left")
    ctrl = entry(line, value)
    ctrl.pack(side="left", fill="x", expand=True, ipady=6)
    return ctrl


class Form:
    def __init__(self, parent, title, subtitle, submit, width=506):
        win = self.win = tk.Toplevel(parent)
        win.withdraw()
        win.title(title)
        win.transient(parent)
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.bind("<Escape>", lambda _: win.destroy())
        outer = frame(win)
        outer.pack(fill="both", expand=True, padx=22, pady=18)
        label(outer, title, 20, TEXT, True).pack(fill="x")
        label(outer, subtitle, 13, DIM, wraplength=width-46, justify="left").pack(fill="x", pady=(6, 12))
        self.body = frame(outer)
        self.body.pack(fill="both", expand=True)
        self.error = label(outer, "", 13, GOLD, wraplength=width-46, justify="left")
        self.error.pack(fill="x", pady=7)
        bar = frame(outer)
        bar.pack(fill="x")
        self.ok = button(bar, submit, self.accept, True)
        self.ok.pack(side="right")
        button(bar, "取消", win.destroy).pack(side="right", padx=8)
        self.width = width

    def show(self, save):
        self.save = save
        w = self.win
        w.update_idletasks()
        width, height = self.width, w.winfo_reqheight()
        left = max(0, min(w.winfo_screenwidth()-width, w.master.winfo_rootx()+(w.master.winfo_width()-width)//2))
        top = max(20, min(w.winfo_screenheight()-height-50, w.master.winfo_rooty()+(w.master.winfo_height()-height)//2))
        w.geometry(f"{width}x{height}+{left}+{top}")
        w.deiconify()
        w.grab_set()
        w.focus_set()
        return self

    def accept(self):
        try:
            self.save()
        except (ValueError, OSError, csv.Error) as exc:
            self.error.configure(text=str(exc))
            self.win.update_idletasks()
            self.win.geometry(f"{self.width}x{self.win.winfo_reqheight()}")
            return
        self.win.destroy()


def team_form(app, create):
    p = app.ws.plan
    form = Form(app.root, "新建方案" if create else "阵容与起手",
                "选择起手角色。用右侧按钮移动槽位，原有换人动作会跟随同名角色。更换成员时按槽位替换。",
                "创建方案" if create else "保存阵容")
    box = form.body
    form.name = field(box, "方案名", "我的输出轴" if create else p.name)
    if create:
        line = frame(box)
        line.pack(fill="x", pady=6)
        label(line, "动作来源", 14, DIM, width=11).pack(side="left")
        form.source = choice(line, ["空白时间轴", "复制当前动作与按键"], 24)
        form.source.current(0)
        form.source.pack(side="left", fill="x", expand=True)
    form.start = tk.IntVar(box, value=p.opening)
    form.names = []
    def swap(i, j):
        left, right = form.names[i].variable, form.names[j].variable
        a, b = left.get(), right.get()
        left.set(b)
        right.set(a)
        form.start.set({i+1:j+1, j+1:i+1}.get(form.start.get(), form.start.get()))
    for i, actor in enumerate(p.roster):
        row = frame(box)
        row.pack(fill="x", pady=7)
        tk.Radiobutton(row, text=f"{i+1} 号起手", variable=form.start, value=i+1,
                       fg=TEXT, bg=PANEL, activeforeground=MINT, activebackground=PANEL,
                       selectcolor=BG, font=font(), cursor="hand2").pack(side="left", padx=(0, 12))
        name = entry(row, actor, width=14)
        name.pack(side="left", fill="x", expand=True, ipady=6)
        form.names.append(name)
        for offset, arrow in ((-1, "↑"), (1, "↓")):
            b = button(row, arrow, lambda a=i,b=i+offset: swap(a,b), compact=True)
            b.pack(side="left", padx=(6, 0))
            if not 0 <= i+offset < 3:
                b.configure(state="disabled")
    form.swap = swap
    def save():
        name = form.name.get().strip()
        members = [e.get().strip() for e in form.names]
        if not create and name == " · ".join(p.roster):
            name = " · ".join(members)[:32].rstrip()
        args = name, members, form.start.get()
        updated = blank(*args) if create and form.source.current() == 0 else lineup(p, *args)
        if create:
            app.ws.add(updated)
        else:
            app.ws.commit(updated)
        app.redraw(updated.items[0].id if create and updated.items else None)
        app.tell("已保存阵容。换人目标和后续在场角色已重新计算。")
    return form.show(save)


def action_form(app, adding):
    p = app.ws.plan
    current = app.action
    index = (p.items.index(current) if current else -1) + int(adding)
    a = None if adding else current
    aid = new_id(p) if adding else current.id
    form = Form(app.root, ("插入动作" if adding else "编辑动作") + "    /    " + aid,
                "新动作插入选中行之后。输入原始键名，实际输出按方案映射。组合键用 + 连接，例如 SHIFT+w。",
                "插入" if adding else "应用")
    box = form.body
    form.title = field(box, "动作名称", a.label if a else "")
    line = frame(box)
    line.pack(fill="x", pady=5)
    label(line, "动作类型", 14, DIM, width=11).pack(side="left")
    form.kind = choice(line, list(KINDS.values()), 9)
    form.kind.set(KINDS[a.kind if a else "tap"])
    form.kind.pack(side="left")
    form.input = choice(line, (), 14, free=True)
    form.input.pack(side="left", padx=(10,0), fill="x", expand=True)
    form.hold = field(box, "按压 ms", a.hold if a else 60)
    form.wait = field(box, "等待 ms", a.wait if a else 350)
    form.check = field(box, "观察条件", a.check if a else "待实测")
    options = [f"{i}  {actor}" for i, actor in enumerate(p.roster, 1)]
    def sync(_=None, initial=False):
        kind = list(KINDS)[form.kind.current()]
        form.hold.configure(state="normal")
        form.input.configure(state="normal")
        if kind == "wait":
            form.input.set("")
            form.input.configure(state="disabled")
            form.hold.variable.set("0")
            form.hold.configure(state="disabled")
            return
        if form.hold.get() == "0":
            form.hold.variable.set("60")
        if kind == "swap":
            form.input.configure(state="readonly", values=options)
            slot = int(a.logical[0]) if initial else 1
            if not initial:
                active = p.items[index-1].actor if index else p.first
                slot = (p.roster.index(active)+1)%3+1
            form.input.current(slot-1)
        else:
            form.input.configure(values=[v for v in sorted(KEYS) if v not in ("1","2","3")])
            form.input.set("+".join(a.logical) if initial else "SHIFT+w" if kind == "combo" else "LEFTCLICK")
    form.kind.bind("<<ComboboxSelected>>", sync)
    sync(initial=bool(a))
    def save():
        kind = list(KINDS)[form.kind.current()]
        raw = str(form.input.current()+1) if kind == "swap" else form.input.get()
        title = form.title.get().strip()
        if kind == "swap" and not title:
            title = "切换角色"
        values = [form.hold.get().strip(), form.wait.get().strip()]
        if not all(s.isascii() and s.isdecimal() and len(s) <= 5 for s in values):
            raise ValueError("时间请填写非负整数毫秒。")
        item = action(aid, kind, raw, int(values[0]), int(values[1]),
                      title or KINDS[kind], form.check.get().strip() or "待实测")
        updated = edit(p, index, item, insert=adding)
        app.ws.commit(updated)
        app.redraw(aid)
        app.tell(f"{aid} 已保存。拖动行可调整顺序。")
    return form.show(save)


def mapping_form(app):
    p = app.ws.plan
    form = Form(app.root, "按键映射", "按方案保存，每个原始键只映射一次。纯键盘模式再将鼠标左右键换成 J 和 K。", "保存映射", 654)
    keys = list(COMMON) + sorted(({k for a in p.items for k in a.logical} | set(dict(p.mapping))) - set(COMMON))
    form.values = {}
    holder = frame(form.body)
    holder.pack(fill="x")
    canvas = tk.Canvas(holder, bg=PANEL, highlightthickness=0, height=min(336, 47*((len(keys)+1)//2)))
    canvas.pack(side="left", fill="both", expand=True)
    scroll = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
    scroll.pack(side="right", fill="y")
    canvas.configure(yscrollcommand=scroll.set)
    grid = frame(canvas)
    canvas.create_window(0,0, window=grid, anchor="nw")
    for i, key in enumerate(keys):
        row = frame(grid)
        row.grid(row=i//2, column=i%2, padx=(0,14), pady=5, sticky="w")
        desc = CAPTIONS.get(key, key)
        if key in ("1","2","3"):
            desc = f"{key} 号 · {p.roster[int(key)-1][:5]}"
        elif len(key) == 1 and key in CAPTIONS:
            desc += "  " + key.upper()
        label(row, desc, 14, TEXT, width=14).pack(side="left")
        ctrl = choice(row, sorted(KEYS), 11)
        ctrl.set(dict(p.mapping).get(key, key))
        ctrl.pack(side="left")
        form.values[key] = ctrl
    grid.update_idletasks()
    canvas.configure(scrollregion=canvas.bbox("all"))
    def reset():
        for key, ctrl in form.values.items():
            ctrl.set(key)
    button(form.body, "还原默认映射", reset, compact=True).pack(anchor="w", pady=(8,0))
    def save():
        mapping = {key: e.get() for key, e in form.values.items()}
        app.ws.commit(rebuild(p, mapping=mapping))
        app.redraw()
        app.tell("映射已保存。请用新导出的 TXT 做输入测试。")
    return form.show(save)
