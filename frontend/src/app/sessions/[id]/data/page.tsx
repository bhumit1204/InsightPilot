import { Suspense } from "react";

import { DataPage } from "@/components/session/pages/data-page";

export const metadata = { title: "Your data" };

export default function Page({ params }: PageProps<"/sessions/[id]/data">) {
  return (
    <Suspense fallback={null}>
      {params.then(({ id }) => (
        <DataPage sessionId={id} />
      ))}
    </Suspense>
  );
}
