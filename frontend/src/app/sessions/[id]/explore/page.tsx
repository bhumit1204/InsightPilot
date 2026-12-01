import { Suspense } from "react";

import { ExplorePage } from "@/components/session/pages/explore-page";

export const metadata = { title: "Explore" };

export default function Page({ params }: PageProps<"/sessions/[id]/explore">) {
  return (
    <Suspense fallback={null}>
      {params.then(({ id }) => (
        <ExplorePage sessionId={id} />
      ))}
    </Suspense>
  );
}
