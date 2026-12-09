import data from "./brent-vol.json";

/** Results of worker/scripts/research_brent_vol.py (ADR 0029): never edited by hand. */
export const BRENT_VOL = data;

export type VolModel = "naive" | "ewma" | "garch" | "har" | "har_l" | "boosting" | "hybrid";

export const VOL_MODEL_NAMES: Record<VolModel, string> = {
  naive: "Naive (last five days)",
  ewma: "EWMA (RiskMetrics, λ = 0.94)",
  garch: "GARCH(1,1)",
  har: "HAR (Corsi, 2009)",
  har_l: "HAR with leverage",
  boosting: "Gradient boosting",
  hybrid: "HAR + boosting on its residuals",
};

/** Rule: one-sided Diebold-Mariano p-value against HAR, read both ways at 5 %. */
export function verdictVsHar(p: number | null): string {
  if (p === null) return "Reference";
  if (p < 0.05) return "Better than HAR";
  if (p > 0.95) return "Worse than HAR";
  return "No significant difference";
}
