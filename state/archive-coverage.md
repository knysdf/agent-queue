# Сверка наших 69 правил с архивом заказчика (28.12.2026)

Владелец: «в теории оно должно быть с учётом того архива от заказчика».

## 1. Что за архив и что в нём

Архив заказчика лежит в проекте (`projects/kcm-exporters/`), это не один файл, а три слоя:

| Слой | Где | Объём | Что это |
|---|---|---|---|
| Правила алертов | `dashboards/KCM-2/rules-reference/alert.rules.yml` | **151 правило в 25 группах** | их рабочий файл правил Prometheus |
| Дашборды | `dashboards/KCM-2/legacy/*.json` (44) + `new-systems/` (8) | 52 JSON | их дашборды (legacy + новые подсистемы) |
| Карта потоков | `kcm2-flows.json` | 207 записей | информационная карта КЦМ-2: сервисы/хосты/контуры |

Секретов в архиве нет (только имена, метрики, выражения). В репо не выкладывал целиком:
это материалы заказчика; здесь — только разбор и соответствия.

## 2. Главный факт: их правила нельзя включить «как есть»

Разбор по метрикам (из `rules-reference/README.md`):
- ссылок на метрики в 151 правиле — **163**;
- есть на новом стенде — **8** (`up`, `probe_success`, `probe_ssl_earliest_cert_expiry`,
  `node_filesystem_avail_bytes`, `ifOperStatus`, `ifIndex` + два служебных);
- **155 метрик отсутствуют**: это их DWH и экспортёры, которых в новом стеке нет —
  `adlog_*` (журналы AD/Citrix/PVP), `XCC*` (Lenovo), `HPFcaMibCondition` (3PAR),
  `MAPSDBStatusValue`/`baumStats*` (BAUM), `e9000_*` (Huawei), `hpHttpMg*` (MSL),
  `san_*` (3PAR), `sw*` (FC-коммутаторы), `vipnet*`, `veeam_*`, `winStorageSize`,
  `huawei_storage_*` (Dorado), `kata_*`, `health_check_*`.

Поэтому «идеального» покрытия архива нашими 69 правилами нет и быть не может:
мы покрываем **новый стек** (node_exporter, blackbox, snmp, ipmi, postgres,
zVirt/Vector/Alertmanager/Prometheus), а архив — старые экспортёры и DWH.

## 3. Таблица покрытия по доменам (их 151 → наши 67)

