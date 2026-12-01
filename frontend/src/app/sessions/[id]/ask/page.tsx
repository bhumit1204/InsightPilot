import { Suspense } from "react";

import { AskPage } from "@/components/session/pages/ask-page";

export const metadata = { title: "Ask" };

export default function Page({ params }: PageProps<"/sessions/[id]/ask">) {
  return (
    <Suspense fallback={null}>
      {params.then(({ id }) => (
        <AskPage sessionId={id} />
      ))}
    </Suspense>
  );
}
