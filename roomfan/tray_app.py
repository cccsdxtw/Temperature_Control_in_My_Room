"""Keep the fan controller in the Windows notification area."""

import json
import subprocess
import sys
import threading
from pathlib import Path


def should_use_tray(*, tray: bool, console: bool, frozen: bool, windows: bool, interactive: bool) -> bool:
    if console:
        return False
    if tray or frozen:
        return True
    return bool(windows and not interactive)


def settings_command(executable: str, config_path: str, *, frozen: bool) -> list[str]:
    if frozen:
        return [executable, "settings", "--config", config_path]
    return [executable, "-m", "roomfan", "settings", "--config", config_path]


def describe_status(status: dict | None, paused: bool, name: str) -> tuple[str, str]:
    temp = None if not status else status.get("cpu_celsius")
    temp_bit = "" if temp is None else f"CPU {float(temp):g}°C，"
    if paused:
        return f"{temp_bit}{name} 暫停", "paused"
    if temp is None:
        return f"{name} 正在看溫度", "unknown"
    plug_on = status.get("plug_on") if status else None
    if plug_on is True:
        return f"{temp_bit}{name}開", "on"
    if plug_on is False:
        return f"{temp_bit}{name}關", "off"
    return f"{temp_bit}{name}未知", "unknown"


def fan_image(state: str):
    from PIL import Image, ImageDraw

    colors = {
        "on": (44, 115, 56, 255),
        "off": (138, 129, 117, 255),
        "paused": (196, 161, 90, 255),
        "unknown": (92, 107, 115, 255),
    }
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = colors.get(state, colors["unknown"])
    draw.ellipse((4, 4, 60, 60), fill=color)
    draw.ellipse((24, 24, 40, 40), fill=(255, 255, 255, 230))
    return image


def read_status(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def toggle_pause(pause_path: Path) -> bool:
    if pause_path.exists():
        pause_path.unlink()
        return False
    pause_path.write_text("paused\n", encoding="utf-8")
    return True


def run_in_tray(run_loop, config_path: str) -> int:
    base = Path(config_path).resolve().parent
    pause_path = base / "PAUSE"
    status_path = base / "status.json"
    stop = threading.Event()
    errors: list[BaseException] = []
    holder: dict = {}

    def worker():
        try:
            run_loop(stop)
        except BaseException as exc:
            errors.append(exc)
            stop.set()
            icon = holder.get("icon")
            if icon is not None:
                icon.stop()

    thread = threading.Thread(target=worker, name="roomfan", daemon=True)
    thread.start()
    thread.join(0.2)
    if errors:
        _tell(str(errors[0]))
        return 1
    try:
        _icon_loop(config_path, pause_path, status_path, stop, holder)
    finally:
        stop.set()
        thread.join(timeout=8)
    if errors:
        _tell(str(errors[0]))
        return 1
    return 0


def _icon_loop(config_path: str, pause_path: Path, status_path: Path, stop: threading.Event, holder: dict) -> None:
    import pystray
    from pystray import Menu, MenuItem

    name = _plug_name(config_path)
    icon = pystray.Icon("roomfan", fan_image("unknown"), f"{name} 正在看溫度")
    holder["icon"] = icon

    def refresh():
        while not stop.is_set():
            title, state = describe_status(read_status(status_path), pause_path.exists(), name)
            icon.title = title
            icon.icon = fan_image(state)
            stop.wait(1)

    def open_settings(_icon, _item):
        _spawn(settings_command(sys.executable, config_path, frozen=bool(getattr(sys, "frozen", False))))

    def on_pause(_icon, _item):
        toggle_pause(pause_path)

    def on_quit(_icon, _item):
        stop.set()
        icon.stop()

    icon.menu = Menu(
        MenuItem("設定溫度", open_settings, default=True),
        MenuItem(lambda _item: "恢復" if pause_path.exists() else "暫停", on_pause),
        MenuItem("結束", on_quit),
    )
    threading.Thread(target=refresh, name="roomfan-icon", daemon=True).start()
    icon.run()


def _plug_name(config_path: str) -> str:
    try:
        from roomfan.thresholds import plug_name

        return plug_name(config_path) or "排風扇"
    except Exception:
        return "排風扇"


def _spawn(command: list[str]) -> None:
    kwargs = {"close_fds": True}
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = 0x00000008 | 0x00000200
    subprocess.Popen(command, **kwargs)


def _tell(message: str) -> None:
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, "排風扇", 0x40)
            return
        except (AttributeError, OSError):
            pass
    print(message)
