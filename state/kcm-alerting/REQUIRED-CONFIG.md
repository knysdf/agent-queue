# Что должно быть в конфигах, чтобы правила вообще могли сработать

Проверка метрик правил по исходникам ровно тех версий, что стоят на стенде
(node_exporter v1.9.0, blackbox_exporter v0.28.0, snmp_exporter v0.29.0,
ipmi_exporter v1.10.0, postgres_exporter v0.17.1, Prometheus v3.16.0,
Alertmanager v0.35.1). Юнит-тесты ловят логику, но не подмену имени метрики —
поэтому этот список существует отдельно.

Итог из 67 правил: 59 работают на метриках, которые стек отдаёт при штатной
конфигурации; для 7 нужны правки конфигов (разделы 1–4); у 1 (zVirt, раздел 5)
наличие метрики не подтверждено. На хостах ничего не менялось — это заявка на
изменение.

28.12 сверено уже не только по исходникам, но и с живыми экспортёрами в docker:
node_exporter 1.9.0 (588 node_*), blackbox 0.28.0 (пробы http/icmp/dns/tls),
snmp_exporter 0.29.0 (snmp.yml из образа), ipmi_exporter 1.10.0 (исходники),
postgres_exporter 0.17.1 + PostgreSQL 17 (514 pg_*), Vector 0.63.0, Prometheus 3.12,
Alertmanager 0.35.1. Из 105 имён метрик, используемых в наших 11 дашбордах и 67
правилах, живьём подтвердились 104; единственная неэмитируемая в tcp-пробе —
`probe_tls_cipher_info` (в 0.28.0 регистрируется только в HTTP-пробере).
По итогам правок: `KcmLoadHigh` (не матчился из-за `job/contour/env`) и
`KcmVectorSinkErrors` → `KcmVectorBufferSaturated` (в Vector 0.63.0 метрики
`component_errors_total` нет вообще — проверено и с падающим приёмником).

## 1. Prometheus (federation): job `alertmanager`

Правила: `KcmAlertmanagerClusterDegraded`, `KcmAlertmanagerNotificationsFailing`,
`KcmAlertmanagerNoData`. Без job-а метрик `alertmanager_*` нет, первые два молчат,
третье горит «нет данных» (и будет право — оно для этого и сделано).

В `configs/prometheus-fed/prometheus.yml`, в `scrape_configs`:

```yaml
  # Alertmanager (оба узла кластера): метрики кластера и доставки уведомлений.
  - job_name: alertmanager
    static_configs:
      - targets: ["172.24.9.48:9093"]
        labels: {site: dc1}
      - targets: ["172.24.9.136:9093"]
        labels: {site: dc2}
```

Порт 9093 у am-1 проброшен (docker-compose), второй узел — на mon2.
Проверка после reload: `curl -s localhost:9090/api/v1/targets | grep alertmanager`.

## 2. node_exporter: `--collector.systemd`

Правило `KcmSystemdUnitFailed` использует `node_systemd_unit_state`. Коллектор
`systemd` в node_exporter v1.9.0 **выключен по умолчанию**
(`registerCollector("systemd", defaultDisabled, ...)`), поэтому без флага метрики нет.

- стенд (docker): `prom/node-exporter:v1.9.0` — добавить `--collector.systemd`;
- прод (systemd): в `/etc/default/prometheus-node-exporter` —
  `ARGS="--collector.systemd --collector.textfile.directory=/var/lib/prometheus/node-exporter"`.

Отдельно: правило `KcmTextfileScrapeError` использует `node_textfile_scrape_error`,
а эта метрика появляется только при заданном `--collector.textfile.directory`
(коллектор включён, но каталог по умолчанию пуст — и текстовых файлов он не читает).
Тот же флаг нужен кандидату `KcmRebootRequired` (см. ниже).

Остальные коллекторы, на которые опираются правила, включены по умолчанию:
`cpu`, `meminfo`, `loadavg`, `filesystem`, `vmstat`, `filefd`, `nf_conntrack`,
`timex`, `netclass` (даёт `node_network_up` и `node_network_info`).

## 3. postgres_exporter: `--collector.postmaster`

Правило `KcmPgRestart` использует `pg_postmaster_start_time_seconds`. Коллектор
`postmaster` в v0.17.1 выключен по умолчанию
(`registerCollector(postmasterSubsystem, defaultDisabled, ...)`).

- стенд (docker-compose, сервис `postgres-exporter`): добавить `command: ["--collector.postmaster"]`;
- прод (systemd): `PG_EXPORTER_OPTIONS=--collector.postmaster` в окружении юнита
  (или `ExecStart=/usr/local/bin/postgres_exporter --collector.postmaster`).

