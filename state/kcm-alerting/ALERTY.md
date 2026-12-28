# Алерты КЦМ: концепция и каталог

Проект алертинга для нового КЦМ (Prometheus → Alertmanager, две площадки, 1318 целей
в 10 контурах). Правила лежат в `alerting/rules/`, маршрутизация — в
`alerting/alertmanager/alertmanager.yml`, тесты — в `alerting/tests/rules_test.yml`.

Как выкладывать (включая то, что старый `kcm-alerts.yml` стенда надо убрать) —
`alerting/DEPLOY.md`. Всё проверено машинно: `promtool check rules` — 69 правил, ошибок нет;
`promtool test rules` — SUCCESS (102 проверок, все 69 правил, включая проверки
«не должно срабатывать»); `amtool check-config` — SUCCESS; маршруты прогнаны через
`amtool config routes test`. Отдельно сверены имена метрик по исходникам тех версий
экспортёров, что стоят на стенде, — что из этого вышло: `alerting/REQUIRED-CONFIG.md`.

## 1. Принципы

Критерий один: **алерт существует, только если человек должен что-то сделать**. Если
действие — «посмотреть на дашборде потом», это панель, а не алерт.

1. **Алерт на симптом, а не на причину.** Пользователю важно, что сервис недоступен
   или деградировал; причина — в аннотации и на дашборде. Исключение — ресурсы с
   предсказуемым исчерпанием (диск, сертификат, соединения): там упреждение и есть действие.
2. **Уровень определяется последствием, а не метрикой.** Один и тот же `up == 0` —
   предупреждение на 5 минутах и отказ на 30. Порог и `for` подобраны так, чтобы не
   будить по одному пропущенному скрейпу.
3. **Молчащий мониторинг хуже отсутствующего.** Отдельный слой `absent_over_time`
   ловит «метрики нет вообще»: экспортёр упал, джоба исчезла из конфигурации, цель
   выпала из discovery. В старых правилах заказчика такого слоя не было — это их
   лучшая идея (7 правил `no_metrics`), она перенесена.
4. **Один отказ — одно письмо.** Группировка в Alertmanager и подавление производных
   алертов. 20 проверок на одном упавшем хосте не должны давать 20 писем.
5. **Никаких чужих порогов.** Числа взяты из измерений стенда (приток 20 ГБ/сутки,
   два открытых чанка, 1318 целей) или из физики (95% памяти, 30 дней до конца
   сертификата). Где измерения нужны, но недоступны — это написано явно (раздел 8).
6. **Алерт без действия не заводится.** В `description` — что проверить/сделать.
7. **Тесты на правила.** Правило — такой же код: `promtool test rules` проверяет,
   что оно срабатывает при данных и не срабатывает при граничных значениях.

## 2. Как устроен конвейер и где считать правила

Схема: `dc1-collect`/`dc2-collect` собирают метрики площадок (15 с), `dc1-fed`/`dc2-fed`
забирают их федерацией (60 с) и считают правила (30 с), оба Alertmanager в кластере
(9094), Grafana показывает.

**Правила считаются на обеих федерациях.** Проверил, что дублей не будет:

- внешние метки (`site: dc1` у dc1-fed) добавляются к алерту **только если такой метки
  нет** — `notifier/alert.go`, `relabelAlerts`: `if a.Labels.Get(l.Name) == "" { lb.Set(...) }`;
- метка `site` приходит в серию от коллектора (`external_labels` коллектора) и
  сохраняется федерацией (`honor_labels: true`), поэтому у dc1-fed и dc2-fed алерт
  получается с одинаковым набором меток;
- Alertmanager в кластере дедуплицирует одинаковые уведомления через журнал уведомлений.

Значит резервирование федераций работает без «дежурной» логики: упала одна — вторая
продолжает считать те же правила и слать те же алерты. Если правила считать только на
одной федерации, это точка отказа, которой быть не должно.

**Метки алертов.** `severity` (critical|warning|none) и `category`
(platform|hosts|probes|db|hardware|virt|apps|nodata) задаются правилом; `site`, `env`,
`contour`, `service`, `instance` приходят из серий. `contour` — подсистема заказчика
(сти, na, сред-разработки, инфраструктурных-сервисов-(новые), сти-управления-соиб,
сти-соиб-ви). Именно по `contour` строится маршрутизация: 502 цели в `na`, 353 в
`сред-разработки`, 335 в `сти` — это разные владельцы.

## 3. Уровни и соответствие РКЭ

