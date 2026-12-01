"use client";

import {
  CalendarRange,
  ChevronDown,
  ChevronRight,
  Info,
  LayoutList,
  LoaderCircle,
  RotateCcw,
  TrendingUp,
  X,
} from "lucide-react";
import { type ReactNode, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Analysis, ViewParams } from "@/lib/api/client";
import { formatNumber } from "@/lib/format";

/** Methods as they read inside the sentence "Show the ___ of revenue". */
const METHOD_WORDS: Record<string, string> = {
  sum: "total",
  mean: "average",
  median: "typical value",
  latest: "latest value",
  ratio: "overall average",
  max: "highest",
  min: "lowest",
  count: "count",
  nunique: "number",
};

type Option = { value: string; label: string; disabled?: boolean; title?: string };

/** A dropdown that sits inside a sentence. A native select: works with keyboards and phones. */
function InlineSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Option[];
  onChange: (value: string) => void;
}) {
  return (
    <span className="relative inline-flex items-center">
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="max-w-[16rem] cursor-pointer appearance-none truncate rounded-md border border-rule bg-surface py-1 pr-7 pl-2 font-semibold text-chart-blue hover:bg-terrain focus-visible:outline-2 focus-visible:outline-focus"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value} disabled={o.disabled} title={o.title}>
            {o.label}
          </option>
        ))}
      </select>
      <ChevronDown
        aria-hidden
        className="pointer-events-none absolute right-2 size-4 text-chart-blue"
      />
    </span>
  );
}

function Line({ children }: { children: ReactNode }) {
  return <p className="flex flex-wrap items-center gap-x-2 gap-y-2 leading-9">{children}</p>;
}

/** Scroll to a chart once it is on screen, and briefly outline it so the eye finds it. */
export function showChart(id: string) {
  window.setTimeout(() => {
    const element = document.getElementById(`chart-${id}`);
    if (!element) return;
    element.scrollIntoView({ behavior: "smooth", block: "start" });
    element.setAttribute("data-flash", "");
    window.setTimeout(() => element.removeAttribute("data-flash"), 1600);
  }, 50);
}

type Question = {
  key: string;
  label: string;
  icon: typeof TrendingUp;
  view: ViewParams;
  chart?: string;
};

/** One-tap questions in everyday words. Each one simply sets the choices below. */
function quickQuestions(analysis: Analysis): Question[] {
  const { controls } = analysis;
  const questions: Question[] = [];
  if (controls.date_max) {
    questions.push({
      key: "trend",
      label: "How is it changing?",
      icon: TrendingUp,
      view: {},
      chart: "trend",
    });
  }
  for (const group of controls.groups.slice(0, 3)) {
    questions.push({
      key: `group-${group.column}`,
      label: `Compare by ${group.label.toLowerCase()}`,
      icon: LayoutList,
      view: { group: group.column },
      chart: "breakdown",
    });
  }
  if (controls.date_max) {
    const [last12] = presets(controls.date_max);
    questions.push({
      key: "last-12",
      label: "Just the last 12 months",
      icon: CalendarRange,
      view: { start: last12.start, end: last12.end },
    });
  }
  return questions;
}

function sameView(a: ViewParams, b: ViewParams): boolean {
  const clean = (v: ViewParams) =>
    JSON.stringify(
      Object.entries(v)
        .filter(([, x]) => x !== undefined && (!Array.isArray(x) || x.length))
        .sort(),
    );
  return clean(a) === clean(b);
}

function iso(date: Date): string {
  return date.toISOString().slice(0, 10);
}

/** Quick date ranges, worked out from the last date in the data (not today). */
function presets(dateMax: string): { label: string; start: string; end: string }[] {
  const last = new Date(`${dateMax}T00:00:00Z`);
  const yearAgo = new Date(last);
  yearAgo.setUTCFullYear(last.getUTCFullYear() - 1);
  yearAgo.setUTCDate(yearAgo.getUTCDate() + 1);
  const endsYear = last.getUTCMonth() === 11 && last.getUTCDate() === 31;
  const fullYear = endsYear ? last.getUTCFullYear() : last.getUTCFullYear() - 1;
  return [
    { label: "Last 12 months", start: iso(yearAgo), end: dateMax },
    { label: String(fullYear), start: `${fullYear}-01-01`, end: `${fullYear}-12-31` },
  ];
}

/**
 * The choices behind the charts, written as a sentence a non-analyst can read and change:
 * "Show the total of Revenue per month, split by category, from … to …".
 */
