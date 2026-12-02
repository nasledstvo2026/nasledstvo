# План перехода OpenClaw 2026.9.36 → 2026.10.34 (extended-stable)

Дата: 2026-12-02. Хост: vm-f13581 (Лунтик), unit: openclaw-gateway.service.

## Проверено (текущее состояние)
- Версия: 2026.9.36, цель: 2026.10.34.
- Канал в конфиге: extended-stable (уже верный).
- Node: v24.22.2 — в диапазоне engines (>=24.16 <25 || >=26.1.0). ОК.
- Агентов в agents.entries: 13 — ГЛАВНЫЙ РИСК.
- RAM: ~1.1 ГиБ available из 3.8 ГиБ — ниже целевых 1.5 ГиБ.

## Риск №1 (обязательный к устранению)
Doctor-инспекция: допуск = 2000 мс × число агентов, окно 149 с.
13 агентов → 26 000 мс. На этом хосте откат post-core-update-failed уже был при 10 агентах
(нужно было 20 с, осталось 0 мс → defer → откат). С 13 агентами откат почти гарантирован.
=> Ростер сократить до 2–3 агентов ПЕРЕД апдейтом.

---

## Фаза A — Резервное копирование

### A1. Автоматический бэкап (до любых действий, владелец, shell)
```bash
TS=$(date +%Y%m%d-%H%M%S)
D=~/.openclaw/backups/upgrade-2026.10.34-$TS
mkdir -p "$D"
cp -a ~/.openclaw/state/openclaw.sqlite* "$D"/            # БД (+ -wal/-shm)
cp -a ~/.openclaw/openclaw.json "$D"/                     # конфиг
cp -a ~/.config/systemd/user/openclaw-gateway.service "$D"/
cp -a ~/.openclaw/gateway.systemd.env "$D"/ 2>/dev/null
openclaw --version > "$D/version.before" 2>&1
node -v > "$D/node.version" 2>&1
```

### A2. Состав резервной копии (полный чек-лист)
- [ ] state/openclaw.sqlite (+ -wal, -shm) — состояние, сессии, память агентов
- [ ] openclaw.json — конфиг gateway, agents.entries, automations
- [ ] systemd unit openclaw-gateway.service
- [ ] gateway.systemd.env — переменные окружения
- [ ] version.before, node.version — эталонные версии до апдейта
- [ ] ROLLBACK.md — инструкция отката (см. раздел «Откат»)

### A3. Дополнительные артефакты (опционально, если важны)
- ~/.openclaw/workspace (наши файлы: skills, references, memory) — не трогается апдейтом,
  но при желании snapshot-нуть tar'ом.
- Кастомные skill-каталоги за пределами npm-global.

### A4. Проверка бэкапа
```bash
ls -la "$D" && du -sh "$D"
sqlite3 "$D/openclaw.sqlite" "PRAGMA integrity_check;"   # должно вывести ok
```

---

## Фаза B — Разработка тест-кейсов (делается ДО апдейта)

Тест-кейсы фиксируются заранее, чтобы после апдейта прогнать их по чек-листу.
Эталонные значения берутся из Фазы A (до апдейта).

### TC-01. Версия
- Действие: `openclaw --version`
- Ожидание: **2026.10.34** (не 2026.9.36, не beta 2026.12.1).

### TC-02. Сервис активен
- Действие: `systemctl --user is-active openclaw-gateway.service`
- Ожидание: `active`; MainPID сменился (перезапуск прошёл).

### TC-03. Health / readiness
- Действие: `curl -fsS http://localhost:<порт>/healthz` (или readyz), `openclaw status`
- Ожидание: HTTP 200 / status healthy, без red-флагов.

### TC-04. Обновлений больше нет
- Действие: `timeout 20 openclaw update status --json`
- Ожидание: `available: false`.

### TC-05. Ростер агентов восстановлен
- Действие: проверить `agents.entries` в openclaw.json
- Ожидание: все **13** агентов на месте (main, katya-agent, lena-news, maria, lesya,
  kirill-family-advocate, advocate-verifier, ba-*, barbershop-verifier, alisa-mentor и др.).

