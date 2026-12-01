import { Suspense } from "react";

import { SessionShell } from "@/components/session/session-shell";

export default function SessionLayout({ params, children }: LayoutProps<"/sessions/[id]">) {
  return (
    <main className="mx-auto flex w-full max-w-6xl flex-col gap-8 px-4 py-8 sm:px-6">
      {/* The session ID is only known at request time, so it is read inside Suspense. */}
      <Suspense fallback={null}>
        {params.then(({ id }) => (
          <SessionShell sessionId={id}>{children}</SessionShell>
        ))}
      </Suspense>
    </main>
  );
}
