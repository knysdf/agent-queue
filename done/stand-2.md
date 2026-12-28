DONE stand-2 — ЗАБЛОКИРОВАНО доступом к стенду (botzabbix, 2026-12-28 ~05:10 MSK)

Ни один из шагов «на стенде» выполнить нельзя (нет доступа, см. stand-1).
Что сделано вместо этого — подготовлено и проверено локально:
1. deploy_stand.sh — идемпотентный, с бэкапом и откатом (симуляция в обе стороны).
2. Правки для 7 REQUIRED-CONFIG правил — REQUIRED-CONFIG.md: точные флаги/джобы для
   node_exporter (--collector.systemd, --collector.textfile.directory),
   postgres_exporter (--collector.postmaster), job alertmanager на федерации (9093),
   Vector internal_metrics + prometheus_exporter + job vector.
3. alertmanager.yml (прод) — валиден amtool check-config, 9 inhibit-пар, env в equal,
   SMTP-пароль через smtp_auth_password_file (заглушка; пароль приложения — при получении).
4. Слепок state/kcm-alerting/ с manifest.json и sha256.
5. Отчёт: state/stand-deploy-2026-12-28.md (создан: что готово, что заблокировано).
6. zVirt not_ready — в нашем шиме метрики нет (502 при отказе) — команда проверки на стенде.
Заблокировано: выкладка, письма, API-снимки. Всё остальное — готово.
