"""Pillaxona datchiklari simulyatori.

Haqiqiy qurilma (masalan, ESP32 + DHT22 + SCD30) bo'lmagan holatda butun
boqish mavsumi uchun o'lchovlar oqimini hosil qiladi. Simulyatsiyaga oldindan
ma'lum (ground truth) hodisalar va datchik nosozliklari qo'shiladi, shuning
uchun tizim ularni qanchalik to'g'ri aniqlaganini o'lchash mumkin.
"""
from dataclasses import dataclass, field

import numpy as np

from .config import INSTAR_NORMS, SAMPLE_PERIOD_S, SEASON_DAYS

DAY = 86400


@dataclass
class Event:
    """Mikroiqlimning haqiqiy buzilishi (tizim aniqlashi kerak)."""
    name: str
    day: int
    start_h: float
    dur_h: float
    kind: str          # "cold", "dry", "co2", "hot"


@dataclass
class Scenario:
    seed: int = 2026
    days: int = SEASON_DAYS
    events: list = field(default_factory=lambda: [
        Event("Isitgich o'chib qolishi", 3, 2.0, 3.0, "cold"),
        Event("Deraza ochiq qolib, havo qurishi", 10, 13.0, 1.5, "dry"),
        Event("Ventilyator ishdan chiqishi", 22, 20.0, 3.0, "co2"),
        Event("Tushdan keyingi issiq to'lqin", 30, 12.0, 3.0, "hot"),
    ])
    n_transients: int = 40            # 10–20 s davom etadigan qisqa tebranishlar
    nan_rate: float = 0.002
    spike_rate: float = 0.0005
    dup_rate: float = 0.0005
    stuck: tuple = (18, 8.0, 1.0)     # kun, boshlanish soati, davomiyligi (soat)
    outages: list = field(default_factory=lambda: [(8, 15.0, 0.5), (25, 9.0, 2.0)])


def _setpoints(day_idx):
    t = np.empty_like(day_idx, dtype=float)
    h = np.empty_like(day_idx, dtype=float)
    for n in INSTAR_NORMS:
        m = (day_idx + 1 >= n.day_from) & (day_idx + 1 <= n.day_to)
        t[m] = (n.t_min + n.t_max) / 2
        h[m] = (n.h_min + n.h_max) / 2
    return t, h