export function ViewControls({
  analysis,
  view,
  onChange,
  onReset,
  changed,
  totalRows,
  busy,
}: {
  analysis: Analysis;
  view: ViewParams;
  onChange: (changes: ViewParams, replaceAll?: boolean) => void;
  onReset: () => void;
  changed: boolean;
  totalRows: number;
  busy: boolean;
}) {
  const { controls, view: shown } = analysis;
  const measure = controls.measures.find((m) => m.id === shown.measure) ?? controls.measures[0];
  const method = measure?.methods.find((m) => m.how === shown.how);
  const recommended = measure?.methods.find((m) => m.recommended);
  const filters = view.filter ?? [];
  const filterColumns = controls.groups.filter(
    (g) => !filters.some((f) => f.startsWith(`${g.column}=`)),
  );
  const [filterColumn, setFilterColumn] = useState("");
  const filterGroup = controls.groups.find((g) => g.column === filterColumn);
  const dateId = useId();

  const groupLabel = (column: string) =>
    controls.groups.find((g) => g.column === column)?.label ?? column;
  const narrowed = Boolean(view.start || view.end || filters.length);
  const [moreOpen, setMoreOpen] = useState(narrowed);
  const questions = quickQuestions(analysis);

  return (
    <section
      aria-label="What the charts show"
      aria-busy={busy}
      className="flex flex-col gap-3 rounded-lg border border-rule bg-surface p-4 sm:p-5"
    >
      {questions.length > 1 && (
        <div className="flex flex-col gap-2">
          <p className="text-sm font-semibold text-ink-muted">Quick questions</p>
          <div className="flex flex-wrap gap-2">
            {questions.map((q) => {
              const active = sameView(view, q.view);
              const Icon = q.icon;
              return (
                <button
                  key={q.key}
                  type="button"
                  aria-pressed={active}
                  onClick={() => {
                    onChange(q.view, true);
                    if (q.chart) showChart(q.chart);
                  }}
                  className={
                    "inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-focus " +
                    (active
                      ? "border-chart-blue bg-chart-blue text-chart-blue-ink"
                      : "border-rule bg-paper text-ink hover:border-chart-blue hover:text-chart-blue")
                  }
                >
                  <Icon aria-hidden className="size-4" />
                  {q.label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      <p className="text-sm font-semibold text-ink-muted">
        What the charts show <span className="font-normal">(tap a blue word to change it)</span>
      </p>
      <Line>
        <span>Show</span>
        {measure && measure.methods.length > 1 && (
          <>
            <span>the</span>
            <InlineSelect
              label="How to combine the values"
              value={shown.how}
              options={measure.methods.map((m) => ({
                value: m.how,
                label: METHOD_WORDS[m.how] ?? m.label,
              }))}
              onChange={(how) => onChange({ how: how === recommended?.how ? undefined : how })}
            />
            <span>of</span>
          </>
        )}
        <InlineSelect
          label="What to measure"
          value={shown.measure}
          options={controls.measures.map((m) => ({ value: m.id, label: m.label }))}
          // A new measure gets its own recommended method.
          onChange={(id) => onChange({ measure: id, how: undefined })}
        />
        {shown.grain && controls.grains.length > 0 && (
          <>
            <span>per</span>
            <InlineSelect
              label="Time scale"
              value={shown.grain}
              options={controls.grains.map((g) => ({
                value: g.grain,
                label: g.available
                  ? g.label.toLowerCase()
                  : `${g.label.toLowerCase()} (not available)`,
                disabled: !g.available,
                title: g.reason ?? undefined,
              }))}
              onChange={(grain) => onChange({ grain })}
            />
          </>
        )}
        {shown.group && controls.groups.length > 1 && (
          <>
            <span>and split by</span>
            <InlineSelect
              label="Break down by"
              value={shown.group}
              options={controls.groups.map((g) => ({
                value: g.column,
                label: g.label.toLowerCase(),
              }))}
              onChange={(group) => onChange({ group })}
            />
          </>
        )}
      </Line>

      {(controls.date_min || controls.groups.length > 0) && (
        <button
          type="button"
          aria-expanded={moreOpen}
          onClick={() => setMoreOpen((v) => !v)}
          className="flex items-center gap-1 self-start text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
        >
          <ChevronRight
            aria-hidden
            className={"size-4 transition-transform" + (moreOpen ? " rotate-90" : "")}
          />
          {moreOpen ? "Fewer options" : "Pick dates or focus on one group"}
          {narrowed && !moreOpen && <span className="font-normal text-ink-muted">(in use)</span>}
        </button>
      )}

      {moreOpen && controls.date_min && controls.date_max && (
        <Line>
          <label htmlFor={`${dateId}-start`}>From</label>
          <input
            id={`${dateId}-start`}
            type="date"
            min={controls.date_min}
            max={view.end ?? controls.date_max}
            value={view.start ?? controls.date_min}
            onChange={(e) =>
              onChange({ start: e.target.value === controls.date_min ? undefined : e.target.value })
            }
            className="rounded-md border border-rule bg-surface px-2 py-1 font-semibold text-chart-blue"
          />
          <label htmlFor={`${dateId}-end`}>to</label>
          <input
            id={`${dateId}-end`}
            type="date"
            min={view.start ?? controls.date_min}
            max={controls.date_max}
            value={view.end ?? controls.date_max}
            onChange={(e) =>
              onChange({ end: e.target.value === controls.date_max ? undefined : e.target.value })
            }
            className="rounded-md border border-rule bg-surface px-2 py-1 font-semibold text-chart-blue"
          />
          <span className="flex flex-wrap gap-1">
            <Button
              variant="ghost"
              size="sm"
              aria-pressed={!view.start && !view.end}
              onClick={() => onChange({ start: undefined, end: undefined })}
            >
              All dates
            </Button>
            {presets(controls.date_max).map((p) => (
              <Button
                key={p.label}
                variant="ghost"
                size="sm"
                aria-pressed={view.start === p.start && view.end === p.end}
                onClick={() => onChange({ start: p.start, end: p.end })}
              >
                {p.label}
              </Button>
            ))}
          </span>
        </Line>
      )}

      {moreOpen && controls.groups.length > 0 && (
        <Line>
          <span>Only include</span>
          {filters.map((filter) => {
            const [column, ...rest] = filter.split("=");
            return (
              <span
                key={filter}
                className="inline-flex items-center gap-1 rounded-full bg-terrain py-0.5 pr-1 pl-3 text-sm"
              >
                {groupLabel(column)}: <strong>{rest.join("=")}</strong>
                <button
                  type="button"
                  aria-label={`Remove the ${groupLabel(column)} filter`}
                  onClick={() => onChange({ filter: filters.filter((f) => f !== filter) })}
                  className="rounded-full p-1 hover:bg-surface"
                >
                  <X aria-hidden className="size-3.5" />
                </button>
              </span>
            );
          })}
          {filterColumns.length > 0 && (
            <>
              <InlineSelect
                label="Filter by"
                value={filterColumn}
                options={[
                  { value: "", label: filters.length ? "add another…" : "everything" },
                  ...filterColumns.map((g) => ({
                    value: g.column,
                    label: `one ${g.label.toLowerCase()}…`,
                  })),
                ]}
                onChange={setFilterColumn}
              />
              {filterGroup && (
                <InlineSelect
                  label={`Which ${filterGroup.label.toLowerCase()}`}
                  value=""
                  options={[
                    { value: "", label: "pick one", disabled: true },
                    ...filterGroup.values.map((v) => ({ value: v, label: v })),
                  ]}
                  onChange={(value) => {
                    onChange({ filter: [...filters, `${filterGroup.column}=${value}`] });
                    setFilterColumn("");
                  }}
                />
              )}
            </>
          )}
        </Line>
      )}

      <div className="flex flex-wrap items-start justify-between gap-3 border-t border-rule pt-3 text-sm text-ink-muted">
        <div className="flex max-w-3xl flex-col gap-1" aria-live="polite">
          {busy && (
            <p className="flex items-center gap-2 font-semibold text-chart-blue">
              <LoaderCircle aria-hidden className="size-4 animate-spin" />
              Updating your charts…
            </p>
          )}
          {method?.reason && (
            <p className="flex gap-2">
              <Info aria-hidden className="mt-0.5 size-4 shrink-0" />
              {method.reason}
            </p>
          )}
          {method && recommended && !method.recommended && (
            <p className="flex flex-wrap items-center gap-2">
              <Info aria-hidden className="size-4 shrink-0" />
              We recommend the {METHOD_WORDS[recommended.how]}: {recommended.reason}
              <Button variant="ghost" size="sm" onClick={() => onChange({ how: undefined })}>
                Use it
              </Button>
            </p>
          )}
          {analysis.notes.map((note) => (
            <p key={note} role="status" className="flex gap-2 text-caution">
              <Info aria-hidden className="mt-0.5 size-4 shrink-0" />
              {note}
            </p>
          ))}
          {analysis.rows < totalRows && (
            <p>
              Using {formatNumber(analysis.rows)} of {formatNumber(totalRows)} rows.
            </p>
          )}
        </div>
        {changed && (
          <Button variant="secondary" size="sm" onClick={onReset}>
            <RotateCcw aria-hidden className="size-4" />
            Start over
          </Button>
        )}
      </div>
    </section>
  );
}
