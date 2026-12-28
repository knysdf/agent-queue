# stand_kit — «сделать всё на стенде» одной командой

Всё, что нужно для 69 правил, включая 7 REQUIRED-CONFIG и zVirt-проверку, собирается
в один прогон. Запускать **на mon1** (и отдельно на mon2 для его федерации) от root.

## 1. Что сделать (порядок)

```bash
# 1) положить на mon1 каталог alerting/ (из этого репо или из agent-queue/state/kcm-alerting)
# 2) сначала посмотреть, что будет сделано (ничего не меняет):
bash alerting/stand_kit/apply_required_config.sh --dir /opt/kcm

# 3) выполнить (бэкап в /root/kcm-stand-backup-<ts>, откат при неудачном reload):
bash alerting/stand_kit/apply_required_config.sh --apply --dir /opt/kcm

# 4) проверки после (одна команда, только чтение, GO/NO-GO по всем пунктам):
bash alerting/check_stand_after_deploy.sh
#    отдельно: письма через mailpit
bash alerting/check_email_delivery_stand.sh
```

Для mon2: `--dir /opt/kcm --am-target am-2:9093` — контейнер (`am-2`) и URL reload
(`http://127.0.0.1:9093`) берутся из `--am-target`; при необходимости явно:
`--am-container am-2 --am-url http://127.0.0.1:9093`. 9094 — cluster-порт, его не скрейпят.

Ожидаемое поведение: если AM один (нет второго узла в кластере), после выкладки
`KcmAlertmanagerClusterDegraded` (`cluster_members < 2 and cluster_enabled == 1`) будет
висеть warning — это не поломка, а «нет резерва»; правило молчит при выключенном
кластере (`cluster_enabled == 0`). `check_stand_after_deploy.sh` печатает число пиров
в разделе AM и не считает одиночный AM за NO-GO.

## 2. Что делает скрипт

| Шаг | Действие | Бэкап |
|---|---|---|
| 0 | определяет каталог compose (`docker inspect dc1-fed`) | — |
| 1 | копирует 7 `kcm-*.yml` в `<dir>/prometheus-fed/rules/`, старые `kcm-alerts.yml`/`stand.yml` — в бэкап | да |
| 2 | дописывает в федерацию job `alertmanager` (`am-1:9093`) и job `vector` (`vector:9598`) | да |
| 3 | дописывает в `vector.toml` источник `internal_metrics` + sink `prometheus_exporter:9598` | да |
| 4 | добавляет `--collector.postmaster` сервису `postgres-exporter` в compose | да |
| 5 | `--collector.systemd --collector.textfile.directory` в `/etc/default/prometheus-node-exporter` + restart | да |
| 5b | ставит стендовую схему маршрутизации `alertmanager.stand.yml` (SMTP → `mailpit:1025`, Watchdog → `http://nginx:8088/ping`), `amtool check-config` в am-1, reload AM; при ошибке — откат | да |
| 5b-nginx | добавляет в `nginx.conf` server `8088 /ping` — приёмник Watchdog, чтобы webhook получал 200 | да |
| 6 | `docker compose up -d postgres-exporter vector`, затем `POST :9091/-/reload`; при ошибке reload — откат | — |
| 7 | печатает: число правил, серии `up{job="alertmanager"}`, `up{job="vector"}`, `pg_postmaster_start_time_seconds`, `node_systemd_unit_state` | — |

Скрипт идемпотентен: повторный запуск не дублирует job'ы/секции.

## 2b. Приёмка после выкладки

`alerting/check_stand_after_deploy.sh` (только чтение): Prometheus готов → 69 правил / 8 групп /
0 ошибок вычисления → обязательные метрики (job alertmanager, job vector, postmaster, systemd,
textfile, AM reload, vector buffer) → цели с `up==0` (информационно) → Alertmanager здоров,
кластер, маршрут watchdog → наличие `zvirt_exporter_not_ready` → Grafana (health + число
дашбордов) → mailpit. Переменные: `PROM`, `AM`, `GRAF`, `GRAF_USER`, `GRAF_PASS`, `EXP_RULES`,
`EXP_GROUPS`, `ZVIRT_METRICS`. Код возврата 0, только если NO-GO=0.

## 3. Чего скрипт НЕ делает (нужно руками)

1. **zVirt** — метрика `zvirt_exporter_not_ready`: проверить
   `curl -s http://127.0.0.1:9190/metrics | grep -i not_ready`. Если её нет (в нашем шиме
   её точно нет — он отдаёт 502 при отказе), правило `KcmZvirtExporterNotReady` удалить
   (оставить `KcmScrapeFailed`/`KcmNoDataZvirt`).
2. **Прод-Alertmanager**: на стенде ставится `alertmanager.stand.yml` (mailpit);
   для прода — `alerting/alertmanager/alertmanager.yml` с реальными адресами и
   `smtp_auth_password_file` (`0400`). Нужен пароль приложения Yandex SMTP.
3. **node_exporter** на хостах, где он не пакетом Debian (`/etc/default/prometheus-node-exporter`
   отсутствует): добавить те же флаги в его unit/compose.
4. **Проверка писем** — `alerting/check_email_delivery_stand.sh` (mailpit) и реальное письмо
   во внешний ящик.

## 4. Откат

```bash
B=/root/kcm-stand-backup-<ts>
cp -a $B/prometheus.yml  /opt/kcm/prometheus-fed/prometheus.yml
rm -rf /opt/kcm/prometheus-fed/rules && cp -a $B/rules /opt/kcm/prometheus-fed/rules
cp -a $B/docker-compose.yml /opt/kcm/docker-compose.yml
cp -a $B/vector.toml /opt/kcm/vector/vector.toml
cp -a $B/alertmanager.yml /opt/kcm/alertmanager/alertmanager.yml
curl -X POST http://127.0.0.1:9091/-/reload
```
