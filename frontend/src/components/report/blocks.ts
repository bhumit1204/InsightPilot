import type { Anomaly, Answer, ChartSpec, InsightCard } from "@/lib/api/client";

/** Pieces of the report, in the editor's own format (the same one the server prints). */
export type Block = Record<string, unknown>;

type Mark = "bold" | "italic" | "underline";

export const text = (value: string, marks: Mark[] = []): Block =>
  marks.length
    ? { type: "text", text: value, marks: marks.map((type) => ({ type })) }
    : { type: "text", text: value };

export const paragraph = (...parts: Block[]): Block =>
  parts.length ? { type: "paragraph", content: parts } : { type: "paragraph" };

export const heading = (level: 1 | 2 | 3, value: string): Block => ({
  type: "heading",
  attrs: { level },
  content: [text(value)],
});

export const bullets = (items: Block[][]): Block => ({
  type: "bulletList",
  content: items.map((parts) => ({
    type: "listItem",
    content: [paragraph(...parts)],
  })),
});

export const chartBlock = (spec: ChartSpec): Block => ({
  type: "chart",
  attrs: { spec },
});

/** A finding: its headline in bold, then what it means. */
export const insightParts = (insight: InsightCard): Block[] =>
  insight.detail
    ? [text(insight.headline, ["bold"]), text(` ${insight.detail}`)]
    : [text(insight.headline, ["bold"])];

const VERDICT: Record<Anomaly["verdict"], string> = {
  data_problem: "Probably a problem in the data.",
  likely_real: "Looks real.",
  unclear: "Not clear yet.",
};

export const anomalyParts = (anomaly: Anomaly): Block[] => [
  text(anomaly.headline, ["bold"]),
  text(` ${anomaly.detail} `),
  text(VERDICT[anomaly.verdict], ["italic"]),
];

/** An answer from the Ask page: the question, what was found, and its chart. */
export function answerBlocks(answer: Answer): Block[] {
  const blocks: Block[] = [
    heading(2, answer.headline),
    paragraph(text(answer.text)),
  ];
  if (answer.points.length)
    blocks.push(bullets(answer.points.map((p) => [text(p)])));
  if (answer.chart) blocks.push(chartBlock(answer.chart));
  return blocks;
}
