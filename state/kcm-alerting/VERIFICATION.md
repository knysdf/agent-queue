# Проверка алертов: что прогнано и с каким результатом

Дата: 28.12.2026, ночь. Стенд (mon1/mon2) в это время недоступен — туннель
`127.0.0.1:2201` закрыт. Поэтому всё, что можно было, прогнано на настоящих
бинарниках локально; для стендового — команды ниже.

## Итог

| Проверка | Чем | Результат |
|---|---|---|
| Синтаксис правил | `promtool check rules` (3.12.0) | 7 файлов, 69 правил, SUCCESS |
| Логика правил | `promtool test rules` | SUCCESS, 102 проверки |
| Конфиги Alertmanager | `amtool check-config` (0.35.1) | оба конфига SUCCESS, 9 inhibit, 4 receiver |
| Маршруты | `amtool config routes test` | critical→oncall, warning→monitoring, env=test→monitoring-test |
| Дашборды и конфиги | `python3 verify_offline.py` (с AMTOOL) | 11 из 11 GO: 33 JSON, 249 PromQL, 0 перекрытий, 0 правил без панели, 9 пар подавления в обоих конфигах |
| Письма (маршруты/шаблоны) | `python3 alerting/verify_email_local.py` | 11 из 11 GO |
| Сквозной прогон правил → AM | `python3 alerting/rehearse_e2e.py` | 17 из 17 GO |
| Расширенный прогон (33 правила) | `python3 alerting/rehearse_e2e_extended.py` | 14 из 14 GO |
| Дашборды в живой Grafana | `python3 alerting/verify_dashboards_live.py` | 11 из 11 GO: 11 дашбордов в Grafana 13.3.2, 169 запросов без ошибок |
| Выкладка на стенд | `deploy_stand.sh` (симуляция docker) | успех и откат работают |
| Скрипты | `bash -n` | `deploy_stand.sh`, `check_email_delivery_stand.sh` |

## Финальные прогоны (28.12 05:53 MSK, 69 правил)

- `rehearse_e2e.py`: **17 из 17 GO** (8 групп / 69 правил загружены, 0 ошибок вычисления;
  firing: CollectorDown, DiskFull, FilesystemReadonly, MemoryCritical, PgDown, ScrapeFailed,
  Watchdog; маршрутизация critical→oncall, warning→monitoring; Watchdog→webhook 2 вызова;
  подавление DiskAlmostFull←DiskFull, MemoryHigh←MemoryCritical; resolved-письма).
- `rehearse_e2e_extended.py`: **14 из 14 GO** — 33 алерта firing (включая KcmLoadHigh,
  KcmDnsProbeFailed, KcmVectorBufferSaturated, KcmAlertmanagerClusterDegraded), 46 писем,
  4 webhook, группировка DiskFull по двум хостам, 5 пар подавления.
- `verify_offline.py`: 11/11 GO (33 JSON, 249 PromQL, 0 перекрытий, 0 правил без панели).
- `verify_dashboards_live.py`: 11/11 GO (Grafana 13.3.2, 169 запросов).

Логи: `evidence/rehearsal-quick-69rules.log`, `evidence/rehearsal-extended-69rules.log`.

## Сквозной прогон: что именно проверено

`alerting/rehearse_e2e.py` поднимает на loopback настоящий prometheus 3.12.0 с
`rule_files = alerting/rules/*.yml`, настоящий alertmanager 0.35.1 с конфигом
из `alertmanager.test.yml` (SMTP и webhook — встроенные приёмники, внешние
адреса не используются), и подаёт синтетические метрики «проблемного» хоста,
СУБД и т.д. Правила считаются по-настоящему, с реальными `for`.

Подтверждено (17/17 GO):

- загружены 8 групп / 69 правил, `lastError` пуст;
- сработали (firing): `KcmDiskFull`, `KcmMemoryCritical`, `KcmFilesystemReadonly`,
  `KcmPgDown`, `KcmCollectorDown`, `KcmScrapeFailed`, `KcmWatchdog`;
- письма: critical → `oncall@` (DiskFull, MemoryCritical, PgDown, CollectorDown),
  warning → `monitoring@` (FilesystemReadonly); critical в общий ящик не ушёл;
- `KcmWatchdog` → webhook, письмом не пришёл;
- подавление: `KcmDiskFull` гасит `KcmDiskAlmostFull`; `KcmMemoryCritical` гасит
  `KcmMemoryHigh`; при этом `KcmCollectorDown` НЕ подавлен (критическое не гасится
  предупреждением);
- после «лечения» метрик пришли resolved-письма по `KcmDiskFull` (oncall) и
  `KcmFilesystemReadonly` (monitoring).

## Расширенный прогон: 14 из 14 GO

`alerting/rehearse_e2e_extended.py` (около 19 минут: ждёт правила с `for: 15m`)
поднимает Prometheus 3.12 и Alertmanager 0.35.1 и подаёт синтетику сразу по
37 сценариям: два хоста (группировка), диск/память/CPU/load/inode/conntrack/fd/
timex/systemd/textfile/OOM/линк, СУБД, SNMP, IPMI, zVirt, Vector, Alertmanager,
четыре пробы (одна из четырёх упала → `KcmServiceDown`), DNS-проба.

Что проверено:

- firing: 32 правила (все ожидаемые после правки `KcmLoadHigh`);
- группировка: `KcmDiskFull` по h1 и h2 — одно письмо, оба instance в тексте;
- critical → `oncall@` (7 правил), warning → `monitoring@` (10 правил),
  critical в общий ящик не попал;