| Уровень | Что значит | Пример | Доставка |
|---|---|---|---|
| critical | отказ функционирования или неизбежный отказ в пределах часа | БД недоступна, диск <5%, половина целей подсистемы лежит, сертификат <7 дней | дежурному, `repeat 1h` |
| warning | деградация или тренд, есть время до рабочего дня | диск <15%, память >90%, цель не опрашивается 5 минут, датчик warning | общий ящик, `repeat 12h` |
| none | служебный (Watchdog) | конвейер жив | внешний dead-man |

Информационные события (запуск сервиса, вход пользователя) в алерты не выносятся:
они не требуют действия и остаются в РКЭ и журналах.

## 4. Каталог: 69 правил в 7 файлах

| Файл | Правил | Что закрывает |
|---|---|---|
| `kcm-platform.yml` | 18 | сам мониторинг: цели, федерация, свежесть данных, скорость скрейпов и отброшенные сэмплы, конфигурация, правила, TSDB, Alertmanager, Vector, Watchdog |
| `kcm-nodata.yml` | 12 | «данных нет»: по 6 джобам и 6 ключевым метрикам |
| `kcm-hosts.yml` | 17 | диск, inode, память, CPU, load, OOM, время (timex), conntrack, fd, юниты, линк |
| `kcm-probes.yml` | 6 | доступность сервисов (по цели и по подсистеме), сертификаты, DNS |
| `kcm-pg.yml` | 8 | СУБД, подключения, deadlock, кэш, перезапуск, сжатие и рост TimescaleDB |
| `kcm-hardware.yml` | 5 | IPMI (BMC, датчики), SNMP (нет ответа, интерфейс без линка) |
| `kcm-virt.yml` | 1 | экспортёр zVirt |
| `apps` | — | Vector (в platform) |

### Каталог правил по файлам

Колонка «Условие» — выражение из правила (длинные обрезаны многоточием, полное — в `alerting/rules/`).

### `kcm-hardware.yml`

| Правило | Severity | for | Условие | Что значит |
|---|---|---|---|---|
| `KcmIpmiUnreachable` | warning | 15m | `ipmi_up == 0` | BMC не отвечает: {{ $labels.instance }} (коллектор {{ $labels.collector }}) |
| `KcmIpmiSensorCritical` | critical | 10m | `ipmi_sensor_state == 2` | Авария датчика: {{ $labels.instance }} — {{ $labels.name }} |
| `KcmIpmiSensorWarning` | warning | 30m | `ipmi_sensor_state == 1` | Предупреждение датчика: {{ $labels.instance }} — {{ $labels.name }} |
| `KcmSnmpNoPdus` | warning | 15m | `snmp_scrape_pdus_returned == 0` | SNMP-устройство не отдаёт данные: {{ $labels.instance }} |
| `KcmSnmpInterfaceDown` | warning | 30m | `(ifOperStatus == 2) and on(instance, ifIndex, site) (ifAdminStatus == 1)` | Интерфейс устройства без линка: {{ $labels.instance }} ifIndex {{ $labels.ifIndex }} |

### `kcm-hosts.yml`

