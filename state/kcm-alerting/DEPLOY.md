# Как выложить алерты (стенд и прод)

Короткая инструкция. На хостах пока ничего не менялось.

## Что кладём

| Файл | Назначение |
|---|---|
| `rules/kcm-platform.yml`, `kcm-nodata.yml`, `kcm-hosts.yml`, `kcm-probes.yml`, `kcm-pg.yml`, `kcm-hardware.yml`, `kcm-virt.yml` | 69 правил, 8 групп |
| `alertmanager/alertmanager.yml` | схема маршрутизации для прода (адреса — плейсхолдеры) |
| `alertmanager/alertmanager.test.yml` | та же схема для стенда (SMTP → mailpit) |
| `tests/rules_test.yml` | юнит-тесты правил |
| `REQUIRED-CONFIG.md` | что добавить в конфиги, чтобы 7 правил вообще имели метрики |

## Важно: старые правила стенда надо убрать

В `configs/prometheus-fed/rules/` лежат `kcm-alerts.yml` (8 правил) и `stand.yml`.
Четыре имени пересекаются с новыми (`KcmDiskAlmostFull`, `KcmDiskFull`,
`KcmVectorBufferSaturated` (в старом файле — `KcmVectorSinkErrors`), `KcmSslCertExpiringSoon`) — при выкладке рядом Prometheus
получит два правила с одним `alertname` и разными выражениями (в `/api/v1/rules`
будет дубль, в Alertmanager — два разных алерта). Плюс группа `kcm-platform`
называется так же, как наша.

Порядок: положить новые 7 файлов → удалить `kcm-alerts.yml` и `stand.yml` →
`promtool check rules` → `POST /-/reload`.

Имена старых правил, которым есть замена в новом наборе:

| Старое | Новое |
|---|---|
| `KcmInstanceDown` | `KcmScrapeFailed` / `KcmScrapeFailedLong` |
| `KcmBlackboxProbeFailed` | `KcmProbeFailed` (+ долевые `KcmServiceDown`/`Degraded`) |
| `KcmPrometheusRuleEvalFailures` | `KcmRuleEvalFailures` |
| `KcmFederationStale` | `KcmDataStale` (переписан: на `timestamp()` без подзапроса был мёртв) |

## Стенд (Docker, mon1)

Одной командой (preflight, бэкап, копирование, откат при ошибке, reload, проверка):

```bash
bash alerting/deploy_stand.sh            # --dry-run — показать, --no-reload — без reload
```

Вручную то же самое:

```bash
# 1. Проверка до копирования
promtool check rules rules/*.yml
promtool test rules tests/rules_test.yml

# 2. Выкладка правил в dc1-fed (каталог смонтирован в /etc/prometheus)
scp rules/kcm-*.yml mon1:/opt/kcm/prometheus-fed/rules/
ssh mon1 'rm -f /opt/kcm/prometheus-fed/rules/kcm-alerts.yml /opt/kcm/prometheus-fed/rules/stand.yml'
ssh mon1 'docker exec dc1-fed promtool check rules /etc/prometheus/rules/*.yml'
ssh mon1 'curl -s -X POST localhost:9091/-/reload'

# 3. Проверка, что правила загрузились
curl -s localhost:9091/api/v1/rules | grep -c '"name":"Kcm'
```

Маршрутизация на стенде: текущий `configs/alertmanager/alertmanager.yml` маршрутизирует
по метке `team="prometheus"` (её у новых правил нет — они уйдут в `default`). Чтобы
проверять новую схему, положить `alertmanager.test.yml` как
`/etc/alertmanager/alertmanager.yml` в `am-1`, затем `amtool check-config` и reload.

## Прод (systemd)

1. Правила — в `/etc/prometheus/rules/` (рядом с `prometheus.yml`, где
   `rule_files: [/etc/prometheus/rules/*.yml]`), владелец `prometheus:prometheus`.
2. `promtool check rules /etc/prometheus/rules/*.yml` → `promtool test rules` на копии
   тестов (в прод тесты не кладём).
3. `curl -X POST http://127.0.0.1:9090/-/reload` (флаг `--web.enable-lifecycle`).
4. Alertmanager: `alertmanager.yml` из `alertmanager/`, заменить адреса и ящики,
   `smtp_auth_password_file` — на файл с паролем (права 0400, владелец `alertmanager`),
   `amtool check-config`, `systemctl restart alertmanager`.
5. Конфиги из `REQUIRED-CONFIG.md`: job `alertmanager`, `--collector.systemd`,
   `--collector.textfile.directory`, `--collector.postmaster`, Vector `internal_metrics`.

## Что смотреть после выкладки

- `up{job="alertmanager"}` — 2 цели, обе 1 (иначе 3 правила AM в «нет данных»).
- `ALERTS{alertstate="firing"}` — не должно быть ничего, кроме `KcmWatchdog`.
- `ALERTS{alertstate="pending"}` — что «почти сработало» на пустом месте: повод
  поднять порог или ужесточить `for`.
- `/api/v1/rules` — число групп 7 (плюс, возможно, чужие), `health: ok`,
  `lastError` пустой.

## Если Prometheus стартует с пустой TSDB

`absent_over_time(...[30m])` в правилах `KcmNoData*` срабатывает сразу, если серии
не было ни разу (это не ошибка правила). При первом запуске с нуля возможен
однократный залп писем `KcmNoData*` до первого успешного скрейпа. На работающем
Prometheus с историей этого не происходит; при первом развёртывании с нуля —
подождать один scrape-интервал или завести правила после первых скрейпов.

## Одной командой всё сразу (rules + 7 REQUIRED-CONFIG)

`alerting/stand_kit/apply_required_config.sh` — dry-run по умолчанию, `--apply` выполняет:
бэкап → 7 правил → job `alertmanager`/`vector` в федерацию → `internal_metrics` в Vector →
`--collector.postmaster` postgres-exporter → `--collector.systemd`/textfile node_exporter →
reload → проверка. Откат при ошибке reload. Подробно — `alerting/stand_kit/README.md`. Приёмка после выкладки —
`alerting/check_stand_after_deploy.sh` (только чтение, GO/NO-GO по правилам,
метрикам REQUIRED-CONFIG, Alertmanager, Grafana, mailpit).
