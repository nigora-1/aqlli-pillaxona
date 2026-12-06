import time

import pytest

from pillaxona.buffer import OutboxQueue
from pillaxona.cloud import LocalThingSpeak, ThingSpeakClient
from pillaxona.gateway import Gateway
from pillaxona.validate import Reading

START = 1_776_643_200.0        # 2026-04-20 00:00 UTC


def feed(gw, minutes, link=lambda ts: True, t=27.0, h=85.0, c=700.0):
    for i in range(int(minutes * 12)):
        ts = START + 5 * i
        gw.ingest(Reading(ts, t, h + 0.1 * (i % 3), c + i % 5), link_up=link(ts))
    gw.flush(link_up=True)


def test_update_and_rate_limit():
    with LocalThingSpeak(min_interval=0.3) as emu:
        cl = ThingSpeakClient(emu.channel_id, emu.write_key, emu.url)
        assert cl.update("2026-04-20T00:00:00Z", {"field1": 27}) == 1
        assert cl.update("2026-04-20T00:00:15Z", {"field1": 27}) == 0   # juda tez
        time.sleep(0.35)
        assert cl.update("2026-04-20T00:00:30Z", {"field1": 27}) == 2


def test_wrong_key_rejected():
    with LocalThingSpeak(min_interval=0) as emu:
        cl = ThingSpeakClient(emu.channel_id, "NOTOGRI", emu.url)
        with pytest.raises(Exception):
            cl.update("2026-04-20T00:00:00Z", {"field1": 1})


def test_bulk_limit_960():
    with LocalThingSpeak(min_interval=0) as emu:
        cl = ThingSpeakClient(emu.channel_id, emu.write_key, emu.url)
        rows = [{"created_at": f"2026-04-20T00:{i // 60:02d}:{i % 60:02d}Z", "field1": i}
                for i in range(960)]
        assert cl.bulk_update(rows)
        with pytest.raises(ValueError):
            cl.bulk_update(rows + rows[:1])


def test_gateway_one_message_per_window():
    with LocalThingSpeak(min_interval=0) as emu:
        gw = Gateway(ThingSpeakClient(emu.channel_id, emu.write_key, emu.url), START)
        feed(gw, minutes=10)
        assert emu.store.count() == 40            # 10 daqiqa / 15 s
        assert gw.stats.windows == 40


def test_outage_without_loss_and_order():
    down = lambda ts: not (START + 120 <= ts < START + 420)   # 5 daqiqa uzilish
    with LocalThingSpeak(min_interval=0) as emu:
        gw = Gateway(ThingSpeakClient(emu.channel_id, emu.write_key, emu.url), START)
        feed(gw, minutes=10, link=down)
        assert emu.store.count() == 40
        assert len(gw.queue) == 0 and gw.stats.bulk_calls == 1
        times = [f["created_at"] for f in emu.store.feeds(emu.channel_id, 100)]
        assert times == sorted(times)


def test_outage_without_buffer_loses_data():
    down = lambda ts: not (START + 120 <= ts < START + 420)
    with LocalThingSpeak(min_interval=0) as emu:
        gw = Gateway(ThingSpeakClient(emu.channel_id, emu.write_key, emu.url), START,
                     use_buffer=False)
        feed(gw, minutes=10, link=down)
        assert gw.stats.lost == 20 and emu.store.count() == 20


def test_queue_persists_on_disk(tmp_path):
    p = str(tmp_path / "outbox.db")
    q = OutboxQueue(p)
    q.push("2026-04-20T00:00:00Z", {"field1": 26.9})
    del q
    assert len(OutboxQueue(p)) == 1


def test_alert_raised_for_cold_room():
    with LocalThingSpeak(min_interval=0) as emu:
        gw = Gateway(ThingSpeakClient(emu.channel_id, emu.write_key, emu.url), START)
        feed(gw, minutes=2, t=24.0)              # I yosh: me'yor 26–28 °C
        assert gw.alerts.state == 2
        assert gw.stats.transitions[0][2] == 2
