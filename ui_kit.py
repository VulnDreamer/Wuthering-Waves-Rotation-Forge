"""Shared Tk appearance for the timeline and edit dialogs."""
import tkinter as tk
from tkinter import ttk

BG, PANEL, SURFACE, LINE = "#0c1420", "#131f2e", "#1c2c40", "#293950"
TEXT, DIM, MINT, GOLD = "#f0f5fa", "#a6bbd0", "#6de5c6", "#ffcc85"
COLORS = (MINT, "#94b9ff", GOLD)
TITLE = "Wuthering Waves Rotation Forge"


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

    style.configure("TCombobox", background=SURFACE, arrowcolor=MINT, foreground=TEXT, fieldbackground=SURFACE,
                    bordercolor=LINE, padding=(7, 6))
    style.map("TCombobox", fieldbackground=[("readonly", SURFACE)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", SURFACE)], selectforeground=[("readonly", TEXT)])
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", "#23504f")
    root.option_add("*TCombobox*Listbox.font", font(14))
