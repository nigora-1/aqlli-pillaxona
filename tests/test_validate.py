import math

from pillaxona.config import STUCK_SAMPLES
from pillaxona.validate import Reading, Validator


def r(ts, t=25.0, h=80.0, c=700.0):
    return Reading(ts, t, h, c)


def test_normal_reading_accepted():
    assert Validator().check(r(0)).ok


def test_nan_and_inf_rejected():
    v = Validator()
    assert not v.check(r(0, t=math.nan)).ok
    assert not v.check(r(5, c=math.inf)).ok


def test_physical_limits():
    v = Validator()
    assert not v.check(r(0, h=101)).ok
    assert not v.check(r(5, t=85)).ok
    assert v.check(r(10, h=100)).ok          # chegaraning o'zi qabul qilinadi


def test_duplicate_and_backward_timestamp():
    v = Validator()
    assert v.check(r(10)).ok
    assert not v.check(r(10)).ok
    assert not v.check(r(5)).ok


def test_spike_rejected_but_next_normal_accepted():
    v = Validator()
    assert v.check(r(0, c=700)).ok
    assert not v.check(r(5, c=5200)).ok
    assert v.check(r(10, c=720)).ok


def test_stuck_sensor_detected():
    v = Validator()
    res = [v.check(r(5 * i, t=25 + 0.1 * (i % 2), h=80.0, c=700 + i % 3)).ok
           for i in range(STUCK_SAMPLES + 5)]
    assert all(res[:STUCK_SAMPLES])
    assert not any(res[STUCK_SAMPLES + 1:])


def test_real_step_change_accepted_after_confirmation():
    # Haqiqiy keskin o'zgarish (masalan, isitgich rejimi almashdi): 3-o'lchovdan qabul
    v = Validator()
    assert v.check(r(0, t=27.0)).ok
    res = [v.check(r(5 * i, t=24.0)).ok for i in range(1, 6)]
    assert res == [False, False, True, True, True]


def test_single_spike_does_not_shift_baseline():
    v = Validator()
    assert v.check(r(0, c=700)).ok
    assert not v.check(r(5, c=5200)).ok
    assert v.check(r(10, c=705)).ok
    assert not v.check(r(15, c=5300)).ok      # hisoblagich nolga qaytgan
