"""Command line for the CPU fan controller."""

import argparse
import getpass
import logging
import os
import sys
import threading
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from roomfan.config import build_plug, load_config
from roomfan.decide import Memory
from roomfan.thresholds import format_clock, hours_sentence, load_rule
from roomfan.errors import RoomFanError, SetupError
from roomfan.loop import (
    acquire_lock,
    cycle,
    make_reader,
    release_lock,
    rule_from_settings,
    write_status,
)
from roomfan.lhm_launch import command_needs_admin, ensure_monitor, ensure_this_process_is_admin
from roomfan.setup_cmd import run_setup


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="roomfan",
        description="依 Windows 的 CPU 溫度，開關米家裡的排風扇插座。",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="run",
        choices=("run", "setup", "check", "once", "pause", "resume", "settings"),
    )
    parser.add_argument("--config", default="config.json")
    parser.add_argument("--tray", action="store_true", help="掛在右下角圖示欄，不留命令視窗")
    parser.add_argument("--console", action="store_true", help="在這個視窗裡看溫度")
    parser.add_argument("--name", help="setup 時直接選這個裝置名稱，例如 桌旁排風扇")
    parser.add_argument("--locale", default="sg", help="小米伺服器，台灣用 sg，中國大陸用 cn")
    parser.add_argument("--force", choices=("on", "off"), help="只配合 once：立刻開或關，用來測試插座")
    args = parser.parse_args(argv)
    if getattr(sys, "frozen", False):
        os.chdir(Path(sys.executable).resolve().parent)
    if args.force and args.command != "once":
        print("--force 只能和 once 一起用", file=sys.stderr)
        return 2

    try:
        if args.command == "setup":
            _setup(args)
            return 0
        if args.command == "pause":
            return _pause(args.config, True)
        if args.command == "resume":
            return _pause(args.config, False)
        if args.command == "settings":
            from roomfan.settings_ui import open_settings

            return open_settings(args.config)
        if command_needs_admin(args.command, args.force):
            forwarded = list(argv) if argv is not None else sys.argv[1:]
            if not ensure_this_process_is_admin(forwarded or [args.command]):
                return 0
        settings = load_config(args.config)
        if args.command == "check":
            return _check(settings, args.config)
        if args.command == "once":
            return _once(settings, args.config, args.force)
        return _run_or_tray(settings, args)
    except RoomFanError as exc:
        print(exc, file=sys.stderr)
        return 1


def _setup(args) -> None:
    try:
        username = input("小米帳號（手機號或信箱）：").strip()
        password = getpass.getpass("小米密碼（輸入時不會顯示）：")
    except EOFError as exc:
        raise SetupError("請在命令列視窗裡執行 setup，才能輸入帳號密碼。") from exc
    if not username or not password:
        raise SetupError("帳號和密碼都不能是空的")
    run_setup(
        args.config,
        username,
        password,
        locale=args.locale,
        name=args.name,
    )


def _check(settings, config_path) -> int:
    _ensure_temperature(settings, config_path)
    reading = make_reader(settings).read()
    plug_on = build_plug(settings).get_on()
    print(f"{reading.label}  {reading.celsius:.1f}°C")
    print(f"{settings.plug.name}  {'開' if plug_on else '關'}  （{settings.plug.mode}）")
    print(
        f"規則：高於 {settings.on_celsius:g}°C 持續 {settings.on_hold_seconds:g} 秒打開，"
        f"低於 {settings.off_celsius:g}°C 持續 {settings.off_hold_seconds:g} 秒關掉。"
    )
    return 0


def _once(settings, config_path, force: str | None) -> int:
    plug = build_plug(settings)
    if force:
        plug.set_on(force == "on")
        state = plug.get_on()
        print(
            f"已送出{'開' if force == 'on' else '關'}。"
            f"「{settings.plug.name}」現在讀到{'開' if state else '關'}。"
        )
        return 0
    _ensure_temperature(settings, config_path)
    result = cycle(
        make_reader(settings),
        plug,
        Memory(),
        rule_from_settings(settings),
        time.monotonic(),
        paused=False,
    )
    _print_result(settings, result)
    print("once 只看這一輪。持續時間還沒到的話不會開關；平常請用 run。")
    return 1 if result.error else 0


def _pause(config_path, paused: bool) -> int:
    path = Path(config_path).resolve().parent / "PAUSE"
    if paused:
        path.write_text("paused\n", encoding="utf-8")
        print("已暫停。正在跑的程式下一輪起不會再開關插座。")
    else:
        if path.exists():
            path.unlink()
        print("已恢復。")
    return 0


def _run_or_tray(settings, args) -> int:
    from roomfan.tray_app import run_in_tray, should_use_tray

    interactive = sys.stderr is not None and sys.stderr.isatty()
    if should_use_tray(
        tray=args.tray,
        console=args.console,
        frozen=bool(getattr(sys, "frozen", False)),
        windows=sys.platform.startswith("win"),
        interactive=interactive,
    ):
        return run_in_tray(lambda stop: _run(settings, args.config, stop=stop), args.config)
    return _run(settings, args.config)


