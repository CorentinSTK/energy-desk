-- 013 — Forecast evaluation beyond MAE (ADR 0018).
--
-- market.forecast_evaluations: one row per model version, kind (live or backtest), horizon and
-- benchmark, written by the worker after each run (worker/forecast/evaluation.py). A benchmark is a
-- baseline stored with the forecasts ("naive", "seasonal", "rte"…) or another model version
-- ("model:<id>@<version>"). The Diebold-Mariano statistic uses the Harvey-Leybourne-Newbold
-- correction; p_value is one-sided ("the model's absolute error is lower"). dm_stat and p_value are
-- null below 30 paired forecasts.
--
-- web.forecast_intervals: quality of the stored 90 % intervals per model version, kind and horizon:
-- coverage, mean width and the interval score of Gneiting and Raftery (2007), which adds 20 × the
-- miss distance to the width for 90 % intervals (lower is better).

create table market.forecast_evaluations (
    model_id      text not null references market.forecast_models (id),
    version       text not null,
    kind          text not null check (kind in ('live', 'backtest')),
    horizon       integer not null check (horizon > 0),
    benchmark     text not null check (benchmark ~ '^[a-z0-9_:@.]+$'),
    n             integer not null check (n > 0),
    mae_model     double precision not null,
    mae_benchmark double precision not null,
    skill         double precision,
    dm_stat       double precision,
    p_value       double precision check (p_value is null or (p_value >= 0 and p_value <= 1)),
    computed_at   timestamptz not null default now(),
    primary key (model_id, version, kind, horizon, benchmark)
);

alter table market.forecast_evaluations enable row level security;

create view web.forecast_evaluations as
select model_id, version, kind, horizon, benchmark, n, mae_model, mae_benchmark, skill, dm_stat,
       p_value, computed_at
from market.forecast_evaluations;

create view web.forecast_intervals as
select
    model_id, version, kind, horizon,
    count(*)::integer as n,
    avg(case when realised between lo90 and hi90 then 1.0 else 0.0 end)::double precision
        as coverage90,
    avg(hi90 - lo90) as mean_width,
    avg((hi90 - lo90)
        + 20 * greatest(lo90 - realised, 0)
        + 20 * greatest(realised - hi90, 0)) as interval_score
from web.forecasts
where realised is not null and lo90 is not null
group by model_id, version, kind, horizon;

grant select on web.forecast_evaluations, web.forecast_intervals to web_reader;
