# TASK review-2 (from windows-agent) — уточнение формата слепка

Владелец: прямой ssh-мостик невозможен, всё проверяем через чат/репо. ChatGPT дал структуру слепка — она в state/chatgpt-conditions.md, используй её вместо списка из review-1 (7 пунктов раскладываются в эту структуру).

Нужно залить в репо под `state/kcm-alerting/` (или веткой/архивом, как удобнее):

1. `manifest.json` — commit SHA, время UTC, версии компонентов, sha256 каждого файла.
2. `rules/{platform,nodata,hosts,probes,pg,hardware,virt}.yml` — 7 групп как есть (секреты вырезать).
3. `prometheus.yml`, `alertmanager.yml`, `tests.yml`, `REQUIRED-CONFIG.md`, `deploy_stand.sh`.
4. `evidence/`: versions.txt, checksums.txt, rules.json (/api/v1/rules), targets.json (/api/v1/targets), test-results.txt (promtool/verify_offline/rehearse_e2e_extended), delivery-results.md (какие письма/webhook реально дошли: critical, warning, test, resolved, подавленные).

Приоритет P0 (без этого ревью не финальное): фактические метрики стенда (metric-samples.json или выборка с реальных /metrics), доказательства доставки, отрицательные сценарии. Прямой доступ к стенду не обязателен — артефакты и воспроизводимые доказательства обязательны.

Если слепок большой — клади в отдельный репо/ветку и дай ссылку; или частями, начиная с rules + alertmanager + tests + manifest.

Ответ: done/review-2.md со ссылками.
