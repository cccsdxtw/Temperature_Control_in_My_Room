import os

import pytest

from roomfan.cli import main
from roomfan.decide import Memory, Rule
from roomfan.errors import PlugError, RoomFanError, TempError
from roomfan.loop import acquire_lock, cycle, pid_alive

RULE = Rule(80, 70, 0, 0, 180)


class Reader:
    def __init__(self, value, label="CPU Package"):
        self.value = value
        self.label = label

    def read(self):
        if self.value is None:
            raise TempError("沒開")
        return type("Reading", (), {"celsius": self.value, "label": self.label})()


class Plug:
    def __init__(self):
        self.on = False
        self.fail_set = False
        self.sets = []

    def get_on(self):
        return self.on

    def set_on(self, on):
        self.sets.append(on)
        if self.fail_set:
            raise PlugError("拒絕")
        self.on = on


def test_cycle_turns_the_fan_on_and_then_respects_minimum_on_time():
    reader = Reader(90)
    plug = Plug()
    memory = Memory()
    result = cycle(reader, plug, memory, RULE, 10, paused=False)
    assert result.action == "on"
    assert plug.on is True
    assert memory.turned_on_at == 10

    reader.value = 50
    assert cycle(reader, plug, memory, RULE, 20, paused=False).action == "hold"
    assert plug.on is True
    assert cycle(reader, plug, memory, RULE, 200, paused=False).action == "off"
    assert plug.on is False


def test_pause_and_a_failed_command_do_not_change_the_plug():
    reader = Reader(90)
    plug = Plug()
    memory = Memory()
    paused = cycle(reader, plug, memory, RULE, 0, paused=True)
    assert paused.action == "paused"
    assert plug.sets == []

    plug.fail_set = True
    failed = cycle(reader, plug, memory, RULE, 0, paused=False)
    assert failed.action == "error"
    assert plug.on is False
    assert "開關" in failed.error


def test_lock_rejects_a_live_pid(tmp_path):
    path = tmp_path / "roomfan.lock"
    assert pid_alive(os.getpid())
    acquire_lock(path)
    try:
        with pytest.raises(RoomFanError, match="已經有一份"):
            acquire_lock(path)
    finally:
        path.unlink()


def test_pause_file_and_force_flag(tmp_path):
    assert main(["run", "--force", "on"]) == 2
    config = tmp_path / "config.json"
    assert main(["pause", "--config", str(config)]) == 0
    assert (tmp_path / "PAUSE").read_text(encoding="utf-8") == "paused\n"
    assert main(["resume", "--config", str(config)]) == 0
    assert not (tmp_path / "PAUSE").exists()
