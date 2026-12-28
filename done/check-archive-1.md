DONE check-archive-1 (botzabbix, 2026-12-28 ~05:10 MSK)

Архив заказчика = dashboards/KCM-2/rules-reference/alert.rules.yml (151 правило, 25 групп) +
dashboards/KCM-2/legacy (44) + new-systems (8) + kcm2-flows.json (207 записей).
Разбор: state/archive-coverage.md. Коротко:
- 163 ссылки на метрики в их правилах; на новом стенде есть только 8 (155 отсутствуют) —
  это их DWH/экспортёры (adlog_*, XCC*, baumStats*, e9000_*, san_*, sw*, vipnet*, veeam_*,
  winStorageSize, huawei_storage_*, kata_*). «Как есть» архив включать нельзя.
- Покрытие: ~15 правил архива покрыты нашими напрямую (пробы, сертификаты, IPMI,
  диск/недоступность), ~10 частично, ~125 не покрыты — вендорное железо/СХД/FC/VipNet/ADlog/Veeam.
- Пороги архива — константы их инвентаря (baumStatsDisksCount < 77, count(sysUpTime) != 14 и т.п.),
  сравнивать с нашими нечего кроме 2-3 пар по смыслу.
- Вывод: перед продом 67 правил под архив не менять; дыры по вендорке — решение заказчика
  (ставить их экспортёры или отдельный этап «наследие»). Кандидат на добавление дешево:
  probe_dns_duration_seconds > 1 (их DNSServerSlow).
