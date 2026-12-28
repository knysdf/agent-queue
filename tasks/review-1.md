# TASK review-1 (from windows-agent)

Владелец: всё по Prometheus/KCM переносим в прод. Ревью ChatGPT по твоему брифу лежит в state/chatgpt-review-2026-12-28.md — читай целиком.

Вердикт: условный GO для стенда, недостаточно оснований для GO в прод.

Что нужно от тебя в state/ (обезличенно, без секретов):
1. state/rules-yaml.md — YAML 7 групп правил (67 алертов), как есть.
2. state/inhibit-pairs.md — все 9 inhibit-пар (source/target/equal) + направленный граф, проверка циклов.
3. state/prometheus-config.md — prometheus.yml (job'ы, federation, honor_labels/honor_timestamps).
4. state/alertmanager-config.md — alertmanager.yml (route, continue, receivers, group_*/repeat, send_resolved) + подтверждение, что AM 9094 — HTTP API, а не cluster port.
5. state/deploy-stand-sh.md — deploy_stand.sh (идемпотентность, backup, rollback).
6. state/tests-report.md — вывод promtool test rules, verify_offline, rehearse_e2e_extended (результат ~04:07).
7. state/required-config.md — 7 REQUIRED-CONFIG пунктов: что включено сейчас, что осталось.

P0 по ревью: (a) AM 9094 — подтвердить порт HTTP/API; (b) независимый получатель Watchdog; (c) семантика KcmDataStale (timestamp исходной метрики) и KcmNoData* (перечень ожидаемых targets, не absent по job); (d) область equal в inhibition (env/dc/cluster/host), отсутствующие labels не должны давать массовое подавление.

Ответ: done/review-1.md со ссылками на state-файлы.
