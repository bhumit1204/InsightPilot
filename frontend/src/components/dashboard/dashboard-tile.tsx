"use client";

import { ArrowDownRight, ArrowUpRight, GripVertical, MoreHorizontal } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Chart } from "@/components/analysis/chart";
import { Skeleton } from "@/components/ui/skeleton";
import type { Tile } from "@/lib/api/client";
import { useTile } from "@/lib/api/hooks";

export type Scope = { start?: string | null; end?: string | null; filters: string[] };

/**
 * One tile: a title bar to drag it by, a menu, and its chart or number. Tapping a bar adds
 * that group to the dashboard's filters, so every tile narrows to it (like a BI tool).
 */
export function DashboardTile({
  sessionId,
  tile,
  scope,
  onEdit,
  onRemove,
  onFilter,
  draggable,
}: {
  sessionId: string;
  tile: Tile;
  scope: Scope;
  onEdit?: () => void; // without these two the tile has no menu (a preview)
  onRemove?: () => void;
  onFilter?: (filter: string) => void;
  draggable: boolean;
}) {
  const result = useTile(sessionId, tile, scope);
  const data = result.data;
  const title = data?.title ?? tile.title ?? "Loading…";

  return (
    <article
      aria-label={title}
      className="flex h-full flex-col overflow-hidden rounded-lg border border-rule bg-surface"
    >
      <header className="flex items-center gap-1 border-b border-rule py-1.5 pr-1 pl-2">
        {draggable && (
          <span
            className="tile-handle flex cursor-grab touch-none items-center text-ink-muted active:cursor-grabbing print:hidden"
            title="Drag to move"
          >
            <GripVertical aria-hidden className="size-4" />
            <span className="sr-only">Drag to move</span>
          </span>
        )}
        <h3 className="min-w-0 flex-1 truncate text-sm font-bold">{title}</h3>
        {onEdit && onRemove && <TileMenu title={title} onEdit={onEdit} onRemove={onRemove} />}
      </header>
      <div
        className={
          "relative min-h-0 flex-1 p-2 transition-opacity" +
          (result.isPlaceholderData ? " opacity-50" : "")
        }
      >
        {result.isError ? (
          <p role="alert" className="p-2 text-sm text-ink-muted">
            {result.error.message}
          </p>
        ) : !data ? (
          <Skeleton className="h-full w-full" />
        ) : data.number ? (
          <div className="flex h-full flex-col justify-center gap-1 px-2">
            {data.number.label !== title && (
              <p className="text-sm text-ink-muted">{data.number.label}</p>
            )}
            <p className="text-3xl font-bold tabular-nums">{data.number.value}</p>
            {data.number.change && (
              <p className="flex items-center gap-1 text-sm text-ink-muted">
                {data.number.direction === "up" && <ArrowUpRight aria-hidden className="size-4" />}
                {data.number.direction === "down" && (
                  <ArrowDownRight aria-hidden className="size-4" />
                )}
                {data.number.change}
              </p>
            )}
          </div>
        ) : data.chart ? (
          <div className={tile.show === "table" ? "h-full overflow-auto" : "h-full"}>
            <Chart
              spec={data.chart}
              bare
              table={tile.show === "table"}
              onPick={
                onFilter && data.chart.axis?.kind === "group"
                  ? (pick) => {
                      const key = data.chart?.axis?.keys[pick.index];
                      const column = data.chart?.axis?.column;
                      if (key && column) onFilter(`${column}=${key}`);
                    }
                  : undefined
              }
            />
          </div>
        ) : (
          <p className="p-2 text-sm text-ink-muted">{data.message}</p>
        )}
      </div>
    </article>
  );
}

function TileMenu({
  title,
  onEdit,
  onRemove,
}: {
  title: string;
  onEdit: () => void;
  onRemove: () => void;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    const key = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    window.addEventListener("pointerdown", away);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("pointerdown", away);
      window.removeEventListener("keydown", key);
    };
  }, [open]);

  return (
    <div ref={box} className="relative print:hidden">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Options for ${title}`}
        onClick={() => setOpen((v) => !v)}
        className="rounded-md p-1.5 text-ink-muted hover:bg-terrain hover:text-ink"
      >
        <MoreHorizontal aria-hidden className="size-4" />
      </button>
      {open && (
        <div
          role="menu"
          className="absolute top-full right-0 z-20 flex w-40 flex-col overflow-hidden rounded-md border border-rule bg-surface shadow-xl"
        >
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onEdit();
            }}
            className="px-3 py-2 text-left text-sm font-semibold hover:bg-terrain"
          >
            Change this tile
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onRemove();
            }}
            className="px-3 py-2 text-left text-sm font-semibold text-danger hover:bg-terrain"
          >
            Remove
          </button>
        </div>
      )}
    </div>
  );
}
