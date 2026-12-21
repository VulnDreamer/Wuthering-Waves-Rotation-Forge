"""Window-level self-test for source and portable builds. Only sends Tk widget events."""
from datetime import datetime, timezone
from pathlib import Path
import tempfile

from measure import save
from rotation import Edge, render, verify


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def check(root, editor, snapshot=None):
    with tempfile.TemporaryDirectory(prefix="WWRF_") as folder:
        state = Path(folder)
        app = editor(root, state)
        root.update()
        require(app.ws.plan.duration == 26800 and len(app.table.get_children()) == 36, "Missing team")
        app.table.selection_set("L09")
        root.update()
        require(app.current == "L09", "Row selection")
        if snapshot:
            snapshot(root, "desktop")
        app.hold.delete(0, "end")
        app.hold.insert(0, "3120")
        app.wait.delete(0, "end")
        app.wait.insert(0, "300")
        app.export_button.invoke()
        require(app.ws.plan.duration == 26840 and app.last_export, "Edit on export")
        verify(app.ws.plan, app.last_export.read_bytes())
        app.tabs["aemeath"].invoke()
        root.update()
        require(app.ws.plan.duration == 30560 and app.hold["state"] == "disabled", "Start delay")
        app.mode.invoke()
        require(app.ws.plan.keyboard, "Keyboard mode")
        app.export_button.invoke()
        require(b"LEFTCLICK" not in app.last_export.read_bytes(), "Keyboard-only output")
        app.tabs["lily"].invoke()
        root.update()
        require(app.ws.plan.duration == 26840, "Per-team state")
        p = app.ws.plan
        events = [Edge(e.ms + 900 + (7 if not e.down else 0), e.key, e.down) for e in p.edges]
        source, _ = save(state, p, events, "window_synthetic", "end", datetime.now(timezone.utc), 30000)
        app.preview(source / "events.csv")
        root.update()
        if snapshot:
            snapshot(app.dialog, "calibration")
        app.accept_button.invoke()
        root.update()
        require(app.ws.plan.items[0].hold == 67 and app.ws.plan.items[0].wait == 353, "Calibration")
        app.back.invoke()
        require(app.ws.plan == p, "Undo")
        cap = app.listen(synthetic=True)
        root.update()
        cap.pad.focus_force()
        root.update()
        for event in ("<KeyPress-F8>", "<ButtonPress-1>", "<ButtonRelease-1>", "<KeyPress-Escape>"):
            cap.pad.event_generate(event, x=110, y=180)
        require(cap.stats and cap.stats["observed"] == 1 and not cap.stats["open_keys"], "Input capture")
        cap.close()
        root.update()
        require(app.lastlog and app.lastlog.is_file(), "Return log to editor")
        app.close()
