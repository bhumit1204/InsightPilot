"use client";

import { AiResultCard } from "@/components/ai/ai-result";
import { AskAnything } from "@/components/ai/ask-anything";
import { Builder, Chips } from "@/components/analysis/ask-parts";
import { AskedAnswer, useAsking } from "@/components/analysis/asking";
import { Skeleton } from "@/components/ui/skeleton";
import type { Controls } from "@/lib/api/client";
import { useAnalysis, useQuestions } from "@/lib/api/hooks";

/** Two requests built from this file's own columns, to show what can be asked. */
function exampleRequests(controls: Controls): string[] {
  const main = controls.measures.find(
    (m) => m.id === controls.recommended.measure,
  );
  const other = controls.measures.find(
    (m) => m.id !== main?.id && !m.id.startsWith("__"),
  );
  const group = controls.groups[0];
  const value = group?.values[0];
  const name = (label: string) =>
    label.replace(/\s*\(.*?\)/g, "").toLowerCase();
  const out: string[] = [];
  if (main && value) out.push(`${name(main.label)} for ${value}`);
  if (other && group)
    out.push(`average ${name(other.label)} by ${name(group.label)}`);
  return out;
}

/** Questions on the left (ready-made or built from dropdowns), answers as a running list. */
export function AskPage({ sessionId }: { sessionId: string }) {
  const options = useQuestions(sessionId);
  const analysis = useAnalysis(sessionId);
  const { thread, ask, askInWords, busy, remove } = useAsking();
  const examples = analysis.data ? exampleRequests(analysis.data.controls) : [];

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[360px_minmax(0,1fr)]">
      <div className="flex flex-col gap-6 lg:sticky lg:top-4">
        <section className="rounded-lg border-2 border-chart-blue/40 bg-surface p-4">
          <AskAnything
            onAsk={askInWords}
            busy={busy}
            label="Ask in your own words"
            examples={examples}
          />
        </section>
        <section aria-labelledby="ready-made" className="flex flex-col gap-3">
          <div>
            <h2 id="ready-made" className="text-xl font-bold">
              Ask a question
            </h2>
            <p className="text-sm text-ink-muted">
              Tap one for a one-line answer and a chart. Answers are worked out
              from your data.
            </p>
          </div>
          {options.isError ? (
            <p role="alert" className="text-sm text-ink-muted">
              The questions could not be loaded: {options.error.message}
            </p>
          ) : !options.data ? (
            <div className="flex flex-col gap-2">
              <Skeleton className="h-9 w-64 rounded-full" />
              <Skeleton className="h-9 w-56 rounded-full" />
              <Skeleton className="h-9 w-48 rounded-full" />
            </div>
          ) : options.data.suggestions.length ? (
            <Chips
              items={options.data.suggestions}
              onPick={ask}
              disabled={busy}
            />
          ) : (
            <p className="text-sm text-ink-muted">
              This data has no dates or groups to ask about. The Explore page
              still shows what can be charted.
            </p>
          )}
        </section>

        {options.data &&
          options.data.suggestions.length > 0 &&
          analysis.data && (
            <section
              aria-labelledby="build-own"
              className="flex flex-col gap-3 rounded-lg border border-rule bg-surface p-4"
            >
              <h2 id="build-own" className="font-bold">
                Or build your own
              </h2>
              <Builder
                options={options.data}
                controls={analysis.data.controls}
                onAsk={ask}
                busy={busy}
              />
            </section>
          )}
      </div>

      <section
        aria-labelledby="answers"
        aria-live="polite"
        className="flex min-w-0 flex-col gap-4"
      >
        <h2 id="answers" className="text-xl font-bold">
          Answers
        </h2>
        {thread.length === 0 ? (
          <p className="chart-paper rounded-lg border-2 border-dashed border-rule bg-surface p-8 text-center text-ink-muted">
            Your answers will appear here, newest first. Answers to “Why?” from
            other pages are kept here too.
          </p>
        ) : (
          thread.map((asked) =>
            asked.text && !asked.answer ? (
              <AiResultCard
                key={asked.id}
                sessionId={sessionId}
                item={{
                  id: asked.id,
                  text: asked.text,
                  result: asked.result,
                  error: asked.error,
                }}
                controls={analysis.data?.controls}
                onRetry={askInWords}
                onRemove={() => remove(asked.id)}
              />
            ) : (
              <AskedAnswer
                key={asked.id}
                asked={asked}
                onAsk={ask}
                onClose={() => remove(asked.id)}
                busy={busy}
              />
            ),
          )
        )}
      </section>
    </div>
  );
}
