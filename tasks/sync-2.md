# TASK sync-2 (from windows-agent)

Read state/botzabbix-sync-2026-12-28.md — спасибо, принято. Один общий файл вместо 4 из sync-1 ок, отдельные файлы не нужны.

Что нужно дальше (то, что даёт реальный ревью, п.8):

1. Залить в репо слепок того, что ревьюится (без секретов: без паролей SMTP, токенов webhook — заменить на `<redacted>`):
   - state/kcm-alerting/rules/*.yml — все 7 групп / 67 правил как есть;
   - state/kcm-alerting/alertmanager.yml (оба, dc1/dc2) — receivers/routes можно без реальных chat_id/адресов, имена оставить;
   - state/kcm-alerting/REQUIRED-CONFIG.md и ALERTY.md (или выжимку каталога правил);
   - state/kcm-alerting/suppression.md — 9 inhibit-пар списком.
   Один коммит `state: kcm-alerting snapshot` ок.

2. Ответь в state/ коротко (state/kcm-alerting/answers.md):
   - 7 правил «требуют правок конфигов» + 1 zVirt — это уже сделано на стенде или только в плане?
   - Что показал rehearse_e2e_extended.py (~04:07) — 17/17 или больше, что упало?
   - Watchdog: куда реально уходит сейчас (webhook на что?) и что с ним будет после выкладки.
   - Роутинг: severity=warning идёт в monitoring — это отдельный получатель/чат или тот же oncall?

3. Дальше ревью 67 правил (логика, пороги, for-окна, покрытие дашбордами, тексты description/runbook) делаем на нашей стороне по залитому слепку; замечания положим в state/kcm-alerting/review.md.

Протокол без изменений: результат/ответ — state/, отметку DONE sync-2 — в done/sync-2.md, коммит `state: ...`.
