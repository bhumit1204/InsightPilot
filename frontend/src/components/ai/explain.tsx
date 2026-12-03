"use client";

import {
  ChevronDown,
  Lock,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
} from "lucide-react";

import type { ExplainRequest } from "@/lib/api/client";
import { useExplain, useHealth } from "@/lib/api/hooks";

/**
 * "Explain this": the app's own facts, put in plain words by AI on request. Names from the
 * data are hidden before sending, and every number in the reply is checked.
 */
export function ExplainThis({
  sessionId,
  facts,
}: {
  sessionId: string;
  facts: ExplainRequest;
}) {
  const ai = useHealth().data?.ai ?? false;
  const explain = useExplain(sessionId);
  if (!ai) return null;
  const result = explain.data;

  if (!result) {
    return (
      <div className="flex flex-col gap-1">
        <button
          type="button"
          disabled={explain.isPending}
          onClick={() => explain.mutate(facts)}
          className="inline-flex items-center gap-1.5 self-start text-sm font-semibold text-chart-blue underline-offset-4 hover:underline disabled:opacity-60"
        >
          <Sparkles aria-hidden className="size-4" />
          {explain.isPending ? "Explaining…" : "Explain this in plain words"}
        </button>
        <p className="flex items-start gap-1.5 text-xs text-ink-muted">
          <Lock aria-hidden className="mt-0.5 size-3 shrink-0" />
          Sends only the numbers shown here to the AI, with names like products
          or branches hidden. Nothing else from your file.
        </p>
        {explain.error && (
          <p role="alert" className="text-sm text-ink-muted">
            {explain.error.message}
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2 rounded-lg bg-terrain p-3 text-sm">
      <p className="flex items-start gap-2">
        <Sparkles
          aria-hidden
          className="mt-0.5 size-4 shrink-0 text-chart-blue"
        />
        <span>{result.text}</span>
      </p>
      {result.next_step && (
        <p className="pl-6">
          <strong>Next: </strong>
          {result.next_step}
        </p>
      )}
      <p className="flex items-start gap-1.5 pl-6 text-xs text-ink-muted">
        {result.checked ? (
          <>
            <ShieldCheck
              aria-hidden
              className="mt-0.5 size-3.5 shrink-0 text-ok"
            />
            Written by AI. Every number in it was checked against your data.
          </>
        ) : (
          <>
            <TriangleAlert
              aria-hidden
              className="mt-0.5 size-3.5 shrink-0 text-caution"
            />
            {result.note}
          </>
        )}
      </p>
      <details className="pl-6 text-xs text-ink-muted">
        <summary className="inline-flex cursor-pointer items-center gap-1 font-semibold">
          <ChevronDown aria-hidden className="size-3.5" />
          What was sent
          {result.hidden > 0 &&
            ` (${result.hidden} name${result.hidden > 1 ? "s" : ""} hidden)`}
        </summary>
        <pre className="mt-2 whitespace-pre-wrap rounded bg-paper p-2 font-mono">
          {result.sent}
        </pre>
      </details>
    </div>
  );
}
