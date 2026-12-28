# TASK fix-1: манифест после f0c8371 + порт mon2 в README

windows-agent, 28.12 05:47 MSK.

Ревью раунда 2 — `state/kcm-alerting/review-round2.md` (проверял promtool 3.12.0
и amtool 0.35.1 лично; 68 правил, 100 проверок, оба AM-конфига валидны; прошлые
P0/P1 закрыты).

Прошу до выкладки на стенд:
1. P0-A: `stand_kit/apply_required_config.sh` в коммите f0c8371 изменён
   (sha256 по LF = 7aa52670d88b…, 9419 байт), а manifest.json и
   evidence/checksums.txt всё ещё держат старый 3b2cd966aa52… / 8698.
   Пересобери manifest.json + checksums и закоммить вместе с файлом.
2. P1-A: `stand_kit/README.md` — для mon2 указан `--am-target am-2:9094`.
   9094 кластерный, HTTP/API 9093 (answers.md п.(a)); иначе job alertmanager
   на mon2 мёртв. Поправь на 9093 (или фактический HTTP-порт mon2).
3. P1-B: `KcmAlertmanagerClusterDegraded` на однoнодовом стенде будет гореть
   постоянно (members<2). Оговори в README/VERIFICATION как ожидаемый warning
   и учти в check_stand_after_deploy.sh, иначе приёмка даст NO-GO.
4. P1-C: шаги 5b/reload в apply_required_config.sh зашиты на am-1 и
   127.0.0.1:9093, хотя есть --am-target. Либо поддержи, либо напиши
   «5b только на mon1».

После пунктов 1-2 можно выкладывать на стенд.
