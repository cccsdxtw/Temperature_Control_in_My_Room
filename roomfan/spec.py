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
    return [
        (siid, piid)
        for siid, piid, kind, role in control_points(spec)
        if kind == "on" and role == "switch"
    ]


def control_points(spec: dict) -> list[tuple[int, int, str, str]]:
    """Writable controls: (siid, piid, kind, role).

    kind is ``on`` for a boolean switch, ``position`` for a curtain
    target, or ``motor`` for open/close. role is light, curtain, fan,
    switch, or other.
    """
    found: list[tuple[int, int, str, str]] = []
    for service in spec.get("services") or []:
        service_type = str(service.get("type") or "")
        role = _role(service_type)
        siid = service.get("iid")
        for prop in service.get("properties") or []:
            if not _writable(prop):
                continue
            prop_type = str(prop.get("type") or "")
            if ":property:on:" in prop_type:
                found.append((int(siid), int(prop["iid"]), "on", role))
            elif ":property:target-position:" in prop_type and role == "curtain":
                found.append((int(siid), int(prop["iid"]), "position", "curtain"))
            elif ":property:motor-control:" in prop_type and role == "curtain":
                found.append((int(siid), int(prop["iid"]), "motor", "curtain"))
    return found


def _role(service_type: str) -> str:
    for key, role in (
        ("light", "light"),
        ("curtain", "curtain"),
        ("window-opener", "curtain"),
        ("fan", "fan"),
        ("switch", "switch"),
    ):
        if f":service:{key}:" in service_type:
            return role
    return "other"


def _writable(prop: dict) -> bool:
    access = prop.get("access") or []
    return not access or "write" in access


def lookup_controls(model: str, fetch=None, timeout: float = 15) -> list[tuple[int, int, str, str]]:
    spec = _load_spec(model, fetch, timeout)
    return control_points(spec) if spec else []


def lookup_switch(model: str, fetch=None, timeout: float = 15) -> list[tuple[int, int]]:
    """Return writable switch properties for a model. Empty when the spec is missing."""
    spec = _load_spec(model, fetch, timeout)
    return switch_properties(spec) if spec else []


def _load_spec(model: str, fetch, timeout: float) -> dict | None:
    if not model:
        return None
    fetch = fetch or _fetch
    try:
        page = fetch(f"https://home.miot-spec.com/spec/{model}", timeout).decode(
            "utf-8", "replace"
        )
        urn = newest_device_urn(page)
        if urn is None:
            return None
        quoted = urllib.request.quote(urn, safe="")
        raw = fetch(
            f"https://miot-spec.org/miot-spec-v2/instance?type={quoted}",
            timeout,
        )
        spec = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None
    return spec if isinstance(spec, dict) else None


def _fetch(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "roomfan"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()
