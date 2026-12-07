import "server-only";

import { cacheLife } from "next/cache";

import { ISO_UTC } from "./db";
import { query } from "./query";

export type ForecastKind = "live" | "backtest";

/** One row of `web.forecast_scores` (migration 007): scored forecasts of one model version. */
export interface ForecastScore {
  modelId: string;
  version: string;
  kind: ForecastKind;
  horizon: number;
  n: number;
  mae: number;
  rmse: number;
  bias: number;
  maeNaive: number | null;
  maeSeasonal: number | null;
  /** 1 − MAE(model) / MAE(baseline), on the targets that baseline covers. Positive = better. */
  skillNaive: number | null;
  skillSeasonal: number | null;
  coverage90: number | null;
  nIntervals: number;
}

/** One forecast with its realised value (null until published). */
export interface ForecastRow {
  issuedAt: string;
  targetTs: string;
  horizon: number;
  point: number;
  lo90: number | null;
  hi90: number | null;
  realised: number | null;
  naive: number | null;
  seasonal: number | null;
  /** RTE's own day-ahead forecast, stored as a benchmark by the French demand model (ADR 0020). */
  rte: number | null;
  inputs: Record<string, unknown>;
}

const num = (v: unknown) => (v === null || v === undefined ? null : Number(v));

export async function getScores(modelId: string): Promise<ForecastScore[]> {
  // In-memory first (free, per server instance), then the shared remote cache:
  // a remote read only on a local miss (Vercel bills remote reads).
  "use cache";
  cacheLife("hours");
  return getScoresRemote(modelId);
}

async function getScoresRemote(modelId: string): Promise<ForecastScore[]> {
  "use cache: remote";
  cacheLife("hours");
  const rows = await query(
    "getScores",
    (sql) => sql`
    select model_id, version, kind, horizon, n, mae, rmse, bias, mae_naive, mae_seasonal,
           skill_naive, skill_seasonal, coverage90, n_intervals
    from web.forecast_scores
    where model_id = ${modelId}
    order by kind, horizon
  `,
  );
  return rows.map((r) => ({
    modelId: r.model_id as string,
    version: r.version as string,
    kind: r.kind as ForecastKind,
    horizon: Number(r.horizon),
    n: Number(r.n),
    mae: Number(r.mae),
    rmse: Number(r.rmse),
    bias: Number(r.bias),
    maeNaive: num(r.mae_naive),
    maeSeasonal: num(r.mae_seasonal),
    skillNaive: num(r.skill_naive),
    skillSeasonal: num(r.skill_seasonal),
    coverage90: num(r.coverage90),
    nIntervals: Number(r.n_intervals),
  }));
}

/** Forecasts of the latest version of one model, kind and horizon whose target is on or after
 * `fromIso`, oldest first. */
export async function getForecasts(
  modelId: string,
  kind: ForecastKind,
  horizon: number,
  fromIso: string,
): Promise<ForecastRow[]> {
  // In-memory first (free, per server instance), then the shared remote cache:
  // a remote read only on a local miss (Vercel bills remote reads).
  "use cache";
  cacheLife("hours");
  return getForecastsRemote(modelId, kind, horizon, fromIso);
}

async function getForecastsRemote(
  modelId: string,
  kind: ForecastKind,
  horizon: number,
  fromIso: string,
): Promise<ForecastRow[]> {
  "use cache: remote";
  cacheLife("hours");
  const rows = await query(
    "getForecasts",
    (sql) => sql`
    select to_char(issued_at at time zone 'UTC', ${ISO_UTC}) as issued_at,
           to_char(target_ts at time zone 'UTC', ${ISO_UTC}) as target_ts,
           horizon, point, lo90, hi90, realised,
           (baselines ->> 'naive')::double precision as naive,
           (baselines ->> 'seasonal')::double precision as seasonal,
           (baselines ->> 'rte')::double precision as rte,
           inputs
    from web.forecasts
    where model_id = ${modelId} and kind = ${kind} and horizon = ${horizon}
      and target_ts >= ${fromIso}::timestamptz
      -- The current version only: an older version's backtest covers the same targets.
      and version = (select max(version) from web.forecasts
                     where model_id = ${modelId} and kind = ${kind})
    order by target_ts, issued_at
  `,
  );
  return rows.map(toRow);
}

/** The latest live forecasts of a model (every horizon of the last issue date). */
export async function getLatestLive(modelId: string): Promise<ForecastRow[]> {
  // In-memory first (free, per server instance), then the shared remote cache:
  // a remote read only on a local miss (Vercel bills remote reads).
  "use cache";
  cacheLife("hours");
  return getLatestLiveRemote(modelId);
}

async function getLatestLiveRemote(modelId: string): Promise<ForecastRow[]> {
  "use cache: remote";
  cacheLife("hours");
  const rows = await query(
    "getLatestLive",
    (sql) => sql`
    select to_char(issued_at at time zone 'UTC', ${ISO_UTC}) as issued_at,
           to_char(target_ts at time zone 'UTC', ${ISO_UTC}) as target_ts,
           horizon, point, lo90, hi90, realised,
           (baselines ->> 'naive')::double precision as naive,
           (baselines ->> 'seasonal')::double precision as seasonal,
           (baselines ->> 'rte')::double precision as rte,
           inputs
    from web.forecasts
    where model_id = ${modelId} and kind = 'live'
      and issued_at = (select max(issued_at) from web.forecasts
                       where model_id = ${modelId} and kind = 'live')
    order by horizon
  `,
  );
  return rows.map(toRow);
}

