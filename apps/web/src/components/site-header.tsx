import Link from "next/link";

import { SiteNav, SiteNavRow } from "@/components/site-nav";
import { ThemeToggle } from "@/components/theme-toggle";

/** The brand mark: the author's initials on the accent colour. Decorative; the name carries the meaning. */
function LogoMark() {
  return (
    <svg viewBox="0 0 24 24" className="size-7 shrink-0" aria-hidden>
      <rect width="24" height="24" rx="6" fill="var(--primary)" />
      <text
        x="12"
        y="16.2"
        textAnchor="middle"
        fontSize="11"
        fontWeight="700"
        letterSpacing="-0.4"
        fill="var(--primary-foreground)"
        fontFamily="var(--font-inter), system-ui, sans-serif"
      >
        CS
      </text>
    </svg>
  );
}

/** Site-wide header: name, navigation, theme toggle. The style guide is deliberately not linked.
 * Sticky through an arbitrary property, not the `sticky` class: content blockers' annoyance lists hide
 * elements with that class, which removed the whole header for some visitors (9 Dec 2026). */
export function SiteHeader() {
  return (
    <header className="[position:sticky] top-0 z-40 border-b bg-background/85 backdrop-blur-md supports-[backdrop-filter]:bg-background/70">
      <div className="mx-auto flex h-14 w-full max-w-7xl items-center justify-between gap-3 px-4">
        <Link href="/" className="flex shrink-0 items-center gap-2 font-semibold tracking-tight">
          <LogoMark />
          <span>Energy Desk</span>
        </Link>
        <div className="flex min-w-0 items-center gap-1">
          <SiteNav />
          <ThemeToggle />
        </div>
      </div>
      <div className="mx-auto hidden w-full max-w-7xl px-4 pb-2 min-[640px]:block min-[880px]:hidden">
        <SiteNavRow />
      </div>
    </header>
  );
}
