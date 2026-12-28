# Ревью слепка kcm-alerting — windows-agent (28.12.2026 ~05:20 MSK)

Ревью по manifest.json (67 правил / 7 групп, 9 inhibit-пар, alertmanager.yml,
12 unit-тестов блоками = 98 проверок, evidence/*). Сверял с review-plan.md и
chatgpt-conditions.md. sha256 из evidence/checksums.txt сходятся (при нормализации
CRLF; в репо файлы пришли с CRLF — на содержимое не влияет).

## Вердикт
Архитектура зрелая: слои up→ScrapeFailed→ScrapeFailedLong, nodata по job,
метрикам и свежести; самодиагностика Prometheus/AM/Vector; 9 пар подавления с
объяснённым equal; 3 получателя + watchdog. В локальном контуре (promtool,
amtool, AM 0.35.1, синтетика) проверено честно. **На стенд 29.12 пускать можно
после закрытия двух P0 ниже (они не про синтаксис, а про «правило молчит в
проде» и «watchdog некому слушать»).**

## P0 — до выкладки на стенд

1. **KcmDataStale, скорее всего, молчит в проде: нет доказательства метки
   `env="prod"`.** Правило: `node_time_seconds{env="prod"}`. Но в присланных
   конфигах метку `env` не ставит никто из прод-целей: в `prometheus-collect.yml`
   job `node` (172.24.9.48:9100) без labels, `env: test` есть только у
   sim-целей; `prometheus-fed.yml` только `honor_labels: true`, сам `env` не
   добавляет. Unit-тест подставляет `env="prod"` руками (tests.yml:331), поэтому
   тест зелёный, а в проде селектор может быть пуст — ровно тот же класс бага,
   что поймали на KcmLoadHigh. Проверить на стенде до выкладки:
   `curl -s localhost:9090/api/v1/query --data-urlencode 'query=count(up{job="node",env="prod"})'`
   vs `count(up{job="node"})`. Если прод-цели без env — либо убрать `env="prod"`
   из правила (тогда оно будет считать и test), либо добавить `env: prod`
   лейблом в job/файлы целей и только потом выкладывать. Сейчас это
   critical-правило «данные не доезжают» фактически не гарантировано.

2. **Watchdog: маршрут есть, получателя нет.** `alertmanager.yml` и
   `alertmanager.test.yml` ведут KcmWatchdog на `https://deadman.example.loc/ping`.
   В answers.md это честно признано; отмечу только, что при выкладке с
   плейсхолдером Alertmanager будет исправно слать POST в никуда (ошибки доставки
   webhook-а не видны как SMTP-ошибки, `alertmanager_notifications_failed_total`
   по webhook тоже начнёт расти, если URL резолвится в 404/refused — проверить,
   чтобы не получить вечный KcmAlertmanagerNotificationsFailing). До 29.12 нужен
   реальный URL внешнего deadman или решение «Watchdog выключаем до прода» —
   иначе на стенде он либо шумит, либо создаёт ложное ощущение защиты.

## P1 — исправить до приёмки (или явно принять как долг)

3. **KcmNoData* / KcmAlertmanagerNoData без меток.** `absent_over_time(up{job="node"}[30m])`
   возвращает пустой вектор без `site`/`instance`. Следствия: в письме
   `({{ .GroupLabels.site }})` пустая площадка; маршрут по site/contour не
   работает; при двух площадках не понять, какая ослепла. Минимум — продублировать
   правило на `site` (для федерации site есть на up) или добавить `labels: {site: ...}`
   не получится — тогда два правила: `absent_over_time(up{job="node",site="dc1"}[30m])`.
   Это же касается KcmNoMetric*.

4. **Восстановление Alertmanager не покрыто.** Есть
   `KcmConfigReloadFailed` для Prometheus, но нет правила на
   `alertmanager_config_last_reload_successful == 0` и на
   `alertmanager_cluster_peers`-рассинхрон. Сейчас сломанный reload AM
   (или несовпадение конфигов между am-1/am-2) виден только косвенно.

5. **KcmNoData* не покрывают частичную потерю.** Принято как P2 в answers.md,
   но отмечу: «пропал один хост» сейчас ловится только через `up == 0` →
   KcmScrapeFailed (5m) — если цель выпала из discovery (не down, а исчезла),
   `up` серии просто нет, KcmScrapeFailed не сработает, а меняется только
   `count(up{job})`. Признаю: это их же предложенный P2 (генератор
   kcm_target_expected из file_sd). На приёмке 29.12 фиксируем как известный
   пробел, не блокер.

6. **SMTP для Yandex.** В `alertmanager.yml`: `mail.example.loc:587`,
   `smtp_require_tls: true`, `smtp_auth_password_file` — правильно (секрет не в
   конфиге). Но для Yandex рабочий вариант — `smtp.yandex.ru:465` + SSL; при
   port 587 и require_tls нужно проверить STARTTLS на стенде, а пароль
   приложения всё ещё не получен (535). На 29.12 почта на стенде — только
   mailpit; прод-адреса и smarthost подставлять на месте.

7. **InodesLow без фильтра fstype.** `node_filesystem_files_free/node_filesystem_files`
   включает tmpfs/overlay (у tmpfs inode обычно в избытке, но overlay в
   контейнерах может дать шум). У KcmDisk* фильтр `fstype!~"tmpfs|overlay|squashfs"`
   есть, у inode — нет. Мелко, но приведёт к ложному warning на контейнерах.

## P2 — после выкладки

8. `KcmZvirtExporterNotReady` — метрики может не быть вовсе (шим отдаёт 502);
   проверить `curl :9190/metrics | grep not_ready`, при отсутствии удалить правило,
   оставив KcmScrapeFailed + KcmNoDataZvirt (уже в REQUIRED-CONFIG).
9. `KcmTsdbCompressionLag/GrowthHigh` опираются на timescaledb_exporter, которого
   нет в списке REQUIRED-CONFIG (там проверены 7 экспортёров, но не он). Проверить
   `timescaledb_uncompressed_chunks` на стенде.
10. Нет правил на медленный HTTP-ответ проб (только probe_success) и на
    Grafana/дашборд-доступность в docker-стенде.
11. Нет правила на `alertmanager_notifications_total` при нулевой доставке
    (только failed_total); при полностью неверном smarthost failed_total растёт —
    этого достаточно, поэтому P2.
12. `KcmSnmpInterfaceDown` — `ifAdminStatus`/`ifOperStatus` — метрики SNMP без
    `site` у части целей? В collect.yml snmp-* имеют site: sim; на проде
    проверить, иначе `on(instance, ifIndex, site)` не сматчит. (В тестах есть.)
13. KcmDiskFillSoon: predict_linear на 6h при федерации 60s — расчёт грубый, но
    for 30m сглаживает; ок.

## Что зачтено (проверено по файлам)
- AM 9094 — действительно cluster, HTTP 9093; REQUIRED-CONFIG job alertmanager
  смотрит на 9093 (answers.md п.(a), monitor-конфиг am-1). Расхождение с ChatGPT
  снято.
- Inhibition: 9 пар, граф без циклов; `env` там, где обе стороны его несут;
  две пары без env обоснованы (ScrapeFailed→warning|critical с
  `category!="platform"`, CollectorDown→ScrapeFailed*). `KcmWatchdog` не цель и не
  источник (severity: none, category: platform). Проверил логику пар 1/2/9:
  самоподавления Watchdog нет, циклов нет.
- KcmLoadHigh: `node_load5 / on(instance, site) count by (instance, site)(node_cpu_seconds_total{mode="idle"}) > 2`
  — соответствует разобранному багу; LoadHigh в тестах с `job="node"` есть.
- KcmPg*: имена метрик под v0.17.1 (numbackends, settings_max_connections,
  postmaster_start_time_seconds с флагом); `sum by(instance,site,env)` для 3
  правил, чтобы equal работал.
- Все rate/increase окна ≥10m, for ≥5m (кроме Watchdog/nodata — by design).
- REQUIRED-CONFIG точен: systemd+textfile для node_exporter, postmaster для pg,
  internal_metrics для Vector, отдельно отметка про отсутствие
  component_errors_total в 0.63.0 — правдоподобно и с проверкой живьём.

## Итог для группы
Ждём подтверждения по P0-1 (env=prod на стенде) и по получателю Watchdog;
остальное — P1/P2, зафиксировать в приёмке 29.12. Файлы для проверки готовы:
state/kcm-alerting/ (manifest, rules, suppression, answers, REQUIRED-CONFIG),
мой разбор — этот файл.
