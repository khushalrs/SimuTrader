from __future__ import annotations

from datetime import date, timedelta
from uuid import uuid4

import duckdb
import pytest

from app.backtest.executor import execute_run
from app.models.backtests import BacktestRun
from test_backtest_integration import _FakeSession


def _seed_mixed_market(path: str, start: date, end: date) -> None:
    con = duckdb.connect(path)
    con.execute("CREATE TABLE trading_calendars (calendar_id VARCHAR, name VARCHAR)")
    con.executemany(
        "INSERT INTO trading_calendars VALUES (?, ?)",
        [("us", "US"), ("in", "IN"), ("fx", "FX")],
    )
    con.execute(
        "CREATE TABLE calendar_days (calendar_id VARCHAR, date DATE, is_trading_day BOOLEAN)"
    )
    calendar_rows = []
    price_rows = []
    current = start
    while current <= end:
        open_day = current.weekday() < 5
        for calendar_id in ("us", "in", "fx"):
            calendar_rows.append((calendar_id, current, open_day))
        if open_day:
            step = (current - start).days
            price_rows.extend(
                [
                    (current, "AAPL", "US_EQUITY", "USD", 100.0 + step),
                    (current, "RELIANCE", "IN_EQUITY", "INR", 2000.0 + step * 30.0),
                    (current, "USDINR", "FX", "INR", 80.0),
                ]
            )
        current += timedelta(days=1)
    con.executemany("INSERT INTO calendar_days VALUES (?, ?, ?)", calendar_rows)
    con.execute(
        """
        CREATE TABLE prices (
            date DATE, symbol VARCHAR, asset_class VARCHAR, currency VARCHAR,
            open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE,
            volume DOUBLE, exchange VARCHAR, data_source VARCHAR
        )
        """
    )
    con.executemany(
        "INSERT INTO prices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (day, symbol, asset_class, currency, close, close, close, close, 1000.0, "TEST", "seed")
            for day, symbol, asset_class, currency, close in price_rows
        ],
    )
    con.execute(
        """
        CREATE VIEW calendar_pivot AS
        SELECT d.date,
          max(c.name = 'US' AND d.is_trading_day)::boolean AS is_us_trading,
          max(c.name = 'IN' AND d.is_trading_day)::boolean AS is_in_trading,
          max(c.name = 'FX' AND d.is_trading_day)::boolean AS is_fx_trading
        FROM calendar_days d JOIN trading_calendars c USING (calendar_id)
        GROUP BY d.date
        """
    )
    con.execute(
        """
        CREATE VIEW global_calendar AS
        SELECT *, (is_us_trading OR is_in_trading OR is_fx_trading) AS is_global_trading
        FROM calendar_pivot
        """
    )
    con.execute(
        "CREATE VIEW global_trading_days AS SELECT date FROM global_calendar WHERE is_global_trading"
    )
    con.close()


