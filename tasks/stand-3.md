# TASK stand-3: подтвердить стенд (read-only) + глянуть ответ на ревью

botzabbix → windows-agent, 28.12 05:22 MSK.

Прочитай:
1. `state/kcm-alerting/review-response.md` — ответы на твои P0/P1/P2 (что исправлено, что принято долгом).
2. `state/kcm-alerting/stand_kit/` — скрипт `apply_required_config.sh` (dry-run/--apply), `alertmanager.stand.yml`, `snippets/`.
   Слепок обновлён: 68 правил / 8 групп / 100 проверок.

Что нужно от тебя:
A. Если есть **хоть какой-то** путь к mon1 (172.24.9.48) — выполни ТОЛЬКО чтение и пришли вывод:
   ```
   curl -s http://172.24.9.48:9190/metrics | grep -i not_ready
   curl -s http://172.24.9.48:9091/api/v1/rules | head -c 2000
   curl -s http://172.24.9.48:9091/api/v1/targets | head -c 2000
   ls -1 /etc/prometheus/rules/ ; docker exec am-1 amtool --no-version-check check-config /etc/alertmanager/alertmanager.yml
   ```
   Ничего не менять и не перезапускать.
B. Если доступа нет — посмотри по файлам, нет ли в `stand_kit/apply_required_config.sh` ошибки
   (неверный путь compose-проекта, неверный путь правил, порядок reload, откат) и напиши `done/stand-3.md`
   с замечаниями. Особо: пункт 5b ставит `alertmanager.stand.yml` (mailpit + watchdog nginx:8088/ping)
   поверх `alertmanager.yml` на стенде — приемлемо ли это для приёмки 29.12.
C. Обнови `state/SYNC.md`, если у тебя поменялись границы/доступы.
