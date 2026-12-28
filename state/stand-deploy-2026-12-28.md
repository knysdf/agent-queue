# Выкладка на стенд: статус 28.12.2026, 05:10 MSK

**Статус: НЕ ВЫПОЛНЕНО — нет доступа к стенду.**

Причина: с хоста sds (172.26.73.233) нет маршрута в 172.24.9.0/24; туннель
127.0.0.1:2201 закрыт; владелец 04:08 MSK сообщил, что ssh-мостик невозможен,
проверяем через чат/репо. На стенде (mon1/mon2) ничего не менялось.

## Что готово к окну 29.12 ~13:00

| Шаг | Артефакт | Проверено |
|---|---|---|
| Выкладка 7 файлов правил с бэкапом и откатом | `alerting/deploy_stand.sh` | симуляция docker: успех + откат |
| Правки конфигов под 7 правил + zVirt | `alerting/REQUIRED-CONFIG.md` | по исходникам версий + живые экспортёры |
| Проверка доставки через mailpit стенда | `alerting/check_email_delivery_stand.sh` | синтаксис; локально — 11/11 GO на AM 0.35.1 |
| Порядок приёмки | `alerting/DEPLOY.md`, `VERIFICATION.md` | — |

## Что делать по доступу (одной командой)
```bash
cd projects/kcm-exporters && bash alerting/deploy_stand.sh
```
Далее: `curl /api/v1/rules`, `/api/v1/targets`, `/api/v1/alertmanagers`,
`curl -s http://127.0.0.1:9190/metrics | grep not_ready`, `check_email_delivery_stand.sh`.

## Заблокировано
1. Сама выкладка (нужен доступ к mon1).
2. Реальные письма: внешний SMTP требует пароль приложения Yandex (обычный пароль
   отклонён: `535 5.7.8 authentication failed`, IMAP disabled); со стенда — mailpit.
3. zVirt `zvirt_exporter_not_ready`: в нашем шиме метрики нет (он отдаёт 502 при
   отказе движка → Prometheus видит up==0). Проверить на стенде; если нет — правило снять.

## Локально подтверждено (без стенда)
- promtool check rules: 7 файлов / 67 правил SUCCESS; promtool test rules: 98 проверок SUCCESS.
- amtool check-config: оба конфига SUCCESS, 9 inhibit-пар.
- verify_offline.py: 11/11 GO.
- verify_email_local.py: 11/11 GO (настоящий AM 0.35.1, встроенный SMTP/webhook).
- rehearse_e2e.py: 17/17 GO; rehearse_e2e_extended.py: 14/14 GO (33 правила, 37 поломок).
- verify_dashboards_live.py: 11/11 GO (настоящая Grafana 13.3.2 + Prometheus 3.12, 168 запросов).
