"""The forecast command line can resolve every registered model before reading the database."""

import psycopg
import pytest

from worker.forecast.__main__ import MODEL_CLASSES, build_models, model_inputs, with_retries
from worker.forecast.data import History


@pytest.mark.parametrize("model_id", list(MODEL_CLASSES))
def test_every_model_has_its_inputs_and_builds(
    model_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    inputs = model_inputs(model_id)
    assert inputs and all(isinstance(c, str) for c in inputs)
    # Backtest mode reads French holidays and archived weather forecasts online: stubbed here.
    monkeypatch.setattr("worker.forecast.__main__.fetch_holidays", lambda client: set())
    monkeypatch.setattr(
        "worker.forecast.__main__.archived_temperatures",
        lambda client, history: lambda issued, day: None,
    )
    [model] = build_models([model_id], History(), live=False)
    assert model.id == model_id
    assert tuple(model.inputs) == tuple(inputs)


def test_a_late_scheduled_run_keeps_the_evening_issue_date() -> None:
    from datetime import UTC, date, datetime

    from worker.forecast.__main__ import scheduled_issue_date

    assert scheduled_issue_date(datetime(2026, 11, 25, 22, 31, tzinfo=UTC)) == date(2026, 11, 25)
    assert scheduled_issue_date(datetime(2026, 11, 26, 4, 15, tzinfo=UTC)) == date(2026, 11, 25)


def test_one_failing_model_does_not_stop_the_others(monkeypatch) -> None:  # type: ignore[no-untyped-def]

    from worker.forecast import __main__ as cli

    ran: list[str] = []

    class FakeConn:
        def __enter__(self):  # type: ignore[no-untyped-def]
            return self

        def __exit__(self, *exc):  # type: ignore[no-untyped-def]
            return False

        def rollback(self) -> None:
            pass

    def build(ids, history, live, **kwargs):  # type: ignore[no-untyped-def]
        if ids[0] == "fr_power_demand":
            raise TimeoutError("weather forecast API did not answer")
        return [type("M", (), {"id": ids[0]})()]

    monkeypatch.setattr(cli, "require", lambda value, name: "postgresql://x")
    monkeypatch.setattr("worker.forecast.__main__.psycopg.connect", lambda url, **kw: FakeConn())
    monkeypatch.setattr("worker.forecast.registry.load_history", lambda conn, codes: None)
    monkeypatch.setattr(cli, "build_models", build)
    monkeypatch.setattr(cli, "run_model", lambda conn, model, history, args: ran.append(model.id))
    monkeypatch.setattr(cli, "issue_outlook", lambda conn, history, dry_run: None)
    args = cli.parse_args(["--model", "all", "--issue", "--dry-run"])
    assert cli.run(args) == 1
    assert "fr_power_demand" not in ran
    assert "eu_storage_30d" in ran and "de_lu_da_price" in ran


def test_retired_models_issue_nothing(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from worker.forecast import __main__ as cli

    built: list[str] = []
    monkeypatch.setattr(cli, "require", lambda value, name: "postgresql://x")
    monkeypatch.setattr(cli, "connect", lambda url=None: _NullConn())
    monkeypatch.setattr("worker.forecast.registry.load_history", lambda conn, codes: None)

    def build(ids, *args, **kwargs):  # type: ignore[no-untyped-def]
        built.extend(ids)
        return []

    monkeypatch.setattr(cli, "build_models", build)
    assert cli.run(cli.parse_args(["--model", "us_crude_stocks", "--issue", "--dry-run"])) == 0
    assert built == []


class _NullConn:
    def __enter__(self) -> "_NullConn":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_with_retries_retries_connection_errors_then_succeeds() -> None:
    calls: list[int] = []
    waits: list[float] = []

    def flaky() -> None:
        calls.append(1)
        if len(calls) < 3:
            raise psycopg.OperationalError("connection dropped")

    with_retries(flaky, waits=(1.0, 2.0, 3.0), sleep=waits.append)
    assert len(calls) == 3
    assert waits == [1.0, 2.0]


def test_with_retries_gives_up_after_the_last_attempt() -> None:
    def broken() -> None:
        raise psycopg.OperationalError("down")

    with pytest.raises(psycopg.OperationalError):
        with_retries(broken, waits=(0.0, 0.0), sleep=lambda _: None)


def test_with_retries_does_not_retry_other_errors() -> None:
    calls: list[int] = []

    def wrong() -> None:
        calls.append(1)
        raise ValueError("bug")

    with pytest.raises(ValueError):
        with_retries(wrong, waits=(0.0,), sleep=lambda _: None)
    assert len(calls) == 1
