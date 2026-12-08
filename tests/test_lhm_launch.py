import json
import zipfile
from io import BytesIO
from xml.etree import ElementTree as ET

import pytest

from roomfan.errors import TempError
from roomfan.lhm_launch import (
    choose_asset,
    command_needs_admin,
    ensure_monitor,
    ensure_this_process_is_admin,
    update_lhm_config,
)

CPU_JSON = json.dumps(
    {
        "Children": [
            {
                "Text": "CPU Package",
                "Type": "Temperature",
                "SensorId": "/intelcpu/0/temperature/0",
                "Value": "40 °C",
                "RawValue": 40,
                "Children": [],
            }
        ]
    }
).encode()


def test_choose_asset_prefers_the_windows_zip_over_the_net10_build():
    release = {
        "assets": [
            {"name": "LibreHardwareMonitor.NET.10.zip", "browser_download_url": "https://example.test/net.zip"},
            {"name": "LibreHardwareMonitor.zip", "browser_download_url": "https://example.test/lhm.zip"},
        ]
    }
    assert choose_asset(release) == "https://example.test/lhm.zip"


def test_update_keeps_unrelated_settings(tmp_path):
    path = tmp_path / "LibreHardwareMonitor.config"
    root = ET.Element("configuration")
    settings = ET.SubElement(root, "appSettings")
    ET.SubElement(settings, "add", {"key": "plotMenuItem", "value": "true"})
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    update_lhm_config(path, {"runWebServerMenuItem": "true", "listenerIp": "127.0.0.1"})
    keys = {node.get("key"): node.get("value") for node in ET.parse(path).findall("./appSettings/add")}
    assert keys["plotMenuItem"] == "true"
    assert keys["runWebServerMenuItem"] == "true"
    assert keys["listenerIp"] == "127.0.0.1"


def test_already_answering_does_not_download(tmp_path):
    def fetch(url):
        raise AssertionError(url)

    def opener(request, timeout):
        class Response:
            def read(self):
                return CPU_JSON

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        return Response()

    import roomfan.cpu_temp as cpu_temp

    original = cpu_temp.urllib.request.urlopen
    cpu_temp.urllib.request.urlopen = opener
    try:
        assert (
            ensure_monitor(
                "http://127.0.0.1:8085/data.json",
                tmp_path,
                fetch=fetch,
                platform_name="win32",
            )
            is None
        )
    finally:
        cpu_temp.urllib.request.urlopen = original


def test_downloads_once_and_starts_in_the_background(tmp_path):
    archive = BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("LibreHardwareMonitor.exe", b"MZ")
        bundle.writestr("LibreHardwareMonitor.exe.config", b"<configuration/>")
    blob = archive.getvalue()
    calls = {"fetches": [], "starts": 0, "up": False}

    def fetch(url):
        calls["fetches"].append(url)
        if "api.github.com" in url:
            return json.dumps(
                {
                    "assets": [
                        {
                            "name": "LibreHardwareMonitor.NET.10.zip",
                            "browser_download_url": "https://example.test/net.zip",
                        },
                        {
                            "name": "LibreHardwareMonitor.zip",
                            "browser_download_url": "https://example.test/lhm.zip",
                        },
                    ]
                }
            ).encode()
        assert url == "https://example.test/lhm.zip"
        return blob

    def start(exe):
        calls["starts"] += 1
        calls["up"] = True
        assert exe.name == "LibreHardwareMonitor.exe"

    import roomfan.cpu_temp as cpu_temp

    original = cpu_temp.urllib.request.urlopen

    def opener(request, timeout):
        if not calls["up"]:
            raise OSError("down")

        class Response:
            def read(self):
                return CPU_JSON

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        return Response()

    cpu_temp.urllib.request.urlopen = opener
    try:
        exe = ensure_monitor(
            "http://127.0.0.1:8085/data.json",
            tmp_path,
            fetch=fetch,
            start=start,
            stop=lambda: None,
            running=lambda: False,
            platform_name="win32",
            sleep=lambda seconds: None,
            attempts=2,
        )
    finally:
        cpu_temp.urllib.request.urlopen = original

    assert calls["starts"] == 1
    assert exe is not None and exe.is_file()
    keys = {
        node.get("key"): node.get("value")
        for node in ET.parse(exe.with_name("LibreHardwareMonitor.config")).findall("./appSettings/add")
    }
    assert keys["runWebServerMenuItem"] == "true"
    assert keys["listenerPort"] == "8085"
    assert keys["listenerIp"] == "127.0.0.1"
    runtime = (exe.parent / "LibreHardwareMonitor.exe.config").read_bytes()
    assert runtime == b"<configuration/>"

    calls["fetches"].clear()
    calls["up"] = False
    calls["starts"] = 0
    cpu_temp.urllib.request.urlopen = opener
    try:
        ensure_monitor(
            "http://127.0.0.1:8085/data.json",
            tmp_path,
            fetch=fetch,
            start=start,
            stop=lambda: None,
            running=lambda: False,
            platform_name="win32",
            sleep=lambda seconds: None,
            attempts=2,
        )
    finally:
        cpu_temp.urllib.request.urlopen = original
    assert calls["fetches"] == []
    assert calls["starts"] == 1


def test_roomfan_relaunches_itself_and_then_opens_the_monitor():
    assert command_needs_admin("run") is True
    assert command_needs_admin("check") is True
    assert command_needs_admin("once", None) is True
    assert command_needs_admin("once", "on") is False
    assert command_needs_admin("setup") is False

    launched = {}

    def relaunch(argv):
        launched["argv"] = argv

    assert (
        ensure_this_process_is_admin(
            ["run", "--config", "config.json"],
            is_admin=lambda: False,
            relaunch=relaunch,
            platform_name="win32",
        )
        is False
    )
    assert launched["argv"] == ["run", "--config", "config.json"]
    assert (
        ensure_this_process_is_admin(
            ["run"],
            is_admin=lambda: True,
            relaunch=lambda argv: (_ for _ in ()).throw(AssertionError(argv)),
            platform_name="win32",
        )
        is True
    )
    assert (
        ensure_this_process_is_admin(
            ["run"],
            is_admin=lambda: False,
            relaunch=lambda argv: (_ for _ in ()).throw(AssertionError(argv)),
            platform_name="linux",
        )
        is True
    )


def test_linux_does_not_pretend_it_can_read_the_cpu(tmp_path):
    with pytest.raises(TempError, match="Windows"):
        ensure_monitor(
            "http://127.0.0.1:8085/data.json",
            tmp_path,
            fetch=lambda url: b"",
            platform_name="linux",
            sleep=lambda seconds: None,
            attempts=1,
        )
