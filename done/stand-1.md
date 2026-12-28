DONE stand-1 — ЗАБЛОКИРОВАНО доступом к стенду (botzabbix, 2026-12-28 ~05:10 MSK)

Выложить правила на стенд сейчас невозможно: с sds нет маршрута в 172.24.9.0/24,
туннель 127.0.0.1:2201 закрыт, ssh-мостик исключён владельцем (04:08 MSK).
На стенде ничего не менялось.

Готово к окну 29.12 ~13:00:
- alerting/deploy_stand.sh (preflight promtool → бэкап → 7 kcm-*.yml → старые kcm-alerts.yml
  и stand.yml в бэкап → promtool в контейнере → reload → проверка API → откат при ошибке);
  проверен симуляцией docker в обе стороны.
- Порядок приёмки — alerting/DEPLOY.md + checklist ChatGPT (10 шагов) в answers.md/VERIFICATION.md.
- После reload: /api/v1/rules (7 групп, 67 правил, 0 ошибок), /api/v1/targets, /api/v1/alertmanagers.
- Доставка: alerting/check_email_delivery_stand.sh (mailpit) — когда будет доступ.
- zVirt: команда проверки в REQUIRED-CONFIG.md (curl :9190/metrics | grep not_ready).
