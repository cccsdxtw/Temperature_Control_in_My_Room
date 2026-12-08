from roomfan.decide import Memory, Rule, decide

RULE = Rule(
    on_celsius=80,
    off_celsius=70,
    on_hold_seconds=60,
    off_hold_seconds=30,
    min_on_seconds=180,
)


def test_heat_must_last_before_the_fan_starts():
    memory = Memory()
    assert decide(85, False, 0, memory, RULE) == "hold"
    assert decide(85, False, 59, memory, RULE) == "hold"
    assert decide(85, False, 60, memory, RULE) == "on"


def test_a_dip_into_the_middle_band_resets_the_timer():
    memory = Memory()
    decide(85, False, 0, memory, RULE)
    decide(75, False, 20, memory, RULE)
    assert decide(85, False, 70, memory, RULE) == "hold"
    assert decide(85, False, 130, memory, RULE) == "on"


def test_missing_temperature_does_not_reset_or_switch():
    memory = Memory()
    decide(85, False, 0, memory, RULE)
    assert decide(None, False, 50, memory, RULE) == "hold"
    assert decide(85, False, 60, memory, RULE) == "on"


def test_already_on_is_left_alone():
    memory = Memory()
    assert decide(90, True, 0, memory, RULE) == "hold"
    assert decide(90, True, 120, memory, RULE) == "hold"


def test_minimum_on_time_blocks_an_early_shutdown():
    memory = Memory()
    assert decide(90, True, 0, memory, RULE) == "hold"
    assert decide(60, True, 30, memory, RULE) == "hold"
    assert decide(60, True, 180, memory, RULE) == "off"


def test_middle_band_holds_whichever_state_the_plug_is_in():
    assert decide(75, True, 0, Memory(), RULE) == "hold"
    assert decide(75, False, 0, Memory(), RULE) == "hold"
