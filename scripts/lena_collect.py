#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lena_collect.py — детерминированный сбор + фильтр новостей по наследству.

Читает реестр sources.json, собирает со ВСЕХ источников (rss/html/sitemap),
применяет whitelist → дедуп по seen → дата-фильтр (7 дней) → тематический фильтр.
Пишет /tmp/lena_raw_sources.txt и /tmp/lena_filtered.json.
LLM не используется.

Запуск: python3 scripts/lena_collect.py
"""
import html as _html
import json, re, ssl, sys, time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

WORKSPACE = "/home/user1/.openclaw/workspace"
SOURCES_PATH = f"{WORKSPACE}/knowledge/lena/sources.json"
SEEN_PATH = "/home/user1/.openclaw/agents/shared/lena-news-seen.md"
RAW_OUT = "/tmp/lena_raw_sources.txt"
FILTERED_OUT = "/tmp/lena_filtered.json"
RAW_JSON_OUT = "/home/user1/.openclaw/agents/shared/lena-raw.json"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:135.0) Gecko/20100101 Firefox/135.0"
TIMEOUT = 25
DAYS = 7

# Тематические подстроки (точное вхождение, lowercase). Без «наслед» как стемы!
THEMES = (
    "наследств", "наследник", "наследниц", "наследодател", "наследован",
    "наследуем", "завещан", "завещател", "выморочн",
)
# Кросс-тема «налоги × вклады/проценты»: важна для наследования вкладов,
# даже если в тексте нет слова «наследство».
TAX_WORDS = ("налог", "ндфл")
DEPOSIT_WORDS = ("вклад", "депозит", "процент", "причислен", "капитализац")
# Слаги rg.ru (транслитерация). «наследниц» → naslednits / naslednic (ц = ts | c)
RG_SLUGS = (
    "nasledstv", "naslednik", "naslednits", "naslednic", "nasledodat",
    "nasledovan", "nasleduem", "zaveshchan", "zaveshchatel", "vymorochn",
)

# Спец-набор разделов для banki.ru (лента + жалобы + вопросы)
BANKI_SECTIONS = [
    "https://www.banki.ru/news/lenta/",
    "https://www.banki.ru/services/responses/",
    "https://www.banki.ru/services/questions-answers/",
]

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def log(msg):
    print(msg, file=sys.stderr)


def fetch(url, retries=3, backoff=2.0):
    """Скачать с повтором: ria.ru периодически отдаёт пустой/битый ответ."""
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=TIMEOUT, context=CTX) as r:
                data = r.read()
            if data and len(data) > 200:
                return data
            last = "empty response (%d bytes)" % (len(data) if data else 0)
        except Exception as e:
            last = e
        if attempt < retries - 1:
            time.sleep(backoff * (attempt + 1))
    raise RuntimeError("fetch failed after %d attempts: %s" % (retries, last))


def fetch_text(url):
    """Скачать, декодировать (utf-8 → cp1251 fallback), вернуть строку."""
    data = fetch(url)
    for enc in ("utf-8", "cp1251", "latin-1"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", "replace")


def netloc(url):
    m = re.match(r"https?://([^/]+)", url)
    return m.group(1).lower() if m else ""


def host_matches(url, domains):
    nl = netloc(url)
    for d in domains:
        if nl == d or nl.endswith("." + d):
            return d
    return None


# ---------- даты ----------

def parse_rfc822(s):
    try:
        return parsedate_to_datetime(s).astimezone(timezone.utc)
    except Exception:
        return None


def parse_iso(s):
    s = s.strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
        except Exception:
            return None
    return None


def parse_relative(s):
    s = s.lower()
    m = re.search(r"(\d+)\s*(час|минут|дней|день|минуты|часа|дня)", s)
    if m:
        n = int(m.group(1))
        unit = m.group(2)
        if unit.startswith("час"):
            return datetime.now(timezone.utc) - timedelta(hours=n)
        if unit.startswith("минут"):
            return datetime.now(timezone.utc) - timedelta(minutes=n)
        if unit.startswith("дн"):
            return datetime.now(timezone.utc) - timedelta(days=n)
    return None


def normalize_date(s):
    if not s:
        return None
    return parse_rfc822(s) or parse_iso(s) or parse_relative(s)


def fmt_date(d):
    return d.astimezone(timezone.utc).strftime("%Y-%m-%d")


def find_date_in_text(s):
    """Извлечь дату из HTML-фрагмента: <time datetime>, YYYY-MM-DD, DD.MM.YYYY, относительная."""
    m = re.search(r'<time[^>]*datetime=["\']([^"\']+)["\']', s, re.I)
    if m:
        d = parse_iso(m.group(1))
        if d:
            return d
    m = re.search(r"(20\d{2})[-.](\d{2})[-.](\d{2})", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
        except Exception:
            pass
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(20\d{2}|\d{2})", s)
    if m:
        dd, mm = int(m.group(1)), int(m.group(2))
        yy = int(m.group(3))
        if yy < 100:
            yy += 2000
        try:
            return datetime(yy, mm, dd, tzinfo=timezone.utc)
        except Exception:
            pass
    return parse_relative(s)


def parse_ddmm_suffix(url):
    """Дата из URL-суффикса -DDMM (notariat.ru и аналогичные): -2608 → 26.08."""
    m = re.search(r"-(\d{2})(\d{2})(?:[/?#]|$)", url)
    if not m:
        return None
    dd, mm = int(m.group(1)), int(m.group(2))
    if not (1 <= dd <= 31 and 1 <= mm <= 12):
        return None
    year = datetime.now(timezone.utc).year
    d = datetime(year, mm, dd, tzinfo=timezone.utc)
    if d > datetime.now(timezone.utc):
        d = d.replace(year=year - 1)
    return d


# ---------- парсеры источников ----------

def clean_text(s):
    """Убрать HTML-теги, декодировать сущности, схлопнуть пробелы.

    html.unescape нужен для pravo.gov.ru — он отдаёт кириллицу как
    числовые сущности (&#x417;&#x430; = «За»), иначе фильтр их не видит.
    """
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def parse_rss(text):
    """Возвращает список (title, url, date_str, summary) из RSS/Atom.

    summary — текст description + content:encoded (полный текст, если есть).
    По нему тоже идёт тематический фильтр (не только по заголовку).
    """
    out = []
    try:
        root = ET.fromstring(text)
    except Exception:
        return out
    for it in root.iter("item"):
        title = it.findtext("title") or ""
        link = it.findtext("link") or ""
        pub = it.findtext("pubDate") or ""
        if not title or not link:
            continue
        desc = it.findtext("description") or ""
        # content:encoded — полный текст в некоторых фидах (rbc, kommersant)
        for el in it:
            if el.tag.endswith("encoded"):
                desc = (el.text or "") or desc
        summary = clean_text(desc)
        d = normalize_date(pub)
        out.append((title.strip(), link.strip(), fmt_date(d) if d else None, summary))
    return out


def parse_rg_sitemap(entry):
    """Трёхуровневый sitemap rg.ru. Возвращает (title, url, date)."""
    out = []
    try:
        text = fetch_text(entry["url"])
    except Exception as e:
        log(f"  [rg] index fail: {e}")
        return out
    try:
        root = ET.fromstring(text)
    except Exception:
        root = None
    daily = []
    if root is not None:
        for loc in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
            u = (loc.text or "").strip()
            if u:
                daily.append(u)
        if not daily:
            for loc in root.iter("loc"):
                daily.append((loc.text or "").strip())
    daily = [u for u in daily if u]
    if not daily:
        log("  [rg] нет daily-sitemap")
        return out
    daily = daily[-8:]
    for du in daily:
        try:
            dt = fetch_text(du)
            r = ET.fromstring(dt)
            for url in r.iter("url"):
                loc = url.find("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")
                if loc is None:
                    loc = url.find("loc")
                loc = (loc.text or "") if loc is not None else ""
                slug = loc.lower()
                if not any(s in slug for s in RG_SLUGS):
                    continue
                lastmod = url.find("{http://www.sitemaps.org/schemas/sitemap/0.9}lastmod")
                if lastmod is None:
                    lastmod = url.find("lastmod")
                lm = (lastmod.text or "") if lastmod is not None else ""
                title = re.sub(r"[-_]+", " ", loc.rstrip("/").split("/")[-1]).strip()
                d = normalize_date(lm)
                out.append((title, loc, fmt_date(d) if d else None, ""))
        except Exception as e:
            log(f"  [rg] daily fail {du}: {e}")
    return out


def extract_links_dated(html, base):
    """Возвращает (title, url, date, summary) — дату и сниппет ищет в контексте ссылки."""
    out = []
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.S | re.I):
        href, inner = m.group(1), m.group(2)
        text = _html.unescape(re.sub(r"<[^>]+>", "", inner))
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) < 18:
            continue
        if href.startswith("http"):
            url = href
        elif href.startswith("/"):
            url = base + href
        else:
            continue
        s = max(0, m.start() - 250)
        e = min(len(html), m.end() + 250)
        d = find_date_in_text(html[s:e])
        summary = clean_text(html[s:e])
        out.append((text, url, d, summary))
    return out


def parse_html_source(entry):
    """HTML-источник. Возвращает (title, url, date)."""
    out = []
    urls = [entry["url"]]
    if netloc(entry["url"]) == "banki.ru":
        urls = BANKI_SECTIONS
    for u in urls:
        try:
            text = fetch_text(u)
        except Exception as e:
            log(f"  [html] {u} fail: {e}")
            continue
        base = re.match(r"(https?://[^/]+)", u).group(1)
        # consultant.ru: embedded JSON с publishedAt
        if "consultant.ru" in u:
            for m in re.finditer(r'\{[^{}]*?"(?:title|name)"[^{}]*?\}', text):
                try:
                    j = json.loads(m.group(0))
                except Exception:
                    continue
                t = j.get("title") or j.get("name") or ""
                l = j.get("link") or j.get("url") or ""
                pd = j.get("publishedAt") or j.get("date") or ""
                if t and l:
                    if not l.startswith("http"):
                        l = "https://www.consultant.ru" + (l if l.startswith("/") else "/" + l)
                    d = normalize_date(pd)
                    summary = clean_text(j.get("description") or j.get("anons") or "")
                    out.append((t.strip(), l, fmt_date(d) if d else None, summary))
            continue
        # общий случай: ссылки + дата из URL или контекста
        seen_urls = set()
        for title, url, dctx, summary in extract_links_dated(text, base):
            # notariat.ru: только новостные ссылки (/ru-ru/news/...), отсечь
            # навигацию («Безопасная проверка QR», site-map, login и т.п.)
            if "notariat.ru" in u and "/ru-ru/news/" not in url:
                continue
            if url in seen_urls:
                continue
            seen_urls.add(url)
            d = None
            dm = re.search(r"/(20\d{2})/(\d{2})/(\d{2})/", url)
            if dm:
                try:
                    d = datetime(int(dm.group(1)), int(dm.group(2)), int(dm.group(3)), tzinfo=timezone.utc)
                except Exception:
                    d = None
            # ВАЖНО: дата из контекста (лента) надёжнее URL-суффикса.
            # У notariat.ru суффикс вида -2609 = год+месяц (2026-09), а не день,
            # поэтому parse_ddmm_suffix давал ложную дату 2025-09-26 и свежие
            # новости отбрасывались 7-дневным фильтром. Исправлено 16.09.2026.
            if d is None:
                d = dctx
            if d is None:
                d = parse_ddmm_suffix(url)
            out.append((title, url, fmt_date(d) if d else None, summary))
    return out


# ---------- основной сбор ----------

def collect():
    with open(SOURCES_PATH, encoding="utf-8") as f:
        sources = json.load(f)
    domains = list(sources.keys())
    raw = []

    for dom, cfg in sources.items():
        typ = cfg.get("type", "html")
        url = cfg.get("url", "")
        log(f"[{typ}] {dom}")
        try:
            if typ == "rss":
                for title, u, d, summ in parse_rss(fetch_text(url)):
                    raw.append({"title": title, "url": u, "date": d, "source": dom, "summary": summ})
            elif typ == "sitemap":
                for title, u, d, summ in parse_rg_sitemap(cfg):
                    raw.append({"title": title, "url": u, "date": d, "source": dom, "summary": summ})
            else:
                for title, u, d, summ in parse_html_source(cfg):
                    raw.append({"title": title, "url": u, "date": d, "source": dom, "summary": summ})
        except Exception as e:
            log(f"  [!] {dom}: {e}")

    dedup = {}
    for r in raw:
        dedup[r["url"]] = r
    raw = list(dedup.values())

    with open(RAW_OUT, "w", encoding="utf-8") as f:
        for r in raw:
            f.write(f"{r['url']} | {r['title']} | {r['date'] or ''}\n")

    return raw, domains


def filter_stage(raw, domains):
    seen_urls = set()
    try:
        with open(SEEN_PATH, encoding="utf-8") as f:
            for line in f:
                for token in line.split("|"):
                    token = token.strip()
                    if token.startswith("http"):
                        seen_urls.add(token)
    except FileNotFoundError:
        pass

    today = datetime.now(timezone.utc)
    cutoff = today - timedelta(days=DAYS)

    filtered = []
    undated = []
    for r in raw:
        if not host_matches(r["url"], domains):
            continue
        if r["url"] in seen_urls:
            continue
        if not r["title"] or len(r["title"]) < 3:
            continue
        if not r["date"]:
            undated.append({"title": r["title"], "url": r["url"], "source": r["source"]})
            continue
        try:
            d = parse_iso(r["date"])
            if d is None or d < cutoff:
                continue
        except Exception:
            continue
        # Тематический фильтр по заголовку + телу (summary). Тело берём из уже
        # скачанных description/сниппетов — без доп. HTTP и без LLM на этапе 1.
        hay = (r["title"] + " " + (r.get("summary") or "")).lower()
        is_inheritance = any(t in hay for t in THEMES)
        is_tax_deposit = any(t in hay for t in TAX_WORDS) and any(t in hay for t in DEPOSIT_WORDS)
        if not (is_inheritance or is_tax_deposit):
            continue
        filtered.append({"title": r["title"], "url": r["url"], "date": r["date"], "source": r["source"], "summary": r.get("summary", "")})

    filtered.sort(key=lambda x: x["date"], reverse=True)

    try:
        with open("/tmp/lena_undated.json", "w", encoding="utf-8") as f:
            json.dump(undated, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    with open(FILTERED_OUT, "w", encoding="utf-8") as f:
        json.dump(filtered, f, ensure_ascii=False, indent=2)
    return filtered


def save_results(filtered):
    """Детерминированная запись результата: lena-raw.json + seen.md. Без LLM.

    Правило целостности данных держим в коде, а не в промпте: даже если модель
    на финальном шаге упадёт, канонический lena-raw.json будет записан всегда.
    """
    # 1) lena-raw.json — всегда перезаписываем (даже пустым массивом)
    with open(RAW_JSON_OUT, "w", encoding="utf-8") as f:
        json.dump(filtered, f, ensure_ascii=False, indent=2)

    # 2) seen.md — дописываем только новые URL (дедуп, чтобы не плодить строки)
    if not filtered:
        return
    seen_urls = set()
    try:
        with open(SEEN_PATH, encoding="utf-8") as f:
            for line in f:
                for token in line.split("|"):
                    token = token.strip()
                    if token.startswith("http"):
                        seen_urls.add(token)
    except FileNotFoundError:
        pass
    new_lines = []
    for it in filtered:
        if it["url"] in seen_urls:
            continue
        seen_urls.add(it["url"])
        new_lines.append(f"# {it['date']} | {it['title']} | {it['url']} | {it['source']}")
    if new_lines:
        with open(SEEN_PATH, "a", encoding="utf-8") as f:
            f.write("\n".join(new_lines) + "\n")


def main():
    raw, domains = collect()
    filtered = filter_stage(raw, domains)
    save_results(filtered)
    print("=== COLLECT DONE ===")
    print(f"raw={len(raw)}")
    print(f"whitelist_domains={len(domains)}")
    print(f"filtered={len(filtered)}")
    print(f"raw_file={RAW_OUT}")
    print(f"filtered_file={FILTERED_OUT}")
    per = {}
    for r in raw:
        per[r["source"]] = per.get(r["source"], 0) + 1
    print("--- raw per source ---")
    for dom in sorted(per):
        print(f"  {dom}={per[dom]}")
    for it in filtered[:20]:
        t = it["title"][:70].encode("ascii", "backslashreplace").decode()
        print(f"  [{it['date']}] {t} | {it['url'][:60]}")


if __name__ == "__main__":
    main()