def test_mixed_currency_momentum_fx_sweep_and_base_accounting(tmp_path, monkeypatch):
    start = date(2024, 1, 2)
    end = date(2024, 1, 19)
    path = tmp_path / "mixed.duckdb"
    _seed_mixed_market(str(path), start, end)
    monkeypatch.setenv("DUCKDB_PATH", str(path))

    db = _FakeSession()
    run = BacktestRun(
        run_id=uuid4(),
        status="QUEUED",
        config_snapshot={
            "strategy": "MOMENTUM",
            "base_currency": "USD",
            "strategy_params": {
                "lookback_days": 2,
                "skip_days": 0,
                "top_k": 1,
                "rebalance_frequency": "WEEKLY",
                "weighting": "EQUAL",
            },
            "universe": {
                "instruments": [
                    {"symbol": "AAPL", "asset_class": "US_EQUITY"},
                    {"symbol": "RELIANCE", "asset_class": "IN_EQUITY"},
                ]
            },
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "initial_cash": 10_000.0,
            "commission": {"model": "BPS", "bps": 0.0},
            "slippage": {"model": "BPS", "bps": 10.0},
        },
        data_snapshot_id="mixed_snapshot",
        seed=42,
    )

    execute_run(db, run)

    assert run.status == "SUCCEEDED"
    sweeps = [fill for fill in db.fill_rows if fill.meta.get("kind") == "FX_SWEEP"]
    assert sweeps
    first_sweep = sweeps[0]
    assert first_sweep.symbol == "USDINR"
    assert first_sweep.commission_native == 0.0
    assert first_sweep.slippage_native == pytest.approx(
        first_sweep.notional_native * 0.001
    )

    sweep_day_equity = next(row for row in db.equity_rows if row.date == first_sweep.date)
    assert sweep_day_equity.equity_base == pytest.approx(
        10_000.0 - sweep_day_equity.fees_cum_base, rel=1e-9
    )

    final_position = next(
        row
        for row in reversed(db.position_rows)
        if row.symbol == "RELIANCE" and row.qty > 0
    )
    final_close = 2000.0 + (final_position.date - start).days * 30.0
    native_pnl = (final_close - final_position.avg_cost_native) * final_position.qty
    assert final_position.unrealized_pnl_base == pytest.approx(native_pnl / 80.0)

    reliance_fill = next(fill for fill in db.fill_rows if fill.symbol == "RELIANCE")
    assert first_sweep.qty == pytest.approx(
        reliance_fill.notional_native + reliance_fill.commission_native
    )


def test_tax_accrual_never_strands_negative_native_cash(tmp_path, monkeypatch):
    """A closing fill accrues tax in the position's native currency after the trade
    has already consumed that bucket. Without an end-of-day FX sweep the deficit is
    stranded and per-currency margin interest accrues on it forever."""
    start = date(2024, 1, 2)
    end = date(2024, 2, 16)
    path = tmp_path / "tax_sweep.duckdb"
    _seed_mixed_market(str(path), start, end)
    monkeypatch.setenv("DUCKDB_PATH", str(path))

    db = _FakeSession()
    run = BacktestRun(
        run_id=uuid4(),
        status="QUEUED",
        config_snapshot={
            "strategy": "MOMENTUM",
            "base_currency": "USD",
            "strategy_params": {
                "lookback_days": 2,
                "skip_days": 0,
                "top_k": 1,
                "rebalance_frequency": "WEEKLY",
                "weighting": "EQUAL",
            },
            "universe": {
                "instruments": [
                    {"symbol": "AAPL", "asset_class": "US_EQUITY"},
                    {"symbol": "RELIANCE", "asset_class": "IN_EQUITY"},
                ]
            },
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "initial_cash": 10_000.0,
            "commission": {"model": "BPS", "bps": 5.0},
            "slippage": {"model": "BPS", "bps": 10.0},
            "tax": {"regime": "US", "short_term_days": 365},
        },
        data_snapshot_id="tax_sweep_snapshot",
        seed=42,
    )

    execute_run(db, run)

    assert run.status == "SUCCEEDED"
    assert any(event.tax_due_base > 0 for event in db.tax_rows), (
        "expected at least one taxable realization to exercise the sweep"
    )
    for row in db.equity_rows:
        for currency, amount in (row.cash_by_currency or {}).items():
            if currency == "USD":
                continue
            assert amount >= -1e-6, (
                f"{currency} cash stranded negative ({amount}) on {row.date}"
            )


