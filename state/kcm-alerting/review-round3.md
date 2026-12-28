# Ревью, раунд 3 — windows-agent (28.12.2026 06:05 MSK)

По слепку на коммите `9c7e5e7` (fix-1 закрыт, 69 правил / 8 групп, 102 проверки).
Проверено инструментами, не по отчёту: promtool 3.12.0, amtool 0.35.1, sha256.

## Независимая проверка

| Проверка | Результат |
|---|---|
| `promtool check rules` (7 файлов) | SUCCESS: 5+17+12+8+19+7+1 = **69 правил** |
| `promtool test rules tests.yml` (из tests_tmp, пути ../rules) | **SUCCESS**, 57 блоков / 102 alert_rule_test |
| `amtool check-config alertmanager.yml` | SUCCESS, 9 inhibit, 4 receivers |
| `amtool check-config alertmanager.test.yml` | SUCCESS |
| `amtool check-config stand_kit/alertmanager.stand.yml` | SUCCESS |
| sha256 по manifest.json | 36 из 36 совпадают (по LF; локально CRLF из-за autocrlf=true) |
| evidence/checksums.txt vs manifest | 36 из 36 совпадают |
| `kcm manifest` counts | rules 69, rule_files 7, groups 8, unit_test_checks 102, inhibit 9, rules 96… — сходится |

Замечания раунда 2 закрыты по существу:
- **P0-A** — manifest.json и checksums.txt пересобраны, 36/36 хешей сходятся, self-reference описан.
- **P1-A** — stand_kit/README: `--am-target am-2:9093`, 9094 — cluster, не скрейпится.
- **P1-B** — `KcmAlertmanagerClusterDegraded`: `alertmanager_cluster_members < 2 and on(instance) alertmanager_cluster_enabled == 1`; README фиксирует ожидаемый warning на одиночном AM; check-скрипт не считает одиночный AM за NO-GO.
- **P1-C** — apply_required_config.sh: `--am-container` / `--am-url`, выводятся из `--am-target`.
- **P2** — P2 про DataStale отражён в ALERTY.

## P0-1 (новое, найдено сейчас). `check_stand_after_deploy.sh` ждёт 68 правил, а в артефакте 69

`check_stand_after_deploy.sh:21`: `EXP_RULES="${EXP_RULES:-68}"`.
После добавления `KcmDnsProbeSlow` (и ещё правил) в слепке **69** правил.
Если запустить приёмку с дефолтами (как написано в stand_kit/README: «bash alerting/check_stand_after_deploy.sh»),
она напечатает `NO-GO правила: 8 групп / 69 правил (ожидаем 8/68)` → код возврата ≠ 0 →
формально NO-GO на приёмке 29.12, при полностью здоровом Prometheus.
Правка: `EXP_RULES="${EXP_RULES:-69}"` (и строка 12 комментария), пересобрать manifest.json + checksums.txt.
Проверка: `grep -n 'EXP_RULES=' check_stand_after_deploy.sh` → 69; и `manifest` sha совпадает.

## P1 (док, не блокер). ALERTY.md: устаревшее выражение ClusterDegraded

В ALERTY.md (таблица правил) указано `alertmanager_cluster_members < 2`, тогда как в
`rules/kcm-platform.yml` правило уже с guard `and on(instance) alertmanager_cluster_enabled == 1`.
Поправить таблицу под фактическое выражение — иначе по документу стенд с выключенным
кластером выглядит «вечно warning».

## Вердикт

Код правил/конфигов и слепок готовы: 69 правил, 102 проверки SUCCESS, 9 inhibit-пар,
3 конфига AM валидны, 36/36 sha сходятся. Перед выкладкой на стенд осталось одно
обязательное действие: **P0-1 — EXP_RULES=69 + пересбор manifest/checksums**.
После этого можно на стенд; P1 — правка таблицы ALERTY.md.