| Правило | Severity | for | Условие | Что значит |
|---|---|---|---|---|
| `KcmDiskAlmostFull` | warning | 10m | `(node_filesystem_avail_bytes{fstype!~"tmpfs\|overlay\|squashfs"} / node_filesystem_size_bytes{fstype!~"tmpf…` | Мало места: {{ $labels.instance }} {{ $labels.mountpoint }} |
| `KcmDiskFull` | critical | 5m | `(node_filesystem_avail_bytes{fstype!~"tmpfs\|overlay\|squashfs"} / node_filesystem_size_bytes{fstype!~"tmpf…` | Критически мало места: {{ $labels.instance }} {{ $labels.mountpoint }} |
| `KcmInodesLow` | warning | 15m | `(node_filesystem_files_free{fstype!~"tmpfs|overlay|squashfs"} / node_filesystem_files{fstype!~"tmpfs|overlay|squashfs"}) < 0.10` | Мало inode: {{ $labels.instance }} {{ $labels.mountpoint }} |
| `KcmDiskFillSoon` | warning | 30m | `(predict_linear(node_filesystem_avail_bytes{fstype!~"tmpfs\|overlay\|squashfs"}[6h], 24 * 3600) < 0) and ((…` | Диск заполнится за сутки: {{ $labels.instance }} {{ $labels.mountpoint }} |
| `KcmFilesystemReadonly` | warning | 5m | `node_filesystem_readonly == 1` | Файловая система только для чтения: {{ $labels.instance }} {{ $labels.mountpoint }} |
| `KcmMemoryHigh` | warning | 10m | `(1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) > 0.90` | Высокое использование памяти: {{ $labels.instance }} |
| `KcmMemoryCritical` | critical | 5m | `(1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) > 0.95` | Память на исходе: {{ $labels.instance }} |
| `KcmCpuHigh` | warning | 15m | `(1 - avg by (instance, site) (rate(node_cpu_seconds_total{mode="idle"}[5m]))) > 0.90` | Высокая загрузка CPU: {{ $labels.instance }} |
| `KcmLoadHigh` | warning | 15m | `(node_load5 / count by (instance, site) (node_cpu_seconds_total{mode="idle"})) > 2` | Высокий load average: {{ $labels.instance }} |
| `KcmOomKilled` | warning | 15m | `increase(node_vmstat_oom_kill[1h]) > 0` | OOM-киллер убивал процессы: {{ $labels.instance }} |
| `KcmTimexNotSynced` | warning | 10m | `node_timex_sync_status == 0` | Системное время не синхронизировано: {{ $labels.instance }} |
| `KcmTimexOffsetHigh` | warning | 10m | `abs(node_timex_offset_seconds) > 0.1` | Смещение часов: {{ $labels.instance }} |
| `KcmConntrackHigh` | warning | 10m | `(node_nf_conntrack_entries / node_nf_conntrack_entries_limit) > 0.90` | Почти исчерпана таблица conntrack: {{ $labels.instance }} |
| `KcmFileDescriptorsHigh` | warning | 10m | `(node_filefd_allocated / node_filefd_maximum) > 0.90` | Мало файловых дескрипторов: {{ $labels.instance }} |
| `KcmTextfileScrapeError` | warning | 10m | `node_textfile_scrape_error == 1` | node_exporter не читает textfile-метрики: {{ $labels.instance }} |
| `KcmSystemdUnitFailed` | critical | 10m | `node_systemd_unit_state{state="failed", type="service", name=~"prometheus.*\|alertmanager.*\|grafana-server…` | Служба в состоянии failed: {{ $labels.name }} ({{ $labels.instance }}) |
| `KcmHostNetworkDown` | warning | 15m | `node_network_info{operstate="down", adminstate="up", device!~"lo\|veth.*\|docker.*\|br-.*\|virbr.*\|tun.*\|…` | Интерфейс без линка: {{ $labels.instance }} {{ $labels.device }} |

### `kcm-nodata.yml`

| Правило | Severity | for | Условие | Что значит |
|---|---|---|---|---|
| `KcmNoDataNode` | critical | — | `absent_over_time(up{job="node"}[30m])` | Нет данных job=node 30 минут |
| `KcmNoDataSnmp` | critical | — | `absent_over_time(up{job="snmp"}[30m])` | Нет данных job=snmp 30 минут |
| `KcmNoDataIpmi` | critical | — | `absent_over_time(up{job="ipmi"}[30m])` | Нет данных job=ipmi 30 минут |
| `KcmNoDataZvirt` | critical | — | `absent_over_time(up{job="zvirt"}[30m])` | Нет данных job=zvirt 30 минут |
| `KcmNoDataPostgres` | critical | — | `absent_over_time(up{job="postgres"}[30m])` | Нет данных job=postgres 30 минут |
| `KcmNoDataBlackbox` | critical | — | `absent_over_time(up{job=~"blackbox.*"}[30m])` | Нет данных blackbox-проб 30 минут |
| `KcmNoMetricProbeSuccess` | critical | — | `absent_over_time(probe_success[30m])` | Метрики probe_success нет 30 минут |
| `KcmNoMetricPgUp` | critical | — | `absent_over_time(pg_up[30m])` | Метрики pg_up нет 30 минут |
| `KcmNoMetricDisk` | warning | — | `absent_over_time(node_filesystem_avail_bytes[30m])` | Нет метрик файловых систем 30 минут |
| `KcmNoMetricIpmiUp` | warning | — | `absent_over_time(ipmi_up[30m])` | Метрики ipmi_up нет 30 минут |
| `KcmNoMetricNodeUname` | warning | — | `absent_over_time(node_uname_info{job="node"}[30m])` | node_exporter не отдаёт node_uname_info 30 минут |
| `KcmNoMetricSnmpPdus` | warning | — | `absent_over_time(snmp_scrape_pdus_returned[30m])` | Нет метрик SNMP-опроса 30 минут |