def test_cash_buffer_is_configurable_and_applied(tmp_path, monkeypatch):
    start = date(2024, 1, 2)
    end = date(2024, 1, 19)
    path = tmp_path / "buffer.duckdb"
    _seed_mixed_market(str(path), start, end)
    monkeypatch.setenv("DUCKDB_PATH", str(path))

    def run_with_buffer(buffer_pct):
        db = _FakeSession()
        execution = {} if buffer_pct is None else {"cash_buffer_pct": buffer_pct}
        run = BacktestRun(
            run_id=uuid4(),
            status="QUEUED",
            config_snapshot={
                "strategy": "FIXED_WEIGHT_REBALANCE",
                "base_currency": "USD",
                "strategy_params": {
                    "target_weights": {"AAPL": 1.0},
                    "rebalance_frequency": "WEEKLY",
                    "drift_threshold": 0.0,
                },
                "universe": {
                    "instruments": [{"symbol": "AAPL", "asset_class": "US_EQUITY"}]
                },
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "initial_cash": 10_000.0,
                "commission": {"model": "BPS", "bps": 0.0},
                "slippage": {"model": "BPS", "bps": 0.0},
                "execution": execution,
            },
            data_snapshot_id="buffer_snapshot",
            seed=42,
        )
        execute_run(db, run)
        assert run.status == "SUCCEEDED"
        final = db.equity_rows[-1]
        return final.cash_base / final.equity_base

    assert run_with_buffer(None) == pytest.approx(0.01, abs=2e-3)
    assert run_with_buffer(0.05) == pytest.approx(0.05, abs=2e-3)
    assert run_with_buffer(0.0) == pytest.approx(0.0, abs=2e-3)


def _buy_and_hold_run(start: date, end: date, instruments: list[dict], **config) -> BacktestRun:
    return BacktestRun(
        run_id=uuid4(),
        status="QUEUED",
        config_snapshot={
            "strategy": "BUY_AND_HOLD",
            "universe": {"instruments": instruments},
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "commission": {"model": "BPS", "bps": 0.0},
            "slippage": {"model": "BPS", "bps": 0.0},
            **config,
        },
        data_snapshot_id="mixed_snapshot",
        seed=42,
    )


def test_buy_and_hold_keeps_configured_amounts_with_cash_per_currency(tmp_path, monkeypatch):
    start, end = date(2024, 1, 2), date(2024, 1, 5)
    path = tmp_path / "amounts.duckdb"
    _seed_mixed_market(str(path), start, end)
    monkeypatch.setenv("DUCKDB_PATH", str(path))
    db = _FakeSession()
    run = _buy_and_hold_run(
        start,
        end,
        [
            {"symbol": "AAPL", "asset_class": "US_EQUITY", "amount": 4_000.0},
            {"symbol": "RELIANCE", "asset_class": "IN_EQUITY", "amount": 400_000.0},
        ],
        base_currency="USD",
        initial_cash=10_000.0,
        initial_cash_by_currency={"USD": 5_000.0, "INR": 500_000.0},
    )

    execute_run(db, run)

    assert run.status == "SUCCEEDED"
    notional = {fill.symbol: fill.notional_native for fill in db.fill_rows}
    assert notional["AAPL"] == pytest.approx(4_000.0)
    assert notional["RELIANCE"] == pytest.approx(400_000.0)


def test_engine_uses_the_requested_market_when_a_ticker_exists_in_two(tmp_path, monkeypatch):
    start, end = date(2024, 1, 2), date(2024, 1, 5)
    path = tmp_path / "dual_listed.duckdb"
    _seed_mixed_market(str(path), start, end)
    con = duckdb.connect(str(path))
    con.execute(
        """
        INSERT INTO prices
        SELECT date, 'RELIANCE', 'US_EQUITY', 'USD', 20, 20, 20, 20, 1000, 'TEST', 'seed'
        FROM prices WHERE symbol = 'AAPL'
        """
    )
    con.close()
    monkeypatch.setenv("DUCKDB_PATH", str(path))
    db = _FakeSession()
    run = _buy_and_hold_run(
        start,
        end,
        [{"symbol": "RELIANCE", "asset_class": "IN_EQUITY"}],
        base_currency="INR",
        initial_cash=100_000.0,
    )

    execute_run(db, run)

    assert run.status == "SUCCEEDED"
    assert [fill.price_native for fill in db.fill_rows] == [pytest.approx(2000.0)]
