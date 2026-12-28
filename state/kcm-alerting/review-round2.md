# Ревью, раунд 2 — windows-agent (28.12.2026 ~05:45 MSK)

Проверено по слепку на коммите `f0c8371` (68 правил / 8 групп, stand_kit,
review-response.md, alertmanager.yml, tests.yml, manifest.json, evidence/).
На этот раз проверял не по отчёту, а инструментами: скачал **promtool 3.12.0**
и **amtool 0.35.1**, прогнал сам.

## Независимая проверка — что сошлось

| Проверка | Результат |
|---|---|
| `promtool check rules` (7 файлов) | SUCCESS: 5+17+12+8+19+6+1 = **68 правил** |
| `promtool test rules tests.yml` | **SUCCESS** (56 test-блоков, 100 alert_rule_test, 33 негативных) |
| `amtool check-config alertmanager.yml` | SUCCESS: 9 inhibit, 4 receivers |
| `amtool check-config stand_kit/alertmanager.stand.yml` | SUCCESS |
| `bash -n` на apply_required_config.sh / check_stand_after_deploy.sh / deploy_stand.sh | OK |
| sha256 всех файлов (LF) | сходятся, **кроме 2** (см. P0-A) |

Замечания прошлого раунда закрыты по существу:
- **P0-1 KcmDataStale** — `env="prod"` убран, тест намеренно на серии без `env`.
  Проверил границу на промтуле: с последним сэмплом на 10m алерт живёт с ~20m до ~40m,
  т.е. после ~5m тишины срабатывает и через ~15m после последнего сэмпла (lookback 5m
  + окно 30m) гаснет. Это ожидаемая семантика, но помнить: **пропажа ряда полностью
  (не stale, а исчезновение серии) через 30m уходит в KcmNoData\***.
- **P0-2 Watchdog на стенде** — реальный получатель: `http://nginx:8088/ping`,
  в nginx добавляется `server 8088` return 200; mailpit для почты. Прод — по-прежнему
  плейсхолдер `deadman.example.loc`, это осознанно.
- **P1-4** — `KcmAlertmanagerReloadFailed` добавлен, юнит-тест есть.
- **P1-7** — `KcmInodesLow` с фильтром fstype, тест с tmpfs есть.
- Счётчики в манифесте сходятся: 68/8/100/9.

## P0-A. Манифест отстал от артефакта — слепок не идентифицирует то, что пойдёт на стенд

Коммит `f0c8371` (05:27) поправил `stand_kit/apply_required_config.sh`
(+21 строка: nginx `/ping`), но `manifest.json` (05:25) и `evidence/checksums.txt`
не обновлены:

- в манифесте `apply_required_config.sh`: `3b2cd966aa52…`, 8698 байт;
- фактически (git blob, LF): **`7aa52670d88b…`**, 9419 байт.
- `manifest.json` в checksums.txt тоже не совпадает с собой (естественно — он сам
  себя хеширует; но тогда его хеш должен считаться по предыдущей версии или
  не включаться в список).

Это прямо P0 из условий ChatGPT: «SHA-256 файлов гарантируют, что проверяется
именно развёрнутый артефакт». Сейчас по манифесту нельзя отличить версию до и
после фикса nginx-шага. **Правка:** пересобрать manifest.json + evidence/checksums.txt
и коммитить их вместе с любым изменением файлов (или добавить `git commit` SHA
в манифест и пересчитывать хеши в том же коммите).

## P1-A. `stand_kit/README.md`: для mon2 указан порт 9094 — это кластерный порт

В README: «Для mon2: `--dir /opt/kcm --am-target am-2:9094` (свой AM и своя федерация)».
По `answers.md` (п.(a)) 9094 — `--cluster.listen-address`, HTTP/API — **9093**.
`--am-target` подставляется в scrape job `alertmanager`; на 9094 `/metrics` нет →
`up{job="alertmanager"}==0`, `KcmAlertmanagerNoData`/`ClusterDegraded` будут врать,
а правила AM на mon2 не получат метрик. **Правка:** `--am-target am-2:9093`
(и проверить, что на mon2 HTTP реально 9093, а не другой проброшенный порт).

## P1-B. `KcmAlertmanagerClusterDegraded` на однoнодовом стенде будет гореть постоянно

`alertmanager_cluster_members < 2` — на стенде в `stand_kit/alertmanager.stand.yml`
и job `alertmanager` один узел (am-1:9093). Значит после выкладки на стенде
правило гарантированно warning через 10m; в `check_stand_after_deploy.sh`
это не оговорено как ожидаемое (скрипт смотрит только `alertmanager_cluster_members`
в разделе «AM здоров / кластер»). При приёмке 29.12 это либо ожидаемый шум, либо
второй AM. **Правка:** в README/VERIFICATION написать «на однoнодовом стенде
KcmAlertmanagerClusterDegraded — ожидаемое warning», а в check-скрипте считать это
GO с пометкой, иначе приёмка упрётся в «NO-GO».

## P1-C. `apply_required_config.sh`: reload AM жёстко на 127.0.0.1:9093 и `docker exec am-1`

Скрипт параметризован `--am-target`, но шаги 5b и reload зашиты на `am-1` и
`127.0.0.1:9093`. На mon2 при запуске с `--am-target am-2:9093` конфиг будет
проверен и перезагружен на am-1 (если контейнер виден) или упадёт. Для стенда
(один mon1) не блокер, но инструкция «запускать отдельно на mon2» не выполнялась бы.
**Правка:** либо честно написать «5b только на mon1», либо брать контейнер/порт
из `--am-target`/`--am-container`.

## P2 (не блокеры)

- `manifest.json`: `counts.rule_groups=7`, но `groups_total=8` — в README и
  контракте 8 групп (nodata даёт 2). Переименовать поле или считать иначе,
  чтобы не путать приёмку.
- `check_stand_after_deploy.sh` вызывает `python3` в heredoc; на mon1 он есть
  (используется и в других скриптах) — ок, просто отметить зависимость.
- `KcmDataStale` гаснет через ~15m после последнего сэмпла (lookback 5m + окно
  30m), т.е. при полном исчезновении ряда остаётся «дыра» до срабатывания
  `KcmNoData*` (30m). Это осознанная страховка, но в ALERTY.md стоит написать
  явно: «stale гаснет через 15m; дальше — KcmNoData\*».

## Вердикт раунда 2

Код правил и конфигов — **готов**: 68 правил, 100 проверок, 9 inhibit-пар,
обa alertmanager.yml валидны, скрипты синтаксически чисты; мои прошлые P0/P1
закрыты по существу. Перед выкладкой на стенд остаются два действия:
1) **P0-A** — пересобрать manifest.json/checksums (иначе проверяем не тот файл);
2) **P1-A** — исправить порт mon2 в README (иначе mon2-федерация получит
   мёртвый job alertmanager);
и решить P1-B (оговорить ожидаемый warning на однoнодовом стенде).
После этого — можно на стенд.
