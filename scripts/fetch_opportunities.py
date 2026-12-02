"""Збирає свіжі можливості з публічного списку Волонтерської Платформи для кожного типу волонтерства
і зберігає їх у assets/opportunities.json (сайт читає цей файл зі свого домену).

Запускається GitHub Action за розкладом (.github/workflows/opportunities.yml), можна й вручну:
    python scripts/fetch_opportunities.py
Лише стандартна бібліотека Python. Читає тільки публічні сторінки /events?tags[]=<тип>.
"""
import datetime as dt
import html
import json
import pathlib
import re
import time
import urllib.request

BASE = "https://platforma.volunteer.country"
# Порядок — як у DIRECTIONS на сторінці (index.html)
SLUGS = ["dopomoga-zaxisnikam", "reguliarne-volonterstvo", "onlain-volonterstvo", "socialne-volonterstvo",
         "vidbudova", "osvita-ta-nauka", "sportivne-volonterstvo", "psixologicna-dopomoga", "kultura-ta-mistectvo",
         "ekologiia", "zoozaxist", "perekladi-ta-zurnalistika", "miznarodne-volonterstvo", "donorstvo-krovi", "pravozaxist"]
PER_TYPE = 3
MAX_PAGES = 3        # до 30 можливостей на тип — щоб було з кого обрати різні організації
OUT = pathlib.Path(__file__).resolve().parents[1] / "assets" / "opportunities.json"


def text(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def fetch_page(slug, n):
    req = urllib.request.Request(f"{BASE}/events?tags%5B%5D={slug}&page={n}", headers={"User-Agent": "UVS volunteer-day site (opportunities sync)"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")


def fetch(slug):
    """Кандидати з перших сторінок, потім — по одній можливості від кожної організації."""
    cands, seen = [], set()
    for n in range(1, MAX_PAGES + 1):
        page = fetch_page(slug, n)
        cands += parse(page, seen)
        if page.count('data-event="') < 10:          # остання сторінка (рахуємо всі картки, і прострочені)
            break
        time.sleep(1)
    picked, orgs = [], set()
    for c in cands:                                  # спершу різні організації
        key = c["org"].lower()
        if key not in orgs:
            picked.append(c); orgs.add(key)
        if len(picked) >= PER_TYPE:
            return picked
    for c in cands:                                  # якщо організацій менше трьох — добираємо
        if c not in picked:
            picked.append(c)
        if len(picked) >= PER_TYPE:
            break
    return picked


def parse(page, seen):
    page = re.sub(r"<svg.*?</svg>", "", page, flags=re.S)
    today = dt.date.today().isoformat()
    items = []
    for chunk in re.split(r'(?=<div\s+data-event=")', page)[1:]:
        m = re.search(r'class="eventCard__text"[^>]*>(.*?)</a>', chunk, re.S)
        link = re.search(r'href="(https://platforma\.volunteer\.country/event/[^"]+)"\s+class="eventCard__text"', chunk)
        if not m or not link or link.group(1) in seen:
            continue
        deadline = (re.search(r'data-deadline="([^"]*)"', chunk) or [None, ""])[1][:10]
        if deadline and deadline < today:
            continue
        org = re.search(r'class="eventCard__author-text">(.*?)</p>', chunk, re.S)
        meta = [text(x) for x in re.findall(r'class="eventCard__item-text">(.*?)</p>', chunk, re.S)]
        img = re.search(r'class="eventCard__pic">\s*<img src="([^"]+)"', chunk)
        seen.add(link.group(1))
        items.append({
            "title": text(m.group(1)),
            "url": link.group(1),
            "org": text(org.group(1)) if org else "",
            "dates": meta[0] if meta else "",
            "place": meta[1] if len(meta) > 1 else "",
            "image": (BASE + img.group(1)) if img and img.group(1).startswith("/") else (img.group(1) if img else ""),
        })
    return items


def main():
    old = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8")).get("types", {})
        except ValueError:
            pass
    types = {}
    for slug in SLUGS:
        try:
            types[slug] = fetch(slug)
        except Exception as e:                      # Платформа недоступна — лишаємо попередні дані цього типу
            print(f"{slug}: помилка {e}, лишаю попереднє")
            types[slug] = old.get(slug, [])
        print(f"{slug}: {len(types[slug])}")
        time.sleep(1)
    if types == old:
        print("без змін"); return
    OUT.write_text(json.dumps({"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "types": types},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("збережено", OUT)


if __name__ == "__main__":
    main()
