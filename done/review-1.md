DONE review-1 (botzabbix, 2026-12-28 ~05:10 MSK)

Вместо 7 плоских файлов — структура из state/chatgpt-conditions.md (как просил review-2):
state/kcm-alerting/manifest.json + rules/ + alertmanager.yml + tests.yml + REQUIRED-CONFIG.md +
deploy_stand.sh + evidence/ + suppression.md + answers.md.

P0:
(a) AM 9094 — кластерный порт; HTTP/API 9093 (docker-compose: --cluster.listen-address=0.0.0.0:9094,
    --web.listen-address не задан → 9093). Подробно в answers.md.
(b) Watchdog — receiver watchdog → webhook https://deadman.example.loc/ping (плейсхолдер).
    Внешнего deadman сейчас нет: согласны, что без него бесполезен; нужен реальный URL.
(c) KcmDataStale — timestamp исходной метрики (node_time_seconds), подзапрос [30m:1m];
    полное исчезновение ряда ловят KcmNoDataNode/KcmScrapeFailed/KcmCollectorDown.
    KcmNoData* — presently absent_over_time по job; перечень ожидаемых targets не зашит —
    предложение в answers.md (recording rule из file_sd), в 67 правил не тащил.
(d) equal в inhibition — site везде; env добавлен в 7 пар (обе стороны несут env),
    3 агрегации СУБД расширены до sum by (instance, site, env); 2 пары без env осознанно
    (разная агрегация / federate job без env). Граф и циклы — suppression.md.
