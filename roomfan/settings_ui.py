"""A window for choosing when the fan turns on and off."""

from pathlib import Path

from roomfan.errors import ConfigError
from roomfan.thresholds import (
    Thresholds,
    describe,
    duration_choices,
    duration_label,
    plug_name,
    read_thresholds,
    validation_message,
    write_thresholds,
)


def open_settings(config_path: str | Path) -> int:
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError:
        print("這台電腦的 Python 沒有視窗元件，沒辦法打開溫度設定。")
        return 1

    path = Path(config_path)
    try:
        current = read_thresholds(path)
    except ConfigError as exc:
        print(exc)
        return 1

    root = tk.Tk()
    root.title("排風扇溫度")
    root.configure(bg="#f6f4f1")
    root.resizable(False, False)
    family = _font_family(tk)
    _build(root, tk, ttk, path, current, family)
    root.mainloop()
    return 0


def _build(root, tk, ttk, path: Path, current: Thresholds, family: str) -> None:
    name = plug_name(path)
    pad = {"padx": 28, "pady": 0}
    title = tk.Label(
        root,
        text="排風扇什麼時候開",
        bg="#f6f4f1",
        fg="#1c1c1c",
        font=(family, 20),
    )
    title.pack(anchor="w", padx=28, pady=(24, 4))
    tk.Label(
        root,
        text=f"調好之後會用在「{name}」。\n正在跑的時候，存檔下一輪就生效。",
        bg="#f6f4f1",
        fg="#5e5a55",
        font=(family, 11),
        wraplength=440,
        justify="left",
    ).pack(anchor="w", padx=28, pady=(0, 18))

    on_var = tk.DoubleVar(value=current.on_celsius)
    off_var = tk.DoubleVar(value=current.off_celsius)
    _temperature_row(tk, root, "CPU 到了這個溫度就準備開", on_var, family, 40, 100)
    _temperature_row(tk, root, "降到這個溫度就準備關", off_var, family, 30, 95)

    holds = duration_choices()
    labels = [label for _, label in holds]
    on_hold = _choice_var(tk, current.on_hold_seconds, holds, labels)
    off_hold = _choice_var(tk, current.off_hold_seconds, holds, labels)
    min_on = _choice_var(tk, current.min_on_seconds, holds, labels)
    _choice_row(tk, ttk, root, "要連續熱著", on_hold, labels, "才打開", family)
    _choice_row(tk, ttk, root, "要連續涼著", off_hold, labels, "才關掉", family)
    _choice_row(tk, ttk, root, "打開之後至少轉", min_on, labels, "", family)

    summary = tk.Label(
        root,
        text="",
        bg="#f6f4f1",
        fg="#1c1c1c",
        font=(family, 12),
        justify="left",
        anchor="w",
    )
    summary.pack(anchor="w", padx=28, pady=(16, 8))
    error = tk.Label(
        root,
        text="",
        bg="#f6f4f1",
        fg="#8a1f1f",
        font=(family, 11),
        wraplength=440,
        justify="left",
    )
    error.pack(anchor="w", **pad)

    def values() -> Thresholds:
        return Thresholds(
            on_celsius=round(float(on_var.get())),
            off_celsius=round(float(off_var.get())),
            on_hold_seconds=_seconds(on_hold.get(), holds),
            off_hold_seconds=_seconds(off_hold.get(), holds),
            min_on_seconds=_seconds(min_on.get(), holds),
        )

    def refresh(*_args) -> None:
        chosen = values()
        message = validation_message(chosen)
        summary.configure(text="" if message else describe(chosen))
        error.configure(text=message)

    def save() -> None:
        chosen = values()
        message = validation_message(chosen)
        if message:
            error.configure(text=message)
            return
        try:
            write_thresholds(path, chosen)
        except ConfigError as exc:
            error.configure(text=str(exc))
            return
        root.destroy()

    for variable in (on_var, off_var, on_hold, off_hold, min_on):
        variable.trace_add("write", refresh)
    refresh()

    button = tk.Button(
        root,
        text="儲存",
        command=save,
        bg="#1f4b3a",
        fg="#ffffff",
        activebackground="#16382b",
        activeforeground="#ffffff",
        font=(family, 13),
        relief="flat",
        padx=22,
        pady=8,
        cursor="hand2",
    )
    button.pack(anchor="e", padx=28, pady=(8, 24))


def _temperature_row(tk, root, caption: str, variable, family: str, low: int, high: int) -> None:
    tk.Label(
        root,
        text=caption,
        bg="#f6f4f1",
        fg="#1c1c1c",
        font=(family, 12),
    ).pack(anchor="w", padx=28, pady=(8, 0))
    row = tk.Frame(root, bg="#f6f4f1")
    row.pack(fill="x", padx=28)
    number = tk.Label(row, text="", bg="#f6f4f1", fg="#1c1c1c", font=(family, 22), width=6, anchor="w")
    number.pack(side="left")
    width = 280
    canvas = tk.Canvas(row, width=width, height=28, bg="#f6f4f1", highlightthickness=0)
    canvas.pack(side="left", fill="x", expand=True)

    def redraw(*_args) -> None:
        value = min(high, max(low, round(float(variable.get()))))
        span = max(1, high - low)
        left, right = 8, width - 8
        knob = left + (value - low) / span * (right - left)
        canvas.delete("all")
        canvas.create_line(left, 14, right, 14, fill="#e4ddd4", width=6, capstyle="round")
        canvas.create_line(left, 14, knob, 14, fill="#1f4b3a", width=6, capstyle="round")
        canvas.create_oval(knob - 8, 6, knob + 8, 22, fill="#1f4b3a", outline="#1f4b3a")
        number.configure(text=f"{value}°C")

    def drag(event) -> None:
        left, right = 8, width - 8
        ratio = min(1, max(0, (event.x - left) / (right - left)))
        variable.set(round(low + ratio * (high - low)))

    canvas.bind("<Button-1>", drag)
    canvas.bind("<B1-Motion>", drag)
    variable.trace_add("write", redraw)
    redraw()


def _choice_row(tk, ttk, root, before: str, variable, labels: list[str], after: str, family: str) -> None:
    row = tk.Frame(root, bg="#f6f4f1")
    row.pack(fill="x", padx=28, pady=4)
    tk.Label(row, text=before, bg="#f6f4f1", fg="#1c1c1c", font=(family, 12)).pack(side="left")
    box = ttk.Combobox(row, textvariable=variable, values=labels, state="readonly", width=8, font=(family, 12))
    box.pack(side="left", padx=8)
    if after:
        tk.Label(row, text=after, bg="#f6f4f1", fg="#1c1c1c", font=(family, 12)).pack(side="left")


def _choice_var(tk, seconds: float, holds: list[tuple[float, str]], labels: list[str]):
    label = duration_label(seconds)
    if label not in labels:
        labels.append(label)
        holds.append((seconds, label))
    return tk.StringVar(value=label)


def _seconds(label: str, holds: list[tuple[float, str]]) -> float:
    for value, text in holds:
        if text == label:
            return value
    return 0


def _font_family(tk) -> str:
    import tkinter.font as tkfont

    try:
        families = set(tkfont.families())
    except tk.TclError:
        return "TkDefaultFont"
    for name in (
        "Microsoft JhengHei UI",
        "Microsoft JhengHei",
        "PingFang TC",
        "Noto Sans CJK TC",
        "Noto Sans CJK JP",
        "WenQuanYi Micro Hei",
        "Source Han Sans TC",
    ):
        if name in families:
            return name
    return "TkDefaultFont"