### `kcm-pg.yml`

| Правило | Severity | for | Условие | Что значит |
|---|---|---|---|---|
| `KcmPgDown` | critical | 2m | `pg_up == 0` | СУБД недоступна ({{ $labels.instance }}) |
| `KcmPgConnectionSaturation` | warning | 10m | `sum by (instance, site, env) (pg_stat_database_numbackends) / on(instance, site, env) pg_settings_max_connections > 0…` | Занято {{ $value \| humanizePercentage }} подключений к СУБД |
| `KcmPgConnectionExhausted` | critical | 5m | `sum by (instance, site, env) (pg_stat_database_numbackends) / on(instance, site, env) pg_settings_max_connections > 0…` | Подключения к СУБД почти исчерпаны ({{ $value \| humanizePercentage }}) |
| `KcmPgDeadlocks` | warning | 15m | `increase(pg_stat_database_deadlocks[1h]) > 0` | Взаимные блокировки в СУБД: {{ $value }} за час |
| `KcmPgCacheHitLow` | warning | 30m | `sum by (instance, site, env) (rate(pg_stat_database_blks_hit[10m])) / (sum by (instance, site, env) (rate(pg_stat_dat…` | Низкий кэш-хит СУБД: {{ $value \| humanizePercentage }} |
| `KcmPgRestart` | warning | 5m | `changes(pg_postmaster_start_time_seconds[1h]) > 1` | СУБД перезапускалась более одного раза за час |
| `KcmTsdbCompressionLag` | warning | 6h | `timescaledb_uncompressed_chunks > 2` | Сжатие чанков TimescaleDB не успевает: {{ $labels.hypertable_name }} |
| `KcmTsdbGrowthHigh` | warning | 30m | `rate(timescaledb_hypertable_size_bytes[6h]) * 86400 > 30e9` | Приток метрик выше плана: {{ $value \| humanize }} в сутки |

### `kcm-platform.yml`

| Правило | Severity | for | Условие | Что значит |
|---|---|---|---|---|
| `KcmWatchdog` | none | — | `vector(1)` | Watchdog: конвейер уведомлений жив |
| `KcmScrapeFailed` | warning | 5m | `up == 0` | Цель {{ $labels.instance }} ({{ $labels.job }}) не опрашивается |
| `KcmScrapeFailedLong` | critical | 30m | `up == 0` | Цель {{ $labels.instance }} ({{ $labels.job }}) недоступна 30 минут |
| `KcmCollectorDown` | critical | 2m | `up{job=~"federate.*"} == 0` | Коллектор {{ $labels.instance }} не отдаёт федерацию |
| `KcmDataStale` | critical | 5m | `time() - max by (site) (max_over_time(timestamp(node_time_seconds)[30m:1m])) > 300` | Свежих метрик нет более 5 минут (site {{ $labels.site }}) |
| `KcmScrapeSlow` | warning | 15m | `scrape_duration_seconds > 10` | Медленный скрейп: {{ $labels.job }} / {{ $labels.instance }} ({{ $value \| humanize }} с) |
| `KcmScrapeSamplesRejected` | warning | 10m | `increase(prometheus_target_scrapes_sample_out_of_order_total[15m]) > 0 or increase(prometheus_target_scrape…` | Prometheus отбрасывает сэмплы при скрейпе |
| `KcmScrapeSampleLimitHit` | warning | 5m | `increase(prometheus_target_scrapes_exceeded_sample_limit_total[15m]) > 0` | Цель упёрлась в sample_limit |
| `KcmConfigReloadFailed` | warning | 10m | `prometheus_config_last_reload_successful == 0` | Конфигурация Prometheus не применилась ({{ $labels.instance }}) |
| `KcmAlertmanagerReloadFailed` | warning | 10m | `alertmanager_config_last_reload_successful == 0` | Конфигурация Alertmanager не применилась ({{ $labels.instance }}) |
| `KcmRuleEvalFailures` | warning | 10m | `increase(prometheus_rule_evaluation_failures_total[1h]) > 0` | Ошибки вычисления правил на {{ $labels.instance }} |
| `KcmRuleIterationsMissed` | warning | 10m | `increase(prometheus_rule_group_iterations_missed_total[1h]) > 0` | Не успевает вычислять правила ({{ $labels.instance }}) |
| `KcmTsdbCompactionFailed` | warning | 15m | `increase(prometheus_tsdb_compactions_failed_total[1h]) > 0` | Ошибка компактизации TSDB ({{ $labels.instance }}) |
| `KcmTsdbWalCorrupt` | warning | 5m | `prometheus_tsdb_wal_corruptions_total > 0` | Повреждения WAL в TSDB ({{ $labels.instance }}) |
| `KcmPrometheusRestartLoop` | warning | 5m | `changes(process_start_time_seconds[1h]) > 1` | Prometheus перезапускался более одного раза за час ({{ $labels.instance }}) |
| `KcmAlertmanagerClusterDegraded` | warning | 10m | `alertmanager_cluster_members < 2 and on(instance) alertmanager_cluster_enabled == 1` | Кластер Alertmanager без резерва ({{ $labels.instance }}) |
| `KcmAlertmanagerNotificationsFailing` | critical | 10m | `sum(rate(alertmanager_notifications_failed_total[10m])) > 0` | Alertmanager не может доставить уведомления |
| `KcmAlertmanagerNoData` | warning | — | `absent_over_time(alertmanager_cluster_members[30m])` | Метрик Alertmanager нет 30 минут |
| `KcmVectorBufferSaturated` | warning | 10m | `(vector_buffer_size_events / vector_buffer_max_size_events) > 0.8` | Vector: буфер компонента {{ $labels.component_id }} заполнен |

