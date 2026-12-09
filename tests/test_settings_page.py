import json
from urllib.request import Request, urlopen

from roomfan.config import load_config, save_config, settings_from_dict
from roomfan.settings_page import apply_device, listed_devices, start_in_background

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


def test_the_page_saves_temperatures_and_hides_the_token(tmp_path):
    path = tmp_path / "config.json"
    save_config(path, _settings())
    server = start_in_background(path, releases=lambda: [{"tag_name": "v0.1.1", "name": "v0.1.1 點兩下就開始", "draft": False}])
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        page = urlopen(base + "/").read().decode("utf-8")
        assert "黑夜模式" in page
        assert "製作名單 / 感恩專區" in page
        assert "蝦默" not in page
        assert "歷史版本" in page
        assert "is-collapsed" in page
        settings = json.loads(urlopen(base + "/api/settings").read().decode("utf-8"))
        assert settings["name"] == "桌旁排風扇"
        assert "token" not in settings
        body = json.dumps(
            {
                "on_celsius": 86,
                "off_celsius": 74,
                "on_hold_seconds": 60,
                "off_hold_seconds": 180,
                "min_on_seconds": 180,
                "active_from": "10:00",
                "active_until": "18:00",
            }
        ).encode("utf-8")
        saved = json.loads(
            urlopen(Request(base + "/api/settings", data=body, method="POST")).read().decode("utf-8")
        )
        assert saved["ok"] is True
        loaded = load_config(path)
        assert loaded.on_celsius == 86
        assert loaded.off_celsius == 74
        assert loaded.active_from == "10:00"
        assert loaded.active_until == "18:00"
        assert "只在指定的時間打開" in page
        assert "平日" in page
        assert loaded.plug.token == TOKEN
        releases = json.loads(urlopen(base + "/api/releases").read().decode("utf-8"))
        assert releases[0]["tag_name"] == "v0.1.1"
        assert settings["devices"][0]["label"] == "風扇"
        assert "token" not in settings["devices"][0]
    finally:
        server.shutdown()
        server.server_close()


def test_a_light_can_stop_following_and_still_be_switched(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    save_config(
        path,
        settings_from_dict(
            {
                "plug": {
                    "name": "桌旁排風扇",
                    "mode": "lan",
                    "ip": "192.168.1.20",
                    "token": TOKEN,
                    "did": "fan",
                    "role": "fan",
                },
                "devices": [
                    {
                        "name": "桌旁排風扇",
                        "mode": "lan",
                        "ip": "192.168.1.20",
                        "token": TOKEN,
                        "did": "fan",
                        "role": "fan",
                    },
                    {
                        "name": "桌燈",
                        "mode": "lan",
                        "ip": "192.168.1.21",
                        "token": TOKEN,
                        "did": "lamp",
                        "role": "light",
                    },
                ],
            }
        ),
    )
    apply_device(path, {"index": 1, "follow": False})
    loaded = load_config(path)
    assert loaded.devices[1].follow is False
    assert loaded.devices[0].follow is True
    calls = []

    class Stub:
        def set_on(self, on):
            calls.append(on)

    monkeypatch.setattr("roomfan.settings_page.build_plug", lambda settings, plug: Stub())
    apply_device(path, {"index": 1, "on": True})
    assert calls == [True]
    assert listed_devices(path)[1]["label"] == "電燈"
