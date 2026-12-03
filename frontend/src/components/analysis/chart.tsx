"use client";

import { BarChart, LineChart } from "echarts/charts";
import {
  AriaComponent,
  GridComponent,
  LegendComponent,
  MarkPointComponent,
  TooltipComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import type { EChartsCoreOption } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { Table2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import type { ChartSpec } from "@/lib/api/client";

import { type ChartColors, useChartColors } from "./chart-theme";
import { formatAxisValue, formatChartValue } from "./value-format";

echarts.use([
  LineChart,
  BarChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkPointComponent,
  AriaComponent,
  MarkPointComponent,
  SVGRenderer,
]);

const FONT = "'Atkinson Hyperlegible Next', system-ui, sans-serif";
/** Room on the right of a line chart for each line's name. */
const END_LABEL_SPACE = 104;
/** Below this width, names go in the legend only. */
const NARROW = 560;

function colorFor(spec: ChartSpec, index: number, colors: ChartColors): string {
  return spec.series[index].other
    ? colors.other
    : colors.series[index % colors.series.length];
}

function tooltipBox(colors: ChartColors) {
  return {
    backgroundColor: colors.surface,
    borderColor: colors.rule,
    borderWidth: 1,
    padding: [8, 12],
    textStyle: { color: colors.ink, fontFamily: FONT, fontSize: 13 },
    extraCssText:
      "box-shadow: 0 4px 16px rgb(0 0 0 / 0.12); border-radius: 8px;",
  };
}

type TooltipParam = {
  seriesName: string;
  name: string;
  value: number | null;
  color: string;
};

function lineOption(
  spec: ChartSpec,
  colors: ChartColors,
  wide: boolean,
): EChartsCoreOption {
  const many = spec.series.length > 1;
  const forecast = spec.id === "forecast";
  const fmt = spec.value_format;
  return {
    grid: {
      left: 8,
      right: many && wide ? END_LABEL_SPACE : 28,
      top: many ? 40 : 16,
      bottom: 8,
      containLabel: true,
    },
    legend: many
      ? {
          top: 0,
          left: 0,
          icon: "roundRect",
          itemWidth: 14,
          itemHeight: 4,
          textStyle: { color: colors.ink, fontFamily: FONT },
        }
      : undefined,
    tooltip: {
      trigger: "axis",
      axisPointer: {
        type: "line",
        lineStyle: { color: colors.muted, type: "dashed" },
      },
      ...tooltipBox(colors),
      formatter: (params: TooltipParam[]) => {
        const rows = params
          .map(
            (p) =>
              `<div style="display:flex;gap:8px;align-items:center;justify-content:space-between">` +
              `<span><span style="display:inline-block;width:10px;height:3px;border-radius:2px;background:${p.color};margin-right:6px;vertical-align:middle"></span>${escape(p.seriesName)}</span>` +
              `<b>${formatChartValue(p.value, fmt)}</b></div>`,
          )
          .join("");
        return `<div style="font-weight:700;margin-bottom:4px">${escape(params[0]?.name ?? "")}</div>${rows}`;
      },
    },
    xAxis: {
      type: "category",
      data: spec.categories,
      boundaryGap: false,
      axisLine: { lineStyle: { color: colors.rule } },
      axisTick: { show: false },
      axisLabel: {
        color: colors.muted,
        fontFamily: FONT,
        hideOverlap: true,
        alignMinLabel: "left", // keep the first and last dates inside the chart
        alignMaxLabel: "right",
      },
    },
    yAxis: {
      type: "value",
      scale: fmt.average, // averages need not start at zero; totals do
      splitLine: { lineStyle: { color: colors.rule, opacity: 0.6 } },
      axisLabel: {
        color: colors.muted,
        fontFamily: FONT,
        formatter: (v: number) => formatAxisValue(v, fmt),
      },
    },
    series: spec.series.map((s, i) => ({
      type: "line",
      name: s.name,
      data: s.values,
      // A forecast: the likely path dashed in the same colour, the range as faint dotted lines.
      color:
        forecast && i > 0
          ? i === 1
            ? colorFor(spec, 0, colors)
            : colors.muted
          : colorFor(spec, i, colors),
      // Unusual periods are circled in route magenta, the colour for "look closer".
      markPoint:
        i === 0 && spec.marks.length
          ? {
              symbol: "circle",
              symbolSize: 16,
              silent: true,
              itemStyle: {
                color: "transparent",
                borderColor: colors.route,
                borderWidth: 2.5,
              },
              label: { show: false },
              data: spec.marks
                .map((mark) => {
                  const index = spec.categories.indexOf(mark.category);
                  const value = index >= 0 ? s.values[index] : null;
                  return value === null || value === undefined
                    ? null
                    : { coord: [mark.category, value], name: mark.label };
                })
                .filter((point) => point !== null),
            }
          : undefined,
      lineStyle:
        forecast && i > 0
          ? i === 1
            ? { width: 2, type: "dashed" }
            : { width: 1, type: "dotted" }
          : { width: 2 },
      showSymbol: spec.categories.length <= 12,
      symbol: "circle",
      symbolSize: 8,
      itemStyle: { borderColor: colors.surface, borderWidth: 2 },
      emphasis: { focus: "series" },
      connectNulls: false,
      endLabel:
        // ECharts misplaces the name of a line that starts with gaps: the legend names it instead.
        many && wide && s.values.every((v) => v !== null)
          ? {
              show: true,
              formatter: "{a}",
              color: colors.ink,
              fontFamily: FONT,
              width: END_LABEL_SPACE - 12,
              overflow: "truncate",
            }
          : undefined,
    })),
  };
}

function barOption(spec: ChartSpec, colors: ChartColors): EChartsCoreOption {
  const fmt = spec.value_format;
  const values = spec.series[0]?.values ?? [];
  const last = spec.categories.length - 1;
  // "12 others" is a leftover bucket, not a group: grey, so it never reads as a winner.
  const isOthers = (i: number) =>
    spec.horizontal && i === last && /^\d+ others$/.test(spec.categories[i]);
  const data = values.map((v, i) => ({
    value: v,
    itemStyle: { color: isOthers(i) ? colors.other : colors.series[0] },
  }));
  const categoryAxis = {
    type: "category",
    data: spec.categories,
    inverse: spec.horizontal, // biggest first, at the top
    axisLine: { lineStyle: { color: colors.rule } },
    axisTick: { show: false },
    axisLabel: {
      color: colors.ink,
      fontFamily: FONT,
      width: spec.horizontal ? 140 : undefined,
      overflow: "truncate",
      hideOverlap: !spec.horizontal,
    },
  };
  const valueAxis = {
    type: "value",
    splitLine: { lineStyle: { color: colors.rule, opacity: 0.6 } },
    axisLabel: {
      color: colors.muted,
      fontFamily: FONT,
      formatter: (v: number) => formatAxisValue(v, fmt),
      hideOverlap: true,
    },
  };
  return {
    grid: {
      left: 8,
      right: spec.horizontal ? 72 : 16,
      top: 16,
      bottom: 8,
      containLabel: true,
    },
    tooltip: {
      trigger: "item",
      ...tooltipBox(colors),
      formatter: (p: TooltipParam) =>
        `<div style="font-weight:700;margin-bottom:2px">${escape(p.name)}</div>${formatChartValue(p.value, fmt)}`,
    },
    xAxis: spec.horizontal ? valueAxis : categoryAxis,
    yAxis: spec.horizontal ? categoryAxis : valueAxis,
    series: [
      {
        type: "bar",
        name: spec.series[0]?.name,
        data,
        barMaxWidth: 28,
        barCategoryGap: spec.horizontal ? "35%" : "12%",
        itemStyle: {
          borderRadius: spec.horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0],
        },
        // A few bars: the value sits at the end of each, so no one has to read the axis.
        label: spec.horizontal
          ? {
              show: true,
              position: "right",
              color: colors.ink,
              fontFamily: FONT,
              formatter: (p: { value: number }) =>
                formatChartValue(p.value, fmt),
            }
          : undefined,
        emphasis: { itemStyle: { opacity: 0.85 } },
      },
    ],
  };
}

function escape(text: string): string {
  return text.replace(
    /[&<>"]/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!,
  );
}

/** "+₹2.8 crore" / "−₹62.4 lakh": the steps of a waterfall carry their sign. */
function signed(value: number | null | undefined, spec: ChartSpec): string {
  if (value === null || value === undefined) return "No data";
  const text = formatChartValue(Math.abs(value), spec.value_format);
  return `${value >= 0 ? "+" : "−"}${text}`;
}

/**
 * Waterfall: the first and last bars are totals; each bar between floats, starting where
 * the last one ended, rising for an increase and falling for a decrease. Built from stacked
 * bars with an invisible base. The scale is cut so small changes stay visible; the reading
 * line under the chart says so.
 */
function waterfallOption(
  spec: ChartSpec,
  colors: ChartColors,
  wide: boolean,
): EChartsCoreOption {
  const fmt = spec.value_format;
  const values = (spec.series[0]?.values ?? []).map((v) => v ?? 0);
  const last = values.length - 1;
  const base: (number | null)[] = [];
  const up: (number | null)[] = [];
  const down: (number | null)[] = [];
  const total: (number | null)[] = [];
  let running = values[0] ?? 0;
  values.forEach((value, i) => {
    if (i === 0 || i === last) {
      base.push(null);
      up.push(null);
      down.push(null);
      total.push(value);
      return;
    }
    total.push(null);
    base.push(value >= 0 ? running : running + value);
    up.push(value >= 0 ? value : null);
    down.push(value < 0 ? -value : null);
    running += value;
  });
  const bottoms = values.map((v, i) =>
    i === 0 || i === last ? v : (base[i] ?? 0),
  );
  const tops = values.map((v, i) =>
    i === 0 || i === last ? v : (base[i] ?? 0) + Math.abs(v),
  );
  const low = Math.min(...bottoms);
  const high = Math.max(...tops);
  const pad = (high - low) * 0.15 || Math.abs(high) * 0.05;
  const axisMin = low > 0 ? Math.max(0, low - pad) : undefined;

  const label = (i: number) =>
    i === 0 || i === last
      ? formatChartValue(values[i], fmt)
      : signed(spec.series[0]?.values[i], spec);
  const bar = (
    name: string,
    data: (number | null)[],
    color: string,
    radius = 4,
  ) => ({
    type: "bar",
    name,
    stack: "waterfall",
    data,
    barMaxWidth: 48,
    itemStyle: { color, borderRadius: radius },
    label: {
      // On a phone the step labels collide; tapping a bar or "Show numbers" gives them.
      show: wide || name === "Total",
      position: "top",
      color: colors.ink,
      fontFamily: FONT,
      fontSize: 12,
      formatter: (p: { dataIndex: number }) => label(p.dataIndex),
    },
    emphasis: { itemStyle: { opacity: 0.85 } },
  });
  return {
    grid: { left: 8, right: 16, top: 48, bottom: 8, containLabel: true },
    legend: {
      top: 0,
      left: 0,
      data: ["Total", "Increase", "Decrease"],
      icon: "roundRect",
      itemWidth: 12,
      itemHeight: 12,
      textStyle: { color: colors.ink, fontFamily: FONT },
    },
    tooltip: {
      trigger: "item",
      ...tooltipBox(colors),
      formatter: (p: { name: string; dataIndex: number }) =>
        `<div style="font-weight:700;margin-bottom:2px">${escape(p.name)}</div>${label(p.dataIndex)}`,
    },
    xAxis: {
      type: "category",
      data: spec.categories,
      axisLine: { lineStyle: { color: colors.rule } },
      axisTick: { show: false },
      axisLabel: {
        color: colors.ink,
        fontFamily: FONT,
        interval: 0,
        rotate: wide ? 0 : 35,
        width: wide ? 96 : 80,
        overflow: "truncate",
      },
    },
    yAxis: {
      type: "value",
      min: axisMin,
      splitLine: { lineStyle: { color: colors.rule, opacity: 0.6 } },
      axisLabel: {
        color: colors.muted,
        fontFamily: FONT,
        formatter: (v: number) => formatAxisValue(v, fmt),
      },
    },
    series: [
      {
        type: "bar",
        name: "base",
        stack: "waterfall",
        data: base,
        silent: true,
        itemStyle: { color: "transparent" },
        tooltip: { show: false },
      },
      bar("Total", total, colors.series[0]),
      bar("Increase", up, colors.series[2]),
      bar("Decrease", down, colors.series[1]),
    ],
  };
}

function chartHeight(spec: ChartSpec): number {
  if (spec.kind === "waterfall") return 340;
  if (spec.kind === "bar" && spec.horizontal)
    return Math.max(160, spec.categories.length * 40 + 40);
  return spec.series.length > 1 ? 320 : 280;
}

/** One chart from the server's spec, with a table of the same numbers one click away. */
/** Where someone tapped: which category (and line), and where on screen to open a menu. */
export type ChartPick = {
  index: number;
  seriesIndex: number | null; // the nearest line, on charts with several
  x: number; // viewport coordinates
  y: number;
  keyboard?: boolean; // opened from the keyboard: move focus into the menu
};

export function Chart({
  spec,
  onPick,
  bare = false,
  table = false,
}: {
  spec: ChartSpec;
  /** Makes each point and bar tappable; also turns the table's row names into buttons. */
  onPick?: (pick: ChartPick) => void;
  /** Just the plot, filling its parent: for dashboard tiles, which have their own title. */
  bare?: boolean;
  /** With bare: show the numbers as a table instead. */
  table?: boolean;
}) {
  const colors = useChartColors();
  // The click handler is set up once per chart; these keep it reading the latest values.
  const pickRef = useRef(onPick);
  const specRef = useRef(spec);
  useEffect(() => {
    pickRef.current = onPick;
    specRef.current = spec;
  });
  const holder = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [tableToggled, setShowTable] = useState(false);
  const showTable = bare ? table : tableToggled;
  const wide = width >= NARROW;
  const sized = width > 0;

  const option = useMemo(() => {
    if (!colors) return null;
    const base =
      spec.kind === "line"
        ? lineOption(spec, colors, wide)
        : spec.kind === "waterfall"
          ? waterfallOption(spec, colors, wide)
          : barOption(spec, colors);
    return {
      ...base,
      animationDuration: 400,
      aria: {
        enabled: true,
        label: { description: `${spec.title}. ${spec.caption ?? ""}` },
      },
    };
  }, [spec, colors, wide]);

  const instance = useRef<echarts.ECharts | null>(null);

  // One chart per mount; resizing only resizes it.
  useEffect(() => {
    const element = holder.current;
    if (!element || showTable) return;
    setWidth(element.clientWidth);
    const chart = echarts.init(element, null, { renderer: "svg" });
    instance.current = chart;
    // A tap anywhere in a category's column or row counts, not just on the thin line or the
    // dot: big targets are easier to hit, especially on a phone.
    const zr = chart.getZr();
    const locate = (offsetX: number, offsetY: number) => {
      const current = specRef.current;
      if (
        !pickRef.current ||
        !current.axis ||
        !chart.containPixel("grid", [offsetX, offsetY])
      ) {
        return null;
      }
      const [a, b] = chart.convertFromPixel({ gridIndex: 0 }, [
        offsetX,
        offsetY,
      ]) as number[];
      const index = Math.round(
        current.kind === "bar" && current.horizontal ? b : a,
      );
      if (!(index >= 0 && index < current.categories.length)) return null;
      let seriesIndex: number | null = null;
      if (current.kind === "line" && current.series.length > 1) {
        let best = Infinity;
        current.series.forEach((series, i) => {
          const value = series.values[index];
          if (value === null || value === undefined) return;
          const [, y] = chart.convertToPixel({ seriesIndex: i }, [
            index,
            value,
          ]) as number[];
          if (Math.abs(y - offsetY) < best) {
            best = Math.abs(y - offsetY);
            seriesIndex = i;
          }
        });
      }
      return { index, seriesIndex };
    };
    zr.on("click", (event) => {
      const found = locate(event.offsetX, event.offsetY);
      if (found) {
        // The menu takes the tooltip's place (after a moment: a touch shows the tooltip last).
        chart.dispatchAction({ type: "hideTip" });
        window.setTimeout(() => chart.dispatchAction({ type: "hideTip" }), 80);
        // From the chart's own position: a touch event has no clientX of its own.
        const box = element.getBoundingClientRect();
        pickRef.current?.({
          ...found,
          x: box.left + event.offsetX,
          y: box.top + event.offsetY,
        });
      }
    });
    zr.on("mousemove", (event) => {
      if (locate(event.offsetX, event.offsetY)) zr.setCursorStyle("pointer");
    });
    const observer = new ResizeObserver(([entry]) => {
      setWidth(entry.contentRect.width);
      chart.resize();
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
      chart.dispose();
      instance.current = null;
    };
  }, [showTable]);

  // New data, theme or width: replace the option on the same chart, once its size is known.
  // showTable is a dependency too: coming back from the table makes a new, empty chart that
  // needs the option again even though nothing else changed.
  useEffect(() => {
    if (!showTable && instance.current && option && sized) {
      instance.current.setOption(option, true);
    }
  }, [option, sized, showTable]);

  if (bare) {
    return showTable ? (
      <ChartTable spec={spec} onPick={onPick} />
    ) : (
      <div ref={holder} className="h-full min-h-0 w-full" />
    );
  }

  return (
    <figure
      id={`chart-${spec.id}`}
      className="flex scroll-mt-24 flex-col gap-3 rounded-lg border border-rule bg-surface p-4 sm:p-5"
    >
      <figcaption className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="flex flex-col gap-1">
          <h3 className="font-bold text-balance">{spec.title}</h3>
          {spec.caption && (
            <p className="text-sm text-ink-muted">{spec.caption}</p>
          )}
        </div>
        <Button
          variant="ghost"
          size="sm"
          aria-pressed={showTable}
          onClick={() => setShowTable((v) => !v)}
        >
          <Table2 aria-hidden className="size-4" />
          {showTable ? "Show chart" : "Show numbers"}
        </Button>
      </figcaption>

      {showTable ? (
        <ChartTable spec={spec} onPick={onPick} />
      ) : (
        <div
          ref={holder}
          style={{ height: chartHeight(spec) }}
          className="w-full"
        />
      )}

      {(spec.reading || spec.note) && (
        <div className="flex flex-col gap-0.5 text-xs text-ink-muted">
          {spec.reading && !showTable && (
            <p>
              {spec.reading}{" "}
              {onPick && spec.axis
                ? `Tap a ${spec.kind === "bar" ? "bar" : "point"} for more: why it changed, news, comparisons.`
                : "Point at or tap the chart to see exact numbers."}
            </p>
          )}
          {spec.note && <p>{spec.note}</p>}
        </div>
      )}
    </figure>
  );
}

export function ChartTable({
  spec,
  onPick,
}: {
  spec: ChartSpec;
  onPick?: (pick: ChartPick) => void;
}) {
  return (
    <div className="max-h-80 overflow-auto rounded-md border border-rule">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-terrain text-left">
          <tr>
            <th scope="col" className="px-3 py-2 font-semibold">
              {spec.kind === "line" ? "Period" : "Group"}
            </th>
            {spec.series.map((s) => (
              <th
                key={s.name}
                scope="col"
                className="px-3 py-2 text-right font-semibold"
              >
                {s.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {spec.categories.map((category, row) => (
            <tr key={category} className="border-t border-rule">
              <th scope="row" className="px-3 py-1.5 text-left font-normal">
                {onPick && spec.axis && spec.axis.keys[row] !== null ? (
                  // Keyboard route to the same menu a tap on the chart opens.
                  <button
                    type="button"
                    aria-haspopup="menu"
                    onClick={(event) => {
                      const box = event.currentTarget.getBoundingClientRect();
                      onPick({
                        index: row,
                        seriesIndex: null,
                        x: box.left,
                        y: box.bottom,
                        keyboard: event.detail === 0, // Enter or Space, not a click
                      });
                    }}
                    className="text-left font-semibold text-chart-blue underline-offset-4 hover:underline"
                  >
                    {category}
                  </button>
                ) : (
                  category
                )}
              </th>
              {spec.series.map((s) => (
                <td
                  key={s.name}
                  className="px-3 py-1.5 text-right tabular-nums"
                >
                  {spec.kind === "waterfall" &&
                  row > 0 &&
                  row < spec.categories.length - 1
                    ? signed(s.values[row], spec)
                    : formatChartValue(s.values[row], spec.value_format)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
