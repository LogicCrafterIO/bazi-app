# 八字命理分析 Web App (BaZi)

A web application that computes a person's BaZi (八字 / Four Pillars) chart from
their date of birth, birth time, and birth location, then uses an LLM to provide
in-depth life analysis — personality, career, wealth, relationships, health,
luck periods (大运), yearly fortune, and answers to any question.

## Accuracy

- **True Solar Time (真太阳时):** the civil clock time is corrected for the
  birth longitude and the Equation of Time, so the day/hour pillars reflect the
  apparent solar time at the birth location.
- **Solar terms (节气):** the year and month pillars are derived from the
  astronomical solar terms (立春 and the 12 "节" terms) using the 寿星天文历
  (`sxtwl`) library, which is accurate to the minute.
- **Day/hour pillars:** the continuous 60-day cycle and the 时辰 (2-hour period)
  are computed from the true solar time, including the 子时 (23:00) day boundary.

## Setup

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

## Run

```bash
export OLLAMA_API_KEY="your-key"
./run.sh
```

Or run directly:

```bash
OLLAMA_API_KEY="your-key" ./venv/bin/python -m bazi_app.app
```

Open http://localhost:5000

### Environment variables

| Variable          | Default                  | Description                          |
|-------------------|--------------------------|--------------------------------------|
| `OLLAMA_BASE_URL` | `https://ollama.com/v1`  | OpenAI-compatible LLM endpoint       |
| `OLLAMA_API_KEY`  | *(empty)*                | API key for the endpoint             |
| `OLLAMA_MODEL`    | `glm-5.3-flash`          | Model used for analysis              |
| `OLLAMA_REASONING_EFFORT` | `low`            | Disables the model's reasoning pass (prevents empty answers) |
| `PORT`            | `5000`                   | Web server port                      |

## City lookup

Enter a city (for example, `Kuala Lumpur, Malaysia`, `Sydney, Australia`, or
`北京, China`) and click **Locate**. The app uses the bundled
[GeoNames cities15000 dataset](https://www.geonames.org/export/) instead of an
external geocoding service. Location data is provided by GeoNames under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It covers major cities worldwide and supports many
alternate and local names. If names match multiple cities, the lookup prefers
an exact city name, then the most populous match. Include the country to narrow
the search and check the displayed match before computing a chart. For smaller
places not in the dataset, enter longitude and UTC offset manually.

The app uses the birth date and time to determine the city's UTC offset,
including daylight saving where applicable. Editing the location coordinates
or UTC offset manually disables automatic timezone calculation for that form.

If updating an existing local installation, rerun
`./venv/bin/pip install -r requirements.txt` before restarting.

## API

- `POST /api/bazi` — compute a chart. Body: `year, month, day, [hour, minute,]
  longitude, utc_offset, gender`. `hour`/`minute` are optional — if omitted the
  hour pillar is marked unknown and excluded from the analysis.
- `POST /api/compatibility` — compute two charts and a rule-based romantic
  compatibility score (六合 / 三合 / 相冲 + day-master relationship). Body:
  `{ a: {...}, b: {...} }` (each with the same fields as `/api/bazi`).
- `POST /api/analyze` — streaming LLM analysis of one chart. Body: `{ chart, question }`.
- `POST /api/analyze_compatibility` — streaming LLM romantic compatibility
  reading. Body: `{ a, b, compatibility }`.
- `POST /api/geocode` — resolve a `city` (optionally `City, Country`) to coordinates
  and timezone. Pass `local_datetime` as an ISO 8601 birth date/time without a
  UTC offset to get the offset at birth; otherwise the current offset is returned.

## Project layout

```
bazi_app/
  app.py        Flask routes
  bazi.py       Four-pillars engine + luck periods
  solar.py      True solar time calculation
  llm.py        LLM client
  templates/    index.html
  static/       style.css, app.js
```

## Disclaimer

BaZi is a traditional cultural reference. It is provided for entertainment and
self-understanding only and is not a basis for any life decision.
