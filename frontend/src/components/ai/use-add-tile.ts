"use client";

import { newTileId, placeBelow } from "@/components/dashboard/tile-options";
import {
  type Block,
  chartBlock,
  paragraph,
  text,
} from "@/components/report/blocks";
import type { Tile, TileRender } from "@/lib/api/client";
import { useDashboard, useSaveDashboard } from "@/lib/api/hooks";

/** Put a custom card on the dashboard, below what is there. */
export function useAddTileToDashboard(sessionId: string) {
  const dashboard = useDashboard(sessionId);
  const save = useSaveDashboard(sessionId);
  const add = (tile: Tile, onDone?: () => void) => {
    const board = dashboard.data?.dashboard;
    if (!board) return;
    const tiles = board.tiles ?? [];
    const placed = {
      ...tile,
      id: newTileId(tiles),
      ...placeBelow(tiles, tile.show),
    } as Tile;
    save.mutate({ ...board, tiles: [...tiles, placed] }, { onSuccess: onDone });
  };
  return { add, ready: Boolean(dashboard.data), pending: save.isPending };
}

/** The report blocks for a card: its number in a sentence, or its chart. */
export function cardBlocks(
  render: TileRender | undefined,
  title?: string | null,
): Block[] {
  if (!render) return [];
  if (render.number) {
    const n = render.number;
    const parts = [text(`${n.label}: `, ["bold"]), text(n.value)];
    if (n.change) parts.push(text(` (${n.change})`));
    return [paragraph(...parts)];
  }
  if (render.chart) {
    return [chartBlock({ ...render.chart, title: title ?? render.title })];
  }
  return [];
}
