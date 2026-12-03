# Changelog

All notable changes to InsightPilot. Versions follow the phases in the [roadmap](README.md#roadmap).

## 2.3.0: Sharper answers

- **Fixed: a confident wrong answer.** "Which region had the lowest revenue growth in 2024?" came back as "Electronics grew the most from 2023 to 2024". The request's own words now win over a careless AI reply: the group it names, "lowest" or "highest", growth, and the years ("in 2024" means 2024 against 2023). The question is in the AI test set.
- **"Understood as" for questions too:** an answer to a request in your own words shows your words and how the app read them.
- **What stands out tells the big stories:** the biggest unusual stretch (the 2020 lockdown), months that run high year after year (the festive season), and a group that fell behind all the others, with where inside it the drop came from (West, mostly Electronics). A small step from one month to the next no longer takes a place.
- **Reports say "so what":** a "What to do next" section with plain suggestions from the findings (plan for shocks, get ready for the season, protect the biggest line, look into the laggard, budget on the careful side of the forecast), worded for costs where the measure is spending. The summary now says the headline.
- **News stays on topic:** for a country, its own news is searched first (the Guardian's country section), more topic words are used, and stories that say the topic or the place in their headline or summary come first.
- Examples in the question boxes come from the file's own columns; opening a sample says what is happening, and that the free server may be waking up; the row limit is written 250,000.

## 2.2.0: Right files, more data

- **Files that can't be analysed are refused, with the reason** and what a usable file looks like: PDFs, pictures, web pages, JSON, old .xls and Word files, Excel files renamed to .csv, binary files, one column of text, fewer than 10 rows, mostly empty files, and tables with only IDs or free text. Nothing of a refused file is kept.
- **Notes on usable files:** summary tables with periods across the top, very few rows, personal-looking columns, and "Grand total" rows at the end (left out automatically). The Overview shows what the file is ready for (totals, groups, trends, forecast) and why not, until closed.
- **Excel uploads (.xlsx):** the sheet with the most data is read exactly like a CSV.
- **More data on small servers:** files are read straight from their bytes in slices, text columns that are clearly words are no longer cleaned row by row, memory is handed back between upload steps, and the PDF libraries load only when a PDF is made (about 45 MB less at rest). Measured on a 12-column file: 200,000 rows peaked at 432 MB before, about 330 MB now. Limits are now rows and cells (`MAX_ROWS`, `MAX_CELLS`); the free-plan settings go from 150,000 rows to 250,000.
- **Uploads are gzipped in the browser** (and `.csv.gz` files are accepted), so a 30 MB CSV usually sends as 5–6 MB. Unpacking stops at the size limit.
- **The upload page shows the server's own limits** (from `/api/health`); `NEXT_PUBLIC_MAX_UPLOAD_MB` is gone, so the page and the server can no longer disagree.
- **Each visitor gets a share of the AI** (`AI_REQUESTS_PER_HOUR`, 20 by default), so one visitor can't use up the free daily allowance for everyone.

## 2.1.0: Complete

- **Explain this in plain words** under every answer and unusual day, only when pressed. Names from the data are hidden as [A], [B]... before sending and put back afterwards; every number in the AI's text is checked against the numbers sent, and the app's own words are shown if one does not match. "What was sent" shows the exact text.
- **Which of these might be related?** in the news panel: AI marks at most three headlines that may connect to the change, labelled as a possibility, not proof.
- **What's next** on the Overview: the coming six months as a likely total and a range, from the data's own seasons and trend (plain maths, no AI), tested on the last six months and labelled close, a rough hint, or not shown. Can be added to the report; "Latest news" shows the last week's headlines on the topic.
- **Evaluation:** 40 plain-English requests with expected results (`backend/evals/ai_cases.json`), checked in the tests, and `python -m scripts.eval_ai` to score the real model.
- **Better reading of requests:** worked examples in the AI's instructions; everyday words matched to the data on the server ("women" → Female, "left" → Exited); fields the model names differently, filters written as text or a list, and words like "average" for methods are all understood; when a value is not found in a column with few values, those values are offered to pick from (on screen only).
- `LLM_MODEL` can list several models, tried in turn when one is busy. The AI's thinking is turned off for these small requests (or kept to the minimum where a model insists), so each request uses a few thousand tokens instead of tens of thousands. A short per-minute limit is waited out once; when the free daily limit is used up, the app says so plainly. Dates written in a request ("from 1 Nov to 1 Dec 2025", "in 2024") are used when the AI leaves them out.
- The evaluation script shows what the app said for each miss, how many free requests are left today, waits when the AI is busy, stops at the daily limit and resumes with `--start N`.
- **Fits the free server:** memory is handed back after every request, at most two requests are worked on at once on the free plan (`WORKER_THREADS`), files can be capped by rows (`MAX_ROWS`) with a plain message, and the Dockerfile stops memory fragmenting (`MALLOC_ARENA_MAX`). Measured: a 200,000-row file now leaves the server at about 340 MB instead of 490 MB. Expired or cleared uploads say so plainly. Optional GitHub Action keeps the free server awake during the day.
- Edge cases: a focus on data without charts, forecasts with filters that match nothing, numeric group names never hidden inside amounts.

## 2.0.0: You decide, AI understands

- **Choose what to see after upload:** "Show me what stands out" (recommended, as before) or "I know what I need": pick the measure, how to add it up, the period, what to compare by and "only include" filters. Every page follows the choices; a bar on the Overview shows them, with Change and "Let the app pick instead".
- **Or just describe it:** a sentence fills in the picks for you to check.
- **Ask in your own words** on the Ask page: custom cards (one number, a line, lines per group, bars, a table) with their own filters and dates, or the app's questions (top, growth, compare, peak, why). Cards go to the dashboard or report, and "Not right? Change it" opens the tile editor.
- **Describe the tile** in the dashboard's tile editor.
- **Private by design:** the AI gets the sentence and column names only, and answers by filling in a form the server checks. Values like "IT" or "engg" are matched to the real data on the server. All numbers come from the app's own code.
- Tiles can have their own dates and filters, and a number tile can cover the whole selection ("average salary for Sales in 2024").
- **A new question: "Why was one day high or low?"** Compares a day (or a few days) with the days before it, or with a stretch you name ("than 1–12 Jan"). It shows the gap, which groups made it, the same weekday in that stretch, any public holiday that day, and a daily chart with the day circled. It's in the question builder and can be asked in your own words.
- **"News from around …" under answers** about a day, a change or a comparison opens the headlines in the side panel.
- **Sturdier AI replies:** the reply is read even when the model writes the call as text, wraps it in a code block or thinks out loud first. One retry when a reply can't be read, more room for models that think before answering, and unreadable replies are logged (the model's words only) so they can be fixed.
- `/api/health` reports whether AI is set up. New settings: `LLM_URL`, `LLM_TIMEOUT_SECONDS`.

## 1.4.0: Report builder

- **A Report tab** with a simple word processor on an A4-like page. It starts with a report written from the analysis: a summary, what stands out, the two main charts, unusual days and a notes section.
- **Edit it like a document:** text styles (normal, title, heading, small heading), bold, italic, underline, bullet and numbered lists, quotes, alignment, lines and page breaks, with undo and redo.
- **A cover page** with your logo, organisation, title, subtitle, author and date.
- **Insert** charts, answers, findings and unusual days where the cursor is. Chart blocks can be dragged, moved up or down and removed.
- **"Add this chart to the report"** in every chart's tap menu, and **"Add to report"** under every answer.
- **Saves by itself**; **Start over** brings back the starter report; **Download PDF** prints it with the cover on its own page.
- The header's "Download PDF report" is now **"Make a report"**, which opens the Report tab.
- Validation errors from the API now always come back as a readable 422 message.

## 1.3.0: Dashboard

- **A Dashboard tab** that starts with tiles made from the analysis: the headline number against last year, the number of records, the trend, two breakdowns and the top groups over time.
- **Add a tile in three questions** (what, how, split by) with a live preview. Only chart types that suit the data are offered: one number, a line, lines per group, bars or a table.
- **Drag and resize** tiles; on phones they stack.
- **Filters for every tile** (dates, "only include"), and tapping a bar filters the whole dashboard by it.
- **"Add this chart to the dashboard"** in every chart's tap menu.
- **Save layout file / Load layout file**, so a dashboard outlives the 24-hour delete and can be reused on a new upload of the same kind of file. **Start over** brings back the starter dashboard.
- **Print or save as PDF** prints only the dashboard.

## 1.2.0: Tap a chart

- **Tap any point or bar** (on Overview and Explore) for a small menu right there:
  - a point in time: why it changed from the period before, a comparison with the same time a year earlier, and news from around then (offered first on unusual points);
  - a line that is one group: the same questions for that group, and "Show only" it;
  - a bar: show only that group, why it changed, how it did against the year before, and which region (product…) leads within it.
- The whole column or row of a category counts as a tap, not just the thin line, so it works on phones.
- Keyboard route: in "Show numbers", each row's name opens the same menu.
- News opens in the side panel, like answers.
- The API marks what each chart's categories stand for (`axis`, `series_column`).

## 1.1.0: A clearer layout

- **Four tabs, one job each:** Overview (start here: what stands out, the main chart, what is worth a look), Explore (all charts, with the choices in a labelled panel beside them, and the unusual days with their checks and news), Ask (questions and every answer, newest first), and Data (what was tidied, how each column was read, deleting the file).
- **Nothing shown twice:** unusual months are no longer repeated as insight cards; the unusual-days checks cover them.
- **Answers open beside the page:** a "Why?" anywhere opens its answer in a side panel, and every answer is kept on the Ask page.
- **Choices are kept per tab:** leaving Explore and coming back keeps what was picked.
- On phones the tabs sit in a bar along the bottom, and Explore's choices fold away above the charts.

## 1.0.1

- Charts redraw after switching back from "Show numbers".

## 1.0.0: v1 launch

- **PDF report** of the current view: what the data is, what stands out, unusual days and months with their checks, and the charts in the app's colours.
- **Uploads deleted after 24 hours** (`SESSION_TTL_HOURS`), on startup, hourly, and when an expired one is opened.
- **Ready to deploy:** a Dockerfile and Render blueprint for the API, Vercel settings for the frontend, and a "Waking the server up" message for free hosting.
- The API reports its version at `/api/health`.

## 0.9.0: News around unusual dates

- "News from around then" on unusual stretches: The Guardian (archive since 1999, free key) and GDELT (last three months, no key). Only topic words and dates are sent; results are cached.

## 0.8.0: Unusual days and months

- Detection against what was usual around each period, weekday-aware for daily data, with neighbouring periods joined into stretches.
- Checks for missing records, records added twice, likely typos, holidays and festivals, everything moving together, and one group causing it. Verdicts in words. Unusual months circled on the trend chart.

## 0.7.0: Why did it change?

- A "Why?" on change insights and a "why" question: the change split by group, price against volume, and mix against rate for averages, shown as a waterfall that adds up exactly.

## 0.6.0: Your choices and questions

- A sentence of choices above the charts: measure, how values combine (total, average, typical, latest, worked out from totals, count), time scale, dates, grouping and filters, kept in the web address.
- Questions answered in one sentence with a chart and follow-ups: top, growth, compare and peak. A short guide for first-time visitors.

## 0.5.0: Charts and insights

- Up to four charts and five plain-sentence insights, chosen by rules from the data.

## 0.4.0: Frontend

- Upload page with samples, automatic tidy-up, a one-sentence summary of the data, light and dark themes.

## 0.3.0: Profiling, cleaning and context

- Column types and roles, quality warnings, one-click fixes with undo, and a guess of what the data is about.

## 0.2.0: Upload and storage

- CSV upload with encoding and delimiter detection, stored per session.

## 0.1.0: Foundations

- FastAPI backend, Next.js frontend, CI, shared error format.
