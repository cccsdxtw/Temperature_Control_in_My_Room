from pathlib import Path

from roomfan.tray_app import (
    describe_status,
    fan_image,
    settings_command,
    should_use_tray,
    toggle_pause,
)
from scripts.start_here import tray_process_args


def test_a_windowed_or_explicit_launch_uses_the_tray():
    assert should_use_tray(tray=True, console=False, frozen=False, windows=True, interactive=True) is True
    assert should_use_tray(tray=False, console=False, frozen=True, windows=True, interactive=False) is True
    assert should_use_tray(tray=False, console=False, frozen=False, windows=True, interactive=False) is True
    assert should_use_tray(tray=True, console=True, frozen=True, windows=True, interactive=False) is False
    assert should_use_tray(tray=False, console=False, frozen=False, windows=False, interactive=True) is False
    assert should_use_tray(tray=False, console=False, frozen=False, windows=True, interactive=True) is False


def test_tooltip_names_the_temperature_and_the_fan():
    status = {"cpu_celsius": 82.0, "plug_on": True}
    assert describe_status(status, False, "桌旁排風扇") == ("CPU 82°C，桌旁排風扇開", "on")
    assert describe_status({"cpu_celsius": 60, "plug_on": False}, False, "桌旁排風扇")[1] == "off"
    assert describe_status(status, True, "桌旁排風扇") == ("CPU 82°C，桌旁排風扇 暫停", "paused")
    assert describe_status(None, False, "排風扇")[1] == "unknown"


def test_icon_color_follows_the_fan():
    assert fan_image("on").getpixel((32, 12)) == (44, 115, 56, 255)
    assert fan_image("off").getpixel((32, 12)) != fan_image("on").getpixel((32, 12))
    assert fan_image("paused").getpixel((32, 32))[3] > 0


def test_pause_file_toggles(tmp_path):
    path = tmp_path / "PAUSE"
    assert toggle_pause(path) is True
    assert path.read_text(encoding="utf-8") == "paused\n"
    assert toggle_pause(path) is False
    assert not path.exists()


def test_settings_open_in_the_same_program():
    assert settings_command(r"C:\fan\RoomFan.exe", r"C:\fan\config.json", frozen=True) == [
        r"C:\fan\RoomFan.exe",
        "settings",
        "--config",
        r"C:\fan\config.json",
    ]
    assert settings_command(r"C:\fan\pythonw.exe", "config.json", frozen=False)[1:3] == ["-m", "roomfan"]


def test_double_click_starts_pythonw_in_the_tray(tmp_path):
    python = tmp_path / "python.exe"
    python.write_text("", encoding="utf-8")
    pythonw = tmp_path / "pythonw.exe"
    pythonw.write_text("", encoding="utf-8")
    assert tray_process_args(python) == [str(pythonw), "-m", "roomfan", "run", "--tray"]
