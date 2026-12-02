"use client";

import {
  Compass,
  Database,
  FileText,
  LayoutDashboard,
  LayoutGrid,
  MessagesSquare,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { rememberedQuery } from "@/components/analysis/use-view";
import { cn } from "@/lib/cn";

const TABS = [
  { path: "", label: "Overview", icon: LayoutDashboard, hint: "Start here" },
  {
    path: "/explore",
    label: "Explore",
    icon: Compass,
    hint: "Charts you can change",
  },
  {
    path: "/ask",
    label: "Ask",
    icon: MessagesSquare,
    hint: "Questions and answers",
  },
  {
    path: "/dashboard",
    label: "Dashboard",
    icon: LayoutGrid,
    hint: "Your own board",
  },
  {
    path: "/report",
    label: "Report",
    icon: FileText,
    hint: "Write and download",
  },
  { path: "/data", label: "Data", icon: Database, hint: "Columns and tidy-up" },
] as const;

/** One tab per job. On phones the same tabs sit in a bar along the bottom of the screen. */
export function SessionTabs({ sessionId }: { sessionId: string }) {
  const pathname = usePathname();
  const router = useRouter();
  const base = `/sessions/${sessionId}`;
  const active =
    TABS.find((t) => t.path && pathname === base + t.path)?.path ?? "";

  const links = (className: string, compact: boolean) =>
    TABS.map((tab) => {
      const href = base + tab.path;
      const current = tab.path === active;
      return (
        <Link
          key={tab.label}
          href={href}
          aria-current={current ? "page" : undefined}
          onClick={(event) => {
            // Coming back to Explore keeps the choices made there.
            const query = rememberedQuery(href);
            if (query && !event.metaKey && !event.ctrlKey) {
              event.preventDefault();
              router.push(`${href}?${query}`);
            }
          }}
          className={cn(
            className,
            current ? "text-chart-blue" : "text-ink-muted hover:text-ink",
          )}
        >
          <tab.icon aria-hidden className={compact ? "size-5" : "size-4"} />
          <span>{tab.label}</span>
          {!compact && (
            <span
              aria-hidden
              className={cn(
                "absolute inset-x-2 -bottom-px h-0.5 rounded-full",
                current ? "bg-chart-blue" : "bg-transparent",
              )}
            />
          )}
        </Link>
      );
    });

  return (
    <>
      <nav
        aria-label="Sections"
        className="hidden border-b border-rule sm:block print:hidden"
      >
        <div className="flex gap-1">
          {links(
            "relative flex items-center gap-2 px-3 py-3 text-sm font-semibold",
            false,
          )}
        </div>
      </nav>
      <nav
        aria-label="Sections"
        className="fixed inset-x-0 bottom-0 z-30 print:hidden grid grid-cols-6 border-t border-rule bg-paper pb-[env(safe-area-inset-bottom)] sm:hidden"
      >
        {links(
          "flex flex-col items-center gap-0.5 py-2 text-[11px] font-semibold",
          true,
        )}
      </nav>
    </>
  );
}
