"use client";

import { Check, Info, X } from "lucide-react";
import { useState } from "react";

import { useSessionInfo } from "@/lib/api/hooks";

const dismissKey = (id: string) => `readiness-seen:${id}`;

/**
 * What this file is ready for, checked on upload, and anything worth knowing about it.
 * Shown until closed, so nobody finds a blank section without knowing why.
 */
export function Readiness({ sessionId }: { sessionId: string }) {
  const readiness = useSessionInfo(sessionId).data?.readiness;
  const [closed, setClosed] = useState(() => {
    try {
      return sessionStorage.getItem(dismissKey(sessionId)) === "1";
    } catch {
      return false;
    }
  });
  if (!readiness || closed) return null;
  const notReady = readiness.ready_for.filter((r) => !r.ready);
  if (!notReady.length && !readiness.warnings.length) return null;

  const close = () => {
    setClosed(true);
    try {
      sessionStorage.setItem(dismissKey(sessionId), "1");
    } catch {
      // Private windows may refuse storage; the note just shows again next time.
    }
  };

  return (
    <section
      aria-label="About this file"
      className="relative flex flex-col gap-3 rounded-lg border border-rule bg-surface p-4 pr-12"
    >
      <button
        type="button"
        onClick={close}
        aria-label="Close this note"
        className="absolute top-3 right-3 rounded-md p-1.5 text-ink-muted hover:bg-terrain hover:text-ink"
      >
        <X aria-hidden className="size-4" />
      </button>
      <h2 className="flex items-center gap-2 font-bold">
        <Info aria-hidden className="size-4 text-chart-blue" />
        About this file
      </h2>
      <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-sm">
        {readiness.ready_for.map((item) => (
          <li key={item.name} className="flex items-start gap-1.5">
            {item.ready ? (
              <Check aria-label="Ready" className="mt-0.5 size-4 shrink-0 text-ok" />
            ) : (
              <X aria-label="Not available" className="mt-0.5 size-4 shrink-0 text-ink-muted" />
            )}
            <span className={item.ready ? "" : "text-ink-muted"}>
              {item.name}
              {!item.ready && item.why && <span className="text-xs"> ({item.why})</span>}
            </span>
          </li>
        ))}
      </ul>
      {readiness.warnings.length > 0 && (
        <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-ink-muted">
          {readiness.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
