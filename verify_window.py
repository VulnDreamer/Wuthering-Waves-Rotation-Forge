"""Optional desktop test. Synthesizes Tk widget events only, never system input."""
import argparse
from pathlib import Path
import tempfile
import time
import tkinter as tk

from listener import Listener
from rotation import load, verify, render, TEAMS


def preview(widget, path):
    """Windows optional PNG of just this Tk window. Pillow is only needed here."""
    import ctypes as ct
    from ctypes import wintypes as wt
    from PIL import Image
    user, gdi = ct.windll.user32, ct.windll.gdi32
    user.GetDC.restype = gdi.CreateCompatibleDC.restype = gdi.CreateCompatibleBitmap.restype = wt.HANDLE
    gdi.SelectObject.restype = wt.HANDLE
    widget.update_idletasks()
    hwnd = wt.HWND(widget.winfo_id())
    width, height = widget.winfo_width(), widget.winfo_height()
    dc = wt.HANDLE(user.GetDC(hwnd))
    mem = wt.HANDLE(gdi.CreateCompatibleDC(dc))
    bitmap = wt.HANDLE(gdi.CreateCompatibleBitmap(dc, width, height))
    prev = wt.HANDLE(gdi.SelectObject(mem, bitmap))
    try:
        if not user.PrintWindow(hwnd, mem, 3):
            raise OSError("PrintWindow failed")
        gdi.SelectObject(mem, prev)
        info = (ct.c_int32 * 10)(40, width, -height, (32 << 16) | 1)
        pixels = ct.create_string_buffer(width * height * 4)
        if not gdi.GetDIBits(mem, bitmap, 0, height, pixels, info, 0):
            raise OSError("GetDIBits failed")
        img = Image.frombytes("RGB", (width, height), pixels.raw, "raw", "BGRX")
        if img.getbbox() is None:
            raise OSError("Empty window")
        path.parent.mkdir(exist_ok=True, parents=True)
        img.save(path)
    finally:
        gdi.SelectObject(mem, prev)
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(mem)
        user.ReleaseDC(hwnd, dc)


def run(folder, team, case, images):
    root = tk.Tk()
    plan = load(team)
    app = Listener(root, plan, folder, synthetic=True)
    root.update()
    app.pad.focus_force()
    root.update()
    send = app.pad.event_generate
    try:
        send("<KeyPress-e>")
        assert not app.events
        send("<KeyPress-F8>")
        assert app.state == "listening", app.state
        send("<KeyPress-x>")
        assert not app.events
        if case == "round":
            for i, edge in enumerate(verify(plan, render(plan))):
                mouse = {"LEFTCLICK": "1", "RIGHTCLICK": "3"}.get(edge.key)
                action = ("Button" if mouse else "Key") + ("Press" if edge.down else "Release")
                send(f"<{action}-{mouse or edge.key}>", x=340, y=240)
                if images and team == "lily" and i == 16:
                    app.elapsed = app.now()
                    app.draw()
                    preview(app.pad, images / "listener.png")
            assert not app.active
            app.finish("test_end")
            assert app.stats["exact_edge_order"] and not app.stats["open_keys"]
        elif case == "focus":
            send("<ButtonPress-1>", x=100, y=240)
            send("<FocusOut>")
            assert app.reason == "focus_lost" and app.stats["open_keys"] == ["LEFTCLICK"]
        elif case == "escape":
            send("<KeyPress-e>")
            time.sleep(.035)
            send("<KeyRelease-e>")
            send("<KeyPress-Escape>")
            assert app.reason == "escape" and app.events[1].ms - app.events[0].ms >= 30
        elif case == "close":
            send("<KeyPress-r>")
            app.close()
            assert app.reason == "close" and app.stats["open_keys"] == ["r"]
            return
        size = len(app.events)
        send("<KeyPress-F8>")
        send("<KeyPress-e>")
        assert app.state == "done" and len(app.events) == size
        assert (app.path / "comparison.csv").exists()
    finally:
        if getattr(app, "reason", "") != "close":
            root.destroy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="仅在本测试窗口内生成 Tk 合成事件")
    parser.add_argument("--images", type=Path, help="Windows 下将测试窗口存为 PNG，需 Pillow")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        for team in TEAMS:
            run(Path(tmp), team, "round", args.images)
        for case in ("escape", "focus", "close"):
            run(Path(tmp), "lily", case, None)
    print("PASS: both Tk sequences, foreground filter, one-shot, Esc, focus loss and close")
