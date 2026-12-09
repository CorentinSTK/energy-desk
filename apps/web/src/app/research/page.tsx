import type { Metadata } from "next";
import Link from "next/link";

import { Card, CardContent } from "@/components/ui/card";
import { formatDate } from "@/lib/format";
import { type NoteKind, RESEARCH_NOTES } from "@/lib/research/notes";
import { AUTHOR } from "@/lib/site";
import { cn } from "@/lib/utils";

/** Research notes and trade ideas are told apart at a glance. */
const KIND_STYLE: Record<NoteKind, string> = {
  Research: "border-primary/50 bg-primary/10 text-primary",
  "Trade idea": "border-warning/50 bg-warning/10 text-warning",
};

export const metadata: Metadata = {
  title: "Research — Energy Desk",
  description:
    "Trade ideas and research notes on energy markets, each dated, with its reasoning, its exits and what happened since.",
};

export default function ResearchPage() {
  return (
    <main className="mx-auto w-full max-w-4xl space-y-8 px-4 py-8">
      <header className="max-w-3xl space-y-2">
        <h1 className="text-3xl font-semibold tracking-tight">Research</h1>
        <p className="text-text-secondary">
          Trade ideas and research notes. Each is dated and kept as written; what happened next is
          added below it, including when the idea was wrong. Site versions leave out licensed data.
        </p>
      </header>
      <ul className="space-y-4">
        {RESEARCH_NOTES.map((note) => (
          <li key={note.slug}>
            <Card className="transition-colors hover:bg-muted/40">
              <CardContent className="space-y-2">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span
                    className={cn(
                      "rounded-full border px-2 py-0.5 font-medium",
                      KIND_STYLE[note.kind],
                    )}
                  >
                    {note.kind}
                  </span>
                  {note.status && (
                    <span className="rounded-full bg-muted px-2 py-0.5 text-text-secondary">
                      {note.status}
                    </span>
                  )}
                  <span className="text-muted-foreground">
                    {note.publishedLabel ?? formatDate(note.published)} · updated{" "}
                    {formatDate(note.updated)}
                  </span>
                </div>
                <h2 className="text-lg font-semibold">
                  <Link href={`/research/${note.slug}`} className="hover:underline">
                    {note.title}
                  </Link>
                </h2>
                <p className="text-sm text-text-secondary">{note.summary}</p>
              </CardContent>
            </Card>
          </li>
        ))}
      </ul>
      <p className="text-sm text-text-secondary">
        To test a rule on the site&apos;s series yourself, with costs and a control period, see the{" "}
        <Link href="/lab" className="text-primary underline underline-offset-2">
          Lab
        </Link>
        .
      </p>
      <p className="text-xs text-muted-foreground">
        Independent research by {AUTHOR.name}, for discussion; not investment advice.
      </p>
    </main>
  );
}