def _run(settings, config_path, stop: threading.Event | None = None) -> int:
    base = Path(config_path).resolve().parent
    _configure_logging(base / "roomfan.log")
    lock = base / "roomfan.lock"
    pause_path = base / "PAUSE"
    status_path = base / "status.json"
    acquire_lock(lock)
    log = logging.getLogger("roomfan")
    try:
        _ensure_temperature(settings, config_path)
        reader = make_reader(settings)
        plug = build_plug(settings)
        memory = Memory()
        rule = rule_from_settings(settings)
        last_config_error = ""
        log.info(
            "開始監控。高於 %s°C 持續 %s 秒打開「%s」，低於 %s°C 持續 %s 秒關掉。",
            _num(settings.on_celsius),
            _num(settings.on_hold_seconds),
            settings.plug.name,
            _num(settings.off_celsius),
            _num(settings.off_hold_seconds),
        )
        announced_pause = False
        last_ensure = time.monotonic()
        last_error = ""
        last_error_at = 0.0
        last_heartbeat = time.monotonic()
        first = True
        while True:
            started = time.monotonic()
            try:
                fresh = load_rule(config_path)
            except RoomFanError as exc:
                text = str(exc)
                if text != last_config_error:
                    log.warning("%s", text)
                    last_config_error = text
            else:
                last_config_error = ""
                if fresh != rule:
                    rule = fresh
                    log.info(
                        "已改成高於 %s°C 持續 %s 秒打開，低於 %s°C 持續 %s 秒關掉。%s",
                        _num(rule.on_celsius),
                        _num(rule.on_hold_seconds),
                        _num(rule.off_celsius),
                        _num(rule.off_hold_seconds),
                        _hours_log(rule),
                    )
            paused = pause_path.exists()
            result = cycle(reader, plug, memory, rule, started, paused)
            try:
                write_status(
                    status_path,
                    result,
                    datetime.now().astimezone().isoformat(timespec="seconds"),
                )
            except OSError as exc:
                log.warning("寫不到狀態檔：%s", exc)
            if paused and not announced_pause:
                log.info("暫停中。執行 python -m roomfan resume 會恢復。")
                announced_pause = True
            if not paused:
                announced_pause = False
            if first or result.action in {"on", "off"}:
                log.info(
                    "CPU %s°C（%s），「%s」目前%s，這一輪：%s",
                    _num(result.temp) if result.temp is not None else "未知",
                    result.sensor or "無",
                    settings.plug.name,
                    _on_off(result.plug_on),
                    _action_text(result.action),
                )
                first = False
            if result.error and "CPU 溫度" in result.error and started - last_ensure >= 120:
                try:
                    _ensure_temperature(settings, config_path)
                except RoomFanError as exc:
                    log.warning("%s", exc)
                last_ensure = started
            if result.error and (result.error != last_error or started - last_error_at >= 60):
                log.warning(result.error)
                last_error = result.error
                last_error_at = started
            if not result.error:
                last_error = ""
            if started - last_heartbeat >= 300 and not first:
                log.info(
                    "溫度 %s°C（%s），插座%s",
                    _num(result.temp) if result.temp is not None else "未知",
                    result.sensor or "無",
                    _on_off(result.plug_on),
                )
                last_heartbeat = started
            wait = max(1.0, settings.poll_seconds - (time.monotonic() - started))
            if stop is not None:
                if stop.wait(wait):
                    log.info("已停止，插座維持現在的開關。")
                    return 0
            else:
                time.sleep(wait)
    except KeyboardInterrupt:
        log.info("已停止，插座維持現在的開關。")
        print("已停止，插座維持現在的開關。")
        return 0
    finally:
        release_lock(lock)


def _ensure_temperature(settings, config_path) -> None:
    ensure_monitor(settings.lhm_url, Path(config_path).resolve().parent)


def _print_result(settings, result) -> None:
    temp = f"{result.temp:.1f}°C" if result.temp is not None else "未知"
    print(f"{result.sensor or 'CPU'}  {temp}")
    print(f"{settings.plug.name}  {_on_off(result.plug_on)}  這一輪：{_action_text(result.action)}")
    if result.error:
        print(result.error)


def _configure_logging(path: Path) -> None:
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = RotatingFileHandler(path, maxBytes=512_000, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    if sys.stderr is not None and sys.stderr.isatty():
        console = logging.StreamHandler()
        console.setFormatter(formatter)
        root.addHandler(console)
    logging.getLogger("miio").setLevel(logging.WARNING)
    logging.getLogger("micloud").setLevel(logging.WARNING)


def _on_off(value: bool | None) -> str:
    if value is True:
        return "開"
    if value is False:
        return "關"
    return "未知"


def _action_text(action: str) -> str:
    return {
        "on": "打開",
        "off": "關掉",
        "hold": "維持",
        "paused": "暫停",
        "error": "失敗",
    }.get(action, action)


def _hours_log(rule) -> str:
    windows = [(format_clock(start), format_clock(end)) for start, end in rule.windows]
    if not windows and rule.active_from is not None and rule.active_until is not None:
        windows = [(format_clock(rule.active_from), format_clock(rule.active_until))]
    text = hours_sentence(windows, rule.weekdays)
    return f" {text}" if text else ""


def _num(value: float) -> str:
    return f"{value:g}"
