"""Qurt yoshiga moslashuvchan holat baholash va ogohlantirish mantig'i."""
from dataclasses import dataclass

from .config import (CO2_DANGER_PPM, CO2_LIMIT_PPM, H_TOLERANCE, T_TOLERANCE,
                     norm_band)

OK, WARN, DANGER = 0, 1, 2
STATUS_NAME = {OK: "me'yor", WARN: "ogohlantirish", DANGER: "xavf"}


def classify(day: float, t: float, h: float, co2: float) -> tuple[int, list[str]]:
    """Bitta oyna (15 s o'rtachasi) uchun lahzali holat va sabablar.

    day - kasr kun: 1.0 = boqishning 1-kuni boshlanishi, 3.5 = 3-kun tushi.
    """
    t_min, t_max, h_min, h_max = norm_band(day)
    level, why = OK, []

    def bump(lvl, text):
        nonlocal level
        level = max(level, lvl)
        why.append(text)

    if t < t_min or t > t_max:
        dev = (t_min - t) if t < t_min else (t - t_max)
        bump(DANGER if dev > T_TOLERANCE else WARN,
             f"harorat {t:.1f} °C (me'yor {t_min:g}–{t_max:g})")
    if h < h_min or h > h_max:
        dev = (h_min - h) if h < h_min else (h - h_max)
        bump(DANGER if dev > H_TOLERANCE else WARN,
             f"namlik {h:.0f} % (me'yor {h_min:g}–{h_max:g})")
    if co2 > CO2_LIMIT_PPM:
        bump(DANGER if co2 > CO2_DANGER_PPM else WARN, f"CO2 {co2:.0f} ppm")
    return level, why


@dataclass
class AlertEngine:
    """Soxta signallarni kamaytirish uchun ketma-ketlik (persistence) filtri.

    Holat faqat `persist` ta ketma-ket oynada tasdiqlansa ko'tariladi va
    xuddi shuncha oyna me'yorda bo'lsa pasayadi (gisterezis).
    """
    persist: int = 3
    state: int = OK
    _cand: int = OK
    _count: int = 0

    def update(self, level: int) -> tuple[int, bool]:
        """Yangi lahzali darajani qabul qiladi. (holat, o'zgardimi) qaytaradi."""
        if level == self.state:
            self._cand, self._count = level, 0
            return self.state, False
        if level == self._cand:
            self._count += 1
        else:
            self._cand, self._count = level, 1
        if self._count >= self.persist:
            self.state, self._count = level, 0
            return self.state, True
        return self.state, False
