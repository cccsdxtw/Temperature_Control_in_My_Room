import json

import pytest

from roomfan.config import load_config, save_config, settings_from_dict
from roomfan.errors import ConfigError
from roomfan.thresholds import (
    Thresholds,
    describe,
    read_thresholds,
    validation_message,
    write_thresholds,
)

TOKEN = "0123456789abcdef0123456789abcdef"


def _settings():
    return settings_from_dict(
        {
            "on_celsius": 80,
            "off_celsius": 70,
            "plug": {
                "name": "桌旁排風扇",
                "mode": "lan",
                "ip": "192.168.1.20",
                "token": TOKEN,
            },
        }
    )


def test_opening_temperature_must_stay_above_the_closing_one():
    assert "高於" in validation_message(Thresholds(70, 70, 60, 180, 180))
    assert validation_message(Thresholds(82, 74, 60, 180, 180)) == ""


def test_saving_keeps_the_plug_and_changes_only_the_temperatures(tmp_path):
    path = tmp_path / "config.json"
    save_config(path, _settings())
    write_thresholds(path, Thresholds(86, 75, 30, 120, 180))
    loaded = load_config(path)
    assert loaded.on_celsius == 86
    assert loaded.off_celsius == 75
    assert loaded.on_hold_seconds == 30
    assert loaded.plug.token == TOKEN
    assert loaded.plug.name == "桌旁排風扇"


def test_saving_before_setup_remembers_the_choice(tmp_path):
    path = tmp_path / "config.json"
    write_thresholds(path, Thresholds(90, 78, 60, 180, 300))
    assert read_thresholds(path).on_celsius == 90
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert "token" not in raw.get("plug", {})
    with pytest.raises(ConfigError):
        load_config(path)


def test_a_time_window_is_saved_with_the_plug(tmp_path):
    path = tmp_path / "config.json"
    save_config(path, _settings())
    write_thresholds(path, Thresholds(80, 70, 60, 180, 180, "10:00", "18:00"))
    loaded = load_config(path)
    assert loaded.active_from == "10:00"
    assert loaded.active_until == "18:00"
    assert loaded.plug.token == TOKEN
    text = describe(read_thresholds(path))
    assert "10:00 到 18:00" in text
    assert "一起填" in validation_message(Thresholds(80, 70, 60, 180, 180, "10:00", ""))
    assert "不同" in validation_message(Thresholds(80, 70, 60, 180, 180, "10:00", "10:00"))


def test_several_windows_and_weekdays_round_trip(tmp_path):
    path = tmp_path / "config.json"
    save_config(path, _settings())
    write_thresholds(
        path,
        Thresholds(80, 70, 60, 180, 180, "", "", (("08:00", "09:00"), ("18:00", "19:00")), (1, 2, 3, 4, 5)),
    )
    loaded = load_config(path)
    assert loaded.windows == (("08:00", "09:00"), ("18:00", "19:00"))
    assert loaded.weekdays == (1, 2, 3, 4, 5)
    assert loaded.active_from == ""
    assert loaded.plug.token == TOKEN
    text = describe(read_thresholds(path))
    assert "平日" in text
    assert "08:00 到 09:00" in text
    assert "18:00 到 19:00" in text


def test_description_is_the_sentence_a_person_reads():
    text = describe(Thresholds(80, 70, 60, 180, 180))
    assert "80°C" in text
    assert "1 分鐘" in text
    assert "3 分鐘" in text
