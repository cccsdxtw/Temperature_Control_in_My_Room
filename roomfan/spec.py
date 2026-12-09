"""Find a plug's switch property in the public MIoT spec."""

import json
import re
import urllib.request

_URN = re.compile(r"urn:miot-spec-v2:device:[0-9A-Za-z:_-]+")


def urn_version(urn: str) -> int:
    parts = urn.split(":")
    try:
        return int(parts[6])
    except (IndexError, ValueError):
        return 0


def newest_device_urn(page: str) -> str | None:
    urns = _URN.findall(page)
    if not urns:
        return None
    return max(set(urns), key=urn_version)


def switch_properties(spec: dict) -> list[tuple[int, int]]:
    found: list[tuple[int, int]] = []
    for service in spec.get("services") or []:
        if ":service:switch:" not in str(service.get("type") or ""):
            continue
        siid = service.get("iid")
        for prop in service.get("properties") or []:
            if ":property:on:" not in str(prop.get("type") or ""):
                continue
            access = prop.get("access") or []
            if access and "write" not in access:
                continue
            found.append((int(siid), int(prop["iid"])))
    return found


def lookup_switch(model: str, fetch=None, timeout: float = 15) -> list[tuple[int, int]]:
    """Return writable switch properties for a model. Empty when the spec is missing."""
    if not model:
        return []
    fetch = fetch or _fetch
    try:
        page = fetch(f"https://home.miot-spec.com/spec/{model}", timeout).decode(
            "utf-8", "replace"
        )
        urn = newest_device_urn(page)
        if urn is None:
            return []
        quoted = urllib.request.quote(urn, safe="")
        raw = fetch(
            f"https://miot-spec.org/miot-spec-v2/instance?type={quoted}",
            timeout,
        )
        spec = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return []
    return switch_properties(spec)


def _fetch(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "roomfan"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()
