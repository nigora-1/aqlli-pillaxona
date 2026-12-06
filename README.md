# Aqlli pillaxona

IoT datchiklaridan kelgan ma'lumotlarni bulutda (ThingSpeak) yig'ish, saqlash va vizuallashtirish.
"Bulutli texnologiyalar" fanidan kurs ishi loyihasi. Muallif: Xuseinova Nigora.

## O'rnatish

```bash
pip install -r requirements.txt
python -m pytest -v
```

## 1. ThingSpeak kanalini ochish (bepul, karta so'ramaydi)

1. https://thingspeak.mathworks.com saytida **Sign Up** tugmasini bosing va MathWorks akkauntini oching.
2. **Channels → My Channels → New Channel** ni tanlang.
3. Kanalga `Aqlli pillaxona` deb nom bering va 8 ta maydonni yoqing:
   1 Harorat, 2 Namlik, 3 CO2, 4 Qurt yoshi, 5 Holat, 6 Yaroqli olchovlar, 7 Rad etilgan, 8 Navbat.
4. **Save Channel** ni bosing. **API Keys** bo'limidan *Channel ID* va *Write API Key* ni ko'chirib oling.

## 2. Ma'lumotni yuklash

```bash
# 1–5-kunlar (~29 ming yozuv, 30 ta bulk so'rov, ~8 daqiqa)
python -m pillaxona replay --channel KANAL_ID --key WRITE_KEY --from-day 1 --to-day 5

# real vaqt rejimi (har 15 s da bitta yozuv, to'xtatish: Ctrl+C)
python -m pillaxona live --channel KANAL_ID --key WRITE_KEY --day 3
```

Kanal sahifasidagi **Private View** bo'limida grafiklar paydo bo'ladi. Skrinshot oling: bu kurs ishidagi
3.8-jadvalning (qabul bayonnomasi) dalili. **Add Widgets** orqali Numeric Display va Lamp Indicator
(field5) vidjetlarini qo'shsangiz, 2.4-rasmdagi panelga o'xshash ko'rinish hosil bo'ladi.

## 3. GitHub va CI/CD

1. GitHub'da `aqlli-pillaxona` nomli **public** repozitoriy oching va shu papkani unga yuklang.
2. **Settings → Pages → Source** maydonida **GitHub Actions** ni tanlang.
3. **Actions** bo'limida `CI-CD` ish oqimi ishga tushadi: test → build → deploy.
   Yashil bo'lgach, Pages manzilida dashboard ochiladi, `version.txt` da esa commit SHA turadi.
4. Xato tekshiruvi: `pillaxona/rules.py` da `if t < t_min or t > t_max:` ni `if t < t_min:` ga o'zgartirib,
   pull request oching. Test qizil bo'ladi va deploy bajarilmaydi. Shu run raqamini bayonnomaga yozing.

## Tajribalarni takrorlash

```bash
python experiments/run_all.py --out natijalar          # ~13 daqiqa
python experiments/figures.py --results natijalar --out rasmlar
```

## Tuzilma

| Papka | Mazmuni |
|---|---|
| `pillaxona/` | shlyuz dasturi: tekshirish, oyna, baholash, navbat, ThingSpeak mijozi |
| `tests/` | 35 ta avtomatik test |
| `experiments/` | III bob tajribalari, grafiklar va dashboard sahifasi |
| `.github/workflows/ci.yml` | GitHub Actions: test, build, deploy |
