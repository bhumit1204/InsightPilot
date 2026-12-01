"use client";

import { ArrowRight, LoaderCircle, MessageCircleQuestion, X } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Answer, Controls, Question, QuestionOptions } from "@/lib/api/client";
import { useAsk, useQuestions } from "@/lib/api/hooks";

import { Chart } from "./chart";
import { InlineSelect, type Option } from "./inline-select";

type Kind = Question["kind"];

const KINDS: { kind: Kind; label: string }[] = [
  { kind: "top", label: "Which one has the most?" },
  { kind: "growth", label: "Which one grew the most?" },
  { kind: "compare", label: "How did one period compare with another?" },
  { kind: "peak", label: "When was it highest or lowest?" },
  { kind: "why", label: "Why did it change?" },
];

function Chips({
  items,
  onPick,
  disabled,
}: {
  items: { label: string; question: Question }[];
  onPick: (question: Question) => void;
  disabled: boolean;
}) {
  return (
    <ul className="flex flex-wrap gap-2">
      {items.map((item) => (
        <li key={item.label}>
          <button
            type="button"
            disabled={disabled}
            onClick={() => onPick(item.question)}
            className="inline-flex items-center gap-2 rounded-full border border-rule bg-paper px-3 py-1.5 text-left text-sm font-semibold text-ink transition-colors hover:border-chart-blue hover:text-chart-blue focus-visible:outline-2 focus-visible:outline-focus disabled:opacity-60"
          >
            <MessageCircleQuestion aria-hidden className="size-4 shrink-0 text-chart-blue" />
            {item.label}
          </button>
        </li>
      ))}
    </ul>
  );
}

/** Build a question from dropdowns, one sentence per kind of question. */
function Builder({
  options,
  controls,
  onAsk,
  busy,
}: {
  options: QuestionOptions;
  controls: Controls;
  onAsk: (question: Question) => void;
  busy: boolean;
}) {
  const periods = options.periods;
  const hasDates = Boolean(controls.date_max);
  const available = KINDS.filter(({ kind }) => {
    if (kind === "top") return controls.groups.length > 0;
    if (kind === "growth") return controls.groups.length > 0 && periods.length >= 2;
    if (kind === "compare" || kind === "why") return periods.length >= 2;
    return hasDates;
  });
  const first = options.suggestions[0]?.question;
  const [draft, setDraft] = useState<Question>({
    kind: available[0]?.kind ?? "top",
    measure: first?.measure ?? controls.recommended.measure,
    group: first?.group ?? controls.groups[0]?.column,
    order: "most",
    before: periods.at(-2)?.key,
    after: periods.at(-1)?.key,
    filters: [],
  });
  if (!available.length) return null;

  const set = (changes: Partial<Question>) => setDraft((d) => ({ ...d, ...changes }));
  const measures: Option[] = controls.measures.map((m) => ({ value: m.id, label: m.label }));
  const groups: Option[] = controls.groups.map((g) => ({
    value: g.column,
    label: g.label.toLowerCase(),
  }));
  const periodOptions: Option[] = periods.map((p) => ({ value: p.key, label: p.label }));
  const measure = (
    <InlineSelect
      label="What to measure"
      value={draft.measure ?? ""}
      options={measures}
      onChange={(id) => set({ measure: id, how: null })}
    />
  );
  const group = (
    <InlineSelect
      label="Compare which groups"
      value={draft.group ?? ""}
      options={groups}
      onChange={(column) => set({ group: column })}
    />
  );

  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        onAsk(draft);
      }}
    >
      <InlineSelect
        label="Kind of question"
        value={draft.kind}
        options={available.map((k) => ({ value: k.kind, label: k.label }))}
        onChange={(kind) => set({ kind: kind as Kind, order: "most" })}
      />
      <p className="flex flex-wrap items-center gap-x-2 gap-y-2 leading-9">
        {draft.kind === "top" && (
          <>
            <span>Which</span>
            {group}
            <span>has the</span>
            <InlineSelect
              label="Most or least"
              value={draft.order ?? "most"}
              options={[
                { value: "most", label: "most" },
                { value: "least", label: "least" },
              ]}
              onChange={(order) => set({ order: order as "most" | "least" })}
            />
            {measure}
            {periods.length > 0 && (
              <>
                <span>in</span>
                <InlineSelect
                  label="When"
                  value={draft.period ?? ""}
                  options={[{ value: "", label: "all the data" }, ...periodOptions]}
                  onChange={(period) => set({ period: period || null })}
                />
              </>
            )}
            <span>?</span>
          </>
        )}
        {draft.kind === "growth" && (
          <>
            <span>Which</span>
            {group}
            <InlineSelect
              label="Grew or fell"
              value={draft.order ?? "most"}
              options={[
                { value: "most", label: "grew the most" },
                { value: "least", label: "fell the most" },
              ]}
              onChange={(order) => set({ order: order as "most" | "least" })}
            />
            <span>in</span>
            {measure}
            <span>from</span>
            <InlineSelect
              label="From"
              value={draft.before ?? ""}
              options={periodOptions}
              onChange={(before) => set({ before })}
            />
            <span>to</span>
            <InlineSelect
              label="To"
              value={draft.after ?? ""}
              options={periodOptions}
              onChange={(after) => set({ after })}
            />
            <span>?</span>
          </>
        )}
        {draft.kind === "compare" && (
          <>
            <span>How did</span>
            {measure}
            <span>in</span>
            <InlineSelect
              label="Later period"
              value={draft.after ?? ""}
              options={periodOptions}
              onChange={(after) => set({ after })}
            />
            <span>compare with</span>
            <InlineSelect
              label="Earlier period"
              value={draft.before ?? ""}
              options={periodOptions}
              onChange={(before) => set({ before })}
            />
            <span>?</span>
          </>
        )}
        {draft.kind === "why" && (
          <>
            <span>Why did</span>
            {measure}
            <span>change from</span>
            <InlineSelect
              label="From"
              value={draft.before ?? ""}
              options={periodOptions}
              onChange={(before) => set({ before })}
            />
            <span>to</span>
            <InlineSelect
              label="To"
              value={draft.after ?? ""}
              options={periodOptions}
              onChange={(after) => set({ after })}
            />
            <span>?</span>
          </>
        )}
        {draft.kind === "peak" && (
          <>
            <span>When was</span>
            {measure}
            <span>at its</span>
            <InlineSelect
              label="Highest or lowest"
              value={draft.order ?? "most"}
              options={[
                { value: "most", label: "highest" },
                { value: "least", label: "lowest" },
              ]}
              onChange={(order) => set({ order: order as "most" | "least" })}
            />
            <span>?</span>
          </>
        )}
      </p>
      <Button type="submit" className="self-start" disabled={busy}>
        Answer this
        <ArrowRight aria-hidden className="size-4" />
      </Button>
    </form>
  );
}