**Про `KcmDataStale`:** правило смотрит `timestamp(node_time_seconds)` в окне 30 минут и
гаснет примерно через 15 минут после последнего сэмпла (lookback 5m + окно). Если ряд
исчез совсем (а не «застыл»), дальше срабатывает `KcmNoData*` (30 минут) — это страховка
на конфигурационную аварию.

### `kcm-probes.yml`

| Правило | Severity | for | Условие | Что значит |
|---|---|---|---|---|
| `KcmProbeFailed` | warning | 15m | `probe_success == 0` | Проба не проходит: {{ $labels.instance }} ({{ $labels.service }}) |
| `KcmServiceDown` | critical | 5m | `count by (contour, service, site, env) (probe_success == 0) / count by (contour, service, site, env) (probe…` | Подсистема {{ $labels.contour }}: недоступно {{ $value \| humanizePercentage }} проверок {{ $labels.service }} |
| `KcmServiceDegraded` | warning | 15m | `count by (contour, service, site, env) (probe_success == 0) / count by (contour, service, site, env) (probe…` | Подсистема {{ $labels.contour }}: недоступно {{ $value \| humanizePercentage }} проверок {{ $labels.service }} |
| `KcmSslCertExpiringSoon` | warning | 1h | `probe_ssl_earliest_cert_expiry - time() < 30 * 86400` | Сертификат истекает через {{ $value \| humanizeDuration }}: {{ $labels.instance }} |
| `KcmSslCertExpiring` | critical | 1h | `probe_ssl_earliest_cert_expiry - time() < 7 * 86400` | Сертификат истекает через {{ $value \| humanizeDuration }}: {{ $labels.instance }} |
| `KcmDnsProbeFailed` | warning | 15m | `probe_dns_query_succeeded == 0` | DNS-проверка не проходит: {{ $labels.instance }} |
| `KcmDnsProbeSlow` | warning | 5m | `probe_dns_duration_seconds{phase="resolve"} > 1` | DNS отвечает медленно: {{ $labels.instance }} ({{ $value \| humanizeDuration }}) |

### `kcm-virt.yml`

| Правило | Severity | for | Условие | Что значит |
|---|---|---|---|---|
| `KcmZvirtExporterNotReady` | warning | 15m | `zvirt_exporter_not_ready == 1` | Экспортёр zVirt не готов: {{ $labels.instance }} |


### Ключевые решения по порогам

**Доступность подсистемы считается долей, а не «любая упавшая цель».** 1318 целей
нельзя проверять поштучно: один перезапуск контроллера даёт 20 «упавших» проверок.
Поэтому два правила: `KcmProbeFailed` (конкретная цель, warning, 15 минут) и
`KcmServiceDown`/`KcmServiceDegraded` — доля недоступных целей в паре
(подсистема, сервис): ≥50% — critical, ≥20% — warning. Считается числом целей через
`count(...)`, а не `sum(...)` — первая версия правила складывала нули и молчала;
это поймал юнит-тест.

**`for` подобраны под два такта.** Сбор 15 с, федерация 60 с, вычисление 30 с. Пять
минут — это минимум три цикла федерации, поэтому один пропущенный скрейп не даёт
алерта. Для 30-минутного «отказа» используется отдельное правило `KcmScrapeFailedLong`,
а не смена severity: так предупреждение может быть подавлено критическим через inhibition.

