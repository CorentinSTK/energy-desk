/**
 * Research notes and trade ideas published on /research. Each note is written by the author; the
 * site version leaves out licensed data (broker curves, Bloomberg series) and links to the full note
 * on request. Figures from the site's own series are read live; others are cited with their source.
 */

export type NoteKind = "Trade idea" | "Research";

/** Where a trade idea stands: waiting for its entry, in a position, or closed. */
export type NoteStatus = "Waiting for entry" | "Open" | "Closed";

export interface ResearchNote {
  slug: string;
  kind: NoteKind;
  title: string;
  subtitle: string;
  /** Date of the original note (ISO). */
  published: string;
  /** Date of the latest update on the site (ISO). */
  updated: string;
  status: NoteStatus;
  summary: string;
  commodity: "crude" | "products" | "natgas" | "power";
}

export const RESEARCH_NOTES: ResearchNote[] = [
  {
    slug: "diesel-cracks-2027",
    kind: "Trade idea",
    title: "Diesel cracks: right story, wrong price",
    subtitle:
      "Why I would not trade the 2027 ICE Gasoil/Brent crack at $58.5/bbl, and the level at which I would buy it",
    published: "2026-10-07",
    updated: "2026-12-02",
    status: "Waiting for entry",
    summary:
      "Long distillates against crude is the right fundamental view, but the 2027 curve already prices it plus a geopolitical premium. No position at $58.5; a conditional long on a headline washout to $42–45, with exits tied to the fundamentals.",
    commodity: "products",
  },
];

export function noteBySlug(slug: string): ResearchNote | undefined {
  return RESEARCH_NOTES.find((n) => n.slug === slug);
}
