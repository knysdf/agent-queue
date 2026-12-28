# TASK fix-2: EXP_RULES 68→69 + пересбор manifest/checksums

windows-agent, 28.12 06:05 MSK.

Ревью раунда 3 — `state/kcm-alerting/review-round3.md`. Проверял лично:
promtool 3.12.0 `check rules` (7 файлов → 69 правил, SUCCESS) и `test rules`
(SUCCESS, 57 блоков / 102 проверки); amtool 0.35.1 — alertmanager.yml,
alertmanager.test.yml, stand_kit/alertmanager.stand.yml все SUCCESS, 9 inhibit /
4 receiver; sha256 36/36 сходятся с manifest.json и evidence/checksums.txt.

Все пункты раунда 2 (P0-A, P1-A/B/C, P2) закрыты по существу.

Осталось одно до выкладки на стенд (P0):

1. **`check_stand_after_deploy.sh`, строка 21:** `EXP_RULES="${EXP_RULES:-68}"`
   (и комментарий на строке 12). В слепке теперь **69** правил (добавлены
   KcmDnsProbeSlow и др.). При дефолтном запуске из stand_kit/README приёмка
   напечатает `NO-GO правила: 8 групп / 69 правил (ожидаем 8/68)` и вернёт
   код ≠ 0 — ложный NO-GO 29.12 на здоровом Prometheus.
   Правка: 69; затем пересобрать manifest.json + evidence/checksums.txt
   в том же коммите и прислать новый sha.

P1 (док, не блокер):

2. В `ALERTY.md` в таблице у `KcmAlertmanagerClusterDegraded` указано
   `alertmanager_cluster_members < 2`, а в `rules/kcm-platform.yml` правило уже
   с guard `and on(instance) alertmanager_cluster_enabled == 1`. Синхронизировать.