**Память — по MemAvailable, а не MemFree.** У Linux свободная память почти всегда съедена
кэшем; порог по MemFree алертил бы постоянно. Порог 90% (warning) и 95% (critical).

**Load — в ядрах, а не абсолютом.** `node_load5 / число ядер > 2`: иначе для 4 и 32 vCPU
один порог бессмысленен.

**Диск — три правила.** 15% (10 минут) — время освободить; 5% (5 минут) — уже отказ;
`predict_linear` на 6 часах при остатке <30% — упреждение «кончится за сутки».
Без условия <30% линейка на молодом стенде врёт: истории мало.

**TimescaleDB — по измеренному стенду.** Норма: два открытых (несжатых) чанка
(текущие сутки) и ~20 ГБ/сутки. Отсюда `uncompressed_chunks > 2` дольше 6 часов
(не отрабатывает политика сжатия) и приток >30 ГБ/сутки (полтора плана).
Проверено: в текущем стенде `timescaledb`-метрики уже есть (`hypertable_size_bytes`,
`num_chunks`), пороги не требуют новых экспортёров.

**SLO-подход не применяем.** Для внутренней инфраструктуры КЦМ (мониторинг, который сам
себя обслуживает) важнее доступность самого мониторинга и ресурсов, чем SLI
пользовательских сервисов — их нет, сервисы чужие. Поэтому алерты на симптомы
доступности сервисов (blackbox) и на инфраструктуру, без error budget.

## 4.1. Чего стоило написание тестов (найденные ловушки)

- **`timestamp()` + lookback.** `KcmDataStale` в исходном виде был мёртв: порог 300 с
  равен lookback-дельте Prometheus (5 минут). Как только сэмпл старше, серия выпадает
  из выборки, выражение возвращает пусто — и алерт не срабатывает никогда. Теперь
  `max_over_time(timestamp(node_time_seconds)[30m:1m])`: подзапрос держит последнюю
  метку времени 30 минут, условие становится истинным и живёт.
- **`increase(...)` с окном короче или равным `for`.** Если окно = `for` (было у
  `KcmRuleEvalFailures`, `KcmRuleIterationsMissed`, `KcmOomKilled`, `KcmPgDeadlocks`),
  условие истинно ровно столько, сколько длится pending, и
  алерт держится на границе — фактически не срабатывает. Все окна расширены до 1h.
- **`sum()` вместо `count()`.** Доля недоступных целей считалась через `sum(probe_success == 0)`,
  то есть всегда 0 (нули складываются в ноль). Поймал тест; теперь `count`.
- **`absent_over_time` не ждёт окно.** Если данных не было ни разу, правило срабатывает
  сразу, а не через 30 минут. Это нормальное поведение (свежий Prometheus без целей
  обязан кричать), но ожидание «30 минут ещё не прошло» в тест ставить нельзя.
- **Подмена имён метрик.** Юнит-тест с синтетическими сериями проходит и на метрике,
  которой в реальности нет. Сверка по исходникам нашла 5 таких мест
  (`pg_stat_activity_count`, `chrony_tracking_*`, `node_reboot_required`, метка
  `unit` у systemd, `node_network_up` для линка) — подробности в `REQUIRED-CONFIG.md`.

## 5. Слой «данных нет»

10 правил `absent_over_time` по 30-минутному окну: `node`, `snmp`, `ipmi`, `zvirt`,
`postgres`, `blackbox-*`, плюс отдельно `probe_success`, `pg_up`,
`node_filesystem_avail_bytes`, `snmp_scrape_pdus_returned`. Логика: отсутствие данных
не «пустая панель», а отказ мониторинга. Правила без `for` — окно уже в `absent_over_time`.

Ограничение: `absent_over_time(up{job="node"}[30m])` срабатывает, если данных нет ни с
одной площадки. Появление/исчезновение одной площадки ловит `KcmDataStale`
(свежесть `timestamp(node_time_seconds)` по `site`, порог 5 минут).

## 6. Маршрутизация, группировка, подавление

- `group_by: [alertname, site, contour, severity]`: один отказ хоста даёт одно письмо
  со всеми целями, а не 20.
- `group_wait 30s`, `group_interval 5m`, `repeat_interval`: critical 1h, warning 12h,
  watchdog 1m (внешний приёмник).
- `severity="critical"` → дежурный (`oncall`), `env="test"` → отдельный ящик,
  остальное → общий ящик мониторинга.
