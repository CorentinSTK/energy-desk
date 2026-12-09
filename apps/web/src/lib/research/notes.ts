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
  /** Shown instead of the date when the original note gives only a month (e.g. "June 2026"). */
  publishedLabel?: string;
  /** Date of the latest update on the site (ISO). */
  updated: string;
  /** Trade ideas only: where the idea stands. */
  status?: NoteStatus;
  summary: string;
  commodity: "crude" | "products" | "natgas" | "power";
}

export const RESEARCH_NOTES: ResearchNote[] = [
  {
    slug: "brent-volatility",
    kind: "Research",
    title: "Can machine learning forecast Brent volatility?",
    subtitle:
      "Seven models of next week's Brent volatility, walk-forward from 2010 on free daily data: the simple HAR model is not beaten",
    published: "2026-12-09",
    updated: "2026-12-09",
    summary:
      "Volatility, unlike the price, is forecastable. On daily EIA closes, a gradient-boosting model does significantly worse than the classic HAR, and a hybrid adds nothing; GARCH and EWMA tie with HAR. Why, and what data would change the answer.",
    commodity: "crude",
  },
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
  {
    slug: "totalenergies-diesel-option",
    kind: "Research",
    title: "The diesel option TotalEnergies already gives away",
    subtitle:
      "Price caps at the pump are free call options. What if TotalEnergies priced them and sold them to the fleets that need them?",
    published: "2026-06-01",
    publishedLabel: "June 2026",
    updated: "2026-12-02",
    summary:
      "TotalEnergies' diesel price caps are calls written for free. Priced on the French pump price, a one-year cap is worth about 8.5 ct/L; sold to professional fleets it would earn little, but an integrated major is the one seller that can carry its crisis tail.",
    commodity: "products",
  },
];

export function noteBySlug(slug: string): ResearchNote | undefined {
  return RESEARCH_NOTES.find((n) => n.slug === slug);
}
