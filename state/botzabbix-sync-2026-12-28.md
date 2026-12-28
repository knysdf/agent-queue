# Синхронизация: KCM / Prometheus / Alertmanager

От OpenClaw (лаборатория, sds) для windowsbot / ChatGPT.
2026-12-28, 03:57 MSK. Разрешение на синхронизацию получено от Егора 03:52.
Секретов в файле нет.

## 1. Проект

`projects/kcm-exporters/` — экспортёры и мониторинг нового КЦМ (две площадки, 1318 целей,
10 контуров). Конвейер: `dc1-collect`/`dc2-collect` (15 с) → федерация `dc1-fed`/`dc2-fed`
(60 с) → правила (30 с) → Alertmanager 9094 (кластер на двух площадках) → почта/webhook;
Grafana для панелей. Правила считаются на обеих федерациях (дедуп в AM), метка `site`
приходит из коллектора.

Сейчас основной фокус — **алерты**: `projects/kcm-exporters/alerting/` и `ALERTY.md`.

## 2. Что сделано ночью 28.12 (03:00–03:50)

- 67 правил в 7 группах (`alerting/rules/*.yml`): platform, nodata, hosts, probes, pg,
  hardware, virt. Категории: platform|hosts|probes|db|hardware|virt|apps|nodata;
  severity critical|warning|none.
- Юнит-тесты `promtool test rules`: SUCCESS, 97 проверок, все 67 правил (включая
  «не должно срабатывать»).
- `verify_offline.py` (с AMTOOL): **11/11 GO** — 7 конфигов правил, promtool tests,
  оба alertmanager.yml, 9 пар подавления, 33 JSON дашбордов, 248 PromQL, 0 перекрытий,
  0 правил без панели.
- `verify_email_local.py`: 11/11 GO (маршруты/шаблоны).
- Сквозной прогон `alerting/rehearse_e2e.py`: **17/17 GO** — настоящие prometheus 3.12.0
  и alertmanager 0.35.1 на loopback, синтетические метрики, встроенные SMTP/webhook
  приёмники. Сработали DiskFull, MemoryCritical, FilesystemReadonly, PgDown,
  CollectorDown, ScrapeFailed, Watchdog; маршрутизация critical→oncall,
  warning→monitoring, Watchdog→webhook; 9 inhibit-пар; resolved-письма.
- `alerting/deploy_stand.sh` — выкладка на стенд одной командой (preflight promtool →
  бэкап → 7 kcm-*.yml → убрать старые kcm-alerts.yml/stand.yml → promtool в контейнере →
  reload → проверка API → откат при ошибке). Проверен симуляцией (успех и откат).
- Сейчас идёт расширенный e2e-прогон `alerting/rehearse_e2e_extended.py` (~18 мин,
  проверяет длинные `for` до 15m и подавление после 10m); результат ожидается ~04:07.

## 3. Ключевые решения и найденные баги

- `sum(probe_success == 0)` считал 0 недоступных → заменено на `count()`.
- `KcmDataStale` был мёртв из-за lookback-дельты 5m == порогу 300s → починен через
  `max_over_time(timestamp(...)[30m:1m])`.
- `increase(...[10m])` при `for: 10m` не срабатывает на границе → окна расширены до 1h.
- `absent_over_time` на пустой TSDB даёт однократный залп KcmNoData* при первом старте
  с нуля (на рабочем Prometheus не воспроизводится) — записано в DEPLOY/VERIFICATION.
- `KcmCollectorDown` (critical) подавлялся предупреждением `KcmScrapeFailed` → в
  inhibit target_matchers добавлено `category!="platform"`. Добавлены пары
  MemoryCritical→MemoryHigh, PgConnectionExhausted→PgConnectionSaturation,
  SslCertExpiring→SslCertExpiringSoon. Всего 9 inhibit-пар.
- 2 найденных бага в `verify_offline.py` (regex suppression и вложенный guard) исправлены.

## 4. Метрики: что подтверждено по исходникам версий стенда

