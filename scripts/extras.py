"""data/extras.json: ESPN'de olmayan bilgiler (TV kanalları, Türkiye Kupası, GS gündemi).

Bu dosyayı her gün Claude'un zamanlanmış görevi web aramasıyla doldurur.
  python3 scripts/extras.py task       # görevin talimatını ve bu haftanın maç listesini basar
  python3 scripts/extras.py validate   # data/extras.json şemaya uyuyor mu
Sadece standart kütüphane.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
ESPN = ROOT / "data" / "espn.json"
EXTRAS = ROOT / "data" / "extras.json"
IST = ZoneInfo("Europe/Istanbul")
WINDOW_DAYS = 14

OUR_TEAMS = {"Galatasaray": "Galatasaray", "Fenerbahce": "Fenerbahçe", "Besiktas": "Beşiktaş", "Trabzonspor": "Trabzonspor"}
COMP = {"tsl": "Süper Lig", "ucl": "Şampiyonlar Ligi", "uel": "Avrupa Ligi", "uecl": "Konferans Ligi"}
CATEGORIES = {"Sakatlık", "Ceza", "Transfer", "Yönetim", "Kulüp"}

FORMAT = """{
  "updated": "YYYY-MM-DDTHH:MMZ",
  "channels": { "<maç id>": { "tr": "Türkiye kanalı", "pt": "Portekiz kanalı veya boş" } },
  "cup": [ { "date": "YYYY-MM-DD veya boş", "time_ist": "HH:MM veya boş", "date_note": "gün belli değilse kısa not, örn. 15-17 Ara",
             "window_start": "gün belli değilse turun ilk günü YYYY-MM-DD (sıralama için), belliyse boş",
             "round": "örn. 5. tur", "home": "Takım", "away": "Takım", "tr": "kanal veya boş", "pt": "",
             "hs": "oynandıysa ev sahibi golü, örn. 2; oynanmadıysa boş", "as": "oynandıysa deplasman golü; oynanmadıysa boş",
             "pens": "penaltılara gittiyse ev sahibi-deplasman penaltı skoru, örn. 4-3; yoksa boş",
             "events": [ { "min": "örn. 23' veya 90'+2'", "kind": "goal | pen | og | red", "name": "Oyuncunun tam adı", "side": "h | a" } ] } ],
  "gs_news": [ { "category": "Sakatlık | Ceza | Transfer | Yönetim | Kulüp", "text": "tek cümle", "date": "haberin yayın günü YYYY-MM-DD", "source_url": "https://..." } ]
}"""


def window_matches() -> list[dict]:
    d = json.loads(ESPN.read_text(encoding="utf-8"))
    teams = d["teams"]
    now = datetime.now(timezone.utc)
    end = now + timedelta(days=WINDOW_DAYS)
    out = []
    for m in d["matches"]:
        t = datetime.fromisoformat(m["date"].replace("Z", "+00:00"))
        if m["state"] == "post" or not (now - timedelta(hours=3) <= t <= end):
            continue
        h, a = teams[m["h"]]["name"], teams[m["a"]]["name"]
        ours = h in OUR_TEAMS or a in OUR_TEAMS
        if not ours and m["lg"] != "ucl":
            continue
        out.append({
            "id": m["id"], "comp": COMP[m["lg"]], "ours": ours,
            "when": t.astimezone(IST).strftime("%Y-%m-%d %H:%M TSİ") if m["timeKnown"] else t.astimezone(IST).strftime("%Y-%m-%d, saat belli değil"),
            "home": OUR_TEAMS.get(h, h), "away": OUR_TEAMS.get(a, a),
        })
    return out


def task() -> None:
    ms = window_matches()
    today = datetime.now(IST).date()
    lines = [
        f"Bugün {today.isoformat()}. Önümüzdeki {WINDOW_DAYS} gün için data/extras.json dosyasını web aramasıyla doldur.",
        "",
        "Kurallar:",
        "- Sadece bulduğun bilgiyi yaz, tahmin etme. Bulamadığın alanı boş string bırak.",
        "- Kaynak önceliği: resmi yayıncılar (beIN SPORTS, TRT, tabii, Sport TV, DAZN, TVI), kulüp siteleri, TFF, UEFA. Sonra güvenilir spor siteleri.",
        "- Mevcut data/extras.json'da doğru olduğu belli olan kanal bilgilerini koru, yenilerini ekle.",
        "",
        "1. Aşağıdaki her maç için Türkiye yayıncısını \"tr\" alanına yaz. \"ours: evet\" olan maçlar için Portekiz yayıncısını da \"pt\" alanına yaz (yoksa boş). Anahtar olarak maç id'sini kullan.",
        "2. Galatasaray, Fenerbahçe, Beşiktaş ve Trabzonspor'un sezon sonuna kadar oynayacağı, rakibi belli olan tüm Türkiye Kupası maçlarını \"cup\" listesine yaz (sadece önümüzdeki 2 hafta değil). Kuranın çekilmediği, rakibi belli olmayan maçları yazma. Günü belli değilse date boş kalsın, date_note ve window_start doldurulsun. Kanal bilgisi sadece önümüzdeki 2 haftadaki kupa maçları için gerekli. Takım adlarını Türkçe yaz (Galatasaray, Fenerbahçe, Beşiktaş, Trabzonspor, Amedspor, Göztepe gibi). Oynanmış kupa maçlarını listeden çıkarma: bu sezon oynanmış her kupa maçının skorunu hs ve as alanlarına yaz, golleri (kind: goal, penaltıdan gol: pen, kendi kalesine: og; side: gol hangi takımın hanesine yazıldıysa h veya a) ve kırmızı kartları (kind: red; side: kartı gören oyuncunun takımı) dakika sırasıyla events listesine ekle, maç penaltılara gittiyse pens alanını doldur. Skoru resmi kaynaktan (TFF, kulüp sitesi veya güvenilir spor sitesi) doğrula; golcü bilgisini bulamazsan events boş kalsın ama skoru yine yaz. Kupa maçı yoksa boş liste.",
        "3. Galatasaray gündemi: listeyi her gün baştan kur, mevcut dosyadaki haberleri kopyalama. En az 5 ayrı arama yap (son dakika, transfer, sakatlık/ceza, yönetim/başkan, kulüp/finans) ve önce son 48 saatin haberlerine bak. Kategoriler: Sakatlık, Ceza, Transfer, Yönetim (başkan, yönetim kurulu, seçim, resmi açıklamalar), Kulüp (finans, borç, sponsorluk, stadyum, tesis, altyapı, kulüp duyuruları). En fazla 7 madde, en yeni ve en önemli önce, her biri tek cümle. 7 günden eski haber yazma. Oynanmış bir maçtan önceki 'maç öncesi' haberlerini (kadro durumu, oynayamayacak oyuncular) maç oynandıysa yazma. Gelişen bir konuda sadece en güncel durumu yaz, eski aşamaları ayrı madde yapma. Söylentiyi kesinleşmiş gibi yazma. Her maddenin date alanı haberin yayın günü olsun. source_url gerçek bir makale linki olmalı (sitede gösterilmez, doğrulama için).",
        "4. \"updated\" alanına şu anki UTC zamanını yaz.",
        "",
        "Maçlar (id | turnuva | İstanbul saati | ev sahibi – deplasman | ours):",
    ]
    lines += [f"{m['id']} | {m['comp']} | {m['when']} | {m['home']} – {m['away']} | ours: {'evet' if m['ours'] else 'hayır'}" for m in ms]
    lines += ["", "Dosya formatı:", FORMAT]
    print("\n".join(lines))


def validate() -> int:
    errs = []
    try:
        x = json.loads(EXTRAS.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"Okunamadı: {e}", file=sys.stderr)
        return 1
    if not isinstance(x, dict):
        print("Kök bir nesne olmalı", file=sys.stderr)
        return 1
    for k, typ in (("channels", dict), ("cup", list), ("gs_news", list)):
        if not isinstance(x.get(k), typ):
            errs.append(f"'{k}' alanı {typ.__name__} olmalı")
    if not isinstance(x.get("updated"), str):
        errs.append("'updated' metin olmalı")
    ids = {m["id"] for m in json.loads(ESPN.read_text(encoding="utf-8"))["matches"]}
    for mid, c in (x.get("channels") or {}).items():
        if mid not in ids:
            errs.append(f"channels: bilinmeyen maç id {mid}")
        if not isinstance(c, dict) or not all(isinstance(c.get(f, ""), str) for f in ("tr", "pt")):
            errs.append(f"channels[{mid}]: tr/pt metin olmalı")
    for i, c in enumerate(x.get("cup") or []):
        for f in ("date", "time_ist", "date_note", "window_start", "round", "home", "away", "tr", "pt", "hs", "as", "pens"):
            if not isinstance(c.get(f, ""), str):
                errs.append(f"cup[{i}].{f} metin olmalı")
        if bool(c.get("hs")) != bool(c.get("as")) or any(c.get(f) and not re.fullmatch(r"\d+", c[f]) for f in ("hs", "as")):
            errs.append(f"cup[{i}]: hs ve as ikisi de sayı olmalı ya da ikisi de boş")
        if c.get("pens") and not re.fullmatch(r"\d+-\d+", c["pens"]):
            errs.append(f"cup[{i}].pens örn. 4-3 olmalı")
        for j, ev in enumerate(c.get("events") or []):
            if ev.get("kind") not in ("goal", "pen", "og", "red") or ev.get("side") not in ("h", "a") or not ev.get("name"):
                errs.append(f"cup[{i}].events[{j}]: kind goal|pen|og|red, side h|a ve name dolu olmalı")
        if c.get("date") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", c["date"]):
            errs.append(f"cup[{i}].date YYYY-MM-DD olmalı")
        if c.get("window_start") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", c["window_start"]):
            errs.append(f"cup[{i}].window_start YYYY-MM-DD olmalı")
        if c.get("time_ist") and not re.fullmatch(r"\d{2}:\d{2}", c["time_ist"]):
            errs.append(f"cup[{i}].time_ist HH:MM olmalı")
        if not c.get("home") or not c.get("away"):
            errs.append(f"cup[{i}]: home ve away dolu olmalı")
    today = datetime.now(IST).date()
    for i, n in enumerate(x.get("gs_news") or []):
        d = str(n.get("date", ""))
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            errs.append(f"gs_news[{i}].date YYYY-MM-DD olmalı")
        elif (today - datetime.strptime(d, "%Y-%m-%d").date()).days > 7:
            errs.append(f"gs_news[{i}]: {d} tarihli haber 7 günden eski")
        if n.get("category") not in CATEGORIES:
            errs.append(f"gs_news[{i}].category {sorted(CATEGORIES)} olmalı")
        if not n.get("text"):
            errs.append(f"gs_news[{i}].text boş")
        if not str(n.get("source_url", "")).startswith("http"):
            errs.append(f"gs_news[{i}].source_url link olmalı")
    for e in errs:
        print(e, file=sys.stderr)
    if not errs:
        print("data/extras.json geçerli")
    return 1 if errs else 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "task":
        task()
    elif cmd == "validate":
        sys.exit(validate())
    else:
        print(__doc__)
        sys.exit(2)
