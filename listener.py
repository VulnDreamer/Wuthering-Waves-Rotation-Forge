"""Manual, focused Tk event receiver. Never hooks or writes to global input."""
from datetime import datetime, timezone
import time
import tkinter as tk

from measure import save
from rotation import Edge

BG, PANEL, STROKE = "#0c1520", "#132333", "#2a3b4d"
WHITE, MUTED, AQUA, AMBER = "#f3f7fa", "#9bb2c7", "#6ee5cd", "#ffcb85"
COLORS = (AQUA, "#9abaff", AMBER)
KEYMAP = {"Shift_L": "SHIFT", "Shift_R": "SHIFT", "space": "SPACE"}
KEYMAP.update(dict(zip(("parenright", "exclam", "at", "numbersign", "dollar", "percent",
                        "asciicircum", "ampersand", "asterisk", "parenleft"), "0123456789")))
NAMES = {"LEFTCLICK": "左键", "RIGHTCLICK": "右键", "SHIFT": "Shift", "SPACE": "Space"}


class Listener:
    def __init__(self, root, plan, logdir, *, synthetic=False):
        self.root, self.plan, self.logdir = root, plan, logdir
        self.mode = "window_synthetic" if synthetic else "window"
        self.events, self.active, self.stats = [], set(), None
        self.state, self.message = "ready", "按 F8 开始记录，再在设备上确认执行"
        self.expected = [a for a in plan.items for _ in a.keys]
        self.allowed = {e.key for e in plan.edges}
        self.first = self.path = None
        self.count = self.elapsed = 0
        root.title("Wuthering Waves Rotation Forge   /   HID 输入测试器")
        root.geometry("920x610")
        root.minsize(840, 580)
        self.pad = tk.Canvas(root, bg=BG, highlightthickness=0, takefocus=True)
        self.pad.pack(fill="both", expand=True)
        root.bind("<KeyPress>", lambda e: self.keyboard(e, True))
        root.bind("<KeyRelease>", lambda e: self.keyboard(e, False))
        for button, key in ((1, "LEFTCLICK"), (3, "RIGHTCLICK")):
            self.pad.bind(f"<ButtonPress-{button}>", lambda e, k=key: self.receive(k, True))
            self.pad.bind(f"<ButtonRelease-{button}>", lambda e, k=key: self.receive(k, False))
        root.bind("<FocusOut>", self.focus_out)
        root.bind("<Unmap>", lambda e: self.finish("minimized") if e.widget == root else None)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.pad.bind("<Configure>", lambda _: self.draw())
        self.pad.focus_set()
        self.timer = root.after(50, self.tick)

    def keyboard(self, event, down):
        name = event.keysym
        if name == "F8" and down and self.state == "ready":
            self.arm()
        elif name == "Escape" and down:
            self.finish("escape")
        else:
            self.receive(KEYMAP.get(name, name.lower()), down)
        return "break"

    def arm(self):
        if self.state != "ready":
            return
        self.started = datetime.now(timezone.utc)
        self.t0 = time.perf_counter_ns()
        self.state = "listening"
        self.message = "等待首个输入  ·  请将光标留在窗口内"
        self.draw()

    def now(self):
        return (time.perf_counter_ns() - self.t0) / 1e6

    def receive(self, key, down):
        if self.state != "listening" or key not in self.allowed:
            return
        stamp = self.now()
        if down:
            if self.first is None:
                self.first = stamp
                self.message = "正在记录  ·  请勿切换窗口"
            self.count += key not in self.active
            self.active.add(key)
        else:
            self.active.discard(key)
        self.events.append(Edge(stamp, key, down))
        if len(self.events) >= max(512, len(self.expected) * 6):
            self.finish("event_limit")

    def focus_out(self, event):
        if self.state == "listening" and event.widget in (self.pad, self.root):
            self.finish("focus_lost")

    def tick(self):
        if self.state == "listening":
            self.elapsed = self.now()
            if self.first is None and self.elapsed > 60000:
                self.finish("no_input")
            elif self.first is not None:
                end = self.plan.duration - self.expected[0].start
                since = self.elapsed - self.first
                if since >= end and self.count >= len(self.expected) and not self.active and self.elapsed - self.events[-1].ms >= 500:
                    self.finish("end")
                elif since > end + 5000:
                    self.finish("timeout")
            self.draw()
        self.timer = self.root.after(50, self.tick)

    def finish(self, reason):
        if self.state != "listening":
            return
        self.elapsed = self.now()
        self.state = "done"
        self.reason = reason
        self.persist()
        self.active.clear()
        self.draw()

    def persist(self):
        try:
            self.path, self.stats = save(self.logdir, self.plan, self.events, self.mode,
                                         self.reason, self.started, self.elapsed)
            print(self.path, self.stats, flush=True)
            self.message = "记录已保存  ·  " + self.path.name
            if self.stats["open_keys"]:
                self.message = "未收到松开  ·  " + " + ".join(self.stats["open_keys"]) + "    请检查设备"
        except OSError as error:
            self.message = "写入失败，请检查日志目录后关闭窗口重试"
            print(error, flush=True)

    def close(self):
        if self.state == "listening":
            self.finish("close")
        elif self.state == "done" and not self.path:
            self.persist()
        if self.state == "done" and not self.path:
            from tkinter import messagebox
            if not messagebox.askyesno("记录尚未保存", "写入失败。仍要丢弃本次记录并退出吗？"):
                return
        self.root.after_cancel(self.timer)
        self.root.destroy()

    def draw(self):
        c = self.pad
        w, h = c.winfo_width(), c.winfo_height()
        if w < 300:
            return
        c.delete("all")

        def label(x, y, value, color=WHITE, size=14, bold=False, anchor="w", latin=False):
            font = ("Consolas" if latin else "Microsoft YaHei UI", -size, "bold" if bold else "normal")
            c.create_text(x, y, text=value, fill=color, font=font, anchor=anchor)

        def block(x, y, right, bottom, color):
            c.create_rectangle(x, y, right, bottom, fill=color, outline="")

        block(0, 0, w, 4, AQUA)
        label(32, 34, "WW   /   ROTATION FORGE      +      HID LAB", AQUA, 15, True, latin=True)
        status = {"ready": "待命", "listening": "记录中", "done": "记录结束"}[self.state]
        label(w-32, 34, status + ("    ·    合成测试" if self.mode.endswith("synthetic") else "    ·    本地窗口"),
              AQUA, 14, True, "e")
        label(32, 82, self.plan.title, WHITE, 27 if len(self.plan.title) <= 20 else 17, True)
        label(w-32, 83, f"{self.plan.duration / 1000:.2f} s   /   {len(self.expected)} 次按压", MUTED, 15, False, "e")
        label(32, 122, self.message, AMBER if self.state != "listening" else AQUA, 15)
        block(32, 150, w-32, 282, PANEL)
        pos = (self.elapsed - self.first + self.expected[0].start) if self.first is not None else 0
        def px(ms):
            return 127 + (w-186) * min(1, ms / self.plan.duration)
        for idx, actor in enumerate(self.plan.roster):
            y = 181 + idx * 34
            label(44, y, actor if len(actor) <= 5 else actor[:4]+"…", COLORS[idx], 14, True)
            block(127, y-1, w-59, y+1, STROKE)
            for a in self.plan.items:
                if a.actor != actor or not a.keys:
                    continue
                x = px(a.start)
                block(x, y-7, max(x+3, px(a.end)), y+7, COLORS[idx])
        if self.first is not None:
            c.create_line(px(pos), 161, px(pos), 270, fill=WHITE, width=2)
        label(32, 313, "已按下", MUTED)
        label(125, 313, f"{self.count:02d} / {len(self.expected):02d}", WHITE, 22, True, latin=True)
        label(w/2-120, 313, "记录时长", MUTED)
        label(w/2-32, 313, f"{self.elapsed/1000:6.2f} s", WHITE, 21, True, latin=True)
        label(w-295, 313, "当前按键", MUTED)
        active = " + ".join(NAMES.get(k, k.upper()) for k in sorted(self.active)) or "—"
        label(w-32, 313, active, AQUA, 14, True, "e")
        block(32, 341, w-32, 342, STROKE)
        if self.stats:
            s = self.stats
            down = "—" if s["max_abs_down_ms"] is None else s["max_abs_down_ms"]
            hold = "—" if s["max_abs_hold_ms"] is None else s["max_abs_hold_ms"]
            label(32, 371, f"漏按 {s['missing']}    多按 {s['extra']}    未松开 {len(s['open_keys'])}    "
                  f"最大按下偏差 {down} ms    最大时长偏差 {hold} ms", WHITE, 15)
        else:
            a = self.expected[min(self.count, len(self.expected)-1)]
            label(32, 372, f"计划顺序    {a.id}    {a.actor}    {a.label}    /    " +
                  " + ".join(NAMES.get(k, k.upper()) for k in a.keys), WHITE, 16, True)
        label(32, 410, "最近事件   /   相对 F8", MUTED, 14)
        for idx, edge in enumerate(reversed(self.events[-4:])):
            y = 440 + 23 * idx
            label(32, y, f"{edge.ms:10.3f} ms", WHITE, 15, latin=True)
            label(218, y, "按下" if edge.down else "松开", AQUA if edge.down else AMBER, 14)
            label(308, y, NAMES.get(edge.key, edge.key.upper()), WHITE, 14, True)
        if not self.events:
            label(32, 450, "此区域只接收本轴用到的键。鼠标请停在画布中央。", MUTED, 15)
            label(32, 482, "条形宽度表示计划按压时长，短按设有最小显示宽度。", MUTED, 14)
        block(0, h-55, w, h, PANEL)
        label(32, h-28, "F8   单次记录      /      Esc   停止记录", WHITE, 14, True)
        label(w-32, h-28, "先按设备 Stop 终止输出，再退出测试器", AMBER, 14, True, "e")


def run(plan, logdir):
    root = tk.Tk()
    Listener(root, plan, logdir)
    root.mainloop()
