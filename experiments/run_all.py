"""III bob tajribalari: barcha natijalar results.json ga va grafiklar fig/ ga yoziladi.

Ishga tushirish:  python experiments/run_all.py --out natijalar
"""
import argparse
import json
import os
import platform
import socket
import statistics
import sys
import threading
import time
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pillaxona.cloud import CloudStore, LocalThingSpeak, ThingSpeakClient  # noqa: E402
from pillaxona.config import SAMPLE_PERIOD_S, WINDOW_S  # noqa: E402
from pillaxona.gateway import Gateway  # noqa: E402
from pillaxona.sensors import DAY, Scenario, generate  # noqa: E402
from pillaxona.validate import Reading, Validator  # noqa: E402

START = datetime(2026, 4, 20, tzinfo=timezone.utc).timestamp()


class Collector:
    """Tarmoqsiz mijoz (algoritmni tez solishtirish uchun)."""
    def __init__(self):
        self.rows = []

    def update(self, created_at, fields):
        self.rows.append({"created_at": created_at, **fields})
        return len(self.rows)

    def bulk_update(self, updates):
        self.rows.extend(updates)
        return True


def run_gateway(data, client, persist=3, use_buffer=True, link=True):
    gw = Gateway(client, START, persist=persist, use_buffer=use_buffer)
    ts, t, h, c, lk = data["ts"], data["t"], data["h"], data["co2"], data["link"]
    for i in range(len(ts)):
        gw.ingest(Reading(float(ts[i]), float(t[i]), float(h[i]), float(c[i])),
                  link_up=bool(lk[i]) if link else True)
    gw.flush()
    return gw


def event_metrics(gw, data, sc):
    """Har bir haqiqiy hodisa uchun aniqlash kechikishi va soxta signallar."""
    ups = [(ts, new) for ts, old, new, _ in gw.stats.transitions if new > old and old == 0]
    events = []
    covered = []
    for ev in sc.events:
        s = START + (ev.day - 1) * DAY + ev.start_h * 3600
        e = s + ev.dur_h * 3600
        covered.append((s, e + 3600))
        hit = [ts for ts, _ in ups if s <= ts <= e + 3600]
        events.append({"nomi": ev.name, "kun": ev.day,
                       "kechikish_daq": round((hit[0] - s) / 60, 1) if hit else None})
    false = [ts for ts, _ in ups if not any(a <= ts <= b for a, b in covered)]
    return events, len(false)


def latency_test(n=1000):
    with LocalThingSpeak(min_interval=0) as emu:
        cl = ThingSpeakClient(emu.channel_id, emu.write_key, emu.url)
        lat = []
        for i in range(n):
            t0 = time.perf_counter()
            cl.update(f"2026-04-20T00:00:{i % 60:02d}Z",
                      {"field1": 26.9, "field2": 84.6, "field3": 731, "field4": 1,
                       "field5": 0, "field6": 3, "field7": 0, "field8": 0})
            lat.append((time.perf_counter() - t0) * 1000)
        bulk = {}
        for size in (1, 10, 100, 480, 960):
            rows = [{"created_at": "2026-04-20T00:00:00Z", "field1": 26.9, "field2": 84.6,
                     "field3": 731, "field4": 1, "field5": 0, "field6": 3, "field7": 0,
                     "field8": 0}] * size
            times = []
            for _ in range(20):
                t0 = time.perf_counter()
                cl.bulk_update(rows)
                times.append((time.perf_counter() - t0) * 1000)
            bulk[size] = statistics.median(times)
    return lat, bulk


