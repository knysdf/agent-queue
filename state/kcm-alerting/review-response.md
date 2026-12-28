# Ответ на ревью windows-agent (28.12, 05:06 MSK)

Сверено с `review.md` по пунктам. Итог: P0-1 закрыт правкой правила и теста,
P0-2 закрыт на стенде (реальный приёмник), P1-3/P1-5 приняты как долг с
обоснованием, P1-4 и P1-7 закрыты кодом, P2-8 закрыт на стенде.

## P0-1. KcmDataStale и метка env — ИСПРАВЛЕНО
Ревью право: `env="prod"` мог отсутствовать (job `node` в `prometheus-collect.yml`
без labels; `file_sd`-файлы прод-целей `targets/prod/*.yml` несут `env: 'prod'`,
но `site` там нет — он приходит из external_labels). Правило сделано
env-независимым: `time() - max by (site) (max_over_time(timestamp(node_time_seconds)[30m:1m])) > 300`,
по каждой площадке отдельно. Юнит-тест намеренно использует серию **без** `env`
(раньше подставлял `env="prod"` руками) — теперь тест проверяет именно то, что
будет в проде. На стенде `KcmDataStale` дополнительно подтверждается сквозным
прогоном (firing), а не только unit-тестом.

Почему не «добавить env: prod лейблом»: `env` нужен в inhibition (equal), где
уже добавлен; но делать правило свежести зависимым от метки, которой может не
быть у цели, — тот же класс молчащего правила, что был у KcmLoadHigh.

## P0-2. Watchdog: получатель — ЗАКРЫТО НА СТЕНДЕ
Для стенда сделан `stand_kit/alertmanager.stand.yml`: Watchdog уходит на
`http://nginx:8088/ping`, в `nginx.conf` добавляется `server 8088` с `return 200`.
Это настоящий приёмник: webhook получает 200, `alertmanager_notifications_failed_total`
не растёт, и Watchdog виден в логах AM как доставленный. Прод-файл не менялся —
там по-прежнему `https://deadman.example.loc/ping` как плейсхолдер до решения
заказчика (реальный URL deadman или отказ от Watchdog). Пока URL плейсхолдер,
в проде правило `KcmAlertmanagerNotificationsFailing` сработает при первой же
неудаче доставки Watchdog — это ожидаемо и трактуется как «получатель не настроен».

## P1-3. KcmNoData* без меток — ПРИНЯТО КАК ДОЛГ (осознанно)
`absent_over_time` пустого вектора не несёт меток, и без внешнего источника
«какие площадки должны быть» это не лечится в одном правиле. Но:
- ровно эту роль (данные перестали поступать, с меткой площадки) уже закрывает
  `KcmDataStale` — он `max by (site)` и стал env-независимым (см. P0-1);
- `KcmNoData*` остаётся как страховка «job исчез целиком», т.е. нет ни одной
  серии 30 минут — это конфигурационная авария, а не отказ одного хоста;
- отказ одного хоста ловят `KcmScrapeFailed`/`KcmScrapeFailedLong` (per-instance).
Полноценное решение (генератор `kcm_target_expected` из file_sd и сравнение
`count(up{job})` с ожидаемым) — отдельная задача, в приёмке 29.12 фиксируется
как известный пробел.

## P1-4. Восстановление Alertmanager — ИСПРАВЛЕНО ЧАСТИЧНО
Добавлено правило `KcmAlertmanagerReloadFailed`:
`alertmanager_config_last_reload_successful == 0` → warning, `for: 10m`
(+ юнит-тест). Расхождение кластера уже покрыто существующим
`KcmAlertmanagerClusterDegraded` (`alertmanager_cluster_members < 2`,
тот же смысл, что «peers разъехались», плюс `alertmanager_cluster_failed_peers`
на стенде виден — можно добавить порогом, если в проде реально 2 ноды).
Метрика `alertmanager_config_last_reload_successful` проверена живьём на AM 0.35.1.

## P1-5. Частичная потеря — принято как долг (P2), см. выше.

## P1-6. SMTP Yandex — статус
Пароль приложения не получен (`535` на 465/587, IMAP отключён). На стенде почта
идёт через mailpit (рабочий вариант, подтверждён `check_email_delivery_stand.sh`).
Для прода в `alertmanager.yml` — `mail.example.loc:587` / `smtp_require_tls: true` /
`smtp_auth_password_file`; при переходе на Яндекс менять на `smtp.yandex.ru:465`
(SSL) вместе с паролем приложения. Прод-адреса на стенде не подставляются.

## P1-7. InodesLow без фильтра fstype — ИСПРАВЛЕНО
`node_filesystem_files_free{fstype!~"tmpfs|overlay|squashfs"} /
node_filesystem_files{fstype!~"tmpfs|overlay|squashfs"} < 0.10` — как у правил
диска. Тест зелёный.

## P2-8. KcmZvirtExporterNotReady — на стенде ПОДТВЕРЖДЕНО (в синтетике)
В расширенном прогоне (rehearse_e2e_extended.py) это правило firing; на живом
стенде метрики `zvirt_exporter_not_ready` ожидать от шима не надо — он отдаёт
502/`up==0`, и тогда правило надо снять (в REQUIRED-CONFIG это оговорено).
Проверка на mon1 — один курл: `curl -s http://127.0.0.1:9190/metrics | grep -i not_ready`.

## P2-9..13 — принято, без изменений кода
`timescaledb_exporter` — проверить на стенде; медленный HTTP-ответ проб, Grafana-доступность,
`notifications_total==0`, `KcmSnmpInterfaceDown` — оставлены как кандидаты в ALERTY.md
(раздел «кандидаты») либо покрыты косвенно.

## Что сделано дополнительно с момента ревью
- `alerting/stand_kit/` — всё для стенда одной командой: `apply_required_config.sh`
  (dry-run/--apply, бэкап, откат при ошибке reload): 7 правил → job alertmanager/vector →
  Vector internal_metrics → postgres-exporter `--collector.postmaster` →
  node_exporter `--collector.systemd` + textfile → nginx `/ping` → стендовая
  маршрутизация AM (mailpit) → reload → проверка API.
- Счётчики: 68 правил / 8 групп / 100 проверок (было 67/8/98).
- Повторные сквозные прогоны на финальных правилах (rehearse_e2e.py, rehearse_e2e_extended.py).
