/**
 * Reading Diebold-Mariano results (ADR 0018). A gain is called significant only with enough paired
 * forecasts and a one-sided p-value below 5 %; the same thresholds as the worker.
 */

export const MIN_PAIRS = 30;
export const SIGNIFICANCE = 0.05;

export type SignificanceVerdict = "better" | "worse" | "no-difference" | "too-few";

export function significance(
  n: number,
  pValue: number | null,
  skill: number | null,
): SignificanceVerdict {
  if (n < MIN_PAIRS || pValue === null) return "too-few";
  if (pValue < SIGNIFICANCE) return "better";
  // One-sided p of "model better" above 95 %: the benchmark is significantly better.
  if (pValue > 1 - SIGNIFICANCE && (skill ?? 0) < 0) return "worse";
  return "no-difference";
}

export const VERDICT_TEXT: Record<SignificanceVerdict, string> = {
  better: "Significantly better",
  worse: "Significantly worse",
  "no-difference": "No significant difference",
  "too-few": `Too few forecasts (< ${MIN_PAIRS})`,
};

/** Names of benchmarks that are not obvious from their key. */
const KNOWN_BENCHMARKS: Record<string, string> = { rte: "RTE's day-ahead forecast" };

/** Display name of a benchmark key. */
export function benchmarkLabel(
  key: string,
  names: Record<string, string> = KNOWN_BENCHMARKS,
): string {
  const version = /^model:[a-z0-9_]+@(.+)$/.exec(key);
  if (version) return `Model version ${version[1]}`;
  return names[key] ?? key.charAt(0).toUpperCase() + key.slice(1);
}

/** p-values as a reader expects them: "< 0.001" rather than 0.000. */
export function formatPValue(p: number | null): string {
  if (p === null) return "—";
  if (p < 0.001) return "< 0.001";
  return p.toFixed(3);
}
