"use client";

import {
  BarChart3,
  CircleAlert,
  Lightbulb,
  MessageSquare,
  Plus,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { useAsking } from "@/components/analysis/asking";
import { SidePanel } from "@/components/analysis/side-panel";
import { Skeleton } from "@/components/ui/skeleton";
import { useAnalysis } from "@/lib/api/hooks";

import {
  answerBlocks,
  anomalyParts,
  type Block,
  bullets,
  chartBlock,
  heading,
  insightParts,
  paragraph,
} from "./blocks";

function Group({
  icon: Icon,
  title,
  children,
}: {
  icon: typeof Plus;
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-ink-muted">
        <Icon aria-hidden className="size-4" />
        {title}
      </h3>
      <ul className="flex flex-col gap-1.5">{children}</ul>
    </section>
  );
}

function Item({
  label,
  note,
  onAdd,
}: {
  label: string;
  note?: string;
  onAdd: () => void;
}) {
  return (
    <li>
      <button
        type="button"
        onClick={onAdd}
        className="flex w-full items-start gap-3 rounded-lg border border-rule bg-surface px-3 py-2.5 text-left hover:border-chart-blue"
      >
        <Plus aria-hidden className="mt-0.5 size-4 shrink-0 text-chart-blue" />
        <span className="flex min-w-0 flex-col">
          <span className="text-sm font-semibold">{label}</span>
          {note && <span className="text-xs text-ink-muted">{note}</span>}
        </span>
      </button>
    </li>
  );
}

/** Everything the app found, ready to drop into the report where the cursor is. */
export function InsertPanel({
  sessionId,
  onInsert,
  onClose,
}: {
  sessionId: string;
  onInsert: (blocks: Block[]) => void;
  onClose: () => void;
}) {
  const analysis = useAnalysis(sessionId);
  const { thread } = useAsking();
  const answers = thread.filter((asked) => asked.answer);
  const data = analysis.data;

  return (
    <SidePanel title="Insert into your report" onClose={onClose}>
      <p className="text-sm text-ink-muted">
        Pick something to add. It goes where your cursor is in the report.
      </p>
      {!data ? (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-12" />
          <Skeleton className="h-12" />
          <Skeleton className="h-12" />
        </div>
      ) : (
        <div className="flex flex-col gap-6">
          <Group icon={BarChart3} title="Charts">
            {data.charts.map((chart) => (
              <Item
                key={chart.id}
                label={chart.title}
                note={chart.caption ?? undefined}
                onAdd={() => onInsert([chartBlock(chart)])}
              />
            ))}
          </Group>
          <p className="-mt-3 text-xs text-ink-muted">
            Want a different chart? Make it on{" "}
            <Link
              href={`/sessions/${sessionId}/explore`}
              className="underline underline-offset-4"
            >
              Explore
            </Link>
            , tap it and choose “Add this chart to the report”.
          </p>

          <Group icon={MessageSquare} title="Your answers">
            {answers.length === 0 ? (
              <li className="text-sm text-ink-muted">
                Answers you get on the{" "}
                <Link
                  href={`/sessions/${sessionId}/ask`}
                  className="underline underline-offset-4"
                >
                  Ask
                </Link>{" "}
                page show up here.
              </li>
            ) : (
              answers.map((asked) => (
                <Item
                  key={asked.id}
                  label={asked.answer!.headline}
                  note={asked.answer!.chart ? "Text and chart" : "Text"}
                  onAdd={() => onInsert(answerBlocks(asked.answer!))}
                />
              ))
            )}
          </Group>

          {data.insights.length > 0 && (
            <Group icon={Lightbulb} title="What stands out">
              <Item
                label="All of them, as a list"
                note={`${data.insights.length} findings with a heading`}
                onAdd={() =>
                  onInsert([
                    heading(2, "What stands out"),
                    bullets(data.insights.map(insightParts)),
                  ])
                }
              />
              {data.insights.map((insight) => (
                <Item
                  key={insight.id}
                  label={insight.headline}
                  onAdd={() => onInsert([paragraph(...insightParts(insight))])}
                />
              ))}
            </Group>
          )}

          {data.anomalies.length > 0 && (
            <Group icon={CircleAlert} title="Unusual days and months">
              <Item
                label="All of them, as a list"
                note={`${data.anomalies.length} with a heading`}
                onAdd={() =>
                  onInsert([
                    heading(2, "Unusual days and months"),
                    bullets(data.anomalies.map(anomalyParts)),
                  ])
                }
              />
              {data.anomalies.map((anomaly) => (
                <Item
                  key={anomaly.id}
                  label={anomaly.headline}
                  onAdd={() => onInsert([paragraph(...anomalyParts(anomaly))])}
                />
              ))}
            </Group>
          )}
        </div>
      )}
    </SidePanel>
  );
}