function toRow(r: Record<string, unknown>): ForecastRow {
  return {
    issuedAt: r.issued_at as string,
    targetTs: r.target_ts as string,
    horizon: Number(r.horizon),
    point: Number(r.point),
    lo90: num(r.lo90),
    hi90: num(r.hi90),
    realised: num(r.realised),
    naive: num(r.naive),
    seasonal: num(r.seasonal),
    rte: num(r.rte),
    inputs: (r.inputs as Record<string, unknown>) ?? {},
  };
}

/** One row of `web.forecast_evaluations` (migration 013, ADR 0018). */
export interface ForecastEvaluation {
  version: string;
  kind: ForecastKind;
  horizon: number;
  /** A stored baseline ("naive", "seasonal", "rte") or another version ("model:<id>@<version>"). */
  benchmark: string;
  n: number;
  maeModel: number;
  maeBenchmark: number;
  skill: number | null;
  /** Diebold-Mariano statistic (HLN-corrected); negative = the model's errors are smaller. */
  dmStat: number | null;
  /** One-sided p-value of "the model is more accurate"; null below 30 paired forecasts. */
  pValue: number | null;
}

/** One row of `web.forecast_intervals`: quality of the stored 90 % intervals. */
export interface IntervalQuality {
  version: string;
  kind: ForecastKind;
  horizon: number;
  n: number;
  coverage90: number;
  meanWidth: number;
  /** Width plus 20 × each miss distance (Gneiting and Raftery, 2007); lower is better. */
  intervalScore: number;
}

export async function getEvaluations(modelId: string): Promise<ForecastEvaluation[]> {
  // In-memory first (free, per server instance), then the shared remote cache:
  // a remote read only on a local miss (Vercel bills remote reads).
  "use cache";
  cacheLife("hours");
  return getEvaluationsRemote(modelId);
}

async function getEvaluationsRemote(modelId: string): Promise<ForecastEvaluation[]> {
  "use cache: remote";
  cacheLife("hours");
  const rows = await query(
    "getEvaluations",
    (sql) => sql`
    select version, kind, horizon, benchmark, n, mae_model, mae_benchmark, skill, dm_stat, p_value
    from web.forecast_evaluations
    where model_id = ${modelId}
    order by kind desc, version desc, horizon, benchmark
  `,
  );
  return rows.map((r) => ({
    version: r.version as string,
    kind: r.kind as ForecastKind,
    horizon: Number(r.horizon),
    benchmark: r.benchmark as string,
    n: Number(r.n),
    maeModel: Number(r.mae_model),
    maeBenchmark: Number(r.mae_benchmark),
    skill: num(r.skill),
    dmStat: num(r.dm_stat),
    pValue: num(r.p_value),
  }));
}

export async function getIntervalQuality(modelId: string): Promise<IntervalQuality[]> {
  // In-memory first (free, per server instance), then the shared remote cache:
  // a remote read only on a local miss (Vercel bills remote reads).
  "use cache";
  cacheLife("hours");
  return getIntervalQualityRemote(modelId);
}

async function getIntervalQualityRemote(modelId: string): Promise<IntervalQuality[]> {
  "use cache: remote";
  cacheLife("hours");
  const rows = await query(
    "getIntervalQuality",
    (sql) => sql`
    select version, kind, horizon, n, coverage90, mean_width, interval_score
    from web.forecast_intervals
    where model_id = ${modelId}
    order by kind desc, version desc, horizon
  `,
  );
  return rows.map((r) => ({
    version: r.version as string,
    kind: r.kind as ForecastKind,
    horizon: Number(r.horizon),
    n: Number(r.n),
    coverage90: Number(r.coverage90),
    meanWidth: Number(r.mean_width),
    intervalScore: Number(r.interval_score),
  }));
}

/** The latest scored live forecast of each model (shortest horizon), for the morning page. */
export interface ScoredForecast {
  modelId: string;
  version: string;
  targetTs: string;
  horizon: number;
  point: number;
  realised: number;
  naive: number | null;
  rte: number | null;
}

export async function getLatestScoredLive(): Promise<ScoredForecast[]> {
  // In-memory first (free, per server instance), then the shared remote cache:
  // a remote read only on a local miss (Vercel bills remote reads).
  "use cache";
  cacheLife("hours");
  return getLatestScoredLiveRemote();
}

async function getLatestScoredLiveRemote(): Promise<ScoredForecast[]> {
  "use cache: remote";
  cacheLife("hours");
  const rows = await query(
    "getLatestScoredLive",
    (sql) => sql`
    select distinct on (model_id) model_id, version,
           to_char(target_ts at time zone 'UTC', ${ISO_UTC}) as target_ts, horizon, point, realised,
           (baselines ->> 'naive')::double precision as naive,
           (baselines ->> 'rte')::double precision as rte
    from web.forecasts
    where kind = 'live' and realised is not null
    order by model_id, target_ts desc, horizon
  `,
  );
  return rows.map((r) => ({
    modelId: r.model_id as string,
    version: r.version as string,
    targetTs: r.target_ts as string,
    horizon: Number(r.horizon),
    point: Number(r.point),
    realised: Number(r.realised),
    naive: num(r.naive),
    rte: num(r.rte),
  }));
}
