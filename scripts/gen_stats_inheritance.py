#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Генератор отчёта stats-inheritance.html по агрегатам katya-summary-7d.json."""
import json, os, sys
from datetime import datetime

SUMMARY = "/home/user1/.openclaw/agents/shared/katya-summary-7d.json"
OUT = "/home/user1/.openclaw/workspace/reports/stats-inheritance.html"
MODEL = os.environ.get("REPORT_MODEL", "deepseek/deepseek-v4-flash")
SYNC_NOTE = os.environ.get("REPORT_SYNC_NOTE", "")

with open(SUMMARY, encoding="utf-8") as f:
    s = json.load(f)

base = s["base"]
win = s["window"]

def esc(t):
    return (str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

def pct(n, d):
    if not d:
        return "0,0"
    return ("%.1f" % (100.0 * n / d)).replace(".", ",")

def rusdt(iso):
    dt = datetime.fromisoformat(iso)
    return dt.strftime("%d.%m.%Y %H:%M")

run_str = datetime.now().strftime("%d.%m.%Y %H:%M МСК")

TOTAL = base["total"]
VER = base.get("totalVerified", 0)
REV = base.get("totalNeedsReview", 0)
WOD = base.get("withoutDate", 0)

CSS = """*{box-sizing:border-box}
body{margin:0;background:#0f1115;color:#e8eaed;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;line-height:1.55}
.container{max-width:1040px;margin:0 auto;padding:28px 18px 60px}
a.back{color:#9aa3b2;text-decoration:none;font-size:14px}
.hero{margin:18px 0 26px;padding:26px;border:1px solid #2a2f3a;border-radius:16px;background:linear-gradient(150deg,#1b2130,#141821)}
.hero h1{margin:0 0 8px;font-size:26px;letter-spacing:-.3px}
.hero .sub{color:#9aa3b2;font-size:14px}
.hero .date{color:#5aa9ff;font-size:13px;margin-top:10px}
.section{margin:26px 0;padding:20px;border:1px solid #2a2f3a;border-radius:16px;background:#171a21}
.section.win{border-color:#2c4a7a;background:#141b28}
.section h2{margin:0 0 16px;font-size:19px}
.section h2 .n{color:#5aa9ff;font-weight:400;font-size:14px}
.section h3{margin:20px 0 10px;font-size:15px;color:#c9d1de;font-weight:600}
.stats-row{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}
.stat{padding:14px;border:1px solid #232833;border-radius:12px;background:#12151c}
.stat .v{font-size:26px;font-weight:700;line-height:1.15}
.stat .v.hl{color:#5aa9ff}.stat .v.ok{color:#37d399}.stat .v.rev{color:#f2b13c}
.stat .l{color:#9aa3b2;font-size:12.5px;margin-top:4px}
.bars{display:flex;flex-direction:column;gap:9px}
.row{display:grid;grid-template-columns:26px minmax(110px,190px) 1fr 74px;gap:10px;align-items:center}
.row.src{grid-template-columns:minmax(110px,190px) 1fr 74px}
.row.undef{margin-top:12px;padding-top:12px;border-top:1px dashed #2a2f3a;opacity:.85}
.row .rk{color:#6b7484;font-size:12px;text-align:right}
.row .nm{font-size:13.5px;color:#dfe4ec;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bar{height:9px;background:#0e1117;border-radius:6px;overflow:hidden}
.bar i{display:block;height:100%;border-radius:6px;background:linear-gradient(90deg,#2f6fd0,#5aa9ff)}
.row .ct{font-size:13px;text-align:right;color:#e8eaed;font-variant-numeric:tabular-nums}
.row .ct span{color:#7d8695;font-size:11.5px;margin-left:6px}
.months{display:flex;flex-direction:column;gap:6px;max-height:560px;overflow:auto;padding-right:6px}
.mrow{display:grid;grid-template-columns:70px 1fr 40px;gap:10px;align-items:center}
.mrow .mm{font-size:12px;color:#9aa3b2;font-variant-numeric:tabular-nums}
.mrow .ct{font-size:12px;text-align:right;color:#dfe4ec;font-variant-numeric:tabular-nums}
.note{margin-top:14px;color:#9aa3b2;font-size:13px}
.note b{color:#dfe4ec}
.entries{display:flex;flex-direction:column;gap:12px}
.entry{padding:14px;border:1px solid #232833;border-radius:12px;background:#10131a}
.entry .meta{display:flex;flex-wrap:wrap;gap:10px;align-items:center;font-size:12px;color:#8b94a3;margin-bottom:7px}
.entry .meta .dt{color:#5aa9ff;font-variant-numeric:tabular-nums}
.entry .t{font-size:15px;font-weight:600}
.entry .t a{color:#e8eaed;text-decoration:none}
.entry .t a:hover{color:#5aa9ff}
.entry .d{color:#a9b2c0;font-size:13.5px;margin-top:6px}
.badge{display:inline-block;padding:1px 7px;border-radius:20px;font-size:11px;border:1px solid #2a2f3a;color:#9aa3b2}
.badge.ok{color:#37d399;border-color:#1f5c45}
.badge.rev{color:#f2b13c;border-color:#5c4a1f}
.section.meta ul{margin:0;padding-left:18px;color:#a9b2c0;font-size:13.5px}
.section.meta li{margin:4px 0}
@media(max-width:560px){.row{grid-template-columns:20px minmax(88px,130px) 1fr 60px;gap:7px}.row.src{grid-template-columns:minmax(88px,130px) 1fr 60px}.hero h1{font-size:21px}}"""

parts = []
A = parts.append

A('<!DOCTYPE html>')
A('<html lang="ru">')
A('<head>')
A('<meta charset="UTF-8">')
A('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
A('<title>Статистика жалоб — наследство в банках РФ</title>')
A('<link rel="stylesheet" href="theme.css">')
A('<style>')
A(CSS)
A('</style>')
A('</head>')
A('<body>')
A('<div class="container">')
A('<a class="back" href="index.html">← На главную</a>')

A('<div class="hero">')
A('<h1>Статистика жалоб: наследство в банках РФ</h1>')
A('<div class="sub">Накопительная база жалоб и споров о наследстве с банковской составляющей</div>')
A('<div class="date">Период базы: %s — %s · запуск %s</div>' % (esc(base["firstDate"]), esc(base["lastDate"]), run_str))
A('</div>')

A('<div class="section"><h2>1. Общая статистика по всей базе</h2><div class="stats-row">')
A('<div class="stat"><div class="v hl">%d</div><div class="l">Всего жалоб</div></div>' % TOTAL)
A('<div class="stat"><div class="v ok">%d</div><div class="l">Подтверждено (verified)</div></div>' % VER)
A('<div class="stat"><div class="v rev">%d</div><div class="l">На ревью (needs_review)</div></div>' % REV)
A('<div class="stat"><div class="v ">%d</div><div class="l">Без даты</div></div>' % WOD)
A('</div>')
A('<div class="note">Период публикаций: <b>%s</b> — <b>%s</b>. Доля подтверждённых: %s%%, на ревью: %s%%.</div>' % (
    esc(base["firstDate"]), esc(base["lastDate"]), pct(VER, TOTAL), pct(REV, TOTAL)))
A('</div>')

banks = [(k, v) for k, v in base["byBank"].items() if k != "не определён"]
banks.sort(key=lambda x: (-x[1], x[0]))
top = banks[:10]
undef = base["byBank"].get("не определён", 0)
rest = banks[10:]
A('<div class="section"><h2>2. Топ-10 банков <span class="n">по числу жалоб</span></h2><div class="bars">')
maxb = top[0][1] if top else 1
for i, (name, cnt) in enumerate(top, 1):
    A('<div class="row"><div class="rk">%d</div><div class="nm">%s</div><div class="bar"><i style="width:%.1f%%"></i></div><div class="ct">%d<span>%s%%</span></div></div>' % (
        i, esc(name), 100.0 * cnt / maxb, cnt, pct(cnt, TOTAL)))
A('</div>')
if rest:
    more = ", ".join("%s — %d" % (k, v) for k, v in rest)
    note = 'Банк не определён в <b>%d</b> жалобах (%s%%) — показан отдельной строкой, в топ не входит. Ещё: %s.' % (undef, pct(undef, TOTAL), esc(more))
else:
    note = 'Банк не определён в <b>%d</b> жалобах (%s%%) — показан отдельной строкой, в топ не входит.' % (undef, pct(undef, TOTAL))
A('<div class="note">%s</div>' % note)
if undef:
    A('<div class="row undef"><div class="rk">—</div><div class="nm">не определён</div><div class="bar"><i style="width:%.1f%%"></i></div><div class="ct">%d<span>%s%%</span></div></div>' % (
        100.0 * undef / maxb if maxb else 0, undef, pct(undef, TOTAL)))
A('</div>')

months = sorted(base["byMonth"].items())
maxm = max((v for _, v in months), default=1)
A('<div class="section"><h2>3. Динамика по месяцам <span class="n">вся база</span></h2><div class="months">')
for m, c in months:
    A('<div class="mrow"><div class="mm">%s</div><div class="bar"><i style="width:%.1f%%"></i></div><div class="ct">%d</div></div>' % (
        esc(m), 100.0 * c / maxm, c))
A('</div>')
peak_m, peak_c = max(months, key=lambda x: x[1])
A('<div class="note">Пиковый месяц: <b>%s</b> — %d жалоб. Месяцы без записей в таблице не показаны.</div>' % (esc(peak_m), peak_c))
A('</div>')

srcs = sorted(base["bySource"].items(), key=lambda x: (-x[1], x[0]))
maxs = srcs[0][1] if srcs else 1
A('<div class="section"><h2>4. Источники</h2><div class="bars">')
for name, cnt in srcs:
    A('<div class="row src"><div class="nm">%s</div><div class="bar"><i style="width:%.1f%%"></i></div><div class="ct">%d<span>%s%%</span></div></div>' % (
        esc(name), 100.0 * cnt / maxs, cnt, pct(cnt, TOTAL)))
A('</div></div>')

wt = win.get("total", 0)
A('<div class="section win"><h2>5. За последние 7 дней <span class="n">%s — %s</span></h2>' % (esc(s.get("dateFrom", "")), esc(s.get("dateTo", ""))))
A('<div class="stats-row">')
A('<div class="stat"><div class="v hl">%d</div><div class="l">Новых жалоб</div></div>' % wt)
A('<div class="stat"><div class="v ok">%d</div><div class="l">verified</div></div>' % win.get("totalVerified", 0))
A('<div class="stat"><div class="v rev">%d</div><div class="l">needs_review</div></div>' % win.get("totalNeedsReview", 0))
A('</div>')

if wt == 0:
    A('<div class="note">За окно новых жалоб нет. Общая статистика по базе выше не изменилась.</div>')
else:
    bydate = sorted((win.get("byDate") or {}).items())
    if bydate:
        maxd = max(v for _, v in bydate)
        A('<h3>По дням</h3><div class="bars">')
        for d, c in bydate:
            A('<div class="row src"><div class="nm">%s</div><div class="bar"><i style="width:%.1f%%"></i></div><div class="ct">%d</div></div>' % (esc(d), 100.0 * c / maxd, c))
        A('</div>')
    bybank = sorted((win.get("byBank") or {}).items(), key=lambda x: (-x[1], x[0]))
    if bybank:
        maxwb = bybank[0][1]
        A('<h3>По банкам</h3><div class="bars">')
        for name, cnt in bybank:
            A('<div class="row src"><div class="nm">%s</div><div class="bar"><i style="width:%.1f%%"></i></div><div class="ct">%d</div></div>' % (esc(name), 100.0 * cnt / maxwb, cnt))
        A('</div>')
    bysrc = sorted((win.get("bySource") or {}).items(), key=lambda x: (-x[1], x[0]))
    if bysrc:
        maxws = bysrc[0][1]
        A('<h3>По источникам</h3><div class="bars">')
        for name, cnt in bysrc:
            A('<div class="row src"><div class="nm">%s</div><div class="bar"><i style="width:%.1f%%"></i></div><div class="ct">%d</div></div>' % (esc(name), 100.0 * cnt / maxws, cnt))
        A('</div>')
    entries = win.get("entries") or []
    if entries:
        A('<h3>Новые записи</h3><div class="entries">')
        for e in entries:
            ver = e.get("verification", "")
            cls = "badge ok" if ver == "verified" else ("badge rev" if ver == "needs_review" else "badge")
            bank = e.get("bank") or "не определён"
            A('<div class="entry">')
            A('<div class="meta"><span class="dt">%s</span><span class="sc">%s</span><span class="%s">%s</span><span class="bk">банк: %s</span></div>' % (
                esc(e.get("date", "")), esc(e.get("source", "")), cls, esc(ver or "—"), esc(bank)))
            A('<div class="t"><a href="%s" target="_blank" rel="noopener">%s</a></div>' % (esc(e.get("url", "")), esc(e.get("title", ""))))
            if e.get("description"):
                A('<div class="d">%s</div>' % esc(e["description"]))
            A('</div>')
        A('</div>')
A('</div>')

A('<div class="section meta"><h2>6. Meta</h2><ul>')
A('<li>Запуск: %s (cron stats-agent)</li>' % run_str)
A('<li>Модель: %s</li>' % esc(MODEL))
A('<li>Всего записей в базе: <b>%d</b></li>' % TOTAL)
A('<li>Агрегаты: katya-summary-7d.json (сгенерированы %s)</li>' % esc(rusdt(s["generatedAt"])))
if SYNC_NOTE:
    A('<li>Синхронизация базы: katya_merge.py — %s</li>' % esc(SYNC_NOTE))
else:
    A('<li>Синхронизация базы: katya_merge.py — идемпотентно</li>')
A('</ul></div>')

A('</div>')
A('</body>')
A('</html>')

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(parts) + "\n")
print("written", OUT, os.path.getsize(OUT), "bytes")

