import math

import pytest

from pillaxona.config import instar_index, norm_for_day
from pillaxona.rules import DANGER, OK, WARN, AlertEngine, classify


@pytest.mark.parametrize("day,expected", [(1, 1), (4, 1), (5, 2), (12, 2), (13, 3),
                                          (19, 3), (20, 4), (26, 4), (27, 5), (35, 5)])
def test_instar_boundaries(day, expected):
    assert instar_index(day) == expected


@pytest.mark.parametrize("day", [0, 36, -1])
def test_day_out_of_season_rejected(day):
    with pytest.raises(ValueError):
        norm_for_day(day)


def test_same_temperature_depends_on_instar():
    # 25,5 °C: I yosh uchun past (xavf), III yosh uchun biroz yuqori, V yosh uchun xavf
    assert classify(2, 25.5, 85, 600)[0] == WARN
    assert classify(15, 25.5, 75, 600)[0] == WARN
    assert classify(30, 25.5, 65, 600)[0] == DANGER


def test_norm_inside_is_ok():
    assert classify(30, 22.5, 65, 800) == (OK, [])


def test_co2_levels():
    assert classify(30, 22.5, 65, 1600)[0] == WARN
    assert classify(30, 22.5, 65, 2600)[0] == DANGER


def test_persistence_filters_single_window():
    eng = AlertEngine(persist=3)
    assert eng.update(WARN) == (OK, False)
    assert eng.update(OK) == (OK, False)
    assert eng.update(WARN)[0] == OK
    assert eng.update(WARN)[0] == OK
    assert eng.update(WARN) == (WARN, True)


def test_hysteresis_on_recovery():
    eng = AlertEngine(persist=2)
    eng.update(DANGER); eng.update(DANGER)
    assert eng.state == DANGER
    assert eng.update(OK) == (DANGER, False)
    assert eng.update(OK) == (OK, True)


def test_grace_period_around_instar_change():
    from pillaxona.config import norm_band
    # 13-kun 00:00 da II -> III yosh. 30 daqiqa oldin va keyin ikkala me'yor birlashadi
    assert norm_band(12.98) == (24.0, 28.0, 70.0, 90.0)
    assert norm_band(13.02) == (24.0, 28.0, 70.0, 90.0)
    assert norm_band(13.5) == (24.0, 25.0, 70.0, 80.0)
    assert norm_band(12.5) == (26.0, 28.0, 80.0, 90.0)
    # o'tish davrida 26,5 °C xavf emas
    assert classify(13.02, 26.5, 80, 700)[0] == OK
