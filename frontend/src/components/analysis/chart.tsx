"use client";

import { BarChart, LineChart } from "echarts/charts";
import {
  AriaComponent,
  GridComponent,
  LegendComponent,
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
  AriaComponent,
  SVGRenderer,
]);

const FONT = "'Atkinson Hyperlegible Next', system-ui, sans-serif";
/** Room on the right of a line chart for each line's name. */
const END_LABEL_SPACE = 104;
/** Below this width, names go in the legend only. */
const NARROW = 560;

function colorFor(spec: ChartSpec, index: number, colors: ChartColors): string {
  return spec.series[index].other ? colors.other : colors.series[index % colors.series.length];
}

function tooltipBox(colors: ChartColors) {
  return {
    backgroundColor: colors.surface,
    borderColor: colors.rule,
    borderWidth: 1,
    padding: [8, 12],
    textStyle: { color: colors.ink, fontFamily: FONT, fontSize: 13 },
    extraCssText: "box-shadow: 0 4px 16px rgb(0 0 0 / 0.12); border-radius: 8px;",
  };
}

type TooltipParam = { seriesName: string; name: string; value: number | null; color: string };

function lineOption(spec: ChartSpec, colors: ChartColors, wide: boolean): EChartsCoreOption {
  const many = spec.series.length > 1;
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
      axisPointer: { type: "line", lineStyle: { color: colors.muted, type: "dashed" } },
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
      color: colorFor(spec, i, colors),
      lineStyle: { width: 2 },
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
    grid: { left: 8, right: spec.horizontal ? 72 : 16, top: 16, bottom: 8, containLabel: true },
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
        itemStyle: { borderRadius: spec.horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0] },
        // A few bars: the value sits at the end of each, so no one has to read the axis.
        label: spec.horizontal
          ? {
              show: true,
              position: "right",
              color: colors.ink,
              fontFamily: FONT,
              formatter: (p: { value: number }) => formatChartValue(p.value, fmt),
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

function chartHeight(spec: ChartSpec): number {
  if (spec.kind === "bar" && spec.horizontal)
    return Math.max(160, spec.categories.length * 40 + 40);
  return spec.series.length > 1 ? 320 : 280;
}

/** One chart from the server's spec, with a table of the same numbers one click away. */
export function Chart({ spec }: { spec: ChartSpec }) {
  const colors = useChartColors();
  const holder = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [showTable, setShowTable] = useState(false);
  const wide = width >= NARROW;
  const sized = width > 0;

  const option = useMemo(() => {
    if (!colors) return null;
    const base = spec.kind === "line" ? lineOption(spec, colors, wide) : barOption(spec, colors);
    return {
      ...base,
      animationDuration: 400,
      aria: { enabled: true, label: { description: `${spec.title}. ${spec.caption ?? ""}` } },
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
  useEffect(() => {
    if (instance.current && option && sized) instance.current.setOption(option, true);
  }, [option, sized]);

  return (
    <figure
      id={`chart-${spec.id}`}
      className="flex scroll-mt-24 flex-col gap-3 rounded-lg border border-rule bg-surface p-4 sm:p-5"
    >
      <figcaption className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="flex flex-col gap-1">
          <h3 className="font-bold text-balance">{spec.title}</h3>
          {spec.caption && <p className="text-sm text-ink-muted">{spec.caption}</p>}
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
        <ChartTable spec={spec} />
      ) : (
        <div ref={holder} style={{ height: chartHeight(spec) }} className="w-full" />
      )}

      {(spec.reading || spec.note) && (
        <div className="flex flex-col gap-0.5 text-xs text-ink-muted">
          {spec.reading && !showTable && (
            <p>{spec.reading} Point at or tap the chart to see exact numbers.</p>
          )}
          {spec.note && <p>{spec.note}</p>}
        </div>
      )}
    </figure>
  );
}

function ChartTable({ spec }: { spec: ChartSpec }) {
  return (
    <div className="max-h-80 overflow-auto rounded-md border border-rule">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-terrain text-left">
          <tr>
            <th scope="col" className="px-3 py-2 font-semibold">
              {spec.kind === "line" ? "Period" : "Group"}
            </th>
            {spec.series.map((s) => (
              <th key={s.name} scope="col" className="px-3 py-2 text-right font-semibold">
                {s.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {spec.categories.map((category, row) => (
            <tr key={category} className="border-t border-rule">
              <th scope="row" className="px-3 py-1.5 text-left font-normal">
                {category}
              </th>
              {spec.series.map((s) => (
                <td key={s.name} className="px-3 py-1.5 text-right tabular-nums">
                  {formatChartValue(s.values[row], spec.value_format)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
