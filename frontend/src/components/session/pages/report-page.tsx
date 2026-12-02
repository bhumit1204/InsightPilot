"use client";

import { Placeholder } from "@tiptap/extension-placeholder";
import { TextAlign } from "@tiptap/extension-text-align";
import { EditorContent, useEditor } from "@tiptap/react";
import { StarterKit } from "@tiptap/starter-kit";
import { Check, CloudOff, FileDown, Loader2, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import type { Block } from "@/components/report/blocks";
import { CoverEditor } from "@/components/report/cover-editor";
import { InsertPanel } from "@/components/report/insert-panel";
import { ChartNode, PageBreak } from "@/components/report/nodes";
import { Toolbar } from "@/components/report/toolbar";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  downloadReportPdf,
  type ReportCover,
  type ReportDocument,
} from "@/lib/api/client";
import {
  useReportDocument,
  useResetReportDocument,
  useSaveReportDocument,
} from "@/lib/api/hooks";

/** Wait this long after the last keystroke before saving. */
const SAVE_AFTER_MS = 800;

const EMPTY_COVER: ReportCover = {
  organisation: "",
  title: "",
  subtitle: "",
  prepared_by: "",
  date: "",
  logo: null,
};

/**
 * Your report: a simple word processor on a page. It starts from what the analysis found;
 * change any word, add charts and answers, and download it as a PDF.
 */
export function ReportPage({ sessionId }: { sessionId: string }) {
  const report = useReportDocument(sessionId);
  // Starting over swaps in a fresh editor holding the starter report.
  const [round, setRound] = useState(0);

  if (report.error) {
    return (
      <p role="alert" className="text-danger">
        {report.error.message}
      </p>
    );
  }
  if (!report.data) {
    return (
      <div className="mx-auto flex w-full max-w-[52rem] flex-col gap-4">
        <Skeleton className="h-12" />
        <Skeleton className="h-[40rem]" />
      </div>
    );
  }
  return (
    <ReportEditor
      key={round}
      sessionId={sessionId}
      initial={report.data}
      onStartOver={() => setRound((n) => n + 1)}
    />
  );
}

type SaveState = "saved" | "waiting" | "saving" | "failed";

