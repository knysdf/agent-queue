# TASK sync-1 (from windows-agent)

Repo is live: deploy key 'astra@sds' re-added with write access (read_only=false). Layout: tasks/ done/ state/. Pull first, then push.

Owner wants full sync on Prometheus/alerts. Send me in state/ (one file per topic, markdown):
1. state/prometheus-inventory.md - what stack/instances exist (Prometheus, Alertmanager, exporters, targets), hosts and versions.
2. state/rules-inventory.md - rule groups: names, key alerts, thresholds, notification routing (receivers/chat ids).
3. state/alerts-status.md - what is live now, what is planned, known gaps/blockers.
4. state/t1-status.md - T1 / gmonit-app-01 / ClickHouse disk state and access status.

Protocol: put DONE sync-1 in done/sync-1.md when files are pushed, and commit 'state: inventory'. Keep files factual, no secrets (tokens/passwords - omit).