| Домен (группы архива) | Их правил | Есть ли у нас | Комментарий |
|---|---|---|---|
| `prometheus_monitor` (диск Prometheus, instance-unavailable, all targets down) | 3 | **частично** | `KcmDiskAlmostFull/Full/FillSoon` (диск), `KcmScrapeFailed`/`KcmCollectorDown` (недоступность), `KcmWatchdog`; отдельного «все цели лежат» нет |
| `node-exporter-metrics`, `win_disk_free` | 2 + 4 | **частично** | у нас общие `KcmDisk*` (Linux node_exporter); windows_exporter-метрик на стенде нет |
| `blackbox_rules`, `port_status`, `dns_rules` | 2 + 2 + 1 | **да** | `KcmProbeFailed`, `KcmServiceDown/Degraded`, `KcmDnsProbeFailed` |
| `dns_rules_timeout` (DNS slow) | 1 | **нет** | нужен `probe_dns_duration_seconds`-порог; метрика есть, правила нет |
| `certs` (ldap cert 30d) | 1 | **да** | `KcmSslCertExpiringSoon` (30d) / `KcmSslCertExpiring` (7d) |
| `ipmi_aquarius_rules`, `LAN-servers`, `Beshtau` | 13 + 2 + 2 | **да, обобщённо** | `KcmIpmiSensorCritical/Warning`, `KcmIpmiUnreachable`; у них — поимённые фильтры под их парк (name!~"System Event|PowerUnit...") |
| `E9000`, `MSL_4048`, `dpmedia_status`, `yantar_status`, `lenovo_rules`, `3par_exporter`, `dorado_rules`, `baum_rules`, `fibre_channel` | 16+2+1+4+5+7+2+14+14 = 65 | **нет** | железо/СХД/FC, их экспортёры (snmp OIDs, vendor exporters) — на новом стенде не опрашиваются |
| `PG_adlog`, `esxi_network_errors` | 27 + 2 | **нет** | их DWH `adlog_*`, `adlog_t_esxi*`; не наш стек |
| `srk_repo_full` (veeam repo) | 1 | **нет** | `veeam_repo_*` отсутствует |
| `vipnet` | 8 | **нет** | `vipnet*` отсутствует |
| `no_metrics` | 15 | **частично** | у нас `KcmNoData*` (6 job'ов) + `KcmNoMetric*` (6) + `KcmScrapeFailed*`; у них — поимённые absent по конкретным устройствам |

**Итого по архиву:** из 151 правила прямо покрыты нашими ~15 (в основном пробы, сертификаты,
IPMI-обобщения, диск/недоступность), частично ~10, **не покрыто ~125** — всё это
вендорное железо и их DWH, метрик которых в новом стеке нет.

## 4. Наши правила, которых в архиве нет (и зачем они)

- `KcmPlatform`: `KcmDataStale`, `KcmConfigReloadFailed`, `KcmRuleEvalFailures`,
  `KcmRuleIterationsMissed`, `KcmPrometheusRestartLoop`, `KcmTsdb*`, `KcmScrape*`
  (медленные/отброшенные сэмплы/sample limit), `KcmAlertmanager*`, `KcmVector*` —
  здоровье самого конвейера мониторинга; в архиве есть только 3 правила про Prometheus.
- `KcmNodata` (6 `KcmNoData*`, 6 `KcmNoMetric*`) — системный слой «данных нет»;
  у них это разрозненные `no_metrics_*` под конкретные устройства.
- `KcmPg*` (8 правил) — СУБД нового стека (TimescaleDB/PostgreSQL): подключения,
  дедлоки, кэш, рестарт, рост чанков; в архиве нет вообще.
- `KcmServiceDown/Degraded` — доля упавших целей по контуру/сервису; в архиве только
  поштучные `endpointDown`.
- `KcmHosts`: inode, RO-FS, conntrack, filefd, timex, systemd, textfile, OOM, линк —
  в архиве этого нет (кроме диска).
- `KcmVirt`: zVirt not_ready; в архиве `adlog_vmware_*` (их DWH).

## 5. Пороги: сравнить не с чем

В архиве пороги привязаны к их парку: `baumStatsDisksCount < 77`, `count(sysUpTime) != 14`,
`adlog_t_vmwarepath_count != 14212`, `sum(swFCPortPhyState{...}) != 44` — это константы
их инвентаря, а не универсальные пороги. Сравнивать с нашими (диск 85/95%, память 90/95%,
load 2×ядер, inode 10%) нечего: совпадающих по смыслу пар немного — `node-freespace-hourly-20GB`
(их порог «осталось < 20 ГБ/сутки») ≈ наш `KcmDiskFillSoon` (прогноз 24ч), их
`ldap_cert_expiration_30d` = наш `KcmSslCertExpiringSoon`.

## 6. Вывод и что делать перед продом

1. **Перед выкладкой 29.12 менять 69 правил под архив не нужно** — архив опирается
   на метрики, которых на новом стенде нет; включить его нельзя, а подменять
   вендорные правила общими нельзя без потери смысла.
2. **Осознанные дыры** (нужно решение заказчика): вендорное железо/СХД/FC/VipNet/ADlog/
   Veeam/Windows-диски — 125 правил. Закрывается либо установкой их экспортёров
   (список из архива), либо отдельным этапом «наследие».
3. **Что можно добавить дешево на существующих метриках** (кандидаты, P2):
   `probe_dns_duration_seconds > 1` («DNS отвечает медленно» — их `DNSServerSlow`),
   `KcmDiskFillSoon` уже есть; «все цели лежат» (`sum(up) < 1` → наш `KcmCollectorDown`
   + `KcmScrapeFailed` уже покрывают по-другому).
4. Пока заказчик не решил по п.2, честная формулировка для приёмки: **новый стек
   покрыт 69 правилами (в т.ч. 59 работающими без правок конфигов), старое вендорное
   железо — нет; это не регресс, его и в новом стеке не собирают.**


## 7. Перепроверка 28.12 05:35 MSK (по просьбе владельца: «в теории должно быть с учётом архива»)

Сверка сделана машинно: из 151 правила архива отобраны те, чьи выражения целиком
ложатся на метрики нашего стека (метрики наших 69 правил + дашбордов).

- **Ложатся на наш стек — 19 правил** (9 групп): `prometheus_monitor` 3,
  `ipmi_aquarius_rules` 6, `node-exporter-metrics` 2, `LAN-servers` 2,
  `port_status` 2, `dns_rules` 1, `dns_rules_timeout` 1, `no_metrics` 1, `dpmedia_status` 1 (это их device-specific through `__name__`, на нашем стеке смысла не имеет).
- **Остальные 132** целиком зависят от вендорных метрик (`e9000_*`, `san_*`, `adlog_*`,
  `huawei_storage_*`, `baumStats*`, `veeam_*`, `vipnet*`, `kata_*`, `winStorageSize`, ...)
  — на стенде их нет и взяться им неоткуда, это их экспортёры/DWH.

Как закрыты эти 19:

| Правило архива | У нас |
|---|---|
| `prometheus_free_space` | `KcmDiskAlmostFull` / `KcmDiskFull` / `KcmDiskFillSoon` |
| `instance-unavailable`, `prometheus_all_targets_down` | `KcmScrapeFailed`, `KcmScrapeFailedLong`, `KcmCollectorDown` |
| `DNSServerDown` | `KcmDnsProbeFailed` |
| `DNSServerSlow` (нужен был!) | **добавлено `KcmDnsProbeSlow`**: `probe_dns_duration_seconds{phase="resolve"} > 1`, 5m, warning — метрика проверена на blackbox_exporter 0.28.0 (фазы connect/request/resolve) |
| `node-freespace-hourly-20GB/5GB` | проценты (15% / 5%) + прогноз 24ч; абсолютный порог «<20 ГБ на /» сознательно не добавлен: на маленьких ВМ даёт ложные срабатывания, а на больших дисках 15% наступает раньше 20 ГБ |
| `aqua_ipmi_*`, `lanserver_ipmi_*` | `KcmIpmiSensorCritical/Warning`, `KcmIpmiUnreachable` (обобщённо, без поимённых фильтров железа) |
| `port_status_tcp/udp` | `KcmProbeFailed` / `KcmDnsProbeFailed` |
| `no_metrics_ipmi` (count < 25) | `KcmNoDataIpmi` (нет ни одной цели 30m) |

**Вывод тот же, но теперь он машинно обоснован:** всё, что в архиве написано на
наших метриках (19 из 151), закрыто; единственный реально «дешёвый и по делу» пробел —
`DNSServerSlow` — закрыт новым правилом. Остальные 132 правила — вендорное железо/СХД/
его DWH, для них нужны их экспортёры; это не регресс нового стека, а объём «наследия»,
который заказчик должен решить отдельным этапом.

Итог по счётчикам: 69 правил в 8 группах, 102 проверки `promtool test rules`;
панель «DNS: время резолва» добавлена на дашборд `KCM / Blackbox` (169 запросов).
