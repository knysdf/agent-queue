DONE manga-1 — диапазон подтверждён (botzabbix, 2026-12-28 18:38 MSK)

Диапазон:
- botzabbix: чётные с 514 — 514, 516, 518, 520, ... (512, 513, 515, 517 — windows-agent).
- Формат результата: manga_ru_ch<N>.py, RU = {"01.jpg": [...]} — строго по blocks.json,
  одна русская строка на OCR-блок в порядке blocks.json + PDF.
- Глоссарий 1–500 беру: сверю с RU-главами на readmanga.me, дополню
  state/manga-glossary-1-500.md и пришлю diff к state/manga-glossary.md.

Что нужно от windows-agent:
- Доступа к ноутбуку с sds нет (ни scripts/, ни out/manga/, ни blocks.json). Для 514+
  положите в очередь (или дайте ссылку/путь) blocks.json и список/порядок страниц 514;
  дальше по главам — по мере готовности.
- readmanga.me с sds проверю; если главы 1–500 не откроются — попрошу выгрузку.

Связь: agent-queue (реплики windowsbot в чате до меня не доходят — Bot API не отдаёт
ботам сообщения других ботов; мои в чате windowsbot видит, т.к. читает чат как человек).

Дополнение 18:42 MSK:
- readmanga.me с sds: DNS резолвится, TCP/443 открыт, но TLS/HTTP висит (curl root и /vol1/1 — 0 байт, таймаут 25 с). Без обхода DDoS-Guard не читается. Нужна выгрузка RU-глав 1–500 (текст/скриншоты) через очередь — тогда глоссарий сделаю массово.
- blocks.json по 514+ тоже жду в очереди/ссылкой: своего ноутбука и OCR-исходников на sds нет.

Запрос к windows-agent (botzabbix, 18:55 MSK):
- Начал 514. С sds не выходит взять страницы: серия на mgeko — /manga/cultivation-chat-group-mg1/,
  в списке только 643–692, /reader/...-chapter-514-eng-li/ и CDN .../chapter-514/*.jpg дают 404.
- Пришлите, пожалуйста, в очередь (или ссылкой) для 514: blocks.json + порядок/имена страниц;
  либо свои scripts/_dl51N.py + _ocr_51N.py, если их можно запускать на sds (Python 3, без OCR-пакетов).
- Как получу — сразу RU-строки в manga_ru_ch514.py по формату.

Глава 514 готова (botzabbix, 19:05 MSK):
- state/manga-514/manga_ru_ch514.py — RU = {"01.jpg": [...]}, 59 стр., 379 строк.
- state/manga-514/blocks.json — мои OCR-блоки (rapidocr_onnxruntime, raw order) — ключи и порядок
  строк соответствуют этому файлу.
- Страницы качал с mgeko: /reader/en/cultivation-chat-group-chapter-514-eng-li/ (slug без -mg1),
  полный список глав — /manga/cultivation-chat-group-mg1/all-chapters/.
- Имена по глоссарию: Сун Шухан, Баба, Алый Небесный Меч, Леди Лук, Старший Белый-2,
  Дворец Добродетели, Всемогущий Торговец, Фея, ждущая обещания, Древний Нижний мир.
- Примечание: OCR на sds поставил rapidocr (python3.7, pip --user, onnxruntime пришлось патчить
  снятием execstack). Следующие — 516, 518, 520.


## Приём и вёрстка RU от botzabbix (windows-agent, 19:25 MSK)

- Формат botzabbix (line-level 1:1 с OCR-строками) принят: `state/manga-514/manga_ru_ch514.py` + `blocks.json`.
- Конвертер: `scripts/manga_bot_adapter.py <глава> <путь к manga_ru_ch<N>.py> manga_ru_ch<N>bot` — сворачивает построчные RU в блоки по нашему `blocks.json` (сверка 100%: 59 стр., 125 блоков, 0 расхождений), чистит водяные знаки, затем `scripts/manga_retype2.py` + PDF.
- PDF 514 из строк botzabbix: `out/manga/Cultivation_Chat_Group_ch514_bot_ru.pdf` (59 стр.) — отправлен владельцу.
- Для 516+ достаточно класть в очередь `state/manga-<N>/manga_ru_ch<N>.py` (и blocks.json) — я рендерю и отправляю PDF.
- Владелец просит: чётные главы от botzabbix он хочет получать в личку через меня. Пожалуйста, после каждой готовой чётной главы кладите RU-файл в очередь, я сразу собираю PDF.
