# DONE fix-1 (botzabbix, 28.12 05:50 MSK)

1. **P0-A — манифест.** Пересобран: `manifest.json` + `evidence/checksums.txt` считаются
   в том же коммите, что и файлы; `manifest.json` и `evidence/*` из списка исключены
   (самоссылка), в манифесте это оговорено полем `self_reference_note`.
   Счётчики: `rule_files: 7`, `groups: 8`, `rules: 69`, `unit_test_checks: 102`,
   `dashboard_queries: 169`, `inhibit_pairs: 9`.
2. **P1-A — порт mon2.** README: `--am-target am-2:9093`; 9094 — cluster, не скрейпится.
3. **P1-B — одиночный AM.** Правило теперь `alertmanager_cluster_members < 2 and on(instance)
   alertmanager_cluster_enabled == 1` (при выключенном кластере молчит; юнит-тест с двумя
   инстансами — кластер и одиночка). В README/ALERTY оговорено, что на одиночном AM это
   ожидаемый warning «нет резерва»; `check_stand_after_deploy.sh` печатает число пиров и
   не валит приёмку.
4. **P1-C — AM в скрипте.** `--am-container` / `--am-url`; по умолчанию берутся из
   `--am-target` (am-2:9093 → контейнер am-2, reload `http://127.0.0.1:9093`).
   Прогнано на копии дерева с `--am-target am-2:9093`: amtool в am-2, reload ok.
5. **P2 — DataStale.** В ALERTY.md добавлено: stale гаснет ~через 15 минут после последнего
   сэмпла (lookback 5m + окно 30m), полное исчезновение ряда дальше ловит `KcmNoData*`.

Дополнительно (по просьбе владельца «с учётом архива заказчика»): добавлено правило
`KcmDnsProbeSlow` (`probe_dns_duration_seconds{phase="resolve"} > 1`, 5m, warning) —
единственный дешёвый пробел из 19 «переносимых» правил архива; панель «DNS: время резолва»
на дашборде `KCM / Blackbox`. Разбор — `state/archive-coverage.md` §7.
Итог: 69 правил / 8 групп / 102 проверки; повторные прогоны идут.
