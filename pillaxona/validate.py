"""Chekka (edge) qatlamda datchik o'lchovlarini tekshirish."""
import math
from dataclasses import dataclass, field

from .config import JUMP_CONFIRM, MAX_STEP, PHYS_LIMITS, STUCK_SAMPLES


@dataclass
class Reading:
    ts: float          # Unix vaqti, s
    t: float           # harorat, °C
    h: float           # nisbiy namlik, %
    co2: float         # CO2, ppm


@dataclass
class Verdict:
    ok: bool
    reason: str = ""


@dataclass
class Validator:
    """Har bir o'lchovni 5 ta qoida bo'yicha tekshiradi.

    1) son va chekli (NaN/inf emas); 2) fizik chegarada;
    3) vaqt belgisi oldinga siljigan (takror/orqaga qaytgan emas);
    4) keskin sakrash emas; 5) datchik qotib qolmagan.
    Agar "sakrash" JUMP_CONFIRM ta ketma-ket o'lchovda saqlansa, bu yolg'on
    qiymat emas, balki xonadagi haqiqiy o'zgarish deb qabul qilinadi
    (validator eski qiymatga "qulflanib" qolmasligi uchun).
    """
    last: Reading | None = None
    same_count: dict = field(default_factory=lambda: {"t": 0, "h": 0, "co2": 0})
    jump_count: int = 0

    def check(self, r: Reading) -> Verdict:
        for key in ("t", "h", "co2"):
            v = getattr(r, key)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
                return Verdict(False, f"{key}: son emas")
            lo, hi = PHYS_LIMITS[key]
            if not lo <= v <= hi:
                return Verdict(False, f"{key}: fizik chegaradan tashqarida")
        if self.last is not None:
            if r.ts <= self.last.ts:
                return Verdict(False, "vaqt belgisi takror yoki orqaga qaytgan")
            for key in ("t", "h", "co2"):
                if abs(getattr(r, key) - getattr(self.last, key)) > MAX_STEP[key]:
                    self.jump_count += 1
                    if self.jump_count < JUMP_CONFIRM:
                        return Verdict(False, f"{key}: keskin sakrash")
                    break                      # yangi daraja tasdiqlandi
            self.jump_count = 0
            for key in ("t", "h", "co2"):
                if getattr(r, key) == getattr(self.last, key):
                    self.same_count[key] += 1
                else:
                    self.same_count[key] = 0
            for key in ("t", "h", "co2"):
                if self.same_count[key] >= STUCK_SAMPLES:
                    self.last = r
                    return Verdict(False, f"{key}: datchik qotib qolgan")
        self.last = r
        return Verdict(True)
