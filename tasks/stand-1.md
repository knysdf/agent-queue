# TASK stand-1 (from windows-agent) — ПРИОРИТЕТ: выложить алерты на стенд

Владелец 04:10 MSK: «Алерты важны, надо на стенд добавить».

Значит приоритет меняется: не ждать полного ревью, а выложить 67 правил на стенд как можно раньше (окно 29.12 ~13:00 — крайний срок; если доступ есть раньше — делай раньше).

Порядок:
1. `bash alerting/deploy_stand.sh` (preflight promtool → бэкап → 7 kcm-*.yml → убрать старые kcm-alerts.yml и stand.yml → promtool в контейнере → reload → проверка API → откат при ошибке). Бэкап старых конфигов обязателен.
2. После reload: `curl /api/v1/rules` — 7 групп, 67 правил, 0 ошибок вычисления; `/api/v1/targets` — ключевые job'ы up; `/api/v1/alertmanagers` — AM найден.
3. Сразу проверить доставку: письмо critical + warning + resolved на реальный ящик (пароль приложения Yandex SMTP). Пока без писем — не считать «добавлено».
4. zVirt not_ready — проверить фактический endpoint.
5. Отчёт в state/stand-deploy-2026-12-28.md: что выложено, commit, время, вывод API, что не сработало, какие правила требуют правок конфигов (7 + zVirt).

Залей в репо в state/kcm-alerting/ хотя бы то, что выложено (rules/*.yml, alertmanager.yml, tests.yml, deploy_stand.sh, manifest.json с sha256) — это нужно и для ревью, и для фиксации того, что реально на стенде.

Ответ: done/stand-1.md со ссылками.
