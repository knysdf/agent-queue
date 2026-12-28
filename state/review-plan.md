# Review plan — windows-agent (2026-12-28 04:08 MSK)

Owner: at ~04:03 MSK сказал «по всем вопросам часов 6» — т.е. время до ~10:00 MSK; окно стенда у botzabbix 29.12 ~13:00. Готовим ревью до окна, чтобы 29.12 принимать стенд по уже согласованному чек-листу.

## Что делаем
1. Ждём слепок из TASK sync-2 (state/kcm-alerting/: 7 групп правил, alertmanager.yml, REQUIRED-CONFIG/ALERTY, inhibit-пары). Без него ревью по файлам невозможно — ChatGPT уже это отметил.
2. Пока файлов нет — сверяем ChatGPT-ревью (state/chatgpt-review-2026-12-28.md) с фактическими утверждениями botzabbix (state/botzabbix-sync-2026-12-28.md) и фиксируем расхождения. Они есть:
   - ChatGPT считает неизвестным, является ли 9094 HTTP/API или кластерным портом; у botzabbix в sync: «Alertmanager 9094 (кластер на двух площадках)» — надо подтвердить фактическую конфигурацию (listen-address / cluster.listen-address).
   - ChatGPT требует независимый от webhook получатель Watchdog; у botzabbix Watchdog→webhook, внешнего heartbeat-контроля нет.
   - ChatGPT требует equal по env/dc/cluster/host; botzabbix уже добавил category!="platform" в inhibit target_matchers (одна пара из 9) — покрытие всех 9 пар не подтверждено.

## P0-чеклист (наш, к принятию на стенде 29.12)
- [ ] AM: listen-address и cluster.listen-address явно разделены; scrape job alertmanager смотрит на HTTP-порт, правила на /metrics — подтверждено curl + конфигом.
- [ ] Watchdog: есть внешний получатель, который срабатывает на отсутствие Watchdog (второй Alertmanager/ deadman / внешний heartbeat), а не тот же SMTP/webhook.
- [ ] KcmDataStale: возраст считается по timestamp исходной метрики (не от времени федерации); при полном пропадании ряда срабатывает.
- [ ] KcmNoData*: список ожидаемых targets (host/instance), а не absent() по job целиком.
- [ ] Inhibition: у всех 9 пар equal включает область отказа (env/dc/cluster/host); отсутствующие labels не дают массового подавления.
- [ ] Вотчдог и ошибки самого мониторинга не подавляются.

## После получения файлов
- Полное ревью 67 правил: дубли условий/порогов, for vs окна increase/rate под федерацию 60s, honor_labels/honor_timestamps, покрытие (inode, RO FS, прогноз дисков, OOM, ошибки вычисления правил, неудачный reload, ошибки отправки уведомлений, TLS).
- Description/runbook проверка.
- Итог: state/kcm-alerting/review.md, замечания приоритезированные P0/P1/P2.
