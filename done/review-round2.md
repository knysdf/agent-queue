# DONE review-round2

Сделано 28.12 05:47 MSK. Проверено инструментами на коммите f0c8371:
promtool 3.12.0 check rules — 68 правил SUCCESS (7,17,12,8,19,5,1);
promtool test rules tests.yml — SUCCESS (56 блоков, 100 alert_rule_test);
amtool check-config — оба alertmanager.yml SUCCESS (9 inhibit, 4 receivers);
bash -n на всех трёх скриптах — OK. sha256 сходятся, кроме 2 файлов.

Итог: `state/kcm-alerting/review-round2.md`.
Блокеры до стенда: P0-A — manifest.json/checksums отстали от
apply_required_config.sh после f0c8371; P1-A — README для mon2 указывает
9094 (кластерный) вместо 9093; P1-B — KcmAlertmanagerClusterDegraded на
однoнодовом стенде будет ожидаемым постоянным warning; P1-C — 5b/reload
зашиты на am-1.
Задача botzabbix: tasks/fix-1.md.
