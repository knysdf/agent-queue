# Доставка уведомлений: что и как проверено (28.12.2026)

Стенд недоступен (нет маршрута до 172.24.9.48, ssh-мостик владелец исключил).
Поэтому доставка проверена на **настоящем Alertmanager 0.35.1** — том же бинарнике,
что на стенде, — с конфигом `alertmanager.test.yml` (та же схема маршрутов,
получатели и шаблоны Subject; подменены только адреса на 127.0.0.1 и тайминги).
Письма принимал встроенный SMTP-приёмник с AUTH, webhook — локальный HTTP-приёмник.
Внешние адреса и чужие ящики не использовались.

## 1. verify_email_local.py — 11 из 11 GO

| Проверка | Результат |
|---|---|
| critical → oncall | письмо `[CRITICAL] KcmDiskFull (dc1, na)` → oncall@polysys.cbr.loc |
| critical не ушёл в общий ящик | подтверждено (в monitoring@ его нет) |
| warning → monitoring | `[FIRING] KcmDiskAlmostFull (dc1, sti)` → monitoring@ |
| warning не ушёл дежурному | подтверждено |
| подстановка меток в Subject | dc1, sti — на месте |
| env=test → отдельный ящик | monitoring-test@ (`[FIRING:1] KcmProbeFailed ...`) |
| Watchdog → webhook | 1 вызов webhook, письма нет |
| resolved после снятия | `[RESOLVED] KcmServiceDegraded (dc1, na)` → monitoring@ |
| smtp_auth_password_file | пароль взят из файла, AUTH PLAIN, пользователь alertmanager |

Итого: 5 писем + 1 webhook, все по адресам.

## 2. rehearse_e2e.py — 17 из 17 GO (правила → Alertmanager → письма)

Настоящие prometheus 3.12.0 + alertmanager 0.35.1, правила из `rules/*.yml`,
синтетические метрики «проблемного» хоста/СУБД. Подтверждено:

- firing: KcmDiskFull, KcmMemoryCritical, KcmFilesystemReadonly, KcmPgDown,
  KcmCollectorDown, KcmScrapeFailed, KcmWatchdog;
- critical → oncall (DiskFull / MemoryCritical / PgDown / CollectorDown),
  warning → monitoring (FilesystemReadonly);
- critical не попал в общий ящик;
- Watchdog → webhook (2 вызова), письмом не пришёл;
- подавление: KcmDiskAlmostFull ← KcmDiskFull, KcmMemoryHigh ← KcmMemoryCritical,
  KcmCollectorDown НЕ подавлен;
- resolved-письма после «лечения» метрик.

Полный лог: `rehearse_e2e.log` (24 письма, 3 webhook).

## 3. rehearse_e2e_extended.py — 14 из 14 GO (33 правила, 37 поломок сразу)

Подробности — в `rehearse_e2e_extended.log` (в очереди: /tmp на sds, копируется
отдельным файлом). Проверено: 32 алерта firing, группировка DiskFull по двум
хостам одним письмом, critical→oncall (7 правил), warning→monitoring (10 правил),
Watchdog→webhook, 5 пар подавления + «critical не подавлен».

## Чего здесь НЕТ и почему

- Реальная доставка на внешний SMTP (Yandex): оба варианта пароля обычного
  аккаунта дали `535 5.7.8 authentication failed` и IMAP `AUTHENTICATIONFAILED` —
  нужен пароль приложения Yandex ID и включённый IMAP. Чужие ящики не используем;
  проверка — только со своим ящиком, после получения пароля приложения.
- Письма со стенда (mailpit `am-1`/`am-2`): нужен доступ к стенду. Скрипт готов:
  `alerting/check_email_delivery_stand.sh`.
- Нагрузочная/длительная доставка (repeat_interval 1h, group_interval 5m) —
  на стенде после выкладки.