- `inhibit_rules` (9 пар): длительный отказ гасит короткое предупреждение; упавшая цель
  гасит производные от неё (диск/память/юниты), но НЕ правила самой платформы
  (`category!="platform"` — иначе предупреждение `KcmScrapeFailed` подавляло бы
  критическое `KcmCollectorDown`, это поймал сквозной прогон); `KcmServiceDown` гасит
  `KcmServiceDegraded` и `KcmProbeFailed`; `KcmPgDown` гасит метрики СУБД;
  `KcmDiskFull` гасит предупреждения того же тома; сработавшее критическое гасит
  предупреждение того же симптома: `KcmMemoryCritical`→`KcmMemoryHigh`,
  `KcmPgConnectionExhausted`→`KcmPgConnectionSaturation`,
  `KcmSslCertExpiring`→`KcmSslCertExpiringSoon`,
  `KcmCollectorDown`→`KcmScrapeFailed(/-Long)`.
- `amtool config routes test` прогнан по 5 наборам меток: маршруты приводят в
  ожидаемые приёмники. Доставка писем проверена локально на настоящем Alertmanager
  0.35.1 (свой SMTP-приёмник и webhook): 11 из 11 GO — маршруты, шаблоны Subject,
  `send_resolved`, `smtp_auth_password_file`. Подробно — `alerting/EMAIL-DELIVERY.md`;
  для стенда готов `alerting/check_email_delivery_stand.sh`. Рядом лежит `alertmanager.test.yml` — та же схема, но
  SMTP смотрит в `mailpit`, ящики на `@polysys.cbr.loc`: её можно выложить на стенд
  и прогнать маршруты/подавление вживую, не трогая прод-адреса.
- Подавление работает только если у алерта есть метки, по которым сравниваем.
  Поэтому агрегации в правилах сделаны `sum by (instance, site, env)` / `count by (...)`,
  а не `sum()`: у `sum()` не остаётся меток, и `equal: [instance, site, env]` не совпадает
  никогда. Так было у `KcmPgCacheHitLow` — исправлено.

## 6.1. Что смотреть на дашбордах

Под каждый алерт есть панель. Дашборд `KCM / Алерты` (uid `kcm-alerts`, 63 панели,
генератор `dashboards/gen_alerts.py`) — единая точка входа:

| Что проверяем | Панель на `KCM / Алерты` |
|---|---|
| что горит и как давно | «Firing по важности», «Firing по подсистемам», «Топ правил», «История алертов» |
| ошибки правил, пропущенные итерации | «Ошибки вычисления правил», «Пропущенные итерации групп», «Длительность вычисления группы» |
| конфигурация и перезапуски Prometheus | «Последний reload конфигурации», «Перезапуски Prometheus» |
| доезжают ли данные | «Свежесть данных по площадкам» (то же выражение, что в `KcmDataStale`) |
| TSDB | «Ошибки компактизации», «Повреждения WAL», «Серии в голове TSDB», «Размер блоков» |
| Alertmanager | «Участники кластера», «Уведомления в секунду», «Ошибки доставки», «Ошибки запросов» |
| хост: диск, inode, ro, conntrack, fd, OOM, время, systemd, линк | «Свободные inode», «ФС только для чтения», «Таблица conntrack», «Файловые дескрипторы», «OOM-киллер», «Смещение часов (timex)», «Синхронизация времени (timex)», «Службы в состоянии failed», «Интерфейсы без линка» |
| СУБД и TimescaleDB | «Занятость подключений к СУБД», «Сессии СУБД», «Перезапуски СУБД», «Несжатые чанки», «Приток в гипертаблицу» |
| железо и экспортёры | «SNMP: PDU в ответе», «SNMP: интерфейсы без линка», «IPMI: доступность BMC», «DNS-пробы», «Vector: ошибки компонентов», «node_exporter: ошибки textfile» |

Общее состояние — `KCM / Обзор` (alertlist, матрицы `probe_success` и `up`), детали по
хостам — `KCM / Хосты`, по Prometheus — `KCM / Prometheus`.

## 7. Watchdog и внешний контроль

`KcmWatchdog` — `vector(1)`, всегда активен, маршрут — webhook во внешний приёмник
(dead-man switch) с `repeat_interval: 1m`. Смысл: единственный способ заметить, что
**не пришло ни одного алерта** — то, что не увидит сам Prometheus. Это закрывает целый
класс отказов (упал Alertmanager, сломан SMTP, всё разом). Внешний URL — плейсхолдер,
нужен реальный сервис или второй независимый мониторинг.

