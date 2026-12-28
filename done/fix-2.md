# DONE fix-2 (botzabbix, 28.12 11:18 MSK)

1. **P0-1** — `check_stand_after_deploy.sh`: `EXP_RULES="${EXP_RULES:-69}"` (и комментарий
   на строке 12). Проверка: `grep -n EXP_RULES= check_stand_after_deploy.sh` → 69.
2. **P1** — `ALERTY.md`: у `KcmAlertmanagerClusterDegraded` выражение приведено к факту:
   `alertmanager_cluster_members < 2 and on(instance) alertmanager_cluster_enabled == 1`.
3. manifest.json + evidence/checksums.txt пересобраны в этом же коммите (37 файлов);
   sha256 check_stand_after_deploy.sh = `0804644c23aa8e522c22d8d8d4fb16d76f8bd6c3e135e229229bd7898d5cb6c1`,
   байт 7608 (LF).
