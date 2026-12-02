"use client";

import { ChevronDown } from "lucide-react";
import { useId, useState } from "react";

import { AskAnything } from "@/components/ai/ask-anything";
import { Button } from "@/components/ui/button";
import type { Controls, Tile } from "@/lib/api/client";
import { useHealth, useInterpret } from "@/lib/api/hooks";

import { DashboardTile, type Scope } from "./dashboard-tile";
import { needsGroup, type Show, showOptions } from "./tile-options";

function Select({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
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
          className="h-10 w-full appearance-none rounded-md border border-rule bg-surface pr-9 pl-3 font-semibold text-ink hover:border-chart-blue focus-visible:outline-2 focus-visible:outline-focus"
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
    </div>
  );
}

/**
 * Add or change a tile in three plain questions: what to show, how, and (if it is split up)
 * by what. Only the ways that suit this data are offered, and a live preview shows the result.
 */
export function TileEditor({
  sessionId,
  controls,
  initial,
  scope,
  onSave,
  onCancel,
}: {
  sessionId: string;
  controls: Controls;
  initial: Tile;
  scope: Scope;
  onSave: (tile: Tile) => void;
  onCancel: () => void;
}) {
  const [draft, setDraft] = useState<Tile>(initial);
  const options = showOptions(controls);
  const set = (changes: Partial<Tile>) =>
    setDraft((d) => ({ ...d, ...changes }));
  const group = draft.show === "lines" ? draft.split : draft.by;
  const titleId = useId();
  const ai = useHealth().data?.ai ?? false;
  const interpret = useInterpret(sessionId);
  const [aiNote, setAiNote] = useState<string | null>(null);
  const [round, setRound] = useState(0);

  /** Fill the picks from a sentence; the user still checks them and saves. */
  const describe = (text: string) => {
    setAiNote(null);
    interpret.mutate(text, {
      onSuccess: (result) => {
        if (result.kind === "card" && result.tile) {
          const { x, y, w, h, id } = draft;
          setDraft({ ...result.tile, id, x, y, w, h });
          setRound((r) => r + 1);
          setAiNote(
            `Understood as: ${result.sentence ?? "a new tile"}. Check it and save.`,
          );
        } else {
          setAiNote(
            result.message ?? "That is a question; ask it on the Ask page.",
          );
        }
      },
      onError: (error) => setAiNote(error.message),
    });
  };

  const pickShow = (show: Show) => {
    const fallback = group ?? controls.groups[0]?.column ?? null;
    if (show === "lines") set({ show, split: fallback, by: null });
    else if (show === "bars" || show === "table")
      set({ show, by: fallback, split: null });
    else set({ show, by: null, split: null });
  };

  return (
    <div className="flex flex-col gap-5">
      {ai && (
        <div className="flex flex-col gap-2 rounded-lg border border-rule bg-surface p-3">
          <AskAnything
            key={round}
            onAsk={describe}
            busy={interpret.isPending}
            label="Describe the tile"
            placeholder="e.g. total revenue in the East last year, by category"
            compact
          />
          {aiNote && (
            <p role="status" className="text-sm">
              {aiNote}
            </p>
          )}
        </div>
      )}
      <form
        className="flex flex-col gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          onSave({ ...draft, title: draft.title?.trim() || null });
        }}
      >
        <Select
          label="1. What should it show?"
          value={draft.measure ?? controls.recommended.measure}
          options={controls.measures.map((m) => ({
            value: m.id,
            label: m.label,
          }))}
          onChange={(measure) => set({ measure, how: null })}
        />

        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1.5 text-sm font-semibold">
            2. How should it show it?
          </legend>
          {options.map((o) => (
            <label
              key={o.show}
              className={
                "flex cursor-pointer items-start gap-3 rounded-md border p-3 " +
                (draft.show === o.show
                  ? "border-chart-blue bg-terrain"
                  : "border-rule")
              }
            >
              <input
                type="radio"
                name="show"
                value={o.show}
                checked={draft.show === o.show}
                onChange={() => pickShow(o.show)}
                className="mt-1 accent-chart-blue"
              />
              <span className="flex flex-col">
                <span className="font-semibold">{o.label}</span>
                <span className="text-xs text-ink-muted">{o.hint}</span>
              </span>
            </label>
          ))}
        </fieldset>

        {needsGroup(draft.show) && (
          <Select
            label="3. Split by"
            value={group ?? ""}
            options={controls.groups.map((g) => ({
              value: g.column,
              label: g.label,
            }))}
            onChange={(column) =>
              draft.show === "lines"
                ? set({ split: column })
                : set({ by: column })
            }
          />
        )}

        {draft.filters?.length || draft.start || draft.end ? (
          <p className="flex flex-wrap items-center gap-2 rounded-md bg-terrain px-3 py-2 text-sm">
            <span>
              Only for this tile:{" "}
              <strong>
                {[
                  ...(draft.filters ?? []).map((f) =>
                    f.slice(f.indexOf("=") + 1),
                  ),
                  draft.start || draft.end
                    ? `${draft.start ?? "start"} to ${draft.end ?? "end"}`
                    : null,
                ]
                  .filter(Boolean)
                  .join(", ")}
              </strong>
            </span>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => set({ filters: [], start: null, end: null })}
            >
              Clear
            </Button>
          </p>
        ) : null}
        <div className="flex flex-col gap-1.5">
          <label htmlFor={titleId} className="text-sm font-semibold">
            Title <span className="font-normal text-ink-muted">(optional)</span>
          </label>
          <input
            id={titleId}
            value={draft.title ?? ""}
            maxLength={120}
            placeholder="Made from your choices"
            onChange={(e) => set({ title: e.target.value })}
            className="h-10 rounded-md border border-rule bg-surface px-3 text-ink"
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <p className="text-sm font-semibold">Preview</p>
          <div style={{ height: draft.show === "number" ? 150 : 300 }}>
            <DashboardTile
              sessionId={sessionId}
              tile={draft}
              scope={scope}
              draggable={false}
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button type="submit">Save tile</Button>
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </form>
    </div>
  );
}
