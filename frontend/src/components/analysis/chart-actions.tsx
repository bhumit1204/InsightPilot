"use client";

import {
  FileText,
  Filter,
  GitCompareArrows,
  HelpCircle,
  LayoutGrid,
  Newspaper,
  Trophy,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import {
  newTileId,
  placeBelow,
  tileFromChart,
} from "@/components/dashboard/tile-options";
import type { Analysis, ChartSpec, Question, Tile } from "@/lib/api/client";
import { chartBlock } from "@/components/report/blocks";
import {
  useAddToReport,
  useDashboard,
  useSaveDashboard,
} from "@/lib/api/hooks";

import { useAsking } from "./asking";
import { Chart, type ChartPick } from "./chart";
import { useView } from "./use-view";
import { formatChartValue } from "./value-format";

type Action = { key: string; label: string; icon: LucideIcon; run: () => void };

/** The same time a year earlier, for keys that have one: "2020-05" → "2019-05". */
function yearBefore(
  key: string,
  grain: string | null | undefined,
): string | null {
  const year = Number(key.slice(0, 4));
  if (!year) return null;
  if (grain === "monthly" && /^\d{4}-\d{2}$/.test(key))
    return `${year - 1}${key.slice(4)}`;
  if (grain === "quarterly" && /^\d{4}Q\d$/.test(key))
    return `${year - 1}${key.slice(4)}`;
  return null;
}

/**
 * A chart whose points and bars can be tapped. A tap opens a small menu right there:
 * why it changed, news from then, a comparison, or narrowing everything to that group.
 * Each action asks the same engine as the rest of the app; nothing here works out numbers.
 */
export function InteractiveChart({
  spec,
  analysis,
  sessionId,
}: {
  spec: ChartSpec;
  analysis: Analysis;
  sessionId: string;
}) {
  const [pick, setPick] = useState<ChartPick | null>(null);
  const close = useCallback(() => setPick(null), []);
  const { ask, showNews } = useAsking();
  const dashboard = useDashboard(sessionId);
  const saveDashboard = useSaveDashboard(sessionId);
  const addToReportMutation = useAddToReport(sessionId);
  const [added, setAdded] = useState<"dashboard" | "report" | null>(null);
  const announce = (where: "dashboard" | "report") => {
    setAdded(where);
    window.setTimeout(() => setAdded(null), 5000);
  };
  /** Put this chart at the end of the report. */
  const addToReport = () =>
    addToReportMutation.mutate([chartBlock(spec)], {
      onSuccess: () => announce("report"),
    });
  const reportAction: Action = {
    key: "report",
    label: "Add this chart to the report",
    icon: FileText,
    run: addToReport,
  };

  /** Put this chart on the dashboard, below what is there, and say so. */
  const addToDashboard = () => {
    const board = dashboard.data?.dashboard;
    const made = tileFromChart(spec, view.measure, view.how);
    if (!board || !made) return;
    const tiles = board.tiles ?? [];
    const tile = {
      ...made,
      id: newTileId(tiles),
      ...placeBelow(tiles, made.show),
    } as Tile;
    saveDashboard.mutate(
      { ...board, tiles: [...tiles, tile] },
      {
        onSuccess: () => announce("dashboard"),
      },
    );
  };
  const { update } = useView();
  const pathname = usePathname();
  const router = useRouter();

  const { view, controls } = analysis;
  const filters = view.filters.map((f) => `${f.column}=${f.value}`);
  const base = { measure: view.measure, how: view.how };

  /** Narrow everything to one group: on Explore straight away, elsewhere by going there. */
  const only = (column: string, value: string) => {
    const filter = [
      ...filters.filter((f) => !f.startsWith(`${column}=`)),
      `${column}=${value}`,
    ];
    if (pathname.endsWith("/explore")) update({ filter });
    else {
      const query = new URLSearchParams();
      filter.forEach((f) => query.append("filter", f));
      router.push(`/sessions/${sessionId}/explore?${query.toString()}`);
    }
  };
  const groupLabel = (column: string) =>
    controls.groups.find((g) => g.column === column)?.label.toLowerCase() ??
    column;

  function actionsFor(p: ChartPick): {
    title: string;
    note: string | null;
    actions: Action[];
  } {
    const axis = spec.axis!;
    const i = p.index;
    const label = spec.categories[i];
    const series =
      p.seriesIndex !== null ? spec.series[p.seriesIndex] : spec.series[0];
    const value = formatChartValue(series?.values[i], spec.value_format);
    const actions: Action[] = [];

    if (axis.kind === "time") {
      const key = axis.keys[i]!;
      const grain = axis.grain ?? null;
      // A line that is one group (a category over time) narrows the questions to it.
      const group =
        spec.series_column && p.seriesIndex !== null && !series.other
          ? series.name
          : null;
      const scope = group
        ? [...filters, `${spec.series_column}=${group}`]
        : filters;
      const forGroup = group ? ` for ${group}` : "";
      const mark = spec.marks.find((m) => m.category === label);
      const news: Action | null = analysis.news_enabled
        ? {
            key: "news",
            label: `News from around ${label}`,
            icon: Newspaper,
            run: () =>
              showNews({
                start: axis.starts[i],
                end: axis.ends[i],
                label,
                focus: group,
              }),
          }
        : null;
      if (mark && news) actions.push(news); // an unusual point: the news is the first question
      if (i > 0) {
        actions.push({
          key: "why",
          label: `Why did it change from ${spec.categories[i - 1]}?`,
          icon: HelpCircle,
          run: () =>
            ask({
              kind: "why",
              ...base,
              before: axis.keys[i - 1],
              after: key,
              grain,
              filters: scope,
            } as Question),
        });
      }
      const lastYear = yearBefore(key, grain);
      const lastYearIndex = lastYear ? axis.keys.indexOf(lastYear) : -1;
      if (lastYearIndex >= 0) {
        actions.push({
          key: "compare",
          label: `Compare with ${spec.categories[lastYearIndex]}`,
          icon: GitCompareArrows,
          run: () =>
            ask({
              kind: "compare",
              ...base,
              before: lastYear,
              after: key,
              grain,
              filters: scope,
            } as Question),
        });
      }
      if (!mark && news) actions.push(news);
      if (group && spec.series_column) {
        actions.push({
          key: "only",
          label: `Show only ${group}`,
          icon: Filter,
          run: () => only(spec.series_column!, group),
        });
      }
      if (dashboard.data) {
        actions.push({
          key: "dashboard",
          label: "Add this chart to the dashboard",
          icon: LayoutGrid,
          run: addToDashboard,
        });
      }
      actions.push(reportAction);
      return {
        title: `${label}${forGroup}`,
        note: mark ? `${mark.label}. ${value}` : value,
        actions,
      };
    }

    // A bar: one group of a column.
    const column = axis.column!;
    const name = axis.keys[i]!;
    const scope = [...filters, `${column}=${name}`];
    actions.push({
      key: "only",
      label: `Show only ${name}`,
      icon: Filter,
      run: () => only(column, name),
    });
    if (controls.date_max) {
      actions.push({
        key: "why",
        label: `Why did ${name} change?`,
        icon: HelpCircle,
        run: () => ask({ kind: "why", ...base, filters: scope } as Question),
      });
      actions.push({
        key: "compare",
        label: `How did ${name} do against the year before?`,
        icon: GitCompareArrows,
        run: () =>
          ask({ kind: "compare", ...base, filters: scope } as Question),
      });
    }
    const other = controls.groups.find(
      (g) =>
        g.column !== column &&
        !filters.some((f) => f.startsWith(`${g.column}=`)),
    );
    if (other) {
      actions.push({
        key: "top",
        label: `Which ${groupLabel(other.column)} leads within ${name}?`,
        icon: Trophy,
        run: () =>
          ask({
            kind: "top",
            ...base,
            group: other.column,
            filters: scope,
          } as Question),
      });
    }
    if (dashboard.data) {
      actions.push({
        key: "dashboard",
        label: "Add this chart to the dashboard",
        icon: LayoutGrid,
        run: addToDashboard,
      });
    }
    actions.push(reportAction);
    return { title: name, note: value, actions };
  }

  const menu = pick && spec.axis ? actionsFor(pick) : null;

  return (
    <>
      <Chart
        spec={spec}
        onPick={
          spec.axis
            ? (p) => {
                // "12 others" is a bucket, not a group: nothing to ask about it.
                if (spec.axis?.keys[p.index] !== null) setPick(p);
              }
            : undefined
        }
      />
      {added && (
        <p
          role="status"
          className="fixed bottom-20 left-1/2 z-50 flex -translate-x-1/2 items-center gap-3 rounded-full bg-ink px-4 py-2 text-sm text-paper shadow-xl sm:bottom-6"
        >
          Added to your {added}.
          <Link
            href={`/sessions/${sessionId}/${added}`}
            className="font-semibold underline underline-offset-4"
          >
            Open it
          </Link>
        </p>
      )}
      {pick && menu && menu.actions.length > 0 && (
        <ActionMenu
          x={pick.x}
          y={pick.y}
          title={menu.title}
          note={menu.note}
          actions={menu.actions}
          focusFirst={Boolean(pick.keyboard)}
          onClose={close}
        />
      )}
    </>
  );
}

const MENU_WIDTH = 288;

/** A small menu where the tap was. Escape, a tap elsewhere or scrolling closes it. */
function ActionMenu({
  x,
  y,
  title,
  note,
  actions,
  focusFirst,
  onClose,
}: {
  x: number;
  y: number;
  title: string;
  note: string | null;
  actions: Action[];
  focusFirst: boolean;
  onClose: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (focusFirst) box.current?.querySelector("button")?.focus();
    const away = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) onClose();
    };
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    // The tap that opened the menu must not close it: listen from the next one.
    const timer = window.setTimeout(() => {
      window.addEventListener("pointerdown", away);
      window.addEventListener("scroll", onClose, { passive: true });
    }, 0);
    window.addEventListener("keydown", key);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("pointerdown", away);
      window.removeEventListener("scroll", onClose);
      window.removeEventListener("keydown", key);
    };
  }, [onClose, focusFirst]);

  const left = Math.max(
    8,
    Math.min(x - 24, window.innerWidth - MENU_WIDTH - 8),
  );
  const below = y + 12 + 56 + actions.length * 44 < window.innerHeight;
  const style = below
    ? { left, top: y + 12 }
    : { left, bottom: Math.max(8, window.innerHeight - y + 12) };

  return (
    <div
      ref={box}
      role="menu"
      aria-label={title}
      // Above the chart's own tooltip, which sits very high.
      style={{ ...style, width: MENU_WIDTH, zIndex: 10_000_000 }}
      className="fixed flex flex-col overflow-hidden rounded-lg border border-rule bg-surface shadow-2xl"
    >
      <div className="border-b border-rule px-3 py-2">
        <p className="font-bold">{title}</p>
        {note && <p className="text-sm text-ink-muted">{note}</p>}
      </div>
      {actions.map((action) => (
        <button
          key={action.key}
          type="button"
          role="menuitem"
          onClick={() => {
            onClose();
            action.run();
          }}
          className="flex items-center gap-2 px-3 py-2.5 text-left text-sm font-semibold text-ink hover:bg-terrain focus-visible:bg-terrain focus-visible:outline-none"
        >
          <action.icon
            aria-hidden
            className="size-4 shrink-0 text-chart-blue"
          />
          {action.label}
        </button>
      ))}
    </div>
  );
}