def capture_http_bytes():
    """urllib yuborgan haqiqiy HTTP so'rov baytlarini ushlab oladi."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    got = {}

    def serve():
        conn, _ = srv.accept()
        buf = b""
        conn.settimeout(2)
        try:
            while True:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                buf += chunk
                if b"\r\n\r\n" in buf:
                    head, body = buf.split(b"\r\n\r\n", 1)
                    ln = [int(x.split(b":")[1]) for x in head.split(b"\r\n")
                          if x.lower().startswith(b"content-length")]
                    if ln and len(body) >= ln[0]:
                        break
        except socket.timeout:
            pass
        got["req"] = buf
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1\r\n\r\n1")
        conn.close()

    th = threading.Thread(target=serve)
    th.start()
    cl = ThingSpeakClient("1", "XXXXXXXXXXXXXXXX", f"http://127.0.0.1:{port}")
    fields = {"field1": 26.94, "field2": 84.6, "field3": 731, "field4": 1, "field5": 0,
              "field6": 3, "field7": 0, "field8": 0}
    cl.update("2026-04-20T07:15:30Z", fields)
    th.join()
    srv.close()
    req = got["req"].replace(f"127.0.0.1:{port}".encode(), b"api.thingspeak.com")
    head, body = req.split(b"\r\n\r\n", 1)
    return len(req), len(head) + 4, len(body), req.decode()


def mqtt_publish_bytes(channel="1234567"):
    """MQTT 3.1.1 PUBLISH paketi (QoS 0) hajmi: ThingSpeak mavzusi va payload."""
    topic = f"channels/{channel}/publish".encode()
    payload = ("field1=26.94&field2=84.6&field3=731&field4=1&field5=0"
               "&field6=3&field7=0&field8=0&created_at=2026-04-20T07:15:30Z").encode()
    rem = 2 + len(topic) + len(payload)
    varint = 1 if rem < 128 else 2 if rem < 16384 else 3
    return 1 + varint + rem, len(payload)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="natijalar")
    ap.add_argument("--quick", action="store_true", help="faqat 3 kunlik qisqa sinov (CI)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    sc = Scenario()
    if a.quick:
        sc.days = 3
        sc.events = sc.events[:1]
        sc.outages = []
        sc.stuck = (2, 8.0, 1.0)
    res = {"muhit": {"python": platform.python_version(), "os": platform.platform(),
                     "protsessor": platform.processor() or platform.machine(),
                     "sana": datetime.now().strftime("%Y-%m-%d %H:%M")}}

    t0 = time.perf_counter()
    data = generate(sc, START)
    res["simulyatsiya"] = {"kunlar": sc.days, "olchovlar": int(len(data["ts"])),
                           "vaqt_s": round(time.perf_counter() - t0, 2)}

    # --- T1: datchik nosozliklarini aniqlash (har bir o'lchov bo'yicha)
    v = Validator()
    verdicts = []
    reasons = {}
    for i in range(len(data["ts"])):
        r = v.check(Reading(float(data["ts"][i]), float(data["t"][i]),
                            float(data["h"][i]), float(data["co2"][i])))
        verdicts.append(r.ok)
        if not r.ok:
            k = r.reason.split(":")[-1].strip()
            reasons[k] = reasons.get(k, 0) + 1
    ok = np.array(verdicts)
    f = data["fault"]
    names = {1: "NaN qiymat", 2: "Keskin sakrash", 3: "Takror vaqt belgisi", 4: "Qotib qolgan datchik"}
    val = {}
    for code, name in names.items():
        m = f == code
        val[name] = {"kiritilgan": int(m.sum()), "aniqlangan": int((~ok & m).sum())}
    clean = (f == 0)
    val["toza_olchov_rad_etilgan"] = int((~ok & clean).sum())
    val["toza_olchovlar"] = int(clean.sum())
    val["sabablar"] = reasons
    res["T1_validatsiya"] = val

    # --- T2: to'liq quvur (HTTP orqali lokal bulut emulyatori)
    db_path = os.path.join(a.out, "bulut_ombori.sqlite")
    if os.path.exists(db_path):
        os.remove(db_path)
    store = CloudStore(db_path)
    with LocalThingSpeak(min_interval=0, store=store) as emu:
        t0 = time.perf_counter()
        gw = run_gateway(data, ThingSpeakClient(emu.channel_id, emu.write_key, emu.url))
        dur = time.perf_counter() - t0
        stored = store.count()
    st = gw.stats
    ev, false_alarms = event_metrics(gw, data, sc)
    res["T2_quvur"] = {
        "olchovlar": st.samples, "rad_etilgan": st.rejected, "oynalar": st.windows,
        "togridan_yuborilgan": st.sent_direct, "bulk_bilan_yuborilgan": st.sent_bulk,
        "bulk_sorovlar": st.bulk_calls, "yoqotilgan": st.lost,
        "max_navbat": st.max_queue, "bulutdagi_yozuvlar": stored,
        "ombor_hajmi_kb": round(os.path.getsize(db_path) / 1024, 1),
        "ishlash_vaqti_s": round(dur, 1), "hodisalar": ev, "soxta_signallar": false_alarms,
        "holat_ozgarishlari": len(st.transitions)}

    # --- T3: buferli va buferli emas variantlar
    nobuf = run_gateway(data, Collector(), use_buffer=False)
    res["T3_uzilish"] = {"buferli": {"yoqotilgan": st.lost, "max_navbat": st.max_queue,
                                     "bulk_sorovlar": st.bulk_calls},
                         "buferli_emas": {"yoqotilgan": nobuf.stats.lost,
                                          "yoqotilgan_ulush_%": round(
                                              100 * nobuf.stats.lost / nobuf.stats.windows, 3)}}

    # --- T4: ketma-ketlik filtri (persist) bo'yicha solishtirish
    sweep = []
    for n in (1, 2, 3, 4, 6, 8, 12):
        g = run_gateway(data, Collector(), persist=n, link=False)
        e, fa = event_metrics(g, data, sc)
        delays = [x["kechikish_daq"] for x in e if x["kechikish_daq"] is not None]
        sweep.append({"persist": n, "oyna_s": n * WINDOW_S, "soxta_signallar": fa,
                      "aniqlangan": len(delays), "hodisalar": len(e),
                      "ortacha_kechikish_daq": round(statistics.mean(delays), 2) if delays else None,
                      "max_kechikish_daq": max(delays) if delays else None})
    res["T4_persist"] = sweep

    # --- T5: kechikish va o'tkazuvchanlik (loopback)
    lat, bulk = latency_test(200 if a.quick else 1000)
    q = np.percentile(lat, [50, 95, 99])
    res["T5_kechikish"] = {"sorovlar": len(lat), "median_ms": round(float(q[0]), 3),
                           "p95_ms": round(float(q[1]), 3), "p99_ms": round(float(q[2]), 3),
                           "ortacha_ms": round(statistics.mean(lat), 3),
                           "bulk_median_ms": {str(k): round(v, 2) for k, v in bulk.items()},
                           "bulk_bir_xabarga_ms": {str(k): round(v / k, 4) for k, v in bulk.items()}}

    # --- T6: protokol yuklamasi
    http_total, http_head, http_body, http_raw = capture_http_bytes()
    mqtt_total, mqtt_payload = mqtt_publish_bytes()
    res["T6_bayt"] = {"http_jami": http_total, "http_sarlavha": http_head,
                      "http_tana": http_body, "mqtt_jami": mqtt_total,
                      "mqtt_payload": mqtt_payload, "http_namuna": http_raw}

    # --- Xarajat (smeta)
    per_day = 86400 // WINDOW_S
    season = per_day * 35
    res["smeta"] = {"xabar_kuniga": per_day, "xabar_mavsumga": season,
                    "xabar_yiliga_uzluksiz": per_day * 365,
                    "olchov_kuniga": 86400 // SAMPLE_PERIOD_S}

    with open(os.path.join(a.out, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)
    np.savez_compressed(os.path.join(a.out, "series.npz"),
                        **{k: data[k] for k in ("ts", "t", "h", "co2", "day", "link", "fault")},
                        lat=np.array(lat))
    with open(os.path.join(a.out, "transitions.json"), "w", encoding="utf-8") as fh:
        json.dump(gw.stats.transitions, fh, ensure_ascii=False)
    print(json.dumps({k: v for k, v in res.items() if k != "T6_bayt"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