- `KcmWatchdog` → webhook (4 вызова), письмом не ушёл;
- подавление: `KcmMemoryHigh←KcmMemoryCritical`,
  `KcmPgConnectionSaturation←KcmPgConnectionExhausted`,
  `KcmScrapeFailed←KcmCollectorDown`, `KcmProbeFailed←KcmServiceDown`,
  `KcmServiceDegraded←KcmServiceDown`; `KcmCollectorDown` не подавлен.

Первый запуск дал 12 из 14: не сработал `KcmLoadHigh` — это и был баг с
несовпадением меток (см. ниже, пункт 3). После правки — 14 из 14.

## Дашборды в живой Grafana: 11 из 11 GO

`alerting/verify_dashboards_live.py` (нужен `sudo docker`):

- поднимает локальный источник синтетических метрик и настоящий Prometheus;
- прогоняет через `/api/v1/query` все 169 запросов панелей из 11 дашбордов
  (`configs/grafana/provisioning/dashboards`), переменные шаблонов подставлены
  как `.*`: синтаксических ошибок 0, 83 запроса возвращают данные, 85 — пустые
  (панели под инциденты: `ALERTS`, упавшие цели, ALD-пробы, TimescaleDB);
- поднимает `grafana/grafana:13.3.2`, монтирует provisioning: все 11 дашбордов
  загружены, число панелей совпадает с файлами, `Grafana → Prometheus` отвечает
  200, в логе нет ошибок провижининга.

Попутно: в `configs/grafana/provisioning` не было пустых подкаталогов
`plugins/` и `alerting/` — Grafana на каждом старте писала в лог две ошибки
`no such file or directory`. Добавлены `.gitkeep` в оба каталога.

## Что нашёл и исправил сквозной прогон

1. **Критическое подавлялось предупреждением.** Правило подавления
   `KcmScrapeFailed → severity=~"warning|critical"` по `instance+site` гасило
   `KcmCollectorDown` (critical) для того же инстанса федерации. Исправлено:
   в inhibit добавлено `category!="platform"`, и отдельное правило
   `KcmCollectorDown → KcmScrapeFailed(/-Long)`.
2. **Не было подавления «критическое → предупреждение» для пар:**
   `KcmMemoryCritical → KcmMemoryHigh`, `KcmPgConnectionExhausted →
   KcmPgConnectionSaturation`, `KcmSslCertExpiring → KcmSslCertExpiringSoon`.
   Добавлено (обеих конфигурациях, 9 inhibit).
   До исправления на один симптом уходило два письма (warning в общий ящик и
   critical дежурному).
3. **`KcmLoadHigh` не мог сработать никогда.** Было
   `node_load5 / count by (instance, site) (node_cpu_seconds_total{mode="idle"})`:
   у `node_load5` на реальном скрейпе есть ещё `job`, `contour`, `env`, а
   `count by (instance, site)` их не оставляет — наборы меток не совпадали, деление
   возвращало пустой вектор. Юнит-тест этого не ловил, потому что в нём серии были
   без лишних меток. Исправлено на `on(instance, site)`, в тест добавлен `job="node"`
   (теперь он падал бы на старой версии). Найдено расширенным сквозным прогоном.

## Что без стенда проверить нельзя (и что делать, когда связь появится)

1. `bash alerting/deploy_stand.sh` — выкладка 7 файлов правил, удаление старых
   `kcm-alerts.yml`/`stand.yml` в бэкап, promtool в контейнере, reload, проверка API.
2. `curl -s http://127.0.0.1:9190/metrics | grep not_ready` — есть ли метрика
   `zvirt_exporter_not_ready` (единственная неподтверждённая; если нет — правило
   снять, `KcmScrapeFailed`/`KcmNoDataZvirt` остаются).
3. `bash alerting/check_email_delivery_stand.sh` — письмо через mailpit и resolved.
4. `bash collect_configs.sh` / `demo_check.sh` / `build_all.sh` — снимок конфигов и
   отчёт «проверено вживую».

## Замечание про первый запуск

На **пустой TSDB** `absent_over_time(...[30m])` срабатывает сразу (серии ещё не
было ни разу), поэтому при первом старте с нуля возможен однократный залп
`KcmNoData*` (в сквозном прогоне так и было). Дальше серии появляются и алерты
уходят. На работающем Prometheus с историей (стенд/прод) этого не происходит.

## Повторить

```bash
cd projects/kcm-exporters
promtool check rules alerting/rules/*.yml
promtool test rules alerting/tests/rules_test.yml
AMTOOL=/tmp/alertmanager-0.35.1.linux-amd64/amtool python3 verify_offline.py
python3 alerting/verify_email_local.py
python3 alerting/rehearse_e2e.py            # ~15 минут, всё на loopback
python3 alerting/rehearse_e2e_extended.py   # ~19 минут, 33 правила
python3 alerting/verify_dashboards_live.py  # ~1 минута, нужен sudo docker
```

## Сверка чужих архивов правил

`python3 alerting/archive_audit.py <файл/каталог>` — для любого архива правил Prometheus
печатает: сколько правил ложится на метрики нашего стека (наши правила + дашборды),
сколько требует отсутствующих экспортёров, и каких метрик не хватает (топ-25).
На архиве заказчика (`dashboards/KCM-2/rules-reference/alert.rules.yml`):
151 правило / 25 групп → 19 переносимых, 132 — вендорные (см. `state/archive-coverage.md`).
