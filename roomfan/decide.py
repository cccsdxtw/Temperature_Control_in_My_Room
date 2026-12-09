"""When to switch the fan.

The on and off temperatures are separate so a reading that sits on the
boundary does not chatter. A spike has to last ``on_hold_seconds`` before the
fan starts, and the fan then stays on for at least ``min_on_seconds``.
"""

from dataclasses import dataclass


@dataclass
class Rule:
    on_celsius: float
    off_celsius: float
    on_hold_seconds: float
    off_hold_seconds: float
    min_on_seconds: float
    active_from: int | None = None
    active_until: int | None = None
    windows: tuple[tuple[int, int], ...] = ()
    weekdays: tuple[int, ...] = ()


@dataclass
class Memory:
    above_since: float | None = None
    below_since: float | None = None
    turned_on_at: float | None = None


def minute_in_window(minute: int, start: int, end: int) -> bool:
    """True from ``start`` inclusive until ``end`` exclusive, including overnight."""
    if start == end:
        return False
    if start < end:
        return start <= minute < end
    return minute >= start or minute < end


def schedule_open(rule: Rule, minute: int | None, weekday: int | None = None) -> bool:
    windows = list(rule.windows)
    if rule.active_from is not None and rule.active_until is not None:
        windows.append((rule.active_from, rule.active_until))
    if rule.weekdays and weekday is not None and weekday not in rule.weekdays:
        return False
    if not windows or minute is None:
        return True
    return any(minute_in_window(minute, start, end) for start, end in windows)


def decide(
    temp: float | None,
    plug_on: bool | None,
    now: float,
    memory: Memory,
    rule: Rule,
    minute: int | None = None,
    weekday: int | None = None,
) -> str:
    """Return ``on``, ``off``, or ``hold``.

    ``now`` is a monotonic clock. A missing temperature keeps the previous
    timers and does not change the plug. ``turned_on_at`` is also set by the
    caller after a successful on command, so a slow status read cannot cancel
    the minimum on time.
    """
    if plug_on is True and memory.turned_on_at is None:
        memory.turned_on_at = now
    elif (
        plug_on is False
        and memory.turned_on_at is not None
        and now - memory.turned_on_at >= rule.min_on_seconds
    ):
        memory.turned_on_at = None

    if not schedule_open(rule, minute, weekday):
        if plug_on is True:
            return "off"
        return "hold"

    if temp is None:
        return "hold"

    if temp >= rule.on_celsius:
        if memory.above_since is None:
            memory.above_since = now
        memory.below_since = None
        hot_long_enough = now - memory.above_since >= rule.on_hold_seconds
        if hot_long_enough and plug_on is not True:
            return "on"
        return "hold"

    if temp <= rule.off_celsius:
        if memory.below_since is None:
            memory.below_since = now
        memory.above_since = None
        cool_long_enough = now - memory.below_since >= rule.off_hold_seconds
        stayed_on = (
            memory.turned_on_at is not None
            and now - memory.turned_on_at < rule.min_on_seconds
        )
        if cool_long_enough and not stayed_on and plug_on is not False:
            return "off"
        return "hold"

    memory.above_since = None
    memory.below_since = None
    return "hold"