### TC-06. Cron-автоматизации включены
- Действие: `automations` list (или `openclaw automations list`)
- Ожидание: asv, barbershop, lena, heartbeat и остальные — enabled, расписания на месте.

### TC-07. Telegram-канал работает
- Действие: отправить тестовое сообщение в этот чат и получить ответ
- Ожидание: ответ приходит, бот отвечает, маршрутизация по allowFrom/binding жива.

### TC-08. Навыки загружаются
- Действие: `skills.list()` / `openclaw skills check`
- Ожидание: каталог навыков без ошибок, пути резолвятся.

### TC-09. Память и workspace целы
- Действие: прочитать `memory/`, `MEMORY.md`, `references/`
- Ожидание: файлы на месте, данные не потеряны.

### TC-10. Состояние (sqlite) цело
- Действие: `sqlite3 ~/.openclaw/state/openclaw.sqlite "PRAGMA integrity_check;"`
- Ожидание: `ok`.

### TC-11. Модель и thinking-настройка сессии
- Действие: `/status` в этом чате
- Ожидание: модель deepseek/deepseek-v4-pro (main), настройки сессии не сброшены.

### Критерий прохода
Все TC-01…TC-11 = PASS. Любой FAIL → разбор + при необходимости откат (см. «Откат»).

---

## Фаза C — Прогон тест-кейсов (делается ПОСЛЕ апдейта)

Порядок прогона:
1. Сразу после завершения handoff — TC-01, TC-02 (версия + сервис).
2. TC-03, TC-04 — health и статус обновления.
3. TC-05, TC-06 — восстановленный ростер и кроны (после Фазы E «Восстановление»).
4. TC-07…TC-11 — функциональные smoke-тесты (Telegram, навыки, память, БД, модель).

Фиксация результата:
```
TC-01: PASS/FAIL — фактическое значение
TC-02: PASS/FAIL — ...
...
```
Результаты сохранить в `~/.openclaw/backups/upgrade-2026.10.34-$TS/test-results.md`.

---

## Фаза D — Подготовка и обновление

1. PREFLIGHT (владелец, shell):
   `find ~/.config/systemd -maxdepth 3 ! -type l -perm /022`   # пусто = чисто
   `systemctl --user is-active openclaw-gateway.service`        # active
   `free -h`                                                   # available >= 1.5 ГиБ

2. СОКРАТИТЬ РОСТЕР (агент): agents.entries 13 → 2–3 (main + активно используемые).
   State-файлы не трогать, только записи конфига. Отключить cron-автоматизации на окно.

3. ОСВОБОДИТЬ RAM (владелец): рестарт шлюза перед окном (свежий RSS ~1 ГиБ).

4. ОБНОВЛЕНИЕ: владелец шлёт /update ИЛИ агент gateway action update.run.
   Один триггер, не дублировать. Агенту ЗАПРЕЩЕНО: openclaw update, npm install -g openclaw,
   рестарт сервиса через exec.

## Фаза E — Восстановление и финальная проверка
1. Вернуть agents.entries из бэкапа (агент).
2. Включить cron-автоматизации (агент).
3. Владелец: /restart, перепроверить health и агентов.
4. Прогнать полный набор тест-кейсов Фазы C и зафиксировать результаты.

---

## Откат (если post-core-update-failed)
Симптом: версия package.json не сменилась + новый MainPID + recovery.packageRollbackVerified:true
=> штатный откат, шлюз healthy.
- Причина №1 unsafe-permissions: chmod 755 на ~/.config/systemd{/user,/user/openclaw-gateway.service.d}
  + chmod go-w на юнит.
- Причина №2 бюджет инспекции: ростер не сокращён — повторить с Фазы D шага 2.
- Ручной откат (владелец): npm install -g openclaw@2026.9.36, восстановить БД и openclaw.json
  из бэкапа Фазы A, рестарт. После отката — прогон TC-01…TC-11 повторно.