## 8. Что требует изменений конфигурации (не сделано, за рамками правил)

1. **Конфиги, без которых 7 правил не работают** — полностью в `alerting/REQUIRED-CONFIG.md`:
   job `alertmanager` (3 правила), `--collector.systemd` (1), `--collector.textfile.directory`
   (1), `--collector.postmaster` (1), `internal_metrics` + scrape у Vector (1).
2. **Метка `host` для проб** (relabel из `instance` без порта). Позволит подавлять
   probe-алерты по упавшему хосту одним правилом с `equal: [host]`; сейчас подавление
   идёт по доле в подсистеме. Сделать после обкатки.
3. **Пороговые значения, требующие сверки со стендом** (данные нужны для бухгалтерии,
   когда откроется доступ): распределение свободного места по 33 хостам, типичное
   время ответа проб, распределение load. Пока пороги физические.
4. **Кому идут critical по контурам** — нужно от заказчика: отдельные дежурные ящики
   для сти / na / сред-разработки. В конфиге заготовлен один закомментированный маршрут.

## 9. Внедрение по этапам

1. **Неделя 1 — платформа и «данные есть».** `kcm-platform.yml`, `kcm-nodata.yml`,
   `kcm-hosts.yml` (диск/память/юниты), `kcm-pg.yml` (pg_down, saturation),
   `kcm-probes.yml` (сертификаты). Критерий: за 5 дней ни одного алерта без действия;
   Watchdog приходит во внешний приёмник.
2. **Неделя 2 — доступность и железо.** `kcm-probes.yml` целиком (долевые правила),
   `kcm-hardware.yml`, `kcm-virt.yml`. Критерий: учебный отказ одного хоста даёт
   1–3 письма, а не 20.
3. **Неделя 3 — TimescaleDB и тонкая настройка.** `kcm-pg.yml` целиком, пороги по
   накопленной статистике, silences на окна обновлений. Критерий: нет повторов
   одного и того же алерта в течение суток без новых событий.

На каждом этапе — `promtool check rules` и `promtool test rules` до выкладки; правила
подключаются файлами в `/etc/prometheus/rules/` (уже смонтировано), reload —
`POST /-/reload` (флаг `--web.enable-lifecycle` есть).

## 10. Качество алертов

- Раз в неделю: топ срабатываний (`count by (alertname)(ALERTS{alertstate="firing"})`
  за 7 дней), доля алертов, закрытых без действия. Правило, дающее >5 срабатываний в
  неделю без действия, — на пересмотр порога или удаление.
- `ALERTS{alertstate="pending"}` — видно, что «почти сработало»: повод поднять порог
  до инцидента.
- После каждого инцидента: если алерта не было, а должен был быть — добавляется правило
  и тест к нему.

## 11. Кандидаты (сознательно не включены)

- `vmware_host_connection_state` — сверено по исходникам pryorda/vmware_exporter:
  метрика несёт состояние в **метке** `state` (connected/disconnected/notResponding),
  а значение всегда 1. Правило `!= 1` не сработало бы никогда; правильный вид —
  `vmware_host_connection_state{state!="connected"} == 1`, for 15m. Нужна одна
  проверка на живом vCenter, что метка приходит как ожидается.
- Длинные транзакции — в postgres_exporter v0.17.1 есть коллектор
  `pg_long_running_transactions` (`--collector.long_running_transactions`), метрика
  `pg_long_running_transactions_oldest_timestamp_seconds`. Старого имени
  `pg_stat_activity_max_tx_duration` не существует.
- `KcmRebootRequired`, `KcmChronyNotSynced`, `KcmChronyOffset` — правила написаны и
  лежат в кандидатах: нужны `--collector.textfile.directory` (reboot) и
  chrony_exporter (chrony) соответственно.
- Латентность проб (`probe_duration_seconds`) — единого порога нет: у icmp/tcp/http
  разные таймауты; нужен порог на сервис, это отдельная работа.
- `ipmi_sel_free_space_bytes`, `ipmi_sel_logs_count` — журнал событий BMC; нужен
  baseline (сколько записей в сутки нормально).
- События заказчика из `alert.rules.yml` (151 правило) — не переносим: 155 из 163
  ссылок на метрики отсутствуют на стенде (их экспортёры и DWH), остальные привязаны к
  их именам джобов. Из файла взяты идеи, не правила (см. `dashboards/KCM-2/rules-reference/README.md`).
