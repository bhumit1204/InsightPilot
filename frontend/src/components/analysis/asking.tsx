"use client";

import { LoaderCircle, MessagesSquare, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
} from "react";

import type { Answer, Interpretation, Question } from "@/lib/api/client";
import { useAsk, useInterpret } from "@/lib/api/hooks";

import { AnswerCard } from "./ask-parts";
import { NewsPanel, type NewsWindow } from "./news-panel";
import { SidePanel } from "./side-panel";

/**
 * One thing asked: a question picked from the app, or a request in the user's own words
 * (`text`), which the AI turns into a custom card (`result`) or one of the app's questions.
 */
export type Asked = {
  id: number;
  question?: Question;
  text?: string;
  result?: Interpretation;
  answer?: Answer;
  error?: string;
};

type Asking = {
  thread: Asked[]; // newest first
  busy: boolean;
  /** Ask a question. Outside the Ask page the answer opens in a side panel, next to the page. */
  ask: (question: Question) => void;
  /** Ask in your own words. The result is kept in the same list, newest first. */
  askInWords: (text: string) => void;
  remove: (id: number) => void;
  /** Open headlines from around a period in the side panel. */
  showNews: (window: NewsWindow) => void;
};

const AskingContext = createContext<Asking | null>(null);

export function useAsking(): Asking {
  const value = useContext(AskingContext);
  if (!value) throw new Error("useAsking must be used inside AskingProvider");
  return value;
}

/**
 * One place for every question asked about this file: from a "Why?" on any page, from the
 * Ask page, or from a follow-up. All answers are kept in one list, so nothing asked is lost.
 */
export function AskingProvider({
  sessionId,
  children,
}: {
  sessionId: string;
  children: ReactNode;
}) {
  const mutation = useAsk(sessionId);
  const interpret = useInterpret(sessionId);
  const pathname = usePathname();
  const onAskPage = pathname.endsWith("/ask");
  const [thread, setThread] = useState<Asked[]>([]);
  // What the side panel shows: the latest answer, or news; null when closed.
  const [panel, setPanel] = useState<"answer" | NewsWindow | null>(null);
  const nextId = useRef(1);

  const ask = useCallback(
    (question: Question) => {
      const id = nextId.current++;
      setThread((current) => [{ id, question }, ...current]);
      if (!onAskPage) setPanel("answer");
      // mutateAsync, not mutate: each question gets its own answer even when several are
      // asked before the first comes back.
      mutation
        .mutateAsync(question)
        .then((answer) =>
          setThread((current) =>
            current.map((a) => (a.id === id ? { ...a, answer } : a)),
          ),
        )
        .catch((error: Error) =>
          setThread((current) =>
            current.map((a) =>
              a.id === id ? { ...a, error: error.message } : a,
            ),
          ),
        );
    },
    [mutation, onAskPage],
  );

  const askInWords = useCallback(
    (text: string) => {
      const id = nextId.current++;
      const update = (changes: Partial<Asked>) =>
        setThread((current) =>
          current.map((a) => (a.id === id ? { ...a, ...changes } : a)),
        );
      setThread((current) => [{ id, text }, ...current]);
      interpret
        .mutateAsync(text)
        .then((result) =>
          update(
            result.kind === "question" && result.answer
              ? {
                  result,
                  question: result.question ?? undefined,
                  answer: result.answer,
                }
              : { result },
          ),
        )
        .catch((error: Error) => update({ error: error.message }));
    },
    [interpret],
  );

  const remove = useCallback(
    (id: number) => setThread((current) => current.filter((a) => a.id !== id)),
    [],
  );

  const showNews = useCallback((window: NewsWindow) => setPanel(window), []);
  const close = useCallback(() => setPanel(null), []);

  const value = useMemo(
    () => ({
      thread,
      busy: mutation.isPending || interpret.isPending,
      ask,
      askInWords,
      remove,
      showNews,
    }),
    [
      thread,
      mutation.isPending,
      interpret.isPending,
      ask,
      askInWords,
      remove,
      showNews,
    ],
  );

  return (
    <AskingContext.Provider value={value}>
      {children}
      {panel === "answer" && !onAskPage && thread[0] && (
        <SidePanel title="Answer" onClose={close}>
          <AskedAnswer
            asked={thread[0]}
            onAsk={ask}
            busy={!thread[0].answer && !thread[0].error}
          />
          {thread.length > 1 && (
            <Link
              href={`/sessions/${sessionId}/ask`}
              onClick={close}
              className="inline-flex items-center gap-2 self-start text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
            >
              <MessagesSquare aria-hidden className="size-4" />
              See all {thread.length} answers on the Ask page
            </Link>
          )}
        </SidePanel>
      )}
      {panel !== null && panel !== "answer" && (
        <SidePanel title={`News from around ${panel.label}`} onClose={close}>
          <NewsPanel sessionId={sessionId} window={panel} />
        </SidePanel>
      )}
    </AskingContext.Provider>
  );
}

/** One answer, or its loading or error state. */
export function AskedAnswer({
  asked,
  onAsk,
  onClose,
  busy,
}: {
  asked: Asked;
  onAsk: (question: Question) => void;
  onClose?: () => void;
  busy: boolean;
}) {
  if (asked.error) {
    return (
      <div className="flex items-start justify-between gap-3 rounded-lg border border-rule bg-surface p-4">
        <p role="alert" className="text-ink-muted">
          {asked.error}
        </p>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Remove"
            className="rounded-md p-1.5 text-ink-muted hover:bg-terrain hover:text-ink"
          >
            <X aria-hidden className="size-4" />
          </button>
        )}
      </div>
    );
  }
  if (!asked.answer) {
    return (
      <p className="flex items-center gap-2 rounded-lg border border-rule bg-surface p-4 font-semibold text-chart-blue">
        <LoaderCircle aria-hidden className="size-4 animate-spin" />
        Working it out…
      </p>
    );
  }
  return (
    <AnswerCard
      answer={asked.answer}
      asked={asked.text}
      onAsk={onAsk}
      onClose={onClose}
      busy={busy}
    />
  );
}
