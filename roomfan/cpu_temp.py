"""CPU temperature from LibreHardwareMonitor's local data.json."""

import json
import re
import urllib.request
from dataclasses import dataclass

from roomfan.errors import TempError

# First match wins. Tdie is the real silicon temperature; Tctl on some Ryzen
# chips adds an offset. Intel publishes one package temperature.
CPU_LABELS = (
    "Core (Tdie)",
    "Core (Tctl/Tdie)",
    "Core (Tctl)",
    "CPU Package",
    "Package",
)

_NUMBER = re.compile(r"^-?\d+(?:[.,]\d+)?")


@dataclass(frozen=True)
class CpuReading:
    celsius: float
    label: str


def parse_number(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None
    match = _NUMBER.match(value.strip())
    if not match:
        return None
    return float(match.group(0).replace(",", "."))


def _sensor_kind(sensor_id: str) -> str | None:
    sid = sensor_id.lower()
    if "/amdcpu/" in sid or "/intelcpu/" in sid:
        return "cpu"
    if "/gpu" in sid:
        return "gpu"
    return None


def _reading(node: dict) -> float | None:
    raw = parse_number(node.get("RawValue"))
    if raw is not None:
        return raw
    return parse_number(node.get("Value"))


def cpu_temperature(tree: dict, preferred: str = "") -> CpuReading:
    """Pick the CPU temperature out of a LibreHardwareMonitor tree.

    GPU temperatures are ignored. ``preferred`` is an exact sensor label,
    used when a machine's package sensor has an unusual name.
    """
    found: dict[str, float] = {}

    def walk(node: dict) -> None:
        if not isinstance(node, dict):
            return
        sensor_id = str(node.get("SensorId") or "")
        if node.get("Type") == "Temperature" and _sensor_kind(sensor_id) == "cpu":
            label = str(node.get("Text") or "")
            value = _reading(node)
            if label and value is not None and label not in found:
                found[label] = value
        for child in node.get("Children") or []:
            walk(child)

    walk(tree)
    if not found:
        raise TempError("LibreHardwareMonitor 的資料裡沒有 CPU 溫度")

    if preferred:
        if preferred not in found:
            names = "、".join(found)
            raise TempError(f"找不到感測器「{preferred}」。這台電腦有：{names}")
        return CpuReading(found[preferred], preferred)

    for label in CPU_LABELS:
        if label in found:
            return CpuReading(found[label], label)

    cores = {
        label: value
        for label, value in found.items()
        if label.startswith("Core") and "distance" not in label.lower()
    }
    if not cores:
        names = "、".join(found)
        raise TempError(f"沒有 CPU Package 或 Tdie。請在設定指定 cpu_sensor。目前有：{names}")
    label = max(cores, key=cores.get)
    return CpuReading(cores[label], label)


class LhmReader:
    def __init__(self, url: str, sensor_name: str = "", timeout: float = 5):
        self.url = url
        self.sensor_name = sensor_name
        self.timeout = timeout

    def read(self) -> CpuReading:
        request = urllib.request.Request(self.url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = response.read()
        except OSError as exc:
            raise TempError(
                "讀不到 LibreHardwareMonitor。請確認它有開著，而且 Options → Remote Web Server 已按 Run。"
                f"（{exc}）"
            ) from exc
        try:
            tree = json.loads(payload.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise TempError("LibreHardwareMonitor 回傳的不是 JSON") from exc
        return cpu_temperature(tree, self.sensor_name)