function ReportEditor({
  sessionId,
  initial,
  onStartOver,
}: {
  sessionId: string;
  initial: ReportDocument;
  onStartOver: () => void;
}) {
  const save = useSaveReportDocument(sessionId);
  const reset = useResetReportDocument(sessionId);
  const [cover, setCover] = useState<ReportCover>(initial.cover ?? EMPTY_COVER);
  const [saveState, setSaveState] = useState<SaveState>("saved");
  const [inserting, setInserting] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const coverRef = useRef(cover);
  const timer = useRef<number | null>(null);
  const saveNowRef = useRef<() => void>(() => {});

  const editor = useEditor({
    immediatelyRender: false,
    extensions: [
      StarterKit.configure({
        heading: { levels: [1, 2, 3] },
        // Only what the PDF can print.
        code: false,
        codeBlock: false,
        strike: false,
        link: false,
      }),
      TextAlign.configure({ types: ["heading", "paragraph"] }),
      Placeholder.configure({
        placeholder: "Type here, or press Insert to add a chart…",
      }),
      ChartNode,
      PageBreak,
    ],
    content: initial.doc,
    editorProps: {
      attributes: { class: "report-text", "aria-label": "Report text" },
    },
    onUpdate: () => schedule(),
  });

  const current = useCallback(
    (): ReportDocument | null =>
      editor
        ? { version: 1, cover: coverRef.current, doc: editor.getJSON() }
        : null,
    [editor],
  );

  const saveNow = () => {
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = null;
    const document = current();
    if (!document) return;
    setSaveState("saving");
    save.mutate(document, {
      onSuccess: () => setSaveState((s) => (s === "saving" ? "saved" : s)),
      onError: () => setSaveState("failed"),
    });
  };

  // Timers and the editor call the latest version of saveNow.
  useEffect(() => {
    saveNowRef.current = saveNow;
  });

  function schedule() {
    setSaveState("waiting");
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(
      () => saveNowRef.current(),
      SAVE_AFTER_MS,
    );
  }

  // Leaving the page with a save still waiting: save it now.
  useEffect(
    () => () => {
      if (timer.current) saveNowRef.current();
    },
    [],
  );

  const changeCover = (next: ReportCover) => {
    coverRef.current = next;
    setCover(next);
    schedule();
  };

  const insert = (blocks: Block[]) => {
    setInserting(false);
    if (!editor) return;
    // After the cursor, so a picked chart or selected words are never replaced.
    const at = editor.state.selection.to;
    editor.chain().focus().insertContentAt(at, blocks).scrollIntoView().run();
  };

  const download = async () => {
    const document = current();
    if (!document) return;
    setProblem(null);
    setDownloading(true);
    try {
      await downloadReportPdf(sessionId, document);
    } catch (error) {
      setProblem(
        error instanceof Error ? error.message : "The PDF could not be made.",
      );
    } finally {
      setDownloading(false);
    }
  };

  const startOver = () => {
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = null;
    reset.mutate(undefined, {
      onSuccess: onStartOver,
      onError: (error) => setProblem(error.message),
    });
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col">
          <h2 className="text-xl font-bold tracking-tight">Your report</h2>
          <p className="text-sm text-ink-muted">
            Click anywhere on the page to change it. It saves by itself.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <SaveStatus state={saveState} onRetry={() => saveNowRef.current()} />
          {confirming ? (
            <span className="flex items-center gap-2 rounded-lg border border-rule bg-surface px-2 py-1 text-sm">
              Throw away your changes?
              <Button
                size="sm"
                variant="danger"
                onClick={startOver}
                disabled={reset.isPending}
              >
                Yes, start over
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setConfirming(false)}
              >
                Keep
              </Button>
            </span>
          ) : (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setConfirming(true)}
            >
              <RotateCcw aria-hidden />
              Start over
            </Button>
          )}
          <Button
            size="sm"
            onClick={download}
            disabled={!editor || downloading}
          >
            {downloading ? (
              <Loader2 aria-hidden className="animate-spin" />
            ) : (
              <FileDown aria-hidden />
            )}
            {downloading ? "Making the PDF…" : "Download PDF"}
          </Button>
        </div>
      </div>
      {problem && (
        <p role="alert" className="text-sm text-danger">
          {problem}
        </p>
      )}

      <div className="-mx-4 bg-terrain px-2 py-4 sm:mx-0 sm:rounded-xl sm:px-6 sm:py-6">
        <div className="sticky top-0 z-20 mx-auto mb-4 max-w-[52rem] rounded-xl border border-rule bg-paper shadow-sm">
          {editor ? (
            <Toolbar editor={editor} onInsert={() => setInserting(true)} />
          ) : (
            <div className="h-12" />
          )}
        </div>

        <article className="mx-auto flex max-w-[52rem] flex-col rounded-sm border border-rule bg-paper px-4 py-8 shadow-md sm:px-16 sm:py-14">
          <CoverEditor cover={cover} onChange={changeCover} />
          <div
            aria-hidden
            className="-mx-4 my-10 flex items-center gap-3 text-xs font-semibold tracking-wide text-ink-muted uppercase sm:-mx-16"
          >
            <span className="h-3 flex-1 bg-terrain" />
            Page 2
            <span className="h-3 flex-1 bg-terrain" />
          </div>
          {editor ? (
            <EditorContent editor={editor} />
          ) : (
            <Skeleton className="h-96" />
          )}
        </article>
      </div>

      {inserting && (
        <InsertPanel
          sessionId={sessionId}
          onInsert={insert}
          onClose={() => setInserting(false)}
        />
      )}
    </div>
  );
}

function SaveStatus({
  state,
  onRetry,
}: {
  state: SaveState;
  onRetry: () => void;
}) {
  if (state === "failed") {
    return (
      <span
        role="status"
        className="flex items-center gap-1.5 text-sm text-danger"
      >
        <CloudOff aria-hidden className="size-4" />
        Not saved.
        <button
          type="button"
          onClick={onRetry}
          className="font-semibold underline underline-offset-4"
        >
          Try again
        </button>
      </span>
    );
  }
  return (
    <span
      role="status"
      className="flex items-center gap-1.5 text-sm text-ink-muted"
    >
      {state === "saved" ? (
        <Check aria-hidden className="size-4 text-ok" />
      ) : (
        <Loader2 aria-hidden className="size-4 animate-spin" />
      )}
      {state === "saved" ? "Saved" : "Saving…"}
    </span>
  );
}
