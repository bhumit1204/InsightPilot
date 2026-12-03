"use client";

import { Lock, Sparkles } from "lucide-react";
import { type FormEvent, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { useHealth } from "@/lib/api/hooks";
import { cn } from "@/lib/cn";

export const PRIVACY_LINE =
  "Only your words and the column names go to the AI, never the rows of your data. The numbers are worked out here.";

/**
 * A box for asking in your own words. The answer is worked out by the app; the AI only reads
 * the sentence. Hidden behind a note when the server has no AI set up.
 */
export function AskAnything({
  onAsk,
  busy,
  label = "Ask anything",
  placeholder,
  examples = [],
  compact = false,
}: {
  onAsk: (text: string) => void;
  busy: boolean;
  label?: string;
  placeholder?: string; // made from the file's own columns where possible
  examples?: string[];
  compact?: boolean;
}) {
  const health = useHealth();
  const [text, setText] = useState("");
  const id = useId();
  const ready = health.data?.ai ?? false;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const value = text.trim();
    if (value.length >= 2 && !busy) onAsk(value);
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-2">
      <label
        htmlFor={id}
        className={cn(
          "flex items-center gap-2 font-bold",
          compact && "text-sm",
        )}
      >
        <Sparkles aria-hidden className="size-4 text-chart-blue" />
        {label}
      </label>
      <div className="flex gap-2">
        <input
          id={id}
          value={text}
          maxLength={300}
          disabled={!ready}
          placeholder={
            ready
              ? (placeholder ?? "e.g. the total for last year, by month")
              : "AI is not set up on this server"
          }
          onChange={(event) => setText(event.target.value)}
          className="h-11 min-w-0 flex-1 rounded-md border border-rule bg-paper px-3 text-ink placeholder:text-ink-muted/70 focus:border-chart-blue disabled:opacity-60"
        />
        <Button
          type="submit"
          disabled={!ready || busy || text.trim().length < 2}
          className="h-11"
        >
          {busy ? "Working…" : "Go"}
        </Button>
      </div>
      {ready && examples.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {examples.map((example) => (
            <button
              key={example}
              type="button"
              disabled={busy}
              onClick={() => {
                setText(example);
                onAsk(example);
              }}
              className="rounded-full border border-rule px-3 py-1 text-xs text-ink-muted hover:border-chart-blue hover:text-ink"
            >
              {example}
            </button>
          ))}
        </div>
      )}
      <p className="flex items-start gap-1.5 text-xs text-ink-muted">
        <Lock aria-hidden className="mt-0.5 size-3 shrink-0" />
        {ready
          ? PRIVACY_LINE
          : "Set OPENROUTER_API_KEY and LLM_MODEL on the server to ask in your own words. Everything else works without it."}
      </p>
    </form>
  );
}
