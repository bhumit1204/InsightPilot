"use client";

import { ArrowRight, SlidersHorizontal, Sparkles, Wand2 } from "lucide-react";
import { useState } from "react";

import { AskAnything } from "@/components/ai/ask-anything";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Focus } from "@/lib/api/client";
import { useAnalysis, useInterpret, useSaveFocus } from "@/lib/api/hooks";
import { cn } from "@/lib/cn";
import { examplePlaceholder } from "@/lib/examples";

import { FocusForm, focusFromResult } from "./focus-form";

/**
 * Right after the file is read: let the app pick what matters, or say what you need, by
 * picking or in your own words. Either way the user decides what comes next.
 */
export function StartChoice({ sessionId }: { sessionId: string }) {
  const analysis = useAnalysis(sessionId);
  const save = useSaveFocus(sessionId);
  const interpret = useInterpret(sessionId);
  const [custom, setCustom] = useState(false);
  const [prefill, setPrefill] = useState<{
    round: number;
    focus: Partial<Focus>;
  }>({
    round: 0,
    focus: {},
  });
  const [understood, setUnderstood] = useState<string | null>(null);
  const [aiProblem, setAiProblem] = useState<string | null>(null);

  const describe = (text: string) => {
    setAiProblem(null);
    setUnderstood(null);
    interpret.mutate(text, {
      onSuccess: (result) => {
        if (result.kind === "card" || result.kind === "question") {
          setPrefill((p) => ({
            round: p.round + 1,
            focus: focusFromResult(result),
          }));
          setUnderstood(result.sentence ?? null);
          setCustom(true);
        } else {
          setAiProblem(
            result.message ?? "That could not be understood. Try the picks.",
          );
        }
      },
      onError: (error) => setAiProblem(error.message),
    });
  };

  const choice =
    "flex flex-col items-start gap-3 rounded-xl border-2 bg-surface p-5 text-left transition-colors";

  return (
    <section aria-labelledby="start" className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <h2 id="start" className="text-2xl font-bold tracking-tight">
          What would you like to see?
        </h2>
        <p className="text-ink-muted">
          Your file is ready. Let the app pick what stands out, or tell it what
          you need.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <button
          type="button"
          disabled={save.isPending}
          onClick={() => save.mutate({ mode: "recommended", filters: [] })}
          className={cn(choice, "border-rule hover:border-chart-blue")}
        >
          <span className="flex items-center gap-2">
            <Wand2 aria-hidden className="size-5 text-chart-blue" />
            <span className="text-lg font-bold">Show me what stands out</span>
            <Badge tone="info">Recommended</Badge>
          </span>
          <span className="text-sm text-ink-muted">
            The app picks the main number, the right way to add it up, the
            charts and the unusual days. You can change anything later.
          </span>
          <span className="mt-auto inline-flex items-center gap-1 text-sm font-semibold text-chart-blue">
            {save.isPending && !custom ? "Working it out…" : "Go ahead"}
            <ArrowRight aria-hidden className="size-4" />
          </span>
        </button>

        <button
          type="button"
          aria-expanded={custom}
          onClick={() => setCustom(true)}
          className={cn(
            choice,
            custom
              ? "border-chart-blue"
              : "border-rule hover:border-chart-blue",
          )}
        >
          <span className="flex items-center gap-2">
            <SlidersHorizontal aria-hidden className="size-5 text-chart-blue" />
            <span className="text-lg font-bold">I know what I need</span>
          </span>
          <span className="text-sm text-ink-muted">
            Pick the number, the period and how to split it. Every page then
            follows your choices: the overview, the charts, the dashboard and
            the report.
          </span>
          <span className="mt-auto inline-flex items-center gap-1 text-sm font-semibold text-chart-blue">
            Choose
            <ArrowRight aria-hidden className="size-4" />
          </span>
        </button>
      </div>

      <div className="rounded-xl border border-rule bg-surface p-5">
        <AskAnything
          onAsk={describe}
          busy={interpret.isPending}
          label="Or just describe it"
          placeholder={examplePlaceholder(analysis.data?.controls)}
        />
        {aiProblem && (
          <p role="alert" className="mt-3 text-sm text-ink-muted">
            {aiProblem}
          </p>
        )}
      </div>

      {custom && (
        <div className="rounded-xl border-2 border-chart-blue/50 bg-surface p-5">
          {understood && (
            <p className="mb-4 flex items-start gap-2 rounded-lg bg-terrain p-3 text-sm">
              <Sparkles
                aria-hidden
                className="mt-0.5 size-4 shrink-0 text-chart-blue"
              />
              <span>
                Understood as <strong>{understood}</strong>. Check the picks
                below and press Show me.
              </span>
            </p>
          )}
          {analysis.data ? (
            <FocusForm
              key={prefill.round}
              controls={analysis.data.controls}
              initial={prefill.focus}
              busy={save.isPending}
              error={save.error?.message}
              onSubmit={(focus) => save.mutate(focus)}
              onCancel={() => setCustom(false)}
            />
          ) : (
            <Skeleton className="h-64" />
          )}
        </div>
      )}
      {!custom && (
        <p className="text-sm text-ink-muted">
          Not sure? You can change this any time from the Overview.
        </p>
      )}
    </section>
  );
}

/** Above the overview: what the pages are following, with a way to change it. */
export function FocusBar({
  sessionId,
  sentence,
  focus,
}: {
  sessionId: string;
  sentence: string | null | undefined;
  focus: Focus;
}) {
  const analysis = useAnalysis(sessionId);
  const save = useSaveFocus(sessionId);
  const [editing, setEditing] = useState(false);
  const custom = focus.mode === "custom";

  return (
    <section
      aria-label="Your focus"
      className="flex flex-col gap-4 rounded-lg border border-rule bg-surface p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm">
          {custom ? (
            <>
              <span className="text-ink-muted">
                Showing what you asked for:{" "}
              </span>
              <strong>{sentence}</strong>
            </>
          ) : (
            <span className="text-ink-muted">
              The app picked what stands out.
            </span>
          )}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setEditing((v) => !v)}
          >
            <SlidersHorizontal aria-hidden />
            {custom ? "Change" : "Choose what to see"}
          </Button>
          {custom && (
            <Button
              variant="ghost"
              size="sm"
              disabled={save.isPending}
              onClick={() => save.mutate({ mode: "recommended", filters: [] })}
            >
              Let the app pick instead
            </Button>
          )}
        </div>
      </div>
      {editing && analysis.data && (
        <FocusForm
          controls={analysis.data.controls}
          initial={custom ? focus : undefined}
          busy={save.isPending}
          error={save.error?.message}
          submitLabel="Update"
          onSubmit={(next) =>
            save.mutate(next, { onSuccess: () => setEditing(false) })
          }
          onCancel={() => setEditing(false)}
        />
      )}
    </section>
  );
}
