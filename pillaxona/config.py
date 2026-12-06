"""Aqlli pillaxona: ipak qurti boqish xonasi uchun me'yorlar va tizim sozlamalari."""
from dataclasses import dataclass


@dataclass(frozen=True)
class InstarNorm:
    """Bir yosh (instar) uchun mikroiqlim me'yori."""
    name: str
    day_from: int      # boqishning nechanchi kunidan (1 dan boshlab)
    day_to: int        # nechanchi kunigacha (shu kun ham kiradi)
    t_min: float       # harorat, °C
    t_max: float
    h_min: float       # nisbiy namlik, %
    h_max: float


# Yaponiya MLIT ma'lumotnomasi bo'yicha ideal harorat va namlik
INSTAR_NORMS = (
    InstarNorm("I yosh",   1,  4, 26.0, 28.0, 80.0, 90.0),
    InstarNorm("II yosh",  5, 12, 26.0, 28.0, 80.0, 90.0),
    InstarNorm("III yosh", 13, 19, 24.0, 25.0, 70.0, 80.0),
    InstarNorm("IV yosh",  20, 26, 22.0, 24.0, 65.0, 75.0),
    InstarNorm("V yosh",   27, 35, 22.0, 23.0, 60.0, 70.0),
)
SEASON_DAYS = 35

# CO2 uchun shartli shamollatish chegarasi (loyiha qarori, ppm)
CO2_LIMIT_PPM = 1500.0

# Xavf darajasi: me'yordan shu qiymatdan ko'p chetlashsa "XAVF"
T_TOLERANCE = 1.0      # °C
H_TOLERANCE = 5.0      # %
CO2_DANGER_PPM = 2500.0

# Sensorlarning fizik o'lchash chegaralari (DHT22 / SCD30 sinfidagi datchiklar)
PHYS_LIMITS = {
    "t": (-10.0, 60.0),
    "h": (0.0, 100.0),
    "co2": (300.0, 10000.0),
}
# Ikki ketma-ket o'lchov orasidagi maksimal real o'zgarish (5 s ichida)
MAX_STEP = {"t": 2.0, "h": 8.0, "co2": 400.0}
# Sakrash shuncha ketma-ket o'lchovda takrorlansa, haqiqiy o'zgarish deb olinadi
JUMP_CONFIRM = 3
# Datchik "qotib qolgan" deb hisoblanadigan bir xil qiymatlar soni (10 daqiqa)
STUCK_SAMPLES = 120

SAMPLE_PERIOD_S = 5          # datchikni o'qish davri
WINDOW_S = 15                # bulutga yuborish oynasi (ThingSpeak bepul limiti)
BULK_MAX = 960               # bitta bulk_update dagi maksimal yozuv (bepul akkaunt)

# ThingSpeak kanal maydonlari
FIELDS = {
    "field1": "Harorat, °C",
    "field2": "Namlik, %",
    "field3": "CO2, ppm",
    "field4": "Qurt yoshi (1-5)",
    "field5": "Holat (0-me'yor, 1-ogohlantirish, 2-xavf)",
    "field6": "Oynadagi yaroqli o'lchovlar soni",
    "field7": "Rad etilgan o'lchovlar soni",
    "field8": "Navbatdagi (buferdagi) xabarlar soni",
}


def norm_for_day(day: int) -> InstarNorm:
    """Boqish kuniga mos yosh me'yorini qaytaradi."""
    if not 1 <= day <= SEASON_DAYS:
        raise ValueError(f"Boqish kuni 1..{SEASON_DAYS} oralig'ida bo'lishi kerak: {day}")
    for norm in INSTAR_NORMS:
        if norm.day_from <= day <= norm.day_to:
            return norm
    raise AssertionError("me'yor jadvali to'liq emas")


GRACE_H = 1.5   # yosh almashuvi atrofidagi o'tish davri, soat


def norm_band(dayf: float) -> tuple[float, float, float, float]:
    """Kasr kun (1.0 = 1-kun boshi) uchun (t_min, t_max, h_min, h_max).

    Yoshlar almashuvidan GRACE_H soat oldin va keyin ikki qo'shni me'yorning
    birlashmasi qo'llaniladi: xona rejimi bir zumda o'zgarmaydi.
    """
    day = int(dayf)
    n = norm_for_day(day)
    band = [n.t_min, n.t_max, n.h_min, n.h_max]
    g = GRACE_H / 24
    for other in INSTAR_NORMS:
        b = other.day_from            # yangi yosh boshlanadigan kun (kasr: b.0)
        if other is not n and b > 1 and abs(dayf - b) <= g:
            band = [min(band[0], other.t_min), max(band[1], other.t_max),
                    min(band[2], other.h_min), max(band[3], other.h_max)]
        if other is n and b > 1 and abs(dayf - b) <= g:
            prev = norm_for_day(b - 1)
            band = [min(band[0], prev.t_min), max(band[1], prev.t_max),
                    min(band[2], prev.h_min), max(band[3], prev.h_max)]
    return tuple(band)


def instar_index(day: int) -> int:
    """1..5 ko'rinishidagi yosh raqami."""
    return INSTAR_NORMS.index(norm_for_day(day)) + 1