def generate(sc: Scenario, start_ts: float):
    """Massivlar qaytaradi: ts, t, h, co2 va haqiqat belgilari."""
    rng = np.random.default_rng(sc.seed)
    n = sc.days * DAY // SAMPLE_PERIOD_S
    ts = start_ts + np.arange(n) * SAMPLE_PERIOD_S
    sec = np.arange(n) * SAMPLE_PERIOD_S
    day_idx = sec // DAY
    hour = (sec % DAY) / 3600.0

    t_set, h_set = _setpoints(day_idx)
    # Yosh almashganda xona rejimi 2 soat davomida silliq o'zgaradi
    # (almashuv vaqtiga nisbatan simmetrik: 1 soat oldin -> 1 soat keyin)
    k = 2 * 3600 // SAMPLE_PERIOD_S
    ker = np.ones(k) / k
    pad_t = np.pad(t_set, (k, k), mode="edge")
    pad_h = np.pad(h_set, (k, k), mode="edge")
    t_set = np.convolve(pad_t, ker, mode="same")[k:k + n]
    h_set = np.convolve(pad_h, ker, mode="same")[k:k + n]
    # Tashqi havo: Samarqand, may oyi (o'rtacha ~20 °C, kunlik tebranish ±6 °C)
    ambient = 20 + 6 * np.sin(2 * np.pi * (hour - 9) / 24) + 0.05 * day_idx
    # Sekin jarayon shovqini (AR(1)), nazorat tizimi qoldiq xatosi
    from scipy.signal import lfilter
    ar = lfilter([1.0], [1.0, -0.995], rng.normal(0, 0.008, n))
    t = t_set + 0.015 * (ambient - t_set) + ar
    h = h_set - 1.0 + 1.0 * np.sin(2 * np.pi * (hour - 3) / 24) - 2.5 * ar

    # Oziqlantirish: 07, 11, 15, 19 da yangi barg -> namlik va CO2 o'sishi
    co2 = 470 + 8 * day_idx.astype(float)
    for fh in (7, 11, 15, 19):
        dt = (hour - fh) % 24
        bump = np.exp(-dt / 1.2)
        h += 2.0 * bump
        co2 += (60 + 12 * day_idx) * (1 - np.exp(-dt / 0.6)) * np.exp(-dt / 3.0)

    truth_event = np.zeros(n, dtype=np.int8)       # 1 = haqiqiy hodisa
    for k, ev in enumerate(sc.events):
        s = (ev.day - 1) * DAY + ev.start_h * 3600
        e = s + ev.dur_h * 3600
        m = (sec >= s) & (sec < e + 3600)
        x = (sec[m] - s) / 60.0                      # daqiqa
        on = sec[m] < e
        rise = 1 - np.exp(-np.minimum(x, ev.dur_h * 60) / 25)
        decay = np.where(on, 1.0, np.exp(-(sec[m] - e) / 60.0 / 10))
        w = rise * decay
        if ev.kind == "cold":
            t[m] += w * (16.0 - t[m])
        elif ev.kind == "hot":
            t[m] += w * (27.5 - t[m])
        elif ev.kind == "dry":
            h[m] += w * (58.0 - h[m])
        elif ev.kind == "co2":
            co2[m] += w * (2900.0 - co2[m])
        truth_event[(sec >= s) & (sec < e)] = k + 1

    truth_transient = np.zeros(n, dtype=bool)        # qisqa, xavfsiz tebranish
    for _ in range(sc.n_transients):
        i0 = rng.integers(0, n - 10)
        ln = rng.integers(2, 5)                      # 10–20 s
        t[i0:i0 + ln] -= rng.uniform(1.3, 1.9)       # eshik ochilganda sovuq havo
        truth_transient[i0:i0 + ln] = True

    # O'lchov shovqini va datchik ruxsat etilgan aniqligi (0,1 °C; 0,1 %; 1 ppm)
    t = np.round(t + rng.normal(0, 0.08, n), 1)
    h = np.round(np.clip(h + rng.normal(0, 0.4, n), 0, 100), 1)
    co2 = np.round(co2 + rng.normal(0, 12, n))

    fault = np.zeros(n, dtype=np.int8)   # 1 NaN, 2 sakrash, 3 takror, 4 qotish
    idx = rng.choice(n, int(n * sc.nan_rate), replace=False)
    t[idx] = np.nan
    fault[idx] = 1
    idx = rng.choice(np.where(fault == 0)[0], int(n * sc.spike_rate), replace=False)
    co2[idx] = co2[idx] + rng.uniform(3000, 6000, len(idx))
    fault[idx] = 2
    idx = rng.choice(np.where(fault == 0)[0][1:], int(n * sc.dup_rate), replace=False)
    ts = ts.astype(float)
    ts[idx] = ts[idx - 1]
    fault[idx] = 3
    d, sh, du = sc.stuck
    s = int(((d - 1) * DAY + sh * 3600) // SAMPLE_PERIOD_S)
    e = s + int(du * 3600 // SAMPLE_PERIOD_S)
    h[s:e] = h[s]
    fault[s:e] = np.where(fault[s:e] == 0, 4, fault[s:e])

    link = np.ones(n, dtype=bool)
    for d, sh, du in sc.outages:
        s = (d - 1) * DAY + sh * 3600
        link[(sec >= s) & (sec < s + du * 3600)] = False

    return dict(ts=ts, t=t, h=h, co2=co2, day=day_idx + 1, sec=sec,
                truth_event=truth_event, truth_transient=truth_transient,
                fault=fault, link=link)
