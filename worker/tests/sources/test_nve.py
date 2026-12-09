from datetime import UTC, datetime

import pytest

from worker.sources.nve import UnexpectedResponse, parse_rows

ROWS = [
    {
        "dato_Id": "2026-11-29",
        "omrType": "NO",
        "omrnr": 0,
        "fyllingsgrad": 0.6278278,
        "fylling_TWh": 54.895744,
    },
    {
        "dato_Id": "2026-11-22",
        "omrType": "NO",
        "omrnr": 0,
        "fyllingsgrad": 0.66,
        "fylling_TWh": 57.7,
    },
    {
        "dato_Id": "2026-11-29",
        "omrType": "EL",
        "omrnr": 1,
        "fyllingsgrad": 0.68,
        "fylling_TWh": 4.1,
    },
    {
        "dato_Id": "2026-11-29",
        "omrType": "VASS",
        "omrnr": 1,
        "fyllingsgrad": 0.5,
        "fylling_TWh": 9.0,
    },
    {
        "dato_Id": "2026-11-15",
        "omrType": "NO",
        "omrnr": 0,
        "fyllingsgrad": None,
        "fylling_TWh": None,
    },
]


def test_energy_of_one_area_in_date_order() -> None:
    obs = parse_rows(ROWS, "NO|0|twh", "nve.no.reservoir_energy")
    assert [(o.ts, o.value) for o in obs] == [
        (datetime(2026, 11, 22, tzinfo=UTC), 57.7),
        (datetime(2026, 11, 29, tzinfo=UTC), 54.895744),
    ]
    assert all(o.series_code == "nve.no.reservoir_energy" for o in obs)


def test_share_is_stored_in_percent_and_areas_are_not_mixed() -> None:
    [obs] = parse_rows(ROWS, "EL|1|share", "nve.no1.reservoir_share")
    assert obs.value == pytest.approx(68.0)


def test_not_a_list_is_an_error_not_empty_data() -> None:
    with pytest.raises(UnexpectedResponse):
        parse_rows({"error": "maintenance"}, "NO|0|twh", "x")
