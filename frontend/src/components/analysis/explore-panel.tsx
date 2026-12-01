"use client";

import { ChevronDown, Info, LoaderCircle, RotateCcw, X } from "lucide-react";
import { type ReactNode, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Analysis, ViewParams } from "@/lib/api/client";
import { formatNumber } from "@/lib/format";

/** How values are combined, in everyday words. */
const METHOD_WORDS: Record<string, string> = {
  sum: "Total",
  mean: "Average",
  median: "Typical value (middle)",
  latest: "Latest value",
  ratio: "Overall average",
  max: "Highest",
  min: "Lowest",
  count: "Count",
  nunique: "Number of different ones",
};

type Option = { value: string; label: string; disabled?: boolean; title?: string };

/** A labelled dropdown, full width: easy to find, easy to tap. */
function Field({
  label,
  hint,
  value,
  options,
  onChange,
}: {
  label: string;
  hint?: ReactNode;
  value: string;
  options: Option[];
  onChange: (value: string) => void;
}) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      <span className="relative">
        <select
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="h-10 w-full cursor-pointer appearance-none truncate rounded-md border border-rule bg-surface pr-9 pl-3 font-semibold text-ink hover:border-chart-blue focus-visible:outline-2 focus-visible:outline-focus"
        >
          {options.map((o) => (
            <option key={o.value} value={o.value} disabled={o.disabled} title={o.title}>
              {o.label}
            </option>
          ))}
        </select>
        <ChevronDown
          aria-hidden
          className="pointer-events-none absolute top-3 right-3 size-4 text-ink-muted"
        />
      </span>
      {hint && <div className="text-xs text-ink-muted">{hint}</div>}
    </div>
  );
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
 * Everything that decides what the charts show, as a short labelled form beside them.
 * The app fills every field with its recommendation; changing one changes only that.
 */