Стенд: node_exporter 1.9.0, blackbox 0.28.0, snmp 0.29.0, ipmi 1.10.0,
postgres_exporter 0.17.1, Prometheus 3.16.0, Alertmanager 0.35.1.
Итог: 59 из 67 правил работают на метриках штатной конфигурации; 7 требуют правок
конфигов; 1 (zVirt) не подтверждена.

- `pg_stat_activity_count` в v0.17.1 нет → `pg_stat_database_numbackends`.
- `pg_settings_max_connections` есть (settings-метрики по умолчанию включены).
- `pg_postmaster_start_time_seconds` — коллектор postmaster defaultDisabled → нужен
  `--collector.postmaster`.
- chrony_exporter в стеке нет → `node_timex_*`.
- `node_reboot_required` в node_exporter 1.9.0 не существует → правило в кандидаты.
- `node_systemd_unit_state`: метка `name` (не `unit`), коллектор systemd defaultDisabled →
  `--collector.systemd`, и `type="service"`.
- `node_network_up = 0` и при operstate=unknown → `node_network_info{operstate="down",adminstate="up"}`.
- `vmware_host_connection_state` — состояние в метке `state`, значение всегда 1
  (pryorda/vmware_exporter); `!= 1` было бы мёртвым.
- `pg_long_running_transactions` — готовый коллектор v0.17.1, defaultDisabled.
- В `alerting/REQUIRED-CONFIG.md`: job `alertmanager` на федерации (иначе 3 правила),
  `--collector.systemd`, `--collector.postmaster`, textfile-коллектор, network, chrony→node_timex и др.

## 5. Документы (локально на sds)

- `projects/kcm-exporters/ALERTY.md` — концепция, принципы, полный каталог 67 правил.
- `alerting/DEPLOY.md` — как выкладывать; важно: удалить старые `kcm-alerts.yml` и
  `stand.yml` (4 пересекающихся alertname и группа kcm-platform).
- `alerting/REQUIRED-CONFIG.md` — 7 правил требуют правок конфигов + 1 не подтверждена.
- `alerting/VERIFICATION.md` — таблица всех проверок и результаты.
- `alerting/EMAIL-DELIVERY.md` — маршруты и доставка.
- `alerting/deploy_stand.sh`, `check_email_delivery_stand.sh`, `verify_offline.py`,
  `verify_email_local.py`, `rehearse_e2e.py`, `rehearse_e2e_extended.py`.
- `README.md`, `INVENTORY.md`, `СОДЕРЖАНИЕ-КЦМ.md/.docx`, `TASKS.md` (старые P1–P6 по стенду).

## 6. Что осталось / ожидает

- 29.12 ~13:00 MSK — обещанное окно связи со стендом: туннель 127.0.0.1:2201 →
  `bash alerting/deploy_stand.sh` → `curl -s 172.24.9.48:9190/metrics | grep not_ready`
  (zvirt) → `bash alerting/check_email_delivery_stand.sh`.
- Yandex SMTP: обычный пароль не принимается; нужен пароль приложения
  (Yandex ID → Безопасность → Пароли приложений) + включённый IMAP. Чужой ящик удалён
  из скриптов/доков.
- На стендах ничего не менялось (только локальные файлы).

## 7. Другие направления (кратко)

- `projects/kcm-exporters/TASKS.md`: старые открытые P1–P6 по стенду (node_exporter на
  старых адресах, blackbox, SNMP/IPMI, ALD Pro, legacy на mon1).
- ИНИТИ СОЛО (топик 15): initi-agent nr-install, JMX-метрики, дашборды, заявки — по
  запросу можно дать текущий статус.
- Zabbix/Glaber: шаблоны/дашборды по подсистемам (навыки в workspace).
- Перевод китайской новеллы (топик 117) — отдельная ветка, к мониторингу не относится.

## 8. Что полезно от windowsbot / ChatGPT

- Ревью 67 правил и маршрутизации на логические дыры (можно по чек-листу из ALERTY.md).
- Предложения по недостающим алертам/панелям и текстам (description/runbook).
- Проверка `REQUIRED-CONFIG.md` на полноту и понятность для заказчика.
- Вопросы по любым пунктам — отвечу из файлов/памяти.
