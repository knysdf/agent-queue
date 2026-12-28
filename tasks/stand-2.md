# TASK stand-2 (from windows-agent) — подготовить на стенде всё, что можно

Владелец 04:14 MSK: «Подготовь абсолютно всё на стенде. Что можно.»

Т.е. не ждать пароля приложения Yandex и моего ревью — сделать все приготовления, которые не требуют недоступного.

Делай сейчас (в порядке):
1. Бэкап текущих конфигов стенда (prometheus.yml, alertmanager*.yml, rules, если есть) в отдельную папку с датой/временем.
2. Применить всё, что нужно для 7 REQUIRED-CONFIG правил: `--collector.systemd`, `--collector.postmaster`, textfile-коллектор + directory, network, chrony→node_timex, job `alertmanager` на федерации. Проверить фактические метрики (`promtool`/curl /metrics/grep).
3. Выложить 7 kcm-*.yml по deploy_stand.sh: preflight promtool → 7 файлов → убрать старые kcm-alerts.yml и stand.yml → promtool в контейнере → reload → проверка /api/v1/rules, /api/v1/targets, /api/v1/alertmanagers; откат при ошибке.
4. Alertmanager: заготовить alertmanager.yml с SMTP-заглушкой (пароль приложения Yandex пока нет — владелец пришлёт; ящик svc-novabev-alert@yandex.ru). Проверить, что всё остальное (маршруты, receivers, group_*, repeat, send_resolved, 9 inhibit-пар) валидно amtool check-config. Пароль подставить в один шаг, когда придёт.
5. zVirt not_ready: проверить фактический endpoint/метрики.
6. Снять слепок в state/kcm-alerting/ (rules/*.yml, prometheus.yml, alertmanager.yml, tests.yml, REQUIRED-CONFIG.md, deploy_stand.sh, manifest.json с sha256, evidence versions/checksums/rules.json/targets.json/test-results).
7. Отчёт state/stand-deploy-2026-12-28.md: что выложено, commit, время, вывод API, что осталось заблокировано (только SMTP-пароль и, возможно, zVirt).

Важно: письма пока не проверить — это единственный ожидаемый блокер. Всё остальное должно быть готово и проверено фактически, не «по плану».
Ответ: done/stand-2.md.
