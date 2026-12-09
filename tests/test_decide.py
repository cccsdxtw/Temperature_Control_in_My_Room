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


def test_the_fan_stays_off_outside_the_allowed_hours():
    rule = Rule(80, 70, 60, 30, 180, active_from=10 * 60, active_until=18 * 60)
    memory = Memory()
    assert decide(90, False, 0, memory, rule, minute=9 * 60) == "hold"
    assert decide(90, False, 60, memory, rule, minute=9 * 60 + 30) == "hold"
    assert decide(90, True, 120, memory, rule, minute=18 * 60) == "off"


def test_the_fan_can_start_inside_the_allowed_hours():
    rule = Rule(80, 70, 60, 30, 180, active_from=10 * 60, active_until=18 * 60)
    memory = Memory()
    assert decide(90, False, 0, memory, rule, minute=10 * 60) == "hold"
    assert decide(90, False, 60, memory, rule, minute=10 * 60) == "on"


def test_two_separate_hours_and_weekdays():
    rule = Rule(
        80,
        70,
        0,
        0,
        0,
        windows=((8 * 60, 9 * 60), (18 * 60, 19 * 60)),
        weekdays=(1, 2, 3, 4, 5),
    )
    assert decide(90, False, 0, Memory(), rule, minute=8 * 60 + 30, weekday=1) == "on"
    assert decide(90, False, 0, Memory(), rule, minute=12 * 60, weekday=3) == "hold"
    assert decide(90, True, 0, Memory(), rule, minute=18 * 60 + 30, weekday=6) == "off"
    assert decide(90, False, 0, Memory(), rule, minute=18 * 60 + 15, weekday=5) == "on"


def test_weekdays_without_hours_block_the_weekend():
    rule = Rule(80, 70, 0, 0, 0, weekdays=(1, 2, 3, 4, 5))
    assert decide(90, False, 0, Memory(), rule, minute=15 * 60, weekday=1) == "on"
    assert decide(90, True, 0, Memory(), rule, minute=15 * 60, weekday=7) == "off"


def test_an_overnight_window_covers_late_and_early_hours():
    rule = Rule(80, 70, 0, 0, 0, active_from=22 * 60, active_until=6 * 60)
    assert decide(90, False, 0, Memory(), rule, minute=23 * 60) == "on"
    assert decide(90, False, 0, Memory(), rule, minute=5 * 60) == "on"
    assert decide(90, False, 0, Memory(), rule, minute=12 * 60) == "hold"


def test_middle_band_holds_whichever_state_the_plug_is_in():
    assert decide(75, True, 0, Memory(), RULE) == "hold"
    assert decide(75, False, 0, Memory(), RULE) == "hold"
