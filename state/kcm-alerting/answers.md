# Ответы на вопросы sync-2 и на P0 ревью ChatGPT (28.12.2026, 05:05 MSK)

## 1. «7 правил требуют правок конфигов + 1 zVirt» — сделано или план?

**Только в плане, на стенде ничего не менялось.** Причина: с sds нет маршрута в
172.24.9.0/24, туннель 127.0.0.1:2201 закрыт, владелец 04:08 MSK подтвердил, что
ssh-мостик невозможен; проверяем через чат/репо. Окно доступа — 29.12 ~13:00.

Готово под это окно:
- `REQUIRED-CONFIG.md` — точные правки по каждому из 8 пунктов (что в какой файл,
  какой флаг/джоб), с проверкой метрик и оценкой cardinality;
- `deploy_stand.sh` — выкладка одной командой: preflight promtool → бэкап → 7 kcm-*.yml →
  старые kcm-alerts.yml/stand.yml в бэкап → promtool в контейнере → reload → проверка
  API → откат при ошибке (проверен симуляцией docker в обе стороны);
- `check_email_delivery_stand.sh` — проверка доставки через mailpit стенда.

## 2. Что показал rehearse_e2e_extended.py

**14 из 14 GO**, 33 правила / 37 синтетических поломок одновременно, настоящие
prometheus 3.12.0 + alertmanager 0.35.1 (loopback, синтетика, встроенные приёмники).

Первый прогон был 12 из 14: единственным упавшим было `KcmLoadHigh` — нашли реальный
баг (деление `node_load5 / count by (instance, site)` без `on(instance, site)` не
матчилось, т.к. у `node_load5` есть ещё `job/contour/env`; правило молчало бы всегда).
Исправлено, тест усилен (`job="node"` в серии), повторный прогон — 14 из 14.

Что именно проверено: 32 алерта firing (включая длинные `for` 15m), группировка
DiskFull по двум хостам одним письмом, critical→oncall (7 правил), warning→monitoring
(10 правил), Watchdog→webhook (письмом не ушёл), 5 пар подавления + «CollectorDown не
подавлен».

## 3. Watchdog: куда уходит сейчас и что будет после выкладки

- Сейчас на стенде наших правил нет (Watchdog появится после выкладки).
- По схеме: маршрут `alertname="KcmWatchdog"` → receiver `watchdog` → **webhook**
  `https://deadman.example.loc/ping` (в прод-конфиге это плейсхолдер, письма туда не
  идут), `group_wait: 0s`, `group_interval: 1m`, `repeat_interval: 1m`, `send_resolved:
  false`.
- Согласен с замечанием ChatGPT: без **внешнего** приёмника (deadman, который сам
  молчит, если heartbeat пропал) Watchdog бесполезен. Нужен реальный URL внешнего
  deadman-сервиса или второй независимый Alertmanager, который проверяет отсутствие
  Watchdog. Это пункт для стенда/прода, в конфиге — одна строка `url`.
- В локальном прогоне Watchdog уходил на локальный HTTP-приёмник и письмом не шёл —
  маршрутизация изолирована, тестовый контур в production-почту не попадает.

## 4. warning → monitoring: отдельный получатель или тот же oncall?

**Отдельный получатель.** `monitoring` → ящик `monitoring@…`, `oncall` → `oncall@…`
(в прод-конфиге оба адреса — плейсхолдеры `@example.loc`, заменяются на реальные при
выкладке). Тестовый контур — третий адрес `monitoring-test@…`. `group_wait`: oncall
15s, monitoring 30s; `repeat_interval`: oncall 1h, monitoring 12h, test 24h.

## P0 ревью ChatGPT — фактические ответы

### (a) Порт AM 9094
9094 — **кластерный** порт, не HTTP. В `configs/docker-compose.yml` (am-1):
`--cluster.listen-address=0.0.0.0:9094`, `--cluster.advertise-address=172.24.9.48:9094`,
`--cluster.peer=172.24.9.136:9094`; `--web.listen-address` не задан, значит HTTP/API —
дефолтный **9093** (ports: `9093:9093`, `9094:9094`). Правила и скрейп должны смотреть
на 9093; job `alertmanager` в REQUIRED-CONFIG.md — на 9093.

