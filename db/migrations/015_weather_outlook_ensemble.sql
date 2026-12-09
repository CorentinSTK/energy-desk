-- 015 — Ensemble spread of the weather outlook (ADR 0027): the 10th, 50th and 90th percentiles of
-- the ECMWF ensemble's 51 runs for each outlook row, and how many runs they come from. Null for rows
-- stored before this migration or when the ensemble was unavailable (shown as a gap).

alter table market.weather_outlook
    add column ensemble_p10 double precision,
    add column ensemble_p50 double precision,
    add column ensemble_p90 double precision,
    add column ensemble_members integer check (ensemble_members is null or ensemble_members > 0),
    add check ((ensemble_p10 is null) = (ensemble_p90 is null)
               and (ensemble_p10 is null) = (ensemble_p50 is null)),
    add check (ensemble_p10 is null
               or (ensemble_p10 <= ensemble_p50 and ensemble_p50 <= ensemble_p90));

-- New columns go at the end, which `create or replace view` allows; the grant is kept.
create or replace view web.weather_outlook as
select issued_on, variable, target_day, forecast, normal, normal_min, normal_max, unit, source,
       ensemble_p10, ensemble_p50, ensemble_p90, ensemble_members
from market.weather_outlook
where issued_on = (select max(issued_on) from market.weather_outlook);
