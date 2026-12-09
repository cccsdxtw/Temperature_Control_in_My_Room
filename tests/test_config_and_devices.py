import json
from pathlib import Path

import pytest

from roomfan.cloud_devices import (
    choose_device,
    list_devices,
    locale_order,
    parse_device,
    rank,
)
from roomfan.config import load_config, save_config, settings_from_dict
from roomfan.errors import ConfigError, SetupError
from roomfan.setup_cmd import Connection, run_setup

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "0123456789abcdef0123456789abcdef"


def test_example_config_is_not_runnable_yet():
    with pytest.raises(ConfigError):
        load_config(ROOT / "config.example.json")


def test_settings_roundtrip_rejects_a_flat_threshold(tmp_path):
    path = tmp_path / "config.json"
    settings = settings_from_dict(
        {
            "on_celsius": 80,
            "off_celsius": 70,
            "plug": {
                "name": "桌旁排風扇",
                "mode": "lan",
                "ip": "192.168.1.20",
                "token": TOKEN,
                "model": "cuco.plug.v3",
                "did": "123",
                "locale": "sg",
                "siid": 2,
                "piid": 1,
            },
        }
    )
    save_config(path, settings)
    loaded = load_config(path)
    assert loaded.plug.name == "桌旁排風扇"
    assert loaded.on_celsius == 80
    with pytest.raises(ConfigError, match="高於"):
        settings_from_dict(
            {
                "on_celsius": 70,
                "off_celsius": 70,
                "plug": {"mode": "lan", "ip": "192.168.1.20", "token": TOKEN},
            }
        )


def test_list_devices_keeps_the_copy_that_has_a_token():
    class Account:
        def get_devices(self, country):
            if country == "cn":
                raise RuntimeError("沒有這個伺服器")
            if country != "sg":
                return []
            return [
                {
                    "did": "fan",
                    "name": "桌旁排風扇",
                    "model": "cuco.plug.v3",
                    "localip": "192.168.1.20",
                    "token": TOKEN,
                    "mac": "aa",
                    "isOnline": True,
                },
                {"name": "沒有編號"},
            ]

    devices = list_devices(Account(), locale_order("sg"))
    assert [device.name for device in devices] == ["桌旁排風扇"]
    assert devices[0].locale == "sg"
    assert rank(devices[0])[0] == 0


def test_choose_by_exact_name_or_number():
    fan = parse_device(
        {"did": "1", "name": "桌旁排風扇", "model": "cuco.plug.v3", "token": TOKEN},
        "sg",
    )
    light = parse_device({"did": "2", "name": "燈", "model": "yeelink.light"}, "sg")
    assert choose_device([light, fan], "桌旁排風扇", input_fn=lambda prompt: "0") is fan
    answers = iter(["9", "2"])
    chosen = choose_device([light, fan], None, input_fn=lambda prompt: next(answers))
    assert chosen.name == "燈"
    with pytest.raises(SetupError):
        choose_device([fan], "不存在", input_fn=lambda prompt: "1")


class Account:
    def get_devices(self, country):
        if country != "sg":
            return []
        return [
            {
                "did": "fan",
                "name": "桌旁排風扇",
                "model": "cuco.plug.v3",
                "localip": "192.168.1.20",
                "token": TOKEN,
                "mac": "aa:bb",
                "isOnline": True,
            }
        ]


def test_setup_saves_lan_mode_without_the_password(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"on_celsius": 88, "off_celsius": 60}), encoding="utf-8")

    def connect(device, pairs, username, password, cloud):
        return Connection("lan", 2, 1, False, "")

    run_setup(
        path,
        "user",
        "secret",
        name="桌旁排風扇",
        cloud=Account(),
        lookup=lambda model: [(2, 1)],
        connect=connect,
    )
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["plug"]["mode"] == "lan"
    assert saved["plug"]["token"] == TOKEN
    assert saved["cloud"]["password"] == ""
    assert saved["on_celsius"] == 88
    assert saved["off_celsius"] == 60


def test_setup_stores_the_password_only_after_a_yes(tmp_path):
    path = tmp_path / "config.json"

    def connect(device, pairs, username, password, cloud):
        return Connection("cloud", 4, 1, True, "連不到")

    run_setup(
        path,
        "user",
        "secret",
        name="桌旁排風扇",
        cloud=Account(),
        lookup=lambda model: [],
        connect=connect,
        confirm_fn=lambda prompt: True,
    )
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["plug"]["mode"] == "cloud"
    assert saved["plug"]["siid"] == 4
    assert saved["cloud"] == {"username": "user", "password": "secret"}


def test_setup_refuses_to_store_a_password_unless_agreed(tmp_path):
    path = tmp_path / "config.json"

    def connect(device, pairs, username, password, cloud):
        return Connection("cloud", 2, 1, True, "連不到")

    with pytest.raises(SetupError, match="已取消"):
        run_setup(
            path,
            "user",
            "secret",
            name="桌旁排風扇",
            cloud=Account(),
            lookup=lambda model: [],
            connect=connect,
            confirm_fn=lambda prompt: False,
        )
    assert not path.exists()


def test_setup_keeps_the_fan_the_light_and_the_curtain(tmp_path):
    class Home:
        def get_devices(self, country):
            if country != "sg":
                return []
            return [
                {
                    "did": "fan",
                    "name": "桌旁排風扇",
                    "model": "cuco.plug.v3",
                    "localip": "192.168.1.20",
                    "token": TOKEN,
                    "mac": "aa",
                    "isOnline": True,
                },
                {
                    "did": "lamp",
                    "name": "桌燈",
                    "model": "yeelink.light.lamp",
                    "localip": "192.168.1.21",
                    "token": TOKEN,
                    "mac": "bb",
                    "isOnline": True,
                },
                {
                    "did": "curtain",
                    "name": "窗簾",
                    "model": "lumi.curtain",
                    "localip": "192.168.1.22",
                    "token": TOKEN,
                    "mac": "cc",
                    "isOnline": True,
                },
            ]

    def lookup(model):
        if "light" in model:
            return [(2, 1, "on", "light")]
        if "curtain" in model:
            return [(2, 3, "position", "curtain")]
        return [(2, 1, "on", "fan")]

    def connect(device, pairs, username, password, cloud):
        return Connection("lan", pairs[0][0], pairs[0][1], False, "")

    path = tmp_path / "config.json"
    answers = iter(["1 2 3"])
    run_setup(
        path,
        "user",
        "secret",
        cloud=Home(),
        lookup=lookup,
        connect=connect,
        input_fn=lambda prompt: next(answers),
    )
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [item["name"] for item in saved["devices"]] == ["桌旁排風扇", "桌燈", "窗簾"]
    assert saved["plug"]["role"] == "fan"
    assert saved["devices"][1]["role"] == "light"
    assert saved["devices"][2]["kind"] == "position"
    assert saved["cloud"]["password"] == ""