export function ExplorePanel({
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
  onChange: (changes: ViewParams) => void;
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
  const free = controls.groups.filter((g) => !filters.some((f) => f.startsWith(`${g.column}=`)));
  const [filterColumn, setFilterColumn] = useState("");
  const filterGroup = controls.groups.find((g) => g.column === filterColumn);
  const dateId = useId();
  const groupLabel = (column: string) =>
    controls.groups.find((g) => g.column === column)?.label ?? column;

  return (
    <section
      aria-label="What the charts show"
      aria-busy={busy}
      className="flex flex-col gap-5 rounded-lg border border-rule bg-surface p-4"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-bold">What the charts show</h2>
        {busy && (
          <span className="flex items-center gap-1 text-xs font-semibold text-chart-blue">
            <LoaderCircle aria-hidden className="size-3.5 animate-spin" />
            Updating
          </span>
        )}
      </div>

      <Field
        label="Measure"
        value={shown.measure}
        options={controls.measures.map((m) => ({ value: m.id, label: m.label }))}
        // A new measure gets its own recommended method.
        onChange={(id) => onChange({ measure: id, how: undefined })}
      />

      {measure && measure.methods.length > 1 && (
        <Field
          label="Combine values as"
          value={shown.how}
          options={measure.methods.map((m) => ({
            value: m.how,
            label: `${METHOD_WORDS[m.how] ?? m.label}${m.recommended ? " (recommended)" : ""}`,
          }))}
          onChange={(how) => onChange({ how: how === recommended?.how ? undefined : how })}
          hint={
            method?.recommended ? (
              method.reason
            ) : recommended ? (
              <span className="flex flex-wrap items-center gap-x-2">
                We recommend {METHOD_WORDS[recommended.how]?.toLowerCase()}: {recommended.reason}
                <button
                  type="button"
                  onClick={() => onChange({ how: undefined })}
                  className="font-semibold text-chart-blue underline-offset-4 hover:underline"
                >
                  Use it
                </button>
              </span>
            ) : null
          }
        />
      )}

      {shown.grain && controls.grains.length > 0 && (
        <Field
          label="Time scale"
          value={shown.grain}
          options={controls.grains.map((g) => ({
            value: g.grain,
            label: g.available ? g.label : `${g.label} (not available)`,
            disabled: !g.available,
            title: g.reason ?? undefined,
          }))}
          onChange={(grain) => onChange({ grain })}
        />
      )}

      {shown.group && controls.groups.length > 1 && (
        <Field
          label="Split by"
          value={shown.group}
          options={controls.groups.map((g) => ({ value: g.column, label: g.label }))}
          onChange={(group) => onChange({ group })}
        />
      )}

      {controls.date_min && controls.date_max && (
        <fieldset className="flex flex-col gap-1.5">
          <legend className="mb-1.5 text-sm font-semibold">Dates</legend>
          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col gap-1 text-xs text-ink-muted" htmlFor={`${dateId}-s`}>
              From
              <input
                id={`${dateId}-s`}
                type="date"
                min={controls.date_min}
                max={view.end ?? controls.date_max}
                value={view.start ?? controls.date_min}
                onChange={(e) =>
                  onChange({
                    start: e.target.value === controls.date_min ? undefined : e.target.value,
                  })
                }
                className="h-10 rounded-md border border-rule bg-surface px-2 text-sm font-semibold text-ink"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-ink-muted" htmlFor={`${dateId}-e`}>
              To
              <input
                id={`${dateId}-e`}
                type="date"
                min={view.start ?? controls.date_min}
                max={controls.date_max}
                value={view.end ?? controls.date_max}
                onChange={(e) =>
                  onChange({
                    end: e.target.value === controls.date_max ? undefined : e.target.value,
                  })
                }
                className="h-10 rounded-md border border-rule bg-surface px-2 text-sm font-semibold text-ink"
              />
            </label>
          </div>
          <div className="flex flex-wrap gap-1">
            {[
              { label: "All dates", start: undefined, end: undefined },
              ...presets(controls.date_max),
            ].map((p) => {
              const active = view.start === p.start && view.end === p.end;
              return (
                <button
                  key={p.label}
                  type="button"
                  aria-pressed={active}
                  onClick={() => onChange({ start: p.start, end: p.end })}
                  className={
                    "rounded-full border px-2.5 py-1 text-xs font-semibold " +
                    (active
                      ? "border-chart-blue bg-chart-blue text-chart-blue-ink"
                      : "border-rule text-ink hover:border-chart-blue")
                  }
                >
                  {p.label}
                </button>
              );
            })}
          </div>
        </fieldset>
      )}

      {controls.groups.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <p className="text-sm font-semibold">Only include</p>
          {filters.length === 0 && <p className="text-xs text-ink-muted">Everything</p>}
          {filters.length > 0 && (
            <ul className="flex flex-wrap gap-1.5">
              {filters.map((filter) => {
                const [column, ...rest] = filter.split("=");
                return (
                  <li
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
                  </li>
                );
              })}
            </ul>
          )}
          {free.length > 0 && (
            <div className="grid grid-cols-2 gap-2">
              <Field
                label="Pick a column"
                value={filterColumn}
                options={[
                  { value: "", label: "Choose…" },
                  ...free.map((g) => ({ value: g.column, label: g.label })),
                ]}
                onChange={setFilterColumn}
              />
              {filterGroup && (
                <Field
                  label={`Which ${filterGroup.label.toLowerCase()}`}
                  value=""
                  options={[
                    { value: "", label: "Choose…", disabled: true },
                    ...filterGroup.values.map((v) => ({ value: v, label: v })),
                  ]}
                  onChange={(value) => {
                    onChange({ filter: [...filters, `${filterGroup.column}=${value}`] });
                    setFilterColumn("");
                  }}
                />
              )}
            </div>
          )}
        </div>
      )}

      {(analysis.notes.length > 0 || analysis.rows < totalRows || changed) && (
        <div className="flex flex-col gap-2 border-t border-rule pt-3 text-sm text-ink-muted">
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
          {changed && (
            <Button variant="secondary" size="sm" onClick={onReset} className="self-start">
              <RotateCcw aria-hidden className="size-4" />
              Start over
            </Button>
          )}
        </div>
      )}
    </section>
  );
}
