"use client";

import { FileText } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { buttonVariants } from "@/components/ui/button";

/** To the Report tab, where the report is written and downloaded. Hidden once there. */
export function ReportLink({ sessionId }: { sessionId: string }) {
  const href = `/sessions/${sessionId}/report`;
  if (usePathname() === href) return null;
  return (
    <Link
      href={href}
      className={buttonVariants({ variant: "secondary", size: "sm" })}
    >
      <FileText aria-hidden className="size-4" />
      Make a report
    </Link>
  );
}