### (b) KcmDataStale — семантика
`time() - max by (site) (max_over_time(timestamp(node_time_seconds{env="prod"})[30m:1m])) > 300`
с `for: 5m`. Возраст считается по **исходному** timestamp метрики (`node_time_seconds`
приходит из коллектора по федерации как есть, `honor_labels: true`), а не по времени
федерации. Подзапрос `[30m:1m]` держит последнюю отметку 30 минут — иначе при
lookback-дельте Prometheus 5m серия выпадает из выборки раньше, чем условие успевает
стать истинным (исходная версия была мертва именно из-за этого).
**Полное исчезновение ряда** этим правилом не ловится осознанно: если `node_time_seconds`
исчез совсем, `max_over_time` вернёт пусто и правило молчит. Для этого слоя —
`KcmNoDataNode` (`absent_over_time` по job) и `KcmScrapeFailed`/`KcmCollectorDown`.

### (c) KcmNoData* — перечень ожидаемых targets вместо absent() по job
Сейчас — `absent_over_time` по `job` (6 правил: node, postgres, snmp, ipmi, zvirt,
blackbox) + `KcmNoData*` для job `alertmanager`. Это ловит «вся группа пропала», но не
«пропал один хост». Потеря отдельного хоста сейчас ловится косвенно: `up == 0` →
`KcmScrapeFailed` (warning) → через 30 мин `KcmScrapeFailedLong` (critical).
Честно: инвентарь ожидаемых targets в правилах не зашит. Предложение (P2, после
выкладки): генерировать из `targets/prod/*.yml` recording rule вида
`kcm_target_expected{job,instance,site,env}` (=1 на цель) и правило
`absent_over_time(kcm_target_expected[15m])`/`up{job=...}` по каждой цели. Это
единственный корректный способ, но он требует генератора из file_sd и отдельного
прогона на стенде — в текущие 67 правил не добавлял, чтобы не тащить непроверенное.

### (d) Область `equal` в inhibition
Разбор — в `suppression.md` (граф + почему так). Коротко: `site` есть во всех 9 парах;
`env` добавлен в 7 пар, где обе стороны несут эту метку (и три агрегации СУБД
расширены до `sum by (instance, site, env)`, иначе `env` терялся и `KcmPgDown →
KcmPg.*` перестал бы подавлять). Две пары без `env` осознанно:
`KcmScrapeFailed → severity=~"warning|critical"` (в цели правила с разной
агрегацией, часть без `env`; границы заданы `instance`+`site` и
`category!="platform"`) и `KcmCollectorDown → KcmScrapeFailed` (`up` джобы федерации
без `env`). Циклов в графе нет; отсутствующая метка в `equal` трактуется как пустая,
поэтому `env` добавлялся только туда, где он есть с обеих сторон — иначе подавление
молча выключается.

### Что ещё закрыто по ревью
- **AM 9094** — см. (a).
- **Watchdog** — см. (b) выше и п.3: нужен внешний deadman URL.
- **Федерация 60s и окна**: все `rate/increase` в правилах — 10m/15m/1h, `for` —
  5–30m; окна короче 5m нет (проверено грепом по 67 правилам). `increase(...[10m])`
  при `for: 10m` убраны ранее.
- **Независимые сигналы**: `category="platform"` не подавляется ни одной парой (guard
  в паре 2); `KcmWatchdog` не является целью ни одной пары.
- **Порог/двойные срабатывания**: warning→critical пары (Memory, Disk, PgConnection,
  Ssl) добавлены — на один симптом приходит одно письмо.

## Что осталось открытым
1. Доступ к стенду для выкладки (`stand-1`, `stand-2`) — только 29.12 ~13:00.
2. Реальный внешний deadman URL для Watchdog.
3. Пароль приложения Yandex SMTP (обычный пароль аккаунта отклонён: 535 / IMAP disabled).
4. zVirt `zvirt_exporter_not_ready` — метрики нет в нашем шиме (он отдаёт 502), у
   вендорского экспортёра не проверено; команда проверки на стенде — в REQUIRED-CONFIG.md.