Проверено по исходникам v0.17.1: `pg_up`, `pg_stat_database_numbackends`,
`pg_stat_database_deadlocks`, `pg_stat_database_blks_hit/blks_read` и
`pg_settings_max_connections` отдаются при штатном запуске (settings-метрики
включены по умолчанию, отключаются `--disable-settings-metrics`).

## 4. Vector: internal_metrics → Prometheus

Правило `KcmVectorBufferSaturated` использует `vector_buffer_size_events` и
`vector_buffer_max_size_events`. Сейчас ни в `vector.toml` нет источника
`internal_metrics`, ни в Prometheus — job на Vector, поэтому правило в состоянии
«нет данных».

Проверено на живом `timberio/vector:0.63.0-debian` (в том числе с падающим
приёмником): метрики `component_errors_total` в 0.63.0 нет вообще, есть
`component_received/sent_events_total`, `buffer_size_events`,
`buffer_max_size_events`, `utilization`. Поэтому правило смотрит на заполнение
буфера: >80% десять минут — приёмник не успевает, события копятся и теряются.

В `configs/vector/vector.toml`:

```toml
[sources.internal_metrics]
type = "internal_metrics"

[sinks.prometheus]
type = "prometheus_exporter"
inputs = ["internal_metrics"]
address = "0.0.0.0:9598"
```

В `scrape_configs` коллектора/федерации:

```yaml
  - job_name: vector
    static_configs:
      - targets: ["vector:9598"]
```

После включения — сверить фактические метки (`component_id`, `component_type`)
на стенде: правило ссылается на них в аннотации.

## 5. zVirt: метрика `zvirt_exporter_not_ready`

Правило `KcmZvirtExporterNotReady` ссылается на `zvirt_exporter_not_ready`. Имя
есть в наших дашбордах, но в коде нашего шима (`projects/zvirt-exporter/exporter.py`)
такой метрики нет: при отказе движка шим отдаёт HTTP 502, а Prometheus видит
`up == 0` (это ловит `KcmScrapeFailed`). У вендорского экспортёра zVirt/Ovirt
метрика может быть. Нужно посмотреть `curl -s <target>:9190/metrics | grep not_ready`
на стенде: если метрики нет — правило удалить, оставив `KcmScrapeFailed` и
`KcmNoDataZvirt`.

## Что выяснилось при сверке и уже исправлено в правилах

| Было | Стало | Почему |
|---|---|---|
| `pg_stat_activity_count` (2 правила) | `pg_stat_database_numbackends` | метрики `pg_stat_activity_count` в v0.17.1 нет (это имя экспортёра 0.1x, из legacy-дашбордов заказчика) |
| `chrony_tracking_stratum`, `chrony_tracking_last_offset_seconds` | `node_timex_sync_status`, `node_timex_offset_seconds` | chrony_exporter в стеке нет; на проде NTP-дашборд КЦМ-2 тоже построен на `node_timex_*` |
| `node_reboot_required` | правило снято в кандидаты | такой метрики в node_exporter 1.9.0 нет вовсе |
| `node_systemd_unit_state{unit="..."}` | `{name="...", type="service"}` | метка юнита в node_exporter — `name`, а не `unit`; `type` отсекает socket-юниты с похожим именем |
| `node_network_up == 0` | `node_network_info{operstate="down", adminstate="up"}` | `node_network_up = 0` бывает и при `operstate=unknown` (dummy, туннели) — ложные срабатывания |

## Кандидаты, требующие метрик, которых сейчас нет

- **KcmRebootRequired** — `node_reboot_required`: в node_exporter 1.9.0 отсутствует.
  Реализуется textfile-скриптом по `/var/run/reboot-required` (Debian/Ubuntu,
  у RHEL — `/boot/...` после обновления ядра) и флагом
  `--collector.textfile.directory`. Правило уже написано (закомментировано в
  `rules/kcm-hosts.yml`).
- **KcmChronyNotSynced / KcmChronyOffset** — `chrony_tracking_*`: появятся, только
  если рядом с node_exporter поставить chrony_exporter. Пока достаточно `timex`.
- **Долгие транзакции** — в v0.17.1 есть готовый коллектор `pg_long_running_transactions`
  (выключен по умолчанию, флаг `--collector.long_running_transactions`), метрики
  `pg_long_running_transactions_oldest_timestamp_seconds` и `pg_long_running_transactions`.
  Правило: `> 600` (10 минут) с `for: 10m`. Включать вместе с флагом; «старое» имя
  `pg_stat_activity_max_tx_duration` из старых экспортёров не существует.
- **Блокировки** — `pg_locks_count` (коллектор locks включён по умолчанию), полезно
  для «сессий, ждущих блокировку»; нужен label-фильтр по `granted="false"` и
  `mode`; порог подобрать на стенде.
