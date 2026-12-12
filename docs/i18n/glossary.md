# NYX interface glossary (EN, RU)

One concept, one word. `web/src/i18n/messages.test.ts` fails on the rejected variants. Add an `LV` column here before adding Latvian.

| EN | RU (primary) | Acceptable | Rejected | Reason / context |
| --- | --- | --- | --- | --- |
| finding | находка | «проблема» in running sentences where EN says "issue" | уязвимость, сработка | A finding can be informational or an unverified inference, so it is not always a vulnerability. Vendors mostly write «уязвимости»/«проблемы»; «находка» is the less common, deliberate choice (see the QA report). |
| scan | сканирование | «Сканы» only as the phone bottom-bar label | скан in sentences | The full word does not fit a 390 px tab bar. |
| scan profile | профиль сканирования | профиль, where context is clear | скан-профиль | |
| scope | область сканирования | список целей, for the user-facing target list | скоуп | |
| target | цель | | таргет | |
| asset | актив | | ассет | Used by F6, BI.ZONE, Group-IB. |
| evidence | доказательства (one item: доказательство) | | свидетельства, улики | Stored raw plugin output with a hash. |
| raw output / raw event | исходный вывод / исходное событие | | сырой | |
| severity | критичность | | серьёзность | Levels: критическая, высокая, средняя, низкая, инфо. |
| false positive | ложное срабатывание | | фолс | |
| accepted risk | принятый риск | | | |
| review (of a finding) | разбор | | ревью | |
| run (plugin run) | запуск | | прогон | |
| plugin | плагин | инструмент, where EN says "tool" | | |
| passive / active scanning | пассивное / активное сканирование | | | |
| attack surface | поверхность атаки | | | Used by Trend Micro, Group-IB, F6. |
| workspace | рабочее пространство | | воркспейс | |
| endpoint | эндпоинт | | | |

Kept as written in every language: NYX, SHA-256, CVE, CWE, URL, IP, CPU, plugin and theme names, finding titles, raw evidence.
