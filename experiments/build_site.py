"""GitHub Pages uchun statik dashboard sahifasini yig'ish."""
import argparse
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import figures  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="natijalar")
    ap.add_argument("--out", default="site")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    res = json.load(open(os.path.join(a.results, "results.json"), encoding="utf-8"))
    cloud = figures.load_cloud(os.path.join(a.results, "bulut_ombori.sqlite"))
    last_day = int((cloud["ts"][-1] - figures.START) // 86400) + 1
    figures.fig_dashboard(cloud, a.out, day=last_day, h_end=24.0, name="dashboard")
    q = res["T2_quvur"]
    rows = "".join(
        f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in [
            ("O‘lchovlar", q["olchovlar"]), ("Rad etilgan", q["rad_etilgan"]),
            ("Bulutdagi yozuvlar", q["bulutdagi_yozuvlar"]),
            ("Yo‘qotilgan xabarlar", q["yoqotilgan"]),
            ("Soxta signallar", q["soxta_signallar"])])
    html = f"""<!DOCTYPE html><html lang="uz"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Aqlli pillaxona — dashboard</title>
<style>body{{font-family:system-ui,sans-serif;max-width:960px;margin:24px auto;padding:0 16px;color:#191919}}
img{{width:100%;border:1px solid #e7e7e7;border-radius:8px}}table{{border-collapse:collapse}}
td{{padding:4px 12px;border-bottom:1px solid #e7e7e7}}small{{color:#666}}</style></head>
<body><h1>Aqlli pillaxona</h1>
<p>IoT datchiklaridan bulutga yig‘ilgan ma’lumotlar paneli. Versiya:
<code id="v">…</code></p>
<img src="dashboard.png" alt="Harorat, namlik, CO₂ va holat grafiklari">
<h2>Avtomatik tajriba natijasi</h2><table>{rows}</table>
<p><small>Sahifa GitHub Actions tomonidan testlar muvaffaqiyatli o‘tgandan keyin yig‘ilgan.</small></p>
<script>fetch('version.txt').then(r=>r.text()).then(t=>document.getElementById('v').textContent=t.trim().slice(0,7)).catch(()=>{{}})</script>
</body></html>"""
    with open(os.path.join(a.out, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html)
    shutil.copy(os.path.join(a.results, "results.json"), os.path.join(a.out, "results.json"))
    print("site tayyor:", os.listdir(a.out))


if __name__ == "__main__":
    main()
