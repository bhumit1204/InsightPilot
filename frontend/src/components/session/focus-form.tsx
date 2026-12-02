"use client";

import { ChevronDown, Plus, X } from "lucide-react";
import { type ReactNode, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Controls, Focus, Interpretation } from "@/lib/api/client";

type Period = "all" | "year" | "last12" | "pick";

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      {children(id)}
      {hint && <p className="text-xs text-ink-muted">{hint}</p>}
    </div>
  );
}

function Select({
  id,
  value,
  options,
  onChange,
}: {
  id: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  return (
    <span className="relative">
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-10 w-full appearance-none rounded-md border border-rule bg-paper pr-9 pl-3 font-semibold text-ink hover:border-chart-blue"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      <ChevronDown
        aria-hidden
        className="pointer-events-none absolute top-3 right-3 size-4 text-ink-muted"
      />
    </span>
  );
}

const shiftYear = (iso: string, years: number) => {
  const d = new Date(`${iso}T00:00:00`);
  d.setFullYear(d.getFullYear() + years);
  d.setDate(d.getDate() + 1);
  return d.toISOString().slice(0, 10);
};

function periodOf(focus: Focus, controls: Controls): Period {
  if (!focus.start && !focus.end) return "all";
  const max = controls.date_max;
  if (max && focus.end === max && focus.start === `${max.slice(0, 4)}-01-01`)
    return "year";
  if (max && focus.end === max && focus.start === shiftYear(max, -1))
    return "last12";
  return "pick";
}

/** What a request in words was understood as, as picks the user can check. */
export function focusFromResult(result: Interpretation): Partial<Focus> {
  if (result.tile) {
    return {
      measure: result.tile.measure,
      how: result.tile.how,
      grain: result.tile.grain,
      group: result.tile.by ?? result.tile.split ?? null,
      start: result.start,
      end: result.end,
      filters: result.filters,
    };
  }
  if (result.question) {
    const q = result.question;
    return {
      measure: q.measure,
      how: q.how,
      group: q.group,
      filters: q.filters ?? [],
    };
  }
  return {};
}

/**
 * "I know what I need": a few picks made from this file's own columns. They become the
 * default view on every page.
 */
export function FocusForm({
  controls,
  initial,
  busy,
  error,
  submitLabel = "Show me",
  onSubmit,
  onCancel,
}: {
  controls: Controls;
  initial?: Partial<Focus>;
  busy: boolean;
  error?: string | null;
  submitLabel?: string;
  onSubmit: (focus: Focus) => void;
  onCancel?: () => void;
}) {
  const recommended = controls.recommended;
  const [measure, setMeasure] = useState(
    initial?.measure ?? recommended.measure,
  );
  const methods =
    controls.measures.find((m) => m.id === measure)?.methods ?? [];
  const [how, setHow] = useState(
    initial?.how && methods.some((m) => m.how === initial.how)
      ? initial.how
      : "",
  );
  const [group, setGroup] = useState(initial?.group ?? "");
  const [filters, setFilters] = useState<string[]>(initial?.filters ?? []);
  const base: Focus = {
    mode: "custom",
    ...initial,
    filters: initial?.filters ?? [],
  };
  const [period, setPeriod] = useState<Period>(periodOf(base, controls));
  const [start, setStart] = useState(initial?.start ?? controls.date_min ?? "");
  const [end, setEnd] = useState(initial?.end ?? controls.date_max ?? "");
  const [filterColumn, setFilterColumn] = useState(
    controls.groups[0]?.column ?? "",
  );
  const filterValues =
    controls.groups.find((g) => g.column === filterColumn)?.values ?? [];
  const [filterValue, setFilterValue] = useState("");
  const hasDates = Boolean(controls.date_min && controls.date_max);
  const max = controls.date_max ?? "";

  const dates = (): { start: string | null; end: string | null } => {
    if (!hasDates || period === "all") return { start: null, end: null };
    if (period === "year")
      return { start: `${max.slice(0, 4)}-01-01`, end: max };
    if (period === "last12") return { start: shiftYear(max, -1), end: max };
    return { start: start || null, end: end || null };
  };

  const label = (column: string) =>
    controls.groups.find((g) => g.column === column)?.label ?? column;

  return (
    <form
      className="flex flex-col gap-5"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit({
          mode: "custom",
          measure,
          how: how || null,
          grain: initial?.grain ?? null,
          group: group || null,
          filters,
          ...dates(),
        });
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="1. What matters most to you?">
          {(id) => (
            <Select
              id={id}
              value={measure}
              options={controls.measures.map((m) => ({
                value: m.id,
                label: m.label,
              }))}
              onChange={(value) => {
                setMeasure(value);
                setHow("");
              }}
            />
          )}
        </Field>
        <Field
          label="2. How should it be added up?"
          hint={methods.find((m) => m.how === how)?.reason ?? undefined}
        >
          {(id) => (
            <Select
              id={id}
              value={how}
              options={[
                {
                  value: "",
                  label: `${methods.find((m) => m.recommended)?.label ?? "The best way"} (recommended)`,
                },
                ...methods
                  .filter((m) => !m.recommended)
                  .map((m) => ({ value: m.how, label: m.label })),
              ]}
              onChange={setHow}
            />
          )}
        </Field>
        {hasDates && (
          <Field label="3. Which period?">
            {(id) => (
              <Select
                id={id}
                value={period}
                options={[
                  { value: "all", label: "All of it" },
                  {
                    value: "year",
                    label: `This year so far (${max.slice(0, 4)})`,
                  },
                  { value: "last12", label: "The last 12 months" },
                  { value: "pick", label: "Pick dates…" },
                ]}
                onChange={(value) => setPeriod(value as Period)}
              />
            )}
          </Field>
        )}
        <Field label={`${hasDates ? "4" : "3"}. Compare by`}>
          {(id) => (
            <Select
              id={id}
              value={group}
              options={[
                { value: "", label: "Let the app choose" },
                ...controls.groups.map((g) => ({
                  value: g.column,
                  label: g.label,
                })),
              ]}
              onChange={setGroup}
            />
          )}
        </Field>
      </div>

      {hasDates && period === "pick" && (
        <div className="grid grid-cols-2 gap-4 sm:max-w-md">
          <Field label="From">
            {(id) => (
              <input
                id={id}
                type="date"
                value={start}
                min={controls.date_min ?? undefined}
                max={max}
                onChange={(e) => setStart(e.target.value)}
                className="h-10 rounded-md border border-rule bg-paper px-3"
              />
            )}
          </Field>
          <Field label="To">
            {(id) => (
              <input
                id={id}
                type="date"
                value={end}
                min={controls.date_min ?? undefined}
                max={max}
                onChange={(e) => setEnd(e.target.value)}
                className="h-10 rounded-md border border-rule bg-paper px-3"
              />
            )}
          </Field>
        </div>
      )}

      {controls.groups.length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1.5 text-sm font-semibold">
            Only include{" "}
            <span className="font-normal text-ink-muted">(optional)</span>
          </legend>
          {filters.length > 0 && (
            <ul className="flex flex-wrap gap-2">
              {filters.map((f) => {
                const [column, value] = [
                  f.split("=")[0],
                  f.slice(f.indexOf("=") + 1),
                ];
                return (
                  <li
                    key={f}
                    className="flex items-center gap-1 rounded-full bg-terrain py-1 pr-1 pl-3 text-sm"
                  >
                    {label(column)}: <strong>{value}</strong>
                    <button
                      type="button"
                      aria-label={`Remove ${value}`}
                      onClick={() => setFilters(filters.filter((x) => x !== f))}
                      className="rounded-full p-1 text-ink-muted hover:bg-paper hover:text-ink"
                    >
                      <X aria-hidden className="size-3.5" />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Column"
              value={filterColumn}
              onChange={(e) => {
                setFilterColumn(e.target.value);
                setFilterValue("");
              }}
              className="h-10 rounded-md border border-rule bg-paper px-2 text-sm"
            >
              {controls.groups.map((g) => (
                <option key={g.column} value={g.column}>
                  {g.label}
                </option>
              ))}
            </select>
            <select
              aria-label="Value"
              value={filterValue}
              onChange={(e) => setFilterValue(e.target.value)}
              className="h-10 min-w-40 rounded-md border border-rule bg-paper px-2 text-sm"
            >
              <option value="">Pick one…</option>
              {filterValues.map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={!filterValue}
              onClick={() => {
                const next = [
                  ...filters.filter((f) => !f.startsWith(`${filterColumn}=`)),
                  `${filterColumn}=${filterValue}`,
                ];
                setFilters(next);
                setFilterValue("");
              }}
            >
              <Plus aria-hidden />
              Add
            </Button>
          </div>
        </fieldset>
      )}

      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? "Working it out…" : submitLabel}
        </Button>
        {onCancel && (
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
