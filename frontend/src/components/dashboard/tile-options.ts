import type { Controls, Tile } from "@/lib/api/client";

export type Show = Tile["show"];

/** Every way a tile can show a measure that suits this data, in plain words. */
export function showOptions(controls: Controls): { show: Show; label: string; hint: string }[] {
  const hasDates = Boolean(controls.date_max);
  const hasGroups = controls.groups.length > 0;
  return [
    {
      show: "number" as const,
      label: "One number",
      hint: "The latest year (or month), with its change on the one before",
    },
    ...(hasDates
      ? [
          {
            show: "line" as const,
            label: "A line over time",
            hint: "How it changed, period by period",
          },
        ]
      : []),
    ...(hasDates && hasGroups
      ? [
          {
            show: "lines" as const,
            label: "Lines over time, one per group",
            hint: "The biggest groups side by side",
          },
        ]
      : []),
    ...(hasGroups
      ? [
          { show: "bars" as const, label: "Bars by group", hint: "Biggest first" },
          { show: "table" as const, label: "A table by group", hint: "Exact numbers" },
        ]
      : []),
  ];
}

export function needsGroup(show: Show): boolean {
  return show === "bars" || show === "table" || show === "lines";
}

/** A new tile's id, unlike any already on the dashboard. */
export function newTileId(tiles: Tile[]): string {
  let n = tiles.length + 1;
  while (tiles.some((t) => t.id === `t${n}`)) n++;
  return `t${n}`;
}

/** Room for a new tile: below everything else, full width or half. */
export function placeBelow(tiles: Tile[], show: Show): Pick<Tile, "x" | "y" | "w" | "h"> {
  const bottom = Math.max(0, ...tiles.map((t) => (t.y ?? 0) + (t.h ?? 4)));
  if (show === "number") return { x: 0, y: bottom, w: 4, h: 2 };
  if (show === "bars" || show === "table") return { x: 0, y: bottom, w: 6, h: 4 };
  return { x: 0, y: bottom, w: 12, h: 4 };
}

/** The tile for a chart someone tapped "Add to dashboard" on. */
export function tileFromChart(
  chart: {
    id: string;
    axis?: { kind: string; column?: string | null; grain?: string | null } | null;
    series_column?: string | null;
  },
  measure: string,
  how: string,
): Omit<Tile, "id" | "x" | "y" | "w" | "h"> | null {
  if (!chart.axis) return null;
  if (chart.axis.kind === "group" && chart.axis.column) {
    return { show: "bars", over: "latest", measure, how, by: chart.axis.column };
  }
  if (chart.series_column) {
    return { show: "lines", over: "latest", measure, how, split: chart.series_column };
  }
  return { show: "line", over: "latest", measure, how, grain: chart.axis.grain ?? null };
}
