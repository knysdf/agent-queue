# Подавление (inhibit_rules): 9 пар, граф, проверка циклов

Источник — `alertmanager.yml` (прод-схема). Оба конфига (прод и стенд) идентичны по inhibit.

| # | source | target | equal |
|---|---|---|---|
| 1 | KcmScrapeFailedLong | KcmScrapeFailed | instance, job, site, env |
| 2 | KcmScrapeFailed | severity=~"warning|critical", category!="platform" | instance, site |
| 3 | KcmServiceDown | KcmServiceDegraded, KcmProbeFailed | contour, service, site, env |
| 4 | KcmPgDown | KcmPg.* | instance, site, env |
| 5 | KcmDiskFull | KcmDiskAlmostFull, KcmDiskFillSoon | instance, mountpoint, site, env |
| 6 | KcmMemoryCritical | KcmMemoryHigh | instance, site, env |
| 7 | KcmPgConnectionExhausted | KcmPgConnectionSaturation | instance, site, env |
| 8 | KcmSslCertExpiring | KcmSslCertExpiringSoon | instance, service, site, env |
| 9 | KcmCollectorDown | KcmScrapeFailed, KcmScrapeFailedLong | instance, job, site |

## Направленный граф (кто кого гасит)

- KcmCollectorDown → KcmScrapeFailed, KcmScrapeFailedLong
- KcmDiskFull → KcmDiskAlmostFull, KcmDiskFillSoon
- KcmMemoryCritical → KcmMemoryHigh
- KcmPgConnectionExhausted → KcmPgConnectionSaturation
- KcmPgDown → KcmPg.*
- KcmScrapeFailedLong → KcmScrapeFailed
- KcmServiceDown → KcmProbeFailed, KcmServiceDegraded
- KcmSslCertExpiring → KcmSslCertExpiringSoon

Циклов нет.

## Почему `equal` именно такой

- `equal` обязан содержать только те метки, которые есть **у обеих** сторон пары.
  Отсутствующая метка считается пустой строкой: если одна сторона несёт `env=prod`,
  а вторая (после `sum by (...)`) — нет, подавление молча перестаёт работать.
- Поэтому во все пары, где обе стороны строятся из метрик целей (там есть `env`),
  `env` добавлен: ScrapeFailedLong, ServiceDown, PgDown, DiskFull, MemoryCritical,
  PgConnectionExhausted, SslCertExpiring. Для трёх правил СУБД агрегация расширена
  до `sum by (instance, site, env)`, иначе `env` терялся и пара PgDown→KcmPg.* ломалась.
- Две пары сознательно без `env`:
  1. `KcmScrapeFailed → severity=~"warning|critical", category!="platform"` —
     в цель попадают правила с разной агрегацией (в т.ч. `KcmDataStale` без `env`,
     `KcmNoData*` без `env`); `env` здесь отрезал бы часть подавлений.
     Границы заданы `instance`+`site` и guard-ом `category!="platform"`.
  2. `KcmCollectorDown → KcmScrapeFailed|KcmScrapeFailedLong` — `up` джобы
     федерации (`federate-dc1/dc2`) не имеет метки `env` (в configs/prometheus-fed
     у job нет labels), поэтому `equal` = `instance`, `job`, `site`.
- `KcmWatchdog` и правила самой платформы (`category="platform"`) не подавляются:
  watchdog и ошибки мониторинга — независимые сигналы.

