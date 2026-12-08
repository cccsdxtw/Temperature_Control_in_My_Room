import json

import pytest

from roomfan.cpu_temp import LhmReader, cpu_temperature
from roomfan.errors import TempError


def _sensor(text, value, sensor_id, raw=None):
    return {
        "Text": text,
        "Type": "Temperature",
        "SensorId": sensor_id,
        "Value": f"{value} °C",
        "RawValue": value if raw is None else raw,
        "Children": [],
    }


def _tree():
    return {
        "Text": "Sensor",
        "Children": [
            {
                "Text": "AMD Ryzen",
                "HardwareId": "/amdcpu/0",
                "Children": [
                    _sensor("Core (Tctl/Tdie)", "71,5", "/amdcpu/0/temperature/2", raw=""),
                    _sensor("Core #1", 68, "/amdcpu/0/temperature/3"),
                ],
            },
            {
                "Text": "NVIDIA",
                "Children": [_sensor("GPU Core", 90, "/gpu-nvidia/0/temperature/0")],
            },
        ],
    }


def test_prefers_cpu_tdie_over_a_hotter_gpu():
    reading = cpu_temperature(_tree())
    assert reading.label == "Core (Tctl/Tdie)"
    assert reading.celsius == 71.5


def test_intel_package_and_preferred_label():
    tree = {
        "Children": [
            _sensor("CPU Package", 64, "/intelcpu/0/temperature/0"),
            _sensor("Core #1", 61, "/intelcpu/0/temperature/1"),
        ]
    }
    assert cpu_temperature(tree).label == "CPU Package"
    chosen = cpu_temperature(tree, preferred="Core #1")
    assert chosen.label == "Core #1"
    assert chosen.celsius == 61


def test_unknown_preferred_sensor_names_the_ones_present():
    tree = {"Children": [_sensor("CPU Package", 40, "/intelcpu/0/temperature/0")]}
    with pytest.raises(TempError, match="CPU Package"):
        cpu_temperature(tree, preferred="不存在")


def test_reader_parses_a_local_payload(monkeypatch):
    payload = json.dumps(_tree()).encode()

    class Response:
        def read(self):
            return payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr("roomfan.cpu_temp.urllib.request.urlopen", lambda *a, **k: Response())
    reading = LhmReader("http://127.0.0.1:8085/data.json").read()
    assert reading.celsius == 71.5
