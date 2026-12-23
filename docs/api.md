# API reference

Interactive docs run at http://localhost:8000/docs.

### Backtests

- `POST /backtests`
- `GET /backtests`
- `GET /backtests/{run_id}`
- `GET /backtests/{run_id}/taxes`
- `GET /backtests/{run_id}/compare?run_ids=<id1,id2,...>`

Backtests can run in:

- `sync` mode for immediate execution in the API process
- `async` mode via Celery worker

The current strategy builder and preset playground both submit runs through this API.

### Runs

- `GET /runs/{run_id}`
- `GET /runs/{run_id}/equity`
- `GET /runs/{run_id}/metrics`
- `GET /runs/{run_id}/positions`
- `GET /runs/{run_id}/exposure`
- `GET /runs/{run_id}/fills`
- `GET /runs/{run_id}/costs_summary`

Persisted run data includes:

- daily equity
- run metrics
- orders
- fills
- positions
- financing rows
- tax events

### Performance Metric Conventions

- Return statistics use every observation in the combined global trading calendar, including
  flat portfolio days when only another market is open.
- Sortino downside deviation is `sqrt(sum(min(return, 0)^2) / observations)` and requires at
  least two negative observations.
- Historical 95% VaR uses linear interpolation on sorted daily returns; VaR and CVaR are
  reported as positive loss magnitudes.
- Turnover is two-way annualized turnover: absolute base-currency notional for buys and sells,
  excluding FX sweep orders, divided by average equity and trading years (`observations / 252`).
- Benchmark-relative metrics are calculated only when an explicit benchmark is present in the
  run config. Foreign benchmark prices are converted to the run's base currency.

Known limitation: using the combined global calendar adds zero-return observations on
single-market holidays in mixed US/India runs. This can reduce measured volatility and bias
Sharpe upward. Version 1 intentionally uses those dates consistently across Sharpe, Sortino,
VaR, win-rate, and benchmark alignment rather than applying metric-specific filtering.

### Structured Error Contract

Backtest public responses expose only structured error fields:

- `error_code`
- `error_message_public`
- `error_retryable`
- `error_id`

Internal stack traces are not returned in API responses.

### Compare & Tax Contracts

`GET /backtests/{run_id}/taxes` returns:

- `event_count`
- `total_realized_pnl_base`
- `total_tax_due_base`
- `by_bucket_tax_due_base`
- `events[]` with per-event realized P&L and tax details

`GET /backtests/{run_id}/compare` returns:

- `metric_rows[]` aligned by `run_id`
- `equity_series[]` as normalized time series (`value` starts at `1.0` per run)

### Explainability Metadata

Run metric metadata includes reproducibility/explainability keys such as:

- `run_id`
- `seed`
- `data_snapshot_id`
- `config_version`
- `universe_summary` (instrument count, symbols, asset classes)

### Assets

- `GET /assets`
- `GET /assets/{symbol}`

Supports search plus filters such as asset class, currency, exchange, and active status. Asset detail also includes DuckDB-derived coverage metadata when available.

### Market Data

- `GET /market/bars`
- `GET /market/coverage`
- `GET /market/snapshot`

Current market route capabilities include:

- multi-symbol queries
- field selection
- trading-calendar alignment
- missing-bar policies: `RAW`, `FORWARD_FILL`, `DROP`
- daily and weekly intervals
- in-memory and optional Redis-backed response caching

## Deterministic E2E Smoke Runner

For backend runtime verification of strategy + policy behavior, use:

```bash
make smoke-backend
```

This runs `scripts/run_backend_smoke.sh`, which:

1. starts `postgres`, `redis`, and `api`
2. recreates `worker` with configurable concurrency
3. runs `python -m app.scripts.e2e_smoke_runner` inside the API container

Smoke scenarios include:

- valid single-currency strategy runs (BUY_AND_HOLD, FIXED_WEIGHT_REBALANCE, DCA, MOMENTUM, MEAN_REVERSION)
- valid mixed-currency run (BUY_AND_HOLD with explicit amounts + `initial_cash_by_currency`)
- valid mixed-currency DCA run with audited FX funding sweeps

The runner asserts:

- terminal run states with long polling
- expected status/error-code per scenario
- tax endpoint shape (`/backtests/{run_id}/taxes`)
- non-empty equity for succeeded runs
- compare contract shape and normalized series (`/backtests/{run_id}/compare`)
- run history visibility (`/backtests`)

Useful overrides:

```bash
WORKER_CONCURRENCY=3 \
SMOKE_EXECUTION_MODE=batch \
SMOKE_BATCH_SIZE=3 \
SMOKE_POLL_TIMEOUT_SECONDS=1200 \
SMOKE_WINDOW_DAYS=10 \
./scripts/run_backend_smoke.sh
```

Notes:

- Default execution mode is `sequential` for deterministic queue behavior.
- To speed up smoke in CI/local, increase `WORKER_CONCURRENCY` and use `batch` mode.

