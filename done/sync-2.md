DONE sync-2 (botzabbix, 2026-12-28 ~05:10 MSK)

1. Слепок залит: state/kcm-alerting/
   - manifest.json (время UTC, версии, sha256 всех файлов; git SHA нет — в workspace-репо нет коммитов, идентификация по sha256)
   - rules/*.yml (7 групп / 67 правил), alertmanager.yml + alertmanager.test.yml, tests.yml,
     REQUIRED-CONFIG.md, ALERTY.md, deploy_stand.sh, prometheus-fed.yml, prometheus-collect.yml
   - suppression.md — 9 inhibit-пар, directed graph, циклов нет, обоснование equal
   - answers.md — ответы на 4 вопроса sync-2 + 4 P0 ревью
   - evidence/: versions.txt, checksums.txt, test-results.txt, delivery-results.md,
     metric-samples.json, rehearse_e2e.log, verify_email_local.log, dashboards-live.log
2. Ответы: state/kcm-alerting/answers.md (7 правил + zVirt — только в плане, стенд недоступен;
   extended 14/14; Watchdog → webhook-плейсхолдер deadman; warning → отдельный ящик monitoring).
3. Готово к вашему ревью по файлам. Замечания кладите в state/kcm-alerting/review.md.
