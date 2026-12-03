-- 014 — Weather outlook (ADR 0022): the weather forecasts the site shows for the next ten days,
-- stored with the normal they are compared with. Forecasts never go into market.observations,
-- which holds outcomes only; this table is the traceable record of what the outlook page displays.
--
-- One row per issue day, variable and target day. A re-run on the same day replaces that day's rows
-- (a display table, not the forecast registry, whose live rows are immutable).

create table market.weather_outlook (
    issued_on   date not null,
    variable    text not null check (variable in ('fr_temperature', 'de_wind', 'de_solar')),
    target_day  date not null,
    forecast    double precision not null,
    normal      double precision,
    normal_min  double precision,
    normal_max  double precision,
    unit        text not null,
    source      text not null,
    created_at  timestamptz not null default now(),
    primary key (issued_on, variable, target_day),
    check (target_day >= issued_on)
);

alter table market.weather_outlook enable row level security;

create view web.weather_outlook as
select issued_on, variable, target_day, forecast, normal, normal_min, normal_max, unit, source
from market.weather_outlook
where issued_on = (select max(issued_on) from market.weather_outlook);

grant select on web.weather_outlook to web_reader;
