"use client";

import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";

import { Download, FolderOpen, Plus, Printer, RotateCcw, X } from "lucide-react";
import { type ReactNode, useRef, useState } from "react";
import ReactGridLayout, { type Layout, useContainerWidth } from "react-grid-layout";

import { SidePanel } from "@/components/analysis/side-panel";
import { DashboardTile, type Scope } from "@/components/dashboard/dashboard-tile";
import { TileEditor } from "@/components/dashboard/tile-editor";
import { newTileId, placeBelow } from "@/components/dashboard/tile-options";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Dashboard, Tile } from "@/lib/api/client";
import {
  useAnalysis,
  useDashboard,
  useResetDashboard,
  useSaveDashboard,
  useSessionInfo,
} from "@/lib/api/hooks";

type Board = Dashboard & { tiles: Tile[]; filters: string[] };

const ROW_HEIGHT = 56;
const MARGIN: [number, number] = [16, 16];
/** Below this width tiles stack in one column and are not dragged. */
const STACK_BELOW = 720;

/**
 * Your dashboard: tiles of charts and numbers you arrange. It starts from what the analysis
 * found. Filters at the top apply to every tile; tapping a bar filters by it.
 */
export function DashboardPage({ sessionId }: { sessionId: string }) {
  const dashboard = useDashboard(sessionId);
  const analysis = useAnalysis(sessionId);
  const info = useSessionInfo(sessionId);
  const save = useSaveDashboard(sessionId);
  const reset = useResetDashboard(sessionId);
  const [editing, setEditing] = useState<Tile | null>(null);
  const [notes, setNotes] = useState<string[]>([]);
  const fileInput = useRef<HTMLInputElement>(null);

  if (dashboard.isError || analysis.isError) {
    return (
      <p role="alert" className="text-ink-muted">
        The dashboard could not be loaded: {(dashboard.error ?? analysis.error)?.message}
      </p>
    );
  }
  if (!dashboard.data || !analysis.data) {
    return (
      <div aria-busy className="grid gap-4 md:grid-cols-3">
        <Skeleton className="h-28" />
        <Skeleton className="h-28" />
        <Skeleton className="h-28" />
        <Skeleton className="h-72 md:col-span-3" />
      </div>
    );
  }

  const raw = dashboard.data.dashboard;
  const board: Board = { ...raw, tiles: raw.tiles ?? [], filters: raw.filters ?? [] };
  const controls = analysis.data.controls;
  const scope: Scope = { start: board.start, end: board.end, filters: board.filters };
  const change = (next: Partial<Dashboard>) => save.mutate({ ...board, ...next });
  const groupLabel = (column: string) =>
    controls.groups.find((g) => g.column === column)?.label ?? column;

  const addFilter = (filter: string) => {
    const column = filter.split("=")[0];
    change({ filters: [...board.filters.filter((f) => !f.startsWith(`${column}=`)), filter] });
  };

  const onLayoutChange = (layout: Layout) => {
    let moved = false;
    const tiles = board.tiles.map((tile) => {
      const item = layout.find((l) => l.i === tile.id);
      if (!item) return tile;
      if (item.x !== tile.x || item.y !== tile.y || item.w !== tile.w || item.h !== tile.h) {
        moved = true;
        return { ...tile, x: item.x, y: item.y, w: item.w, h: item.h };
      }
      return tile;
    });
    if (moved) change({ tiles });
  };

  const saveTile = (tile: Tile) => {
    const exists = board.tiles.some((t) => t.id === tile.id);
    change({
      tiles: exists
        ? board.tiles.map((t) => (t.id === tile.id ? tile : t))
        : [...board.tiles, tile],
    });
    setEditing(null);
  };

  const startNewTile = () => {
    const best = analysis.data.view.group ?? controls.groups[0]?.column ?? null;
    const show = best ? "bars" : controls.date_max ? "line" : "number";
    setEditing({
      id: newTileId(board.tiles),
      measure: analysis.data.view.measure,
      show,
      by: show === "bars" ? best : null,
      ...placeBelow(board.tiles, show),
    } as Tile);
  };

  const downloadLayout = () => {
    const file = new Blob([JSON.stringify(board, null, 2)], { type: "application/json" });
    const link = document.createElement("a");
    const stem = (info.data?.filename ?? "data").replace(/\.[^.]+$/, "");
    link.href = URL.createObjectURL(file);
    link.download = `${stem} dashboard layout.json`;
    link.click();
    URL.revokeObjectURL(link.href);
  };

  const loadLayout = async (file: File) => {
    try {
      const layout = JSON.parse(await file.text()) as Dashboard;
      save.mutate(layout, {
        onSuccess: (saved) => setNotes(saved.notes),
        onError: (error) => setNotes([`That file could not be used: ${error.message}`]),
      });
    } catch {
      setNotes(["That file is not a dashboard layout saved from InsightPilot."]);
    }
  };

  const layout: Layout = board.tiles.map((t) => ({
    i: t.id,
    x: t.x ?? 0,
    y: t.y ?? 0,
    w: t.w ?? 6,
    h: t.h ?? 4,
    minW: 2,
    minH: 2,
  }));

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
        <div>
          <h2 className="text-xl font-bold">Your dashboard</h2>
          <p className="text-sm text-ink-muted">
            <span className="hidden md:inline">
              Drag a tile by its title to move it, and its corner to resize it.{" "}
            </span>
            Tap a bar to filter every tile by it.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={startNewTile}>
            <Plus aria-hidden className="size-4" />
            Add a tile
          </Button>
          <Button variant="secondary" onClick={() => window.print()}>
            <Printer aria-hidden className="size-4" />
            Print or save as PDF
          </Button>
        </div>
      </div>

      <FilterBar
        board={board}
        dateMin={controls.date_min}
        dateMax={controls.date_max}
        groups={controls.groups}
        groupLabel={groupLabel}
        onChange={change}
        onAddFilter={addFilter}
      />

      {notes.length > 0 && (
        <div
          role="status"
          className="flex items-start justify-between gap-3 rounded-md border border-rule bg-terrain p-3 text-sm"
        >
          <ul className="flex flex-col gap-1">
            {notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
          <button type="button" aria-label="Dismiss" onClick={() => setNotes([])}>
            <X aria-hidden className="size-4" />
          </button>
        </div>
      )}

      {board.tiles.length === 0 ? (
        <p className="chart-paper rounded-lg border-2 border-dashed border-rule bg-surface p-8 text-center text-ink-muted">
          No tiles yet. “Add a tile” puts the first one here.
        </p>
      ) : (
        <TileGrid
          tiles={board.tiles}
          layout={layout}
          onLayoutChange={onLayoutChange}
          renderTile={(tile, draggable) => (
            <DashboardTile
              sessionId={sessionId}
              tile={tile}
              scope={scope}
              draggable={draggable}
              onEdit={() => setEditing(tile)}
              onRemove={() => change({ tiles: board.tiles.filter((t) => t.id !== tile.id) })}
              onFilter={addFilter}
            />
          )}
        />
      )}

      <div className="flex flex-wrap items-center gap-2 border-t border-rule pt-4 text-sm print:hidden">
        <span className="text-ink-muted">
          The dashboard is deleted with the file after 24 hours. Keep its layout:
        </span>
        <Button variant="ghost" size="sm" onClick={downloadLayout}>
          <Download aria-hidden className="size-4" />
          Save layout file
        </Button>
        <Button variant="ghost" size="sm" onClick={() => fileInput.current?.click()}>
          <FolderOpen aria-hidden className="size-4" />
          Load layout file
        </Button>
        <input
          ref={fileInput}
          type="file"
          accept="application/json,.json"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void loadLayout(file);
            event.target.value = "";
          }}
        />
        <Button
          variant="ghost"
          size="sm"
          onClick={() => reset.mutate(undefined, { onSuccess: () => setNotes([]) })}
        >
          <RotateCcw aria-hidden className="size-4" />
          Start over
        </Button>
      </div>

      {editing && (
        <SidePanel
          title={board.tiles.some((t) => t.id === editing.id) ? "Change this tile" : "Add a tile"}
          onClose={() => setEditing(null)}
        >
          <TileEditor
            sessionId={sessionId}
            controls={controls}
            initial={editing}
            scope={scope}
            onSave={saveTile}
            onCancel={() => setEditing(null)}
          />
        </SidePanel>
      )}
    </div>
  );
}

