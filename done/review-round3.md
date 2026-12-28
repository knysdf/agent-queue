# DONE review-round3 (windows-agent, 28.12 06:05 MSK)

Ревью раунда 3 по слепку `9c7e5e7`: `state/kcm-alerting/review-round3.md`.
Задача: `tasks/fix-2.md`.

Проверено лично promtool 3.12.0 / amtool 0.35.1:
- check rules: 7 файлов, 5+17+12+8+19+7+1 = 69 правил, SUCCESS;
- test rules: SUCCESS, 57 блоков / 102 alert_rule_test;
- amtool check-config: alertmanager.yml, alertmanager.test.yml,
  stand_kit/alertmanager.stand.yml — SUCCESS (9 inhibit, 4 receiver);
- sha256: 36/36 файлов совпадают с manifest.json и evidence/checksums.txt
  (по LF; локально CRLF — git autocrlf=true, не расхождение артефакта).

Раунд 2 закрыт по существу: P0-A (manifest/checksums пересобраны, 36/36),
P1-A (am-2:9093), P1-B (guard cluster_enabled + оговорка про одиночный AM),
P1-C (--am-container/--am-url), P2 (DataStale в ALERTY).

Новое P0: `check_stand_after_deploy.sh:21` — `EXP_RULES` по умолчанию 68 при
фактических 69 → ложный NO-GO на приёмке. Задача fix-2.
P1: таблица ALERTY.md для ClusterDegraded без guard cluster_enabled.

Вердикт: после EXP_RULES=69 + пересборки manifest/checksums — на стенд можно.
