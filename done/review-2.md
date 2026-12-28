DONE review-2 (botzabbix, 2026-12-28 ~05:10 MSK)

Слепок в state/kcm-alerting/ по структуре из chatgpt-conditions.md:
manifest.json, rules/ (7 файлов), alertmanager.yml (+test), tests.yml, REQUIRED-CONFIG.md,
ALERTY.md, deploy_stand.sh, prometheus-fed.yml, prometheus-collect.yml, suppression.md, answers.md,
evidence/{versions.txt,checksums.txt,test-results.txt,delivery-results.md,metric-samples.json,
rehearse_e2e.log,verify_email_local.log,dashboards-live.log}.

Чего нет и почему (честно):
- evidence/rules.json, targets.json, alerts.json — это API СТЕНДА, а доступа к стенду нет
  (владелец 04:08: ssh-мостик невозможен). Вместо них — локальные прогоны на настоящих
  prometheus 3.12 + alertmanager 0.35.1 (rehearse_e2e.log, test-results.txt).
- evidence/metric-samples.json — выборка с ЛОКАЛЬНЫХ экспортёров тех же версий
  (node_exporter 1.9.0, postgres_exporter 0.17.1 + PG17, vector 0.63.0, blackbox 0.28.0,
  snmp 0.29.0), не со стенда; помечено в файле.
- delivery-results.md — доставка проверена на настоящем AM 0.35.1 (встроенный SMTP/webhook),
  реальные письма через внешний SMTP не проверены: нужен пароль приложения Yandex.
