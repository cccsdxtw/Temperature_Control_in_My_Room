"""Browser page for the temperature settings, matching the other programs."""

import json
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from dataclasses import replace

from roomfan import __version__
from roomfan.config import build_plug, display_role, load_config, role_label, save_config
from roomfan.errors import ConfigError, PlugError
from roomfan.thresholds import (
    Thresholds,
    duration_choices,
    plug_name,
    read_thresholds,
    sentence_windows,
    write_thresholds,
)

def web_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS")) / "web"
    return Path(__file__).resolve().parent / "web"
RELEASES_URL = (
    "https://api.github.com/repos/cccsdxtw/Temperature_Control_in_My_Room/releases?per_page=20"
)
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def settings_document(path: str | Path) -> dict:
    values = read_thresholds(path)
    return {
        "name": plug_name(path),
        "version": f"v{__version__}",
        "on_celsius": values.on_celsius,
        "off_celsius": values.off_celsius,
        "on_hold_seconds": values.on_hold_seconds,
        "off_hold_seconds": values.off_hold_seconds,
        "min_on_seconds": values.min_on_seconds,
        "active_from": values.active_from,
        "active_until": values.active_until,
        "windows": [list(pair) for pair in sentence_windows(values)],
        "weekdays": list(values.weekdays),
        "holds": [{"seconds": seconds, "label": label} for seconds, label in duration_choices()],
        "devices": listed_devices(path),
    }


def save_settings_document(path: str | Path, raw: dict) -> None:
    write_thresholds(
        path,
        Thresholds(
            on_celsius=float(raw["on_celsius"]),
            off_celsius=float(raw["off_celsius"]),
            on_hold_seconds=float(raw["on_hold_seconds"]),
            off_hold_seconds=float(raw["off_hold_seconds"]),
            min_on_seconds=float(raw["min_on_seconds"]),
            active_from="" if raw.get("windows") else str(raw.get("active_from") or ""),
            active_until="" if raw.get("windows") else str(raw.get("active_until") or ""),
            windows=tuple(tuple(pair) for pair in raw.get("windows") or ()),
            weekdays=tuple(int(day) for day in raw.get("weekdays") or ()),
        ),
    )


def listed_devices(path: str | Path) -> list[dict]:
    file = Path(path)
    try:
        raw = json.loads(file.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(raw, dict):
        return []
    items = raw.get("devices")
    if not isinstance(items, list) or not items:
        plug = raw.get("plug")
        items = [plug] if isinstance(plug, dict) else []
    rows = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        role = display_role(str(item.get("name") or ""), str(item.get("role") or "switch"))
        rows.append(
            {
                "index": index,
                "name": str(item.get("name") or "裝置"),
                "role": role,
                "label": role_label(role),
                "follow": item.get("follow", True) is not False,
            }
        )
    return rows


def apply_device(path: str | Path, raw: dict) -> None:
    settings = load_config(path)
    devices = list(settings.devices) if settings.devices else [settings.plug]
    try:
        index = int(raw["index"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError("沒有這個裝置") from exc
    if index < 0 or index >= len(devices):
        raise ConfigError("沒有這個裝置")
    item = devices[index]
    if "follow" in raw:
        item = replace(item, follow=bool(raw["follow"]))
        devices[index] = item
        plug = settings.plug
        if plug.did == item.did and plug.name == item.name:
            plug = item
        settings = replace(settings, devices=tuple(devices), plug=plug)
        save_config(path, settings)
    if "on" in raw:
        try:
            build_plug(load_config(path), item).set_on(bool(raw["on"]))
        except PlugError as exc:
            raise ConfigError(str(exc)) from exc


def fetch_releases(opener=None) -> list:
    request = urllib.request.Request(
        RELEASES_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "roomfan",
        },
    )
    open_url = opener or urllib.request.urlopen
    with open_url(request, timeout=8) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, list):
        raise ConfigError("版本清單不是陣列")
    return payload


def make_handler(config_path: Path, releases=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/api/settings":
                self._json(200, settings_document(config_path))
                return
            if path == "/api/releases":
                try:
                    payload = releases() if releases else fetch_releases()
                except (OSError, urllib.error.URLError, ConfigError, json.JSONDecodeError):
                    self._json(502, {"error": "讀不到版本"})
                    return
                self._json(200, payload)
                return
            item = FILES.get(path)
            if item is None:
                self.send_error(404)
                return
            name, content_type = item
            body = (web_dir() / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            if path not in {"/api/settings", "/api/device"}:
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length") or 0)
            try:
                raw = json.loads(self.rfile.read(length).decode("utf-8"))
                if path == "/api/device":
                    apply_device(config_path, raw)
                else:
                    save_settings_document(config_path, raw)
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                self._json(400, {"error": "沒有填好"})
                return
            except ConfigError as exc:
                self._json(400, {"error": str(exc)})
                return
            self._json(200, {"ok": True})

        def _json(self, status: int, payload) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def serve_settings(config_path: str | Path, open_browser: bool = True) -> int:
    path = Path(config_path)
    try:
        read_thresholds(path)
    except ConfigError as exc:
        print(exc)
        return 1
    server = start_in_background(path)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        if not open_browser:
            return 0
        return _show_window(url)
    finally:
        server.shutdown()
        server.server_close()


def _show_window(url: str) -> int:
    try:
        import webview
    except ImportError:
        print("這台電腦沒有自己的視窗，改在瀏覽器打開。")
        print(url)
        webbrowser.open(url)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            return 0
        return 0
    print("設定視窗已打開。調好溫度後按「確定」。關掉視窗就結束。")
    webview.create_window(
        "排風扇溫度",
        url,
        width=880,
        height=960,
        min_size=(640, 720),
        background_color="#f3eee4",
        text_select=True,
    )
    webview.start()
    return 0


def open_settings(config_path: str | Path) -> int:
    return serve_settings(config_path)


def start_in_background(config_path: str | Path, releases=None):
    path = Path(config_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(path, releases))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server