/**
 * The tiles on a 12-column grid, dragged by their title bar and resized from the corner.
 * Its own component, so it measures its width once it is on the page. On narrow screens the
 * tiles stack in one column instead, in the same order, and are not dragged.
 */
function TileGrid({
  tiles,
  layout,
  onLayoutChange,
  renderTile,
}: {
  tiles: Tile[];
  layout: Layout;
  onLayoutChange: (layout: Layout) => void;
  renderTile: (tile: Tile, draggable: boolean) => ReactNode;
}) {
  const { width, containerRef, mounted } = useContainerWidth();
  const stacked = width < STACK_BELOW;
  return (
    <div ref={containerRef}>
      {!mounted ? null : stacked ? (
        <div className="flex flex-col gap-3">
          {[...tiles]
            .sort((a, b) => (a.y ?? 0) - (b.y ?? 0) || (a.x ?? 0) - (b.x ?? 0))
            .map((tile) => (
              <div key={tile.id} style={{ height: tile.show === "number" ? 150 : 320 }}>
                {renderTile(tile, false)}
              </div>
            ))}
        </div>
      ) : (
        <ReactGridLayout
          layout={layout}
          width={width}
          gridConfig={{ cols: 12, rowHeight: ROW_HEIGHT, margin: MARGIN, containerPadding: [0, 0] }}
          dragConfig={{ enabled: true, handle: ".tile-handle" }}
          resizeConfig={{ enabled: true, handles: ["se"] }}
          onLayoutChange={onLayoutChange}
        >
          {tiles.map((tile) => (
            <div key={tile.id}>{renderTile(tile, true)}</div>
          ))}
        </ReactGridLayout>
      )}
    </div>
  );
}

