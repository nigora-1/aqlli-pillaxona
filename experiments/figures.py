"""Natijalardan (bulut omboridagi yozuvlardan) grafiklar chizish.

python experiments/figures.py --results natijalar --out rasmlar
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pillaxona.config import CO2_DANGER_PPM, CO2_LIMIT_PPM, INSTAR_NORMS  # noqa: E402

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GOOD, WARN, CRIT = "#0aac23", "#fbb315", "#dc3c3d"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BAND = "#cce3fd"
START = datetime(2026, 4, 20, tzinfo=timezone.utc).timestamp()

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9.5, "axes.edgecolor": AXIS,
    "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "axes.titlesize": 10, "axes.titlecolor": INK, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "lines.linewidth": 1.6, "savefig.dpi": 220,
})


def norm_arrays(days):
    t_lo = np.empty(len(days)); t_hi = np.empty(len(days))
    h_lo = np.empty(len(days)); h_hi = np.empty(len(days))
    for n in INSTAR_NORMS:
        m = (days >= n.day_from) & (days < n.day_to + 1)
        t_lo[m], t_hi[m], h_lo[m], h_hi[m] = n.t_min, n.t_max, n.h_min, n.h_max
    return t_lo, t_hi, h_lo, h_hi


def load_cloud(path):
    db = sqlite3.connect(path)
    rows = db.execute("SELECT created_at, field1, field2, field3, field4, field5, field8"
                      " FROM feeds ORDER BY created_at").fetchall()
    ts = np.array([datetime.strptime(r[0], "%Y-%m-%dT%H:%M:%SZ")
                   .replace(tzinfo=timezone.utc).timestamp() for r in rows])
    arr = np.array([r[1:] for r in rows], dtype=float)
    return dict(ts=ts, t=arr[:, 0], h=arr[:, 1], co2=arr[:, 2], instar=arr[:, 3],
                state=arr[:, 4], queue=arr[:, 5])


def _comma(x, pos=None):
    txt = f"{x:.6g}"
    return txt.replace(".", ",").replace("-", "−")


def hhmm(x, pos=None):
    h = int(x) % 24
    m = int(round((x - int(x)) * 60))
    return f"{h:02d}:{m:02d}"


def save(fig, out, name):
    from matplotlib.ticker import FuncFormatter, ScalarFormatter
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            if type(axis.get_major_formatter()) is ScalarFormatter:
                axis.set_major_formatter(FuncFormatter(_comma))
    fig.savefig(os.path.join(out, name + ".png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_norms(out):
    d = np.linspace(1, 36, 2000)
    t_lo, t_hi, h_lo, h_hi = norm_arrays(d)
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.7))
    for a, lo, hi, lab, c in ((ax[0], t_lo, t_hi, "Harorat, °C", BLUE),
                              (ax[1], h_lo, h_hi, "Nisbiy namlik, %", AQUA)):
        a.fill_between(d, lo, hi, color=c, alpha=0.25, linewidth=0, step="post")
        a.plot(d, lo, color=c, lw=1.4); a.plot(d, hi, color=c, lw=1.4)
        a.set_xlabel("Boqish kuni"); a.set_ylabel(lab); a.set_xlim(1, 36)
        for n in INSTAR_NORMS:
            a.axvline(n.day_from, color=AXIS, lw=0.8, ls=":")
            a.text((n.day_from + n.day_to + 1) / 2, a.get_ylim()[1] if False else hi.max() + (0.6 if c == BLUE else 2.5),
                   n.name.split()[0], ha="center", fontsize=8.5, color=INK2)
    ax[0].set_ylim(21, 29.5); ax[1].set_ylim(55, 95)
    ax[0].set_title("Harorat me’yori"); ax[1].set_title("Namlik me’yori")
    fig.tight_layout()
    save(fig, out, "f_meyorlar")


def fig_season(cloud, out, events):
    day = (cloud["ts"] - START) / 86400 + 1
    di = np.floor(day).astype(int)
    days = np.arange(1, 36)
    tm = np.array([cloud["t"][di == k].mean() for k in days])
    tmin = np.array([cloud["t"][di == k].min() for k in days])
    tmax = np.array([cloud["t"][di == k].max() for k in days])
    hm = np.array([cloud["h"][di == k].mean() for k in days])
    hmin = np.array([cloud["h"][di == k].min() for k in days])
    hmax = np.array([cloud["h"][di == k].max() for k in days])
    t_lo, t_hi, h_lo, h_hi = norm_arrays(days.astype(float))
    fig, ax = plt.subplots(2, 1, figsize=(7.2, 4.6), sharex=True)
    for a, m, lo_, hi_, nlo, nhi, c, lab in (
            (ax[0], tm, tmin, tmax, t_lo, t_hi, BLUE, "Harorat, °C"),
            (ax[1], hm, hmin, hmax, h_lo, h_hi, AQUA, "Namlik, %")):
        a.fill_between(days, nlo, nhi, step="mid", color=BAND, alpha=0.8, linewidth=0,
                       label="Yoshga mos me’yor")
        a.vlines(days, lo_, hi_, color=c, alpha=0.45, lw=2.2, label="Kunlik min–max")
        a.plot(days, m, "o-", color=c, ms=3.2, lw=1.4, label="Kunlik o‘rtacha")
        a.set_ylabel(lab)
    ax[0].legend(loc="lower left", fontsize=8, ncol=3)
    ax[1].set_xlabel("Boqish kuni")
    ax[0].set_title("Mavsum davomida bulutga yozilgan 15 soniyalik o‘rtachalar (kunlik jamlanma)")
    ax[1].set_xlim(0.3, 35.7)
    fig.tight_layout()
    save(fig, out, "f_mavsum")


def _state_bg(a, ts_h, state):
    for lvl, col in ((1, WARN), (2, CRIT)):
        m = state == lvl
        if m.any():
            a.fill_between(ts_h, 0, 1, where=m, transform=a.get_xaxis_transform(),
                           color=col, alpha=0.18, linewidth=0, step="mid")


def fig_event(series, cloud, out, day, h0, h1, key, name, title, ylabel, limits=None):
    s0 = START + (day - 1) * 86400 + h0 * 3600
    s1 = START + (day - 1) * 86400 + h1 * 3600
    m = (series["ts"] >= s0) & (series["ts"] < s1)
    mc = (cloud["ts"] >= s0) & (cloud["ts"] < s1)
    to_h = lambda x: (x - (START + (day - 1) * 86400)) / 3600
    fig, a = plt.subplots(figsize=(7.2, 3.0))
    _state_bg(a, to_h(cloud["ts"][mc]), cloud["state"][mc])
    a.plot(to_h(series["ts"][m]), series[key][m], ".", ms=1.4, color="#9c9c9c",
           label="Xom o‘lchovlar (5 s)")
    a.plot(to_h(cloud["ts"][mc]), cloud[key][mc], color=BLUE, lw=1.5,
           label="Bulutdagi 15 s o‘rtacha")
    if limits:
        for v, txt, col in limits:
            a.axhline(v, color=col, lw=1.1, ls="--")
            a.text(h0 + 0.05, v, txt, ha="left", va="bottom", fontsize=8, color=INK2)
    st = cloud["state"][mc]
    tt = to_h(cloud["ts"][mc])
    up = np.where((st[1:] > 0) & (st[:-1] == 0))[0]
    if len(up):
        x = tt[up[0] + 1]
        a.annotate("signal", (x, cloud[key][mc][up[0] + 1]), xytext=(x + 0.25, a.get_ylim()[0]),
                   fontsize=8, color=INK, arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
    a.set_xlim(h0, h1)
    from matplotlib.ticker import FuncFormatter
    a.xaxis.set_major_formatter(FuncFormatter(hhmm))
    a.set_xlabel(f"{day}-kun, vaqt (UTC)")
    a.set_ylabel(ylabel)
    a.set_title(title)
    from matplotlib.patches import Patch
    hs, ls = a.get_legend_handles_labels()
    hs += [Patch(color=WARN, alpha=0.35), Patch(color=CRIT, alpha=0.35)]
    ls += ["Ogohlantirish holati", "Xavf holati"]
    a.legend(hs, ls, fontsize=7.8, ncol=2, loc="best")
    fig.tight_layout()
    save(fig, out, name)


def fig_persist(res, out):
    sw = res["T4_persist"]
    n = [x["persist"] for x in sw]
    fa = [x["soxta_signallar"] for x in sw]
    dl = [x["ortacha_kechikish_daq"] for x in sw]
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.7))
    ax[0].bar([str(v) for v in n], fa, color=ORANGE, width=0.6)
    for i, v in enumerate(fa):
        ax[0].text(i, v, str(v), ha="center", va="bottom", fontsize=8, color=INK)
    ax[0].set_xlabel("N, ketma-ket oynalar soni"); ax[0].set_ylabel("Soxta signallar, dona")
    ax[0].set_title("Soxta signallar")
    ax[1].plot([str(v) for v in n], dl, "o-", color=BLUE, ms=5)
    for i, v in enumerate(dl):
        ax[1].text(i, v + 0.25, f"{v:.1f}".replace(".", ","), ha="center", fontsize=8, color=INK)
    ax[1].set_xlabel("N, ketma-ket oynalar soni"); ax[1].set_ylabel("O‘rtacha kechikish, daq")
    ax[1].set_title("Haqiqiy hodisani aniqlash kechikishi")
    ax[1].set_ylim(0, max(dl) * 1.25)
    fig.tight_layout()
    save(fig, out, "f_persist")


def fig_outage(cloud, out, day=25, h0=8.5, h1=11.5):
    s0 = START + (day - 1) * 86400 + h0 * 3600
    s1 = START + (day - 1) * 86400 + h1 * 3600
    m = (cloud["ts"] >= s0) & (cloud["ts"] < s1)
    x = (cloud["ts"][m] - (START + (day - 1) * 86400)) / 3600
    fig, a = plt.subplots(figsize=(7.2, 2.6))
    a.axvspan(9, 11, color="#efefef", lw=0)
    a.text(10, 0.92, "Internet uzilgan (2 soat)", transform=a.get_xaxis_transform(),
           ha="center", fontsize=8.5, color=INK2)
    a.plot(x, cloud["queue"][m], color=ORANGE, lw=1.6)
    a.set_xlim(h0, h1); a.set_ylim(0, 560)
    from matplotlib.ticker import FuncFormatter
    a.xaxis.set_major_formatter(FuncFormatter(hhmm))
    a.set_xlabel(f"{day}-kun, vaqt (UTC)"); a.set_ylabel("Navbatdagi xabarlar, dona")
    a.set_title("Shlyuz navbati: xabarlar yo‘qolmay to‘planadi va bitta bulk so‘rov bilan yuboriladi")
    fig.tight_layout()
    save(fig, out, "f_uzilish")


def fig_latency(res, series, out):
    lat = series["lat"]
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.7))
    ax[0].hist(lat, bins=40, range=(0, np.percentile(lat, 99.5)), color=BLUE)
    med = np.median(lat)
    ax[0].axvline(med, color=INK, lw=1, ls="--")
    ax[0].text(med, ax[0].get_ylim()[1] * 0.92, f" mediana {med:.2f} ms".replace(".", ","), fontsize=8)
    ax[0].set_xlabel("Bitta /update so‘rov vaqti, ms"); ax[0].set_ylabel("So‘rovlar soni")
    ax[0].set_title("Yagona yozuv")
    b = res["T5_kechikish"]["bulk_bir_xabarga_ms"]
    xs = [int(k) for k in b]; ys = list(b.values())
    ax[1].plot(xs, ys, "o-", color=AQUA, ms=5)
    ax[1].set_xscale("log"); ax[1].set_yscale("log")
    ax[1].set_xticks([1, 10, 100, 960]); ax[1].set_xticklabels(["1", "10", "100", "960"])
    ax[1].xaxis._keep = True
    ax[1].yaxis._keep = True
    for xv, yv in zip(xs, ys):
        ax[1].text(xv, yv * 1.3, f"{yv:.3g}".replace(".", ","), ha="center", fontsize=7.5)
    ax[1].set_xlabel("Bulk so‘rovdagi yozuvlar soni"); ax[1].set_ylabel("Bir yozuvga vaqt, ms")
    ax[1].set_title("Bulk yozuv")
    fig.tight_layout()
    save(fig, out, "f_kechikish")


def fig_validator(res, out):
    v = res["T1_validatsiya"]
    names = ["NaN qiymat", "Keskin sakrash", "Takror vaqt belgisi", "Qotib qolgan datchik"]
    inj = [v[k]["kiritilgan"] for k in names]
    det = [v[k]["aniqlangan"] for k in names]
    fig, a = plt.subplots(figsize=(7.2, 2.5))
    y = np.arange(len(names))
    a.barh(y + 0.19, inj, height=0.36, color="#c2c2c2", label="Kiritilgan nosozlik")
    a.barh(y - 0.19, det, height=0.36, color=BLUE, label="Aniqlangan")
    for i in range(len(names)):
        a.text(det[i], y[i] - 0.19, f" {det[i]} ({100 * det[i] / inj[i]:.1f} %)".replace(".0 %", " %").replace(".", ","),
               va="center", fontsize=8, color=INK)
        a.text(inj[i], y[i] + 0.19, f" {inj[i]}", va="center", fontsize=8, color=INK2)
    a.set_yticks(y); a.set_yticklabels(names); a.invert_yaxis()
    a.set_xlabel("O‘lchovlar soni, dona"); a.set_xlim(0, max(inj) * 1.3)
    a.legend(loc="lower right", fontsize=8)
    a.set_title("Datchik nosozliklarini chekka qatlamda aniqlash")
    fig.tight_layout()
    save(fig, out, "f_validatsiya")


def fig_dashboard(cloud, out, day=22, h_end=24.0, name="f_dashboard"):
    """ThingSpeak kanaliga o'xshash panel: so'nggi 24 soat."""
    e = START + (day - 1) * 86400 + h_end * 3600
    m = (cloud["ts"] > e - 86400) & (cloud["ts"] <= e)
    ts = [datetime.fromtimestamp(x, tz=timezone.utc) for x in cloud["ts"][m]]
    i_last = np.where(m)[0][-1]
    fig = plt.figure(figsize=(7.2, 5.4))
    gs = fig.add_gridspec(3, 4, height_ratios=[0.62, 1, 1], hspace=0.75, wspace=0.45)
    st = int(cloud["state"][i_last])
    tiles = [("Harorat", f"{cloud['t'][i_last]:.1f} °C".replace(".", ","), BLUE),
             ("Namlik", f"{cloud['h'][i_last]:.0f} %", AQUA),
             ("CO₂", f"{cloud['co2'][i_last]:.0f} ppm", ORANGE),
             ("Holat", ["✓ me’yor", "! ogohlantirish", "✕ xavf"][st], [GOOD, WARN, CRIT][st])]
    for k, (lab, val, col) in enumerate(tiles):
        a = fig.add_subplot(gs[0, k])
        a.axis("off")
        a.add_patch(plt.Rectangle((0, 0), 1, 1, transform=a.transAxes, color="#f9f9f9", zorder=0))
        a.add_patch(plt.Rectangle((0, 0), 0.035, 1, transform=a.transAxes, color=col, zorder=1))
        a.text(0.12, 0.70, lab, transform=a.transAxes, fontsize=8.5, color=INK2)
        a.text(0.12, 0.25, val, transform=a.transAxes, fontsize=12.5 if k < 3 else 10.5,
               color=INK, weight="bold")
    day_now = int((cloud["ts"][i_last] - START) // 86400) + 1
    n = [x for x in INSTAR_NORMS if x.day_from <= day_now <= x.day_to][0]
    specs = [(gs[1, :2], "t", "Harorat, °C", BLUE, (n.t_min, n.t_max)),
             (gs[1, 2:], "h", "Namlik, %", AQUA, (n.h_min, n.h_max)),
             (gs[2, :2], "co2", "CO₂, ppm", ORANGE, (None, CO2_LIMIT_PPM)),
             (gs[2, 2:], "state", "Holat (0–2)", INK2, None)]
    for g, key, lab, col, band in specs:
        a = fig.add_subplot(g)
        if band:
            lo = band[0] if band[0] is not None else 0
            a.axhspan(lo, band[1], color=BAND, alpha=0.7, lw=0) if band[0] is not None else \
                a.axhline(band[1], color=CRIT, lw=1, ls="--")
        if key == "state":
            a.step(ts, cloud[key][m], where="post", color=col, lw=1.3)
            a.set_yticks([0, 1, 2]); a.set_ylim(-0.2, 2.3)
        else:
            a.plot(ts, cloud[key][m], color=col, lw=1.1)
        a.set_title(lab, fontsize=9)
        a.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        a.xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 6)))
        a.tick_params(labelsize=8)
    fig.suptitle(f"Aqlli pillaxona — kanal paneli ({day}-kun, {n.name}, so‘nggi 24 soat)",
                 x=0.01, ha="left", fontsize=10.5, weight="bold", color=INK, y=0.99)
    save(fig, out, name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="natijalar")
    ap.add_argument("--out", default="rasmlar")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    res = json.load(open(os.path.join(a.results, "results.json"), encoding="utf-8"))
    series = dict(np.load(os.path.join(a.results, "series.npz")))
    cloud = load_cloud(os.path.join(a.results, "bulut_ombori.sqlite"))
    fig_norms(a.out)
    fig_season(cloud, a.out, res["T2_quvur"]["hodisalar"])
    fig_event(series, cloud, a.out, 3, 1.0, 7.0, "t", "f_hodisa_isitgich",
              "Isitgich o‘chib qolishi (I yosh, me’yor 26–28 °C)", "Harorat, °C",
              [(26, "26 °C (me’yor chegarasi)", BLUE), (25, "25 °C (xavf chegarasi)", CRIT)])
    fig_event(series, cloud, a.out, 22, 19.0, 25.0, "co2", "f_hodisa_co2",
              "Ventilyator ishdan chiqishi (IV yosh)", "CO₂, ppm",
              [(CO2_LIMIT_PPM, "1500 ppm (shamollatish)", WARN),
               (CO2_DANGER_PPM, "2500 ppm (xavf)", CRIT)])
    fig_persist(res, a.out)
    fig_outage(cloud, a.out)
    fig_latency(res, series, a.out)
    fig_validator(res, a.out)
    fig_dashboard(cloud, a.out, day=22, h_end=22.0)
    print("tayyor:", sorted(os.listdir(a.out)))


if __name__ == "__main__":
    main()
