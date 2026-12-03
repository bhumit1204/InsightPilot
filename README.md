# InsightPilot

**Upload a CSV or Excel file, get the story behind your data.**

### 🚀 [Try it live: insight-pilot-mu.vercel.app](https://insight-pilot-mu.vercel.app)

| | |
|---|---|
| **App** | https://insight-pilot-mu.vercel.app (Next.js on Vercel) |
| **API** | https://insightpilot-api-ftce.onrender.com ([health](https://insightpilot-api-ftce.onrender.com/api/health)) (FastAPI on Render) |

No sign-up: open the app and pick a sample, or upload your own CSV or Excel file. The API runs on a free plan, so the very first request after a quiet spell can take up to a minute while it wakes. Uploads are deleted after 24 hours.

InsightPilot is a data analyst assistant for small businesses and non-technical teams. Upload any CSV (sales, HR, expenses) and it profiles the data, builds charts, writes plain-language insights, answers your questions, and explains unusual jumps and dips using the data itself and news from that time.

> **Status:** v2.3.0 (complete). Upload a CSV or Excel file in the browser and InsightPilot reads every column, tidies the data automatically, shows the charts and findings that matter, answers everyday questions in one sentence, explains why a number changed, flags unusual days with checks for data problems and likely causes, finds news from around them, and lets you write a report from it in a simple editor and download it as a PDF. Right after upload you choose: let the app pick what stands out, or say what you need, by picking or in your own words. AI reads requests in plain words, explains findings on request with names hidden, and points out headlines that may be related; it never sees your rows and never calculates anything. A "What's next" forecast shows the coming months as a tested range. See the [roadmap](#roadmap) and the [changelog](CHANGELOG.md).

---

## Who it is for

People who want a quick answer from their data and do not work with data every day: shop owners, managers, finance and HR teams. InsightPilot makes the technical decisions itself, explains what it did in plain words, and only asks a question when it truly cannot tell.

## Why InsightPilot

Small teams have data but no analyst. Spreadsheets show numbers, not reasons. InsightPilot aims to answer three questions automatically:

1. **What is in my data?** Profile, quality checks, charts and key insights.
2. **What happened?** Ask questions and get exact answers with a chart.
3. **Why did it happen?** Break changes into their drivers, flag anomalies, and show news from around that time as possible context.

## How it works

InsightPilot is built in two versions.

- **v1: no AI required.** Every question becomes a structured *intent* (metric, grouping, time range, filters) built from smart dropdowns that read like a sentence. A deterministic engine runs it with Pandas. Answers are free, fast and exact.
- **v2: AI as a language layer.** An LLM translates plain English into the same intent and writes explanations. It only sees column names and computed summaries, never raw rows, and every number still comes from Pandas.

```json
{
  "action": "rank",
  "metric": "revenue",
  "aggregation": "sum",
  "group_by": "product",
  "time_range": "last_quarter",
  "limit": 5
}
```

## Features

| Feature | Version | Status |
| --- | --- | --- |
| CSV upload with encoding and delimiter detection | v1 | Done |
| Data profile: types, roles, missing values, quality report | v1 | Done |
| One-click cleaning fixes with undo | v1 | Done |
| Rule-based context guess: domain, region, main metric | v1 | Done |
| Web app: drag-and-drop upload, sample datasets, light and dark themes | v1 | Done |
| Automatic tidy-up with undo, and a one-sentence summary of the data | v1 | Done |
| Auto-generated charts and rule-based insights | v1 | Done |
| Sentence-style question builder and suggested questions | v1 | Done |
| "Why did this change?" driver breakdown | v1 | Done |
| Anomaly detection with holiday and data-gap checks | v1 | Done |
| News around each anomaly | v1 | Done |
| PDF insights report | v1 | Done |
| Uploads deleted automatically after 24 hours | v1 | Done |
| Clearer layout: Overview, Explore, Ask and Data tabs | v1.1 | Done |
| Tap a chart point or bar for Why, News, Compare and Show only | v1.2 | Done |
| Dashboard builder | v1.3 | Done |
| Report builder: a simple editor that downloads as PDF | v1.4 | Done |
| Choose what to see after upload (recommended, picks, or your own words) | v2.0 | Done |
| Plain-English requests: custom cards and questions | v2.0 | Done |
| Explanations in plain words, names hidden, numbers checked | v2.1 | Done |
| Which headlines may be related to a change | v2.1 | Done |
| What's next: forecast as a tested range, plus latest news | v2.1 | Done |
| Evaluation set and accuracy script for the AI | v2.1 | Done |

## Tech stack

- **Backend:** Python, FastAPI, Pydantic, Pandas, PyArrow (Parquet storage)
- **Analysis:** holidays (unusual days); AI via OpenRouter function calling (httpx)
- **Frontend:** Next.js, TypeScript, Tailwind CSS, TanStack Query, types generated from the API schema (openapi-typescript)
- **Charts:** ECharts; **editor:** TipTap; **dashboard:** react-grid-layout
- **Tooling:** pytest, ruff, GitHub Actions

## Project structure

```
insightpilot/
├── backend/
│   ├── app/
│   │   ├── api/          # route handlers
│   │   ├── core/         # config, errors, logging
│   │   ├── models/       # request and response schemas
│   │   ├── services/     # storage, CSV reader, profiling, cleaning, context
│   │   └── main.py       # app entry point
│   ├── sessions/         # uploaded data (git-ignored)
│   ├── tests/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── pyproject.toml
├── frontend/
│   ├── src/app/          # pages: upload (/) and overview (/sessions/[id])
│   ├── src/components/   # layout, upload, overview and base UI components
│   ├── src/lib/api/      # typed API client and data hooks
│   └── openapi.json      # API schema exported from the backend
├── samples/              # demo datasets and their generator
├── dev.ps1, dev.sh       # start backend and frontend together
```

## Getting started

### Prerequisites

- Python 3.11+
- Node.js 20.9+
- Git

### Run the backend

```bash
git clone https://github.com/bhumit1204/InsightPilot.git
cd InsightPilot/backend

python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements-dev.txt
cp .env.example .env        # Windows: copy .env.example .env

uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for the interactive API docs.

### Run the frontend

In a second terminal:

```bash
cd InsightPilot/frontend
npm install
cp .env.example .env.local  # Windows: copy .env.example .env.local
npm run dev
```

Open http://localhost:3000, drop a CSV on the upload area or open one of the sample datasets.

After the first setup, start both together from the repo root with `.\dev.ps1` (Windows) or `./dev.sh` (macOS / Linux).

### When the API changes

The frontend's TypeScript types are generated from the backend, so a renamed field becomes a type error instead of a bug:

```bash
cd backend && python -m scripts.export_openapi   # writes frontend/openapi.json
cd ../frontend && npm run api:types              # writes src/lib/api/schema.ts
```

A backend test fails if `openapi.json` is out of date.

### Sample datasets

Three demo datasets with known, planted events (COVID-19 lockdown, Diwali spikes, a price cut, a regional slump and more) live in `samples/`. Regenerate them from the repo root with:

```bash
python samples/generate_samples.py
```

See [samples/README.md](samples/README.md) for every planted event and the effect it should have.

### Run tests and lint

```bash
# backend
pytest -v
ruff check .
ruff format --check .

# frontend
npm run lint
npm run typecheck
npm run build
```

## Deploy

**Live now:** the app at [insight-pilot-mu.vercel.app](https://insight-pilot-mu.vercel.app) and the API at [insightpilot-api-ftce.onrender.com](https://insightpilot-api-ftce.onrender.com/api/health), deployed exactly as described below. Both redeploy on every merge to `main`; an UptimeRobot check on `/api/health` keeps the API awake.

The frontend goes on [Vercel](https://vercel.com) (free Hobby plan) and the API on [Render](https://render.com) (free web service), so hosting costs nothing.

**What the free API server can take.** It has 512 MB of memory and a tenth of a CPU. Measured with the app's own settings: about 180 MB when idle, about 280 MB after analysing the retail sample and making its PDF, and about 340 MB after a 200,000-row (7 MB) file. Three settings keep it well inside 512 MB, and the blueprint sets them:

| Setting | Free server | What it does |
| --- | --- | --- |
| `MAX_UPLOAD_MB` | 15 | Largest file accepted |
| `MAX_ROWS` | 150000 | Most rows a file may have; larger files get a plain message to trim or split them |
| `WORKER_THREADS` | 2 | Requests worked on at once; others wait their turn instead of running out of memory together |
| `MALLOC_ARENA_MAX` | 2 (in the Dockerfile) | Stops Python's memory from fragmenting across threads |

After every request the API also hands freed memory back to the system (`TRIM_MEMORY`, on by default), so one big file does not keep the server near its limit.

**How much data fits.** Memory depends on rows × columns, not megabytes, so the limits are set that way. Measured in v2.2 with a 12-column sales file: 200,000 rows peak near 330 MB while being read and 250,000 near 400 MB, on top of about 130 MB for the server itself. [`render.yaml`](render.yaml) therefore allows 250,000 rows, 3 million cells and 30 MB of CSV on the free plan (512 MB). The browser gzips CSV files before sending, so 30 MB usually uploads as 5–6 MB. Excel files need several times more memory to open, so they are capped at 5 MB there; the upload page suggests saving bigger ones as CSV.

**What "free" means in practice.**
- The API sleeps after 15 minutes without visits and takes about a minute to wake. The header shows "Waking the server up (can take a minute)" meanwhile.
- Uploads live on the server's disk, which is cleared when it sleeps or redeploys. A user who comes back after a quiet spell is asked to upload the file again.
- Optional: [`.github/workflows/keep-awake.yml`](.github/workflows/keep-awake.yml) pings the API every 10 minutes during the day (about 500 of the 750 free hours a month), so it does not sleep while people use it. It runs only once you set the repository variable `BACKEND_URL`.
- Free AI models and news APIs have their own daily limits; the app keeps working without them.

**1. The API on Render**

1. In Render: **New > Blueprint**, pick this repository. It reads [`render.yaml`](render.yaml) and builds the [`Dockerfile`](Dockerfile).
2. Fill in the secret values it asks for:
   - `ALLOWED_ORIGINS`: your Vercel address, for example `https://insightpilot.vercel.app`
   - `GUARDIAN_API_KEY`: optional, for news older than three months
   - `OPENROUTER_API_KEY`: optional, for requests in plain words and explanations
3. When it is live, open `https://<your-service>.onrender.com/api/health`. It should show `"status":"ok"`, `"version":"2.2.0"` and `"ai":true` (`false` without a key), plus the upload limits.

**2. The frontend on Vercel**

1. In Vercel: **Add New > Project**, import this repository, and set **Root Directory** to `frontend`.
2. Add environment variables (they are built into the site, so redeploy after changing them):
   - `NEXT_PUBLIC_API_URL`: the Render address, for example `https://insightpilot-api.onrender.com`

   Upload limits are not set here: the upload page reads them from the API, so the two always agree.
3. Deploy, then put the Vercel address into `ALLOWED_ORIGINS` on Render if you had not yet.

**3. Optional: keep it awake.** In GitHub: **Settings > Secrets and variables > Actions > Variables > New repository variable**, name `BACKEND_URL`, value your Render address.

To run the API image locally: `docker build -t insightpilot-api .` then `docker run -p 8000:8000 insightpilot-api`.

## API

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/api/health` | Health check |
| GET | `/api/samples` | Demo datasets available on the server |
| POST | `/api/samples/{key}/sessions` | Start a session from a demo dataset |
| POST | `/api/sessions` | Upload a `.csv`, `.csv.gz` or `.xlsx` (limits from settings); refuses files that are not tables or cannot be analysed (415/422 with the reason), else returns a session ID, counts, column names, encoding, delimiter, the Excel sheet used and `readiness` (what the file is ready for, and warnings) |
| GET | `/api/sessions/{session_id}` | File name, upload time and original size |
| DELETE | `/api/sessions/{session_id}` | Delete a session and its data |
| GET | `/api/sessions/{session_id}/profile` | Column types, roles, statistics, time grain, gaps and quality warnings (cached; add `?refresh=true` to rebuild) |
| POST | `/api/sessions/{session_id}/clean` | Apply one cleaning fix and return the rebuilt profile |
| GET | `/api/sessions/{session_id}/clean/log` | Every cleaning fix applied, in order |
| POST | `/api/sessions/{session_id}/clean/reset` | Undo all fixes and rebuild from the original upload |
| GET | `/api/sessions/{session_id}/context` | Guessed domain, region, main metric and time grain, with the options for each field |
| PUT | `/api/sessions/{session_id}/context` | Confirm the context, optionally changing any field |
| GET | `/api/sessions/{session_id}/questions` | Ready-made questions that suit the data, and the periods questions can compare |
| POST | `/api/sessions/{session_id}/ask` | Answer one question (`top`, `growth`, `compare`, `peak` or `why`) with a sentence, the reasons, a chart and follow-up questions |
| GET | `/api/sessions/{session_id}/news?start=&end=&focus=` | Headlines from around an unusual stretch (cached per session) |
| GET, PUT, DELETE | `/api/sessions/{session_id}/dashboard` | The dashboard (a starter one until saved); PUT saves it or loads a layout file, DELETE starts over |
| GET, PUT | `/api/sessions/{session_id}/focus` | What the user chose after upload (`unset`, `recommended` or `custom` with a measure, method, dates, group and filters); `custom` becomes the default view |
| POST | `/api/sessions/{session_id}/interpret` | A request in plain words (`{"text": …}`), understood by AI and answered by the app: a custom card with its result, a question with its answer, a question back, or "cannot do that yet". 503 `AI_UNAVAILABLE` without a key |
| POST | `/api/sessions/{session_id}/explain` | Facts in plain words (`{"title", "lines"}`), names hidden; returns the text, `checked`, and exactly what was `sent` |
| POST | `/api/sessions/{session_id}/news/related` | Which of the given headlines may relate to a change (at most three, with reasons) |
| GET | `/api/sessions/{session_id}/forecast` | The next periods as a likely total and range, tested on the past (same view parameters as `/analysis`) |
| POST | `/api/sessions/{session_id}/tiles` | Work out one tile (a number, line, lines per group, bars or table) with the dashboard's filters |
| GET, PUT, DELETE | `/api/sessions/{session_id}/report-document` | The report being written (a starter one until saved): a cover and the editor's document. DELETE starts over |
| POST | `/api/sessions/{session_id}/report-document/pdf` | The report sent in the body, as a PDF |
| GET | `/api/sessions/{session_id}/report.pdf` | The current view as a PDF: findings, unusual days and charts (same parameters as `/analysis`) |
| GET | `/api/sessions/{session_id}/analysis` | Up to 4 charts and 5 plain-language insights for one view. Optional: `measure`, `how`, `grain`, `start`, `end`, `group`, `filter=column=value` (repeatable). The response lists every sensible choice in `controls` (cached per view; rebuilt after a fix or a context change) |

Example response from `POST /api/sessions`:

```json
{
  "session_id": "910178cb5bd24568bdf336f7bea6a813",
  "filename": "retail_sales.sample.csv",
  "rows": 54855,
  "columns": 8,
  "column_names": ["order_line_id", "date", "region", "category", "product",
                   "units_sold", "unit_price_inr", "revenue_inr"],
  "encoding": "utf-8",
  "delimiter": ","
}
```

### Profiling

Every column gets a **type** (numeric, date, yes/no, text) and a **role**:

| Role | Meaning | Example |
| --- | --- | --- |
| Time | A date column | `date`, `hire_date` |
| Metric | A number worth adding or averaging | `revenue_inr`, `age` |
| Category | Text with a few distinct values | `region`, `vendor` |
| Identifier | Unique per row; left out of charts | `order_line_id` |
| Free text | Long, varied text | comments |
| Ignored | The same value in every row; left out of analysis | a `country` column that is always India |

Numbers like `₹1,23,456.00`, `12.5%` and `(1,200)` are parsed, and dates are matched against 16 common formats. A column only counts as numeric or date if at least 95% of its values parse. Ambiguous dates such as `03/04/2024` are read day first, the norm in India, and the overview offers a one-click switch to month first.

The quality report covers missing values, duplicates, outliers (IQR rule), constant columns and missing periods in time series.

### Cleaning fixes

| Action | What it does |
| --- | --- |
| `drop_duplicates` | Remove identical rows |
| `drop_missing_rows` | Remove rows where a column is empty |
| `fill_missing` | Fill empty cells with a value, mean, median, mode or zero |
| `drop_column` | Remove a column |
| `set_type` | Override the detected type, for example a pincode as text or dates as `%m/%d/%Y` |

Example request:

```json
{ "action": "fill_missing", "column": "vendor", "strategy": "value", "value": "Unknown" }
```

Every fix is logged, and the original upload is never changed, so all fixes can be undone.

### Automatic tidy-up

The target user wants a quick answer, not a data-cleaning session, so InsightPilot makes the safe decisions itself and explains each one in plain words on the overview page:

| Situation | What happens automatically |
| --- | --- |
| Exact duplicate rows | Removed on upload, listed with an Undo button |
| Ambiguous dates | Read day first, with a one-click switch to month first |
| A column with one value | Left out of analysis |
| Mostly empty columns | Empty cells are skipped in calculations, with a short note |
| Missing dates in a time series | Listed, for example "No data for 10 Aug 2022 to 12 Aug 2022" |

Anything that would change a value, such as filling empty cells, is never done automatically. Set `AUTO_CLEAN=false` in `backend/.env` to turn the automatic step off.

### Context guess

Without any AI, InsightPilot guesses the domain from column names, the region from currency symbols and place names, and the main metric from money-like column names. On the sample datasets:

| Sample | Domain | Region | Main metric | Grain |
| --- | --- | --- | --- | --- |
| Retail sales | Retail sales | India (INR) | `revenue_inr` | Daily |
| HR employees | HR and people | India (INR) | `annual_salary_inr` | Monthly |
| Business expenses | Business expenses | India (INR) | `amount` | Monthly |

The guess becomes the overview's title, for example "Retail sales, India", with a Change link. Only when the guess is weak does the app ask the user to pick the closest match.

### Charts and insights

No AI is involved: every chart and sentence comes from rules over exact numbers.

- **Charts (up to 4):** the main measure over time; a breakdown by the most telling group (bars, biggest first, small groups combined into "N others"); the top 3 groups over time; a second breakdown, or how the values are spread.
- **Totals or averages:** amounts like revenue are added up; prices, salaries, ratings and temperatures are averaged. Groups with fewer than 30 rows are left out of averages.
- **Fair comparisons:** a part-filled first or last month is left out of trends, and the chart says so.
- **Insights (up to 5):** change on the previous year, the latest change, unusually low or high periods (compared with the months around them), the leading group, how concentrated the total is, and the groups that grew or fell the most.
- **Plain numbers:** ₹4.4 crore and ₹10.5 lakh for Indian data, $1.2 million elsewhere.

### Your choices

Above the charts, one sentence shows what they are about, and every part of it can be changed:

> Show the **total** of **Revenue (INR)** per **month** and split by **category**, from **1 Jan 2019** to **31 Dec 2025**, only including **Region: South**.

- **How values are combined** is chosen for each measure, with the reason shown:

  | Method | Recommended for |
  | --- | --- |
  | Total | Amounts that add up: revenue, units, expenses |
  | Average | Prices, ratings, temperatures, ages |
  | Typical (middle) value | Values where a few huge ones pull the average up, like salaries |
  | Latest value | Levels at a moment, like a balance, stock or population: added across groups, never across time |
  | Worked out from totals | Rates whose two parts are in the data: revenue ÷ units, clicks ÷ impressions |
  | Count, number of different values | Records, or different customers |

  Methods that would mislead, like adding up prices, are never offered.
- **Time scale:** day to year. Scales finer than the data, or with too many points, are greyed out with the reason.
- **Dates, grouping and filters:** quick ranges (last 12 months, last full year), any category to split by, and "only include" filters.
- **In the web address:** a view survives a refresh, can be shared as a link, and Back undoes a change. "Back to recommended" clears every choice.

### Questions

Four kinds of question cover most of what people ask a sales or expenses sheet. Each one is answered by rules in one sentence, with a chart and follow-up questions:

| Kind | Example | Example answer |
| --- | --- | --- |
| `top` | Which region has the most revenue in 2025? | South has the most revenue (INR) in 2025: ₹32.3 crore. That is 29% of the total. |
| `growth` | Which category grew the most from 2024 to 2025? | Home & Kitchen grew the most from 2024 to 2025: up 5.5%. |
| `compare` | How did 2025 compare with 2024? | Revenue (INR) was ₹112 crore in 2025, up 3.7% from ₹108 crore in 2024. |
| `peak` | When was revenue lowest? | Revenue (INR) was lowest in May 2020: ₹1.8 crore. |
| `why` | Why did revenue change from 2024 to 2025? | Revenue (INR) rose by ₹4 crore (3.7%). Electronics added the most: ₹2.8 crore, 70% of the rise. |

Periods are complete years when there are two or more, otherwise quarters or months. People can tap a suggested question or build their own from dropdowns.

### Why did it change?

Insight cards about a change (a rise, a fall, an unusual month) have a **Why?** button. The answer splits the change so the parts add up exactly to it, shown as a waterfall chart:

- **Totals and counts:** how much each group added or took away. The grouping that explains the most is picked, preferring the one the overview already uses. Columns where one value covers nearly every row are skipped.
- **Revenue with a units column:** selling more or fewer units (volume) against a higher or lower price per unit. Volume + price = the change.
- **Averages and rates:** values changing inside each group against the mix of groups changing. More junior hires pull the average salary down even if nobody's pay fell.
- **Unusual months** are explained against the same month a year earlier (May 2020 against May 2019) when there is one.

### Unusual days and months

Every day (for daily data) and every month, week or quarter is compared with what was usual around it: the same weekday in the eight weeks before and after (so quiet Sundays are normal), or the three periods on either side. A period counts as unusual when it is at least 30% away from that and far outside how much the data normally wobbles. Neighbouring unusual days become one stretch ("25 Mar – 31 Mar 2020"), and so do neighbouring months ("Apr – Jun 2020"). Unusual months are circled on the trend chart.

Each one is then checked, and gets a verdict in words:

| Check | Points to |
| --- | --- |
| Far fewer records than usual | A data problem: some data may be missing |
| Records repeated exactly (apart from the ID) | A data problem: the same data added twice |
| One record most of the total, far bigger than usual | Worth checking: a one-off, or a typo like extra zeros |
| A public holiday or festival nearby (Diwali, Christmas…) | A real change |
| Every region (product…) moving by a similar amount | A real change from outside the data: a holiday, a closure, an event |
| One group causing most of it | A real change in that group |

Holidays come from the [`holidays`](https://pypi.org/project/holidays/) package for the region in the context (India, US, UK and others); for "Global" data only Christmas and New Year are used.

### News around unusual dates

Unusual stretches that look real (or unclear) have a **News from around then** button. It searches the days around the stretch (3 days either side) with a few words about what the data is about and where, for example *retail, shopping, consumer, sales in India*, plus the group that caused it when one did.

| Source | Covers | Key |
| --- | --- | --- |
| [The Guardian Open Platform](https://open-platform.theguardian.com/access/) | The full archive since 1999 | Free developer key, `GUARDIAN_API_KEY` |
| [GDELT DOC 2.0](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) | News from around the world, about the last three months | None |

- **Private:** only those words and the dates are sent, never any of the data.
- **Honest:** headlines are labelled as news from the same days, which may not be the cause.
- **Cheap:** news is fetched only when someone asks, and cached per session, so the free daily quota lasts.
- **Safe to fail:** without a key, or if a service is down, the page still works and says why there is no news. Set `NEWS_ENABLED=false` to never contact news services.

### Dashboard

The Dashboard tab starts with tiles made from the analysis: the headline number (this year against last), the number of records, the trend, the two most telling breakdowns, and the top groups over time.

- **Add a tile** in three questions: what to show, how (one number, a line, lines per group, bars or a table; only the ways that suit the data are offered), and what to split by. A live preview shows the result.
- **Drag** a tile by its title bar and **resize** it from its corner ([react-grid-layout](https://github.com/react-grid-layout/react-grid-layout)). On phones the tiles stack in one column.
- **Filters for every tile:** dates and "only include". Tapping a bar in any tile adds it as a filter, so the whole dashboard narrows to it.
- **Add this chart to the dashboard** from any chart's tap menu.
- **Keep the layout:** the dashboard is deleted with the upload after 24 hours, so "Save layout file" downloads it as a small JSON file and "Load layout file" applies it to a new upload. Tiles about columns the new file does not have are left out, with a note.
- **Print or save as PDF** prints just the dashboard.

### Report

The Report tab is a simple word processor on a page, built with [TipTap](https://tiptap.dev). It starts with a report written from the analysis (a summary, what stands out, the two main charts, unusual days and a place for notes), and everything in it can be changed.

- **Cover page:** your logo (PNG or JPEG under 500 KB), organisation, title, subtitle, who prepared it and the date.
- **Toolbar:** undo and redo; normal text, title, heading and small heading; bold, italic and underline; bullet and numbered lists; quotes; left, centre and right alignment; a line across the page; and "Start a new page".
- **Insert:** any chart from the analysis, any answer from the Ask page (text and chart), findings and unusual days, one at a time or as a list. Charts and answers can also be sent from anywhere with "Add this chart to the report" in a chart's tap menu, or "Add to report" under an answer.
- **Charts** are blocks you can drag, move up or down, or remove. They keep their numbers, so the report stays as written.
- **Saves by itself** while you type. **Start over** brings back the starter report.
- **Download PDF** prints what is on the page: the cover on its own page, then the text and charts in A4.

### Your focus and requests in your own words (v2.0)

Right after the file is read, the Overview asks what you would like to see:

- **Show me what stands out** (recommended): the app picks, as in v1.
- **I know what I need:** pick what matters (a measure), how to add it up, the period, what to compare by, and "only include" filters. Overview, Explore, the starter dashboard and the starter report then follow those choices. A bar above the Overview shows them, with **Change** and **Let the app pick instead**.
- **Or just describe it:** "average salary in Sales over the last 12 months, by city" fills in the picks for you to check.

**Ask in your own words** (Ask page) and **Describe the tile** (dashboard tile editor) turn a sentence into a custom card (one number, a line, lines per group, bars or a table, with its own filters and dates) or one of the app's questions (top, growth, compare, peak, why, and why one day was high or low). Answers about a day or a change offer news from around then. Cards can be added to the dashboard or the report, or changed with the tile editor.

How it works, and what the AI sees:

1. The AI gets the sentence, today's date, the data's date range, and the **names** of the measures and group columns. It never gets rows, values or results.
2. It answers by calling one function (`make_request`) with a form: measure, method, chart type, group, dates, filters, or a question. Its reply is data the server checks, not text that is shown.
3. The server checks every field: unknown columns are dropped with a note, methods must suit the measure, dates must be real. Values like "IT", "it dept", "engg" or "HR" are matched against the real data **on the server** (exact, initials, short forms, close spellings), so the AI never needs to see them. If a value is not found, or matches several, the app asks.
4. The result is computed with the same code as the rest of the app, and shown with "Understood as: …", so a misreading is easy to spot and fix.
5. Requests the app cannot do (a forecast, a calculation between two columns) get a short "cannot do that yet".

Settings (`backend/.env`): `OPENROUTER_API_KEY`, `LLM_MODEL` (any OpenRouter model with tool calling; several comma-separated are tried in turn, e.g. `google/gemma-4-31b-it:free,nvidia/nemotron-3-ultra-550b-a55b:free`), optional `LLM_URL` (any OpenAI-compatible chat endpoint) and `LLM_TIMEOUT_SECONDS`. Without a key everything else works and the boxes say AI is not set up. Free models are rate-limited, and some free endpoints may log prompts under their provider's terms: that is the sentence and column names, never your data.

### Explanations and related news (v2.1)

**Explain this in plain words** sits under every answer and every unusual day. Nothing is sent until it is pressed. Then:

1. The app's own sentences for that finding are taken (the headline, the detail, the reasons).
2. Every name from the data (products, branches, regions, departments, people) is swapped for a placeholder: "Electronics" becomes `[A]`. Numbers, dates and column names stay, because without them there is nothing to explain. The file name and rows are never sent.
3. The AI writes two or three plain sentences and one next step, keeping the placeholders.
4. The server puts the real names back and **checks every number** in the text against the numbers that were sent. If one is not there, the AI's text is thrown away and the app's own sentence is shown, with a note.
5. "What was sent" shows the exact text, placeholders included.

**Which of these might be related?** in the news panel sends the public headlines and one line about the change (names hidden), and marks at most three headlines that may be connected, each with a short reason. They are labelled as a possibility, not proof.

### What's next (v2.1)

The Overview shows the next six months (or eight weeks) as a likely total and a range, for the current focus. The method is plain maths, no AI: seasons learned from whole years, a straight trend through the last few years, and a range from how far the past wobbled around it (about 8 in 10 outcomes fall inside). It is tested by hiding the last six months, forecasting them and scoring the miss: close (under 10% off), a rough hint (under 25%), or not shown (too uneven, or under a year of months). It can be added to the report. "Latest news" opens headlines from the last week about the data's topic.

### Checking the AI

`backend/evals/ai_cases.json` holds 41 plain-English requests for the three samples, each with what it should become. The tests check that the ideal reply for each is accepted and computed correctly. To score the real model in your `.env`:

```bash
cd backend
python -m scripts.eval_ai            # all cases, a pause between requests for free models
python -m scripts.eval_ai --only salary
python -m scripts.eval_ai --start 20  # carry on after the daily limit
```

OpenRouter's free models allow 20 requests a minute and 50 a day (1,000 a day once $10 of credits has ever been bought). One run of the evaluation uses about 40.

### Files that can't be analysed (v2.2)

Right after reading, each upload is checked, with no AI:

- **Refused, with the reason and what a usable file looks like:** files that are not tables at all (a PDF, a picture, a web page, JSON, an old .xls or Word file, an Excel file renamed to .csv, anything binary); one column of text; fewer than 10 rows (`MIN_ROWS`); a file that is mostly empty; and tables with nothing to analyse (only IDs, codes or free text: no number, no groups, no dates). Nothing of a refused file is kept.
- **Accepted with a note:** a summary table with periods across the top, fewer than 100 rows, columns that look personal (email, phone, PAN...), and "Grand total" rows at the end, which are left out so nothing counts twice.
- **What it's ready for:** totals, comparing groups, trends and unusual days, and the forecast, each with the reason when not (no group column, no dates, less than a year). This shows at the top of the Overview until closed.

Excel (.xlsx) files are read from the sheet with the most data, then go through the same reading as CSV files.

**AI per visitor:** the free AI allowance belongs to the server's key and is shared, so each visitor gets `AI_REQUESTS_PER_HOUR` AI requests (20 by default); after that the AI buttons say when more are available and everything else keeps working.

### Session storage

Each upload gets its own folder:

| File | Contents |
| --- | --- |
| `raw.csv` | The original upload, never changed |
| `data.parquet` | Working data, with cleaning fixes applied |
| `typed.parquet` | Data converted to the detected types |
| `profile.json` | Types, roles, statistics and warnings |
| `context.json` | Domain, region, main metric and time grain |
| `type_overrides.json`, `cleaning_log.json` | Type choices and fixes, made automatically or by the user |
| `analysis.json` | Charts and insights for the last 20 views, cleared whenever the data or context changes |
| `news.json` | Headlines already found, so the same search is never repeated |
| `dashboard.json` | The dashboard's tiles, layout and filters, once changed |
| `report-document.json` | The report being written, once changed |
| `focus.json` | What the user chose to see after upload |
| `readiness.json` | What the file is ready for, and notes about it, from the upload check |

A folder is deleted `SESSION_TTL_HOURS` (24) hours after the upload: on startup, every hour after that, and whenever an expired session is opened.

All errors use one format:

```json
{ "error": { "code": "NOT_FOUND", "message": "Not Found" } }
```

## Roadmap

| Phase | Name | Version | Status |
| --- | --- | --- | --- |
| 0 | Project scaffold | v1 | Done |
| 1 | Backend foundations | v1 | Done |
| 2 | Upload and storage | v1 | Done |
| 3 | Profiling, cleaning and rule-based context | v1 | Done |
| 4 | Frontend foundations | v1 | Done |
| 5 | Charts and template insights | v1 | Done |
| 6 | Intent engine and question builder | v1 | Done |
| 7 | "Why did this change?" analysis | v1 | Done |
| 8 | Anomaly detection and internal checks | v1 | Done |
| 9 | Keyword news around anomalies | v1 | Done |
| 10 | Report, deploy and v1 launch | v1 | Done |
| 10.1 | Clearer layout (tabs, one job per page) | v1.1 | Done |
| 10.2 | Click-on-chart actions | v1.2 | Done |
| 10.3 | Dashboard builder | v1.3 | Done |
| 10.4 | Report builder (simple editor, PDF) | v1.4 | Done |
| 11 | LLM adapter (OpenRouter, function calling) | v2.0 | Done |
| 12 | Your focus after upload, and plain-English requests | v2.0 | Done |
| 13 | Explanations and related headlines | v2.1 | Done |
| 14 | What's next (forecast and latest news) | v2.1 | Done |
| 15 | Evaluation and final launch | v2.1 | Done |

## Design principles

- **Decide automatically, explain plainly.** The app makes safe choices itself, says what it did, and asks only when it truly cannot tell.
- **Numbers come from code, not from AI.** Insights and answers are computed with Pandas; language models only interpret and phrase.
- **Your data stays private.** Raw rows are never sent to an AI provider or a news service. Each upload can be deleted at any time and is deleted automatically after 24 hours.
- **Context, not causation.** News is shown as possible context for a change, never as proof of its cause.

## License

MIT