/** Dates and "only include" filters that apply to every tile. */
function FilterBar({
  board,
  dateMin,
  dateMax,
  groups,
  groupLabel,
  onChange,
  onAddFilter,
}: {
  board: Board;
  dateMin?: string | null;
  dateMax?: string | null;
  groups: { column: string; label: string; values: string[] }[];
  groupLabel: (column: string) => string;
  onChange: (next: Partial<Dashboard>) => void;
  onAddFilter: (filter: string) => void;
}) {
  const [column, setColumn] = useState("");
  const group = groups.find((g) => g.column === column);
  const free = groups.filter((g) => !board.filters.some((f) => f.startsWith(`${g.column}=`)));
  const input = "h-9 rounded-md border border-rule bg-surface px-2 text-sm font-semibold text-ink";

  return (
    <section
      aria-label="Filters for every tile"
      className="flex flex-wrap items-end gap-x-4 gap-y-3 rounded-lg border border-rule bg-surface p-3"
    >
      {dateMin && dateMax && (
        <>
          <label className="flex flex-col gap-1 text-xs text-ink-muted">
            From
            <input
              type="date"
              min={dateMin}
              max={board.end ?? dateMax}
              value={board.start ?? dateMin}
              onChange={(e) =>
                onChange({ start: e.target.value === dateMin ? null : e.target.value })
              }
              className={input}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-ink-muted">
            To
            <input
              type="date"
              min={board.start ?? dateMin}
              max={dateMax}
              value={board.end ?? dateMax}
              onChange={(e) =>
                onChange({ end: e.target.value === dateMax ? null : e.target.value })
              }
              className={input}
            />
          </label>
        </>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs text-ink-muted">Only include</span>
        {board.filters.length === 0 && <span className="text-sm">everything</span>}
        {board.filters.map((filter) => {
          const [c, ...rest] = filter.split("=");
          return (
            <span
              key={filter}
              className="inline-flex items-center gap-1 rounded-full bg-terrain py-0.5 pr-1 pl-3 text-sm"
            >
              {groupLabel(c)}: <strong>{rest.join("=")}</strong>
              <button
                type="button"
                aria-label={`Remove the ${groupLabel(c)} filter`}
                onClick={() => onChange({ filters: board.filters.filter((f) => f !== filter) })}
                className="rounded-full p-1 hover:bg-surface print:hidden"
              >
                <X aria-hidden className="size-3.5" />
              </button>
            </span>
          );
        })}
        {free.length > 0 && (
          <span className="flex gap-2 print:hidden">
            <select
              aria-label="Filter by"
              value={column}
              onChange={(e) => setColumn(e.target.value)}
              className={input}
            >
              <option value="">Add a filter…</option>
              {free.map((g) => (
                <option key={g.column} value={g.column}>
                  {g.label}
                </option>
              ))}
            </select>
            {group && (
              <select
                aria-label={`Which ${group.label.toLowerCase()}`}
                value=""
                onChange={(e) => {
                  onAddFilter(`${group.column}=${e.target.value}`);
                  setColumn("");
                }}
                className={input}
              >
                <option value="" disabled>
                  Which {group.label.toLowerCase()}?
                </option>
                {group.values.map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </select>
            )}
          </span>
        )}
      </div>
    </section>
  );
}
