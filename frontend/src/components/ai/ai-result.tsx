"use client";

import {
  Check,
  CircleHelp,
  FilePlus2,
  LayoutGrid,
  Pencil,
  X,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { SidePanel } from "@/components/analysis/side-panel";
import { DashboardTile } from "@/components/dashboard/dashboard-tile";
import { TileEditor } from "@/components/dashboard/tile-editor";
import { Button } from "@/components/ui/button";
import type { Controls, Interpretation, Tile } from "@/lib/api/client";
import { useAddToReport, useTile } from "@/lib/api/hooks";

import { cardBlocks, useAddTileToDashboard } from "./use-add-tile";

const NO_SCOPE = { filters: [] as string[] };

export type AiResult = {
  id: number;
  text: string;
  result?: Interpretation;
  error?: string;
};

/** One request in the user's words and what came back: a card, a question to pick, or why not. */
export function AiResultCard({
  sessionId,
  item,
  controls,
  onRetry,
  onRemove,
}: {
  sessionId: string;
  item: AiResult;
  controls?: Controls;
  onRetry: (text: string) => void;
  onRemove: () => void;
}) {
  const { result, error } = item;
  return (
    <article
      aria-label={`Result for: ${item.text}`}
      className="flex flex-col gap-3 rounded-lg border-2 border-chart-blue/50 bg-surface p-4 sm:p-5"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <p className="text-sm text-ink-muted">“{item.text}”</p>
          {result?.sentence && (
            <p className="text-sm">
              <span className="text-ink-muted">Understood as: </span>
              <strong>{result.sentence}</strong>
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={onRemove}
          aria-label="Remove this result"
          className="rounded-md p-1.5 text-ink-muted hover:bg-terrain hover:text-ink"
        >
          <X aria-hidden className="size-4" />
        </button>
      </div>

      {!result && !error && (
        <p className="font-semibold text-chart-blue">Working it out…</p>
      )}
      {error && (
        <p role="alert" className="text-ink-muted">
          {error}
        </p>
      )}
      {result &&
        (result.kind === "clarify" || result.kind === "unsupported") && (
          <div className="flex flex-col gap-2">
            <p className="flex items-start gap-2">
              <CircleHelp
                aria-hidden
                className="mt-0.5 size-4 shrink-0 text-chart-blue"
              />
              {result.message}
            </p>
            {result.choices.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {result.choices.map((choice) => (
                  <button
                    key={choice}
                    type="button"
                    onClick={() =>
                      onRetry(
                        `${item.text.replace(/ \(I mean [^)]*\)$/, "")} (I mean ${choice})`,
                      )
                    }
                    className="rounded-full border border-rule bg-paper px-3 py-1.5 text-sm font-semibold hover:border-chart-blue"
                  >
                    {choice}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      {result?.kind === "card" && result.tile && (
        <CardBody
          sessionId={sessionId}
          tile={result.tile}
          controls={controls}
        />
      )}
      {result && result.notes.length > 0 && (
        <ul className="flex flex-col gap-1 text-xs text-ink-muted">
          {result.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
    </article>
  );
}

function CardBody({
  sessionId,
  tile: first,
  controls,
}: {
  sessionId: string;
  tile: Tile;
  controls?: Controls;
}) {
  const [tile, setTile] = useState<Tile>(first);
  const [editing, setEditing] = useState(false);
  const [done, setDone] = useState<"dashboard" | "report" | null>(null);
  const dashboard = useAddTileToDashboard(sessionId);
  const report = useAddToReport(sessionId);
  // The same request the card below makes, so this is read from the cache.
  const rendered = useTile(sessionId, tile, NO_SCOPE);

  return (
    <>
      <div style={{ height: tile.show === "number" ? 140 : 340 }}>
        <DashboardTile
          sessionId={sessionId}
          tile={tile}
          scope={NO_SCOPE}
          draggable={false}
        />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="secondary"
          size="sm"
          disabled={!dashboard.ready || dashboard.pending}
          onClick={() => dashboard.add(tile, () => setDone("dashboard"))}
        >
          <LayoutGrid aria-hidden />
          Add to dashboard
        </Button>
        <Button
          variant="secondary"
          size="sm"
          disabled={
            report.isPending || !rendered.data || rendered.isPlaceholderData
          }
          onClick={() =>
            report.mutate(cardBlocks(rendered.data, tile.title), {
              onSuccess: () => setDone("report"),
            })
          }
        >
          <FilePlus2 aria-hidden />
          Add to report
        </Button>
        {controls && (
          <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>
            <Pencil aria-hidden />
            Not right? Change it
          </Button>
        )}
        {done && (
          <span
            role="status"
            className="flex items-center gap-1.5 text-sm text-ink-muted"
          >
            <Check aria-hidden className="size-4 text-ok" />
            Added to your {done}.
            <Link
              href={`/sessions/${sessionId}/${done}`}
              className="font-semibold text-ink underline underline-offset-4"
            >
              Open it
            </Link>
          </span>
        )}
      </div>
      {editing && controls && (
        <SidePanel title="Change this card" onClose={() => setEditing(false)}>
          <h2 className="text-xl font-bold">Change this card</h2>
          <TileEditor
            sessionId={sessionId}
            controls={controls}
            initial={tile}
            scope={NO_SCOPE}
            onSave={(next) => {
              setTile(next);
              setEditing(false);
            }}
            onCancel={() => setEditing(false)}
          />
        </SidePanel>
      )}
    </>
  );
}