function AnswerCard({
  answer,
  onAsk,
  onClose,
  busy,
}: {
  answer: Answer;
  onAsk: (question: Question) => void;
  onClose: () => void;
  busy: boolean;
}) {
  return (
    <article
      aria-label="Answer"
      className={
        "flex flex-col gap-4 rounded-lg border-2 border-chart-blue/50 bg-surface p-4 sm:p-5 transition-opacity" +
        (busy ? " opacity-50" : "")
      }
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <p className="text-sm text-ink-muted">{answer.text}</p>
          <p className="text-xl font-bold text-balance">{answer.headline}</p>
          {answer.detail && <p className="text-ink-muted">{answer.detail}</p>}
          {answer.points.length > 0 && (
            <ul className="mt-2 flex flex-col gap-1 text-sm">
              {answer.points.map((point) => (
                <li key={point} className="flex gap-2">
                  <span aria-hidden className="mt-2 size-1.5 shrink-0 rounded-full bg-chart-blue" />
                  {point}
                </li>
              ))}
            </ul>
          )}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close this answer"
          className="rounded-md p-1.5 text-ink-muted hover:bg-terrain hover:text-ink"
        >
          <X aria-hidden className="size-4" />
        </button>
      </div>
      {answer.chart && <Chart spec={answer.chart} />}
      {answer.follow_ups.length > 0 && (
        <div className="flex flex-col gap-2">
          <p className="text-sm font-semibold text-ink-muted">Ask next</p>
          <Chips items={answer.follow_ups} onPick={onAsk} disabled={busy} />
        </div>
      )}
    </article>
  );
}

/** Questions people ask about a sheet like this, answered in one sentence and a chart. */
/** Asking lives above the page sections, so a "Why?" on an insight card can ask too. */
export function useAsking(sessionId: string) {
  const ask = useAsk(sessionId);
  const answerRef = useRef<HTMLDivElement>(null);
  const run = (question: Question) => {
    const show = () =>
      window.setTimeout(
        () => answerRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }),
        50,
      );
    show(); // show "Working it out…" straight away
    ask.mutate(question, { onSettled: show });
  };
  return { ask, run, answerRef };
}

export function AskSection({
  sessionId,
  controls,
  asking,
}: {
  sessionId: string;
  controls: Controls;
  asking: ReturnType<typeof useAsking>;
}) {
  const options = useQuestions(sessionId);
  const { ask, run, answerRef } = asking;
  const [building, setBuilding] = useState(false);

  const suggestions = options.data?.suggestions ?? [];
  const asked = ask.isPending || ask.isError || Boolean(ask.data);
  // Nothing to suggest (or the suggestions failed): the section only appears for a "Why?".
  if (!asked && (options.isError || (options.data && !suggestions.length))) return null;
  if (!asked && !options.data) {
    return (
      <div className="flex flex-col gap-3">
        <h2 className="text-xl font-bold">Ask a question</h2>
        <div className="flex flex-wrap gap-2">
          <Skeleton className="h-9 w-64 rounded-full" />
          <Skeleton className="h-9 w-56 rounded-full" />
          <Skeleton className="h-9 w-48 rounded-full" />
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <h2 className="text-xl font-bold">Ask a question</h2>
      <div className="flex flex-col gap-4 rounded-lg border border-rule bg-surface p-4 sm:p-5">
        {suggestions.length > 0 && options.data && (
          <>
            <p className="text-sm text-ink-muted">
              Tap a question to get a one-line answer and a chart.
            </p>
            <Chips items={suggestions} onPick={run} disabled={ask.isPending} />
            <button
              type="button"
              aria-expanded={building}
              onClick={() => setBuilding((v) => !v)}
              className="self-start text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
            >
              {building ? "Hide" : "Or ask your own, by picking the words"}
            </button>
            {building && (
              <Builder
                options={options.data}
                controls={controls}
                onAsk={run}
                busy={ask.isPending}
              />
            )}
          </>
        )}

        <div ref={answerRef} aria-live="polite" className="scroll-mt-24">
          {ask.isPending && !ask.data && (
            <p className="flex items-center gap-2 font-semibold text-chart-blue">
              <LoaderCircle aria-hidden className="size-4 animate-spin" />
              Working it out…
            </p>
          )}
          {ask.isError && (
            <p role="alert" className="text-ink-muted">
              {ask.error.message}
            </p>
          )}
          {ask.data && !ask.isError && (
            <AnswerCard
              answer={ask.data}
              onAsk={run}
              onClose={() => ask.reset()}
              busy={ask.isPending}
            />
          )}
        </div>
      </div>
    </div>
  );
}
