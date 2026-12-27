# Russian localisation of the NYX app: QA report (2026-12-13)

Scope: `web/` only (606 UI strings). The marketing site is not touched. Source: English `web/src/messages/en.json`; Russian translated directly from it.
Translator and reviewer: Claude (builder-9). No native-speaker or client review has happened yet.

## Brief

| Field | Value |
| --- | --- |
| Client / product | NYX, evidence-first attack surface analysis workspace (`PRODUCT.md`) |
| Audience | The team running scans and judging how well NYX works; Russian is more comfortable for them than English |
| Languages | EN (default), RU. LV later |
| Site / market | The app is behind sign-in and `noindex`. No public pages in scope |
| Do not translate | Scan data: finding titles and descriptions, CVE/CWE, plugin names, raw evidence, authorisation notes, custom profile names |

## A. Industry terminology

Attack surface management vocabulary in Russian is settled for «актив», «поверхность атаки», «инвентаризация», «ложное срабатывание», «уязвимость». There is no single settled word for "finding" or "scope" in product UI. No Latvia-specific Russian usage was found.

## B. Competitor / reference pages

Fetched 2026-12-13, word counts of the page text. These are marketing and review pages, not product interfaces.

| Page | Observed |
| --- | --- |
| https://www.group-ib.com/ru/products/attack-surface-management/ | актив 41, поверхность атаки 22, уязвимост- 12 |
| https://www.f6.ru/products/attack-surface-management/ | актив 24, уязвимост- 15, доказательств- 4 |
| https://bi.zone/catalog/products/easm/ | уязвимост- 113, актив 47 |
| https://www.anti-malware.ru/analytics/Market_Analysis/EASM-2026 | актив 84, уязвимост- 66, находк- 4, ложн- срабатыв- 10 |
| https://www.anti-malware.ru/reviews/DeteAct-EASM-v1 | уязвимост- 45, актив 40 |
| https://kod.ru/attack-surface-management-zabytye-aktivy/amp | актив 15, находк- 1, скоуп 1 |
| https://www.trendmicro.com/ru_ru/what-is/attack-surface/attack-surface-management.html | поверхность атаки 19, актив 12 |

Unavailable: securitylab.ru review (401). No Latvian provider with a Russian-language ASM page was found.

## C. Glossary

[glossary.md](glossary.md)

## D. SEO, search intent, AI search, E-E-A-T

N/A: every screen is an authenticated application with `robots: noindex, nofollow`. There is no search demand to target and nothing to index.

## E. Issues

Found in this QA pass and fixed:

- «Простой» for Idle read as downtime; now «Ожидание».
- «Остановлено на {count} целях» and «после {count} событий» broke for 1; reworded so no noun depends on the number.
- «строку, в которой они сообщены» was ungrammatical.
- «Сообщить нечего», «Коротко», «Почему (по желанию)», «неверно», «{plugins} — отключён» (agreement) reworded.
- Layout on RU: register heading ran to the screen edge, phone tab labels collided, sidebar label was cut, quick-scan field was squeezed.
- Cyrillic had no self-hosted font (PR #75 shipped Latin only); added Inter Cyrillic.
- English left on screen: breadcrumbs for evidence/audit/report, command list label, target types, built-in profile descriptions, one Close button.

`SOURCE ISSUE — NEEDS CHECK` (English not changed):

- Sign-in: "Terms" and "Privacy Policy" both link to `/legal#privacy`. Proposed: give Terms its own anchor.
- Sign-in says "Scan only what you own", while the consent text allows authorised targets. Proposed: "Scan only what you are allowed to".
- ~~Breadcrumb "Evidence" links to `/app/evidence`, which has no page (404).~~ Fixed: evidence sits under its scan's Evidence tab.

English changes made on purpose: "Foto:" became "Photo:"; times and sizes now come from `Intl` ("45 min. ago", "Oct 11"); tab titles are sentence case.

## F. Final translation

`web/src/messages/ru.json`.

## Second pass (Master stage 13)

| Check | Result |
| --- | --- |
| Meaning, grammar, style | All 606 EN/RU pairs read side by side; fixes above |
| Terminology | Glossary; automated test for rejected variants |
| Locale | Dates, numbers, units via `Intl`; Russian plural forms (one/few/many/other), tested |
| SEO, intent, AI search, E-E-A-T | N/A, see D |
| UI fit | Every screen walked at 1440 px and three at 390 px against a mock API |
| Technical | Placeholders and tags match (tested); every key used in code exists (tested) |
| Cross-language | Same key set both ways (tested) |

## Not translated (backlog)

The API answers in English. `web/src/lib/api/messages.ts` translates the sentences it knows; these stay as written:

- FastAPI/Pydantic validation messages (422 `detail[].msg`).
- Plugin stderr and runner error text in `run.error`, and the `{detail}` of a plugin config error.
- Plugin descriptions and config option names from manifests; plugin `produces` and `network` values.

A lasting fix is error codes from the API.

## Adding Latvian

1. `web/src/messages/lv.json`, plus `"lv"` in `locales` and `localeNames` (`web/src/i18n/config.ts`). The tests then require every key.
2. Fonts: Latvian letters (ā, č, ē, ģ, š, ž) need the `latin-ext` subset, which is not shipped yet.
3. Plural forms differ (zero/one/other); extend the plural test.

## Open

- Native-speaker review.
- JetBrains Mono has no Cyrillic file here, so Russian words in monospace lines use the system font.
