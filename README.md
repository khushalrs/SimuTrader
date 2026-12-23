# SimuTrader

[![tests](https://github.com/khushalrs/SimuTrader/actions/workflows/tests.yml/badge.svg)](https://github.com/khushalrs/SimuTrader/actions/workflows/tests.yml)

Backtest a portfolio strategy across US and Indian stocks and see what it would have kept after
commissions, slippage, taxes, borrowing costs and currency moves.

SimuTrader is a full-stack app: a Next.js front end, a FastAPI back end, a Celery worker that runs
backtests in the background, DuckDB for price history and Postgres for results.

![Run dashboard for a portfolio of US and Indian stocks](docs/images/run-dashboard.png)

## What it does

- **Five strategies:** buy and hold, fixed-weight rebalancing, dollar-cost averaging, momentum and
  mean reversion.
- **Two markets, two currencies:** US and Indian trading calendars, with cash held in dollars and
  rupees and converted at daily rates.
- **Realistic costs:** commissions, slippage, short-borrow fees, margin interest, and US and Indian
  capital gains tax rules with first-in, first-out tax lots.
- **Run dashboard:** returns, drawdowns, exposure, costs, trades, taxes, and a day-by-day replay.
- **Research Lab:** sweep strategy settings, test on unseen periods, and resample returns to see
  how much a result depends on luck.
- **Repeatable runs:** each run stores its settings, random seed and data snapshot.

A 20-run sweep of a momentum strategy, with its robustness checks:

![Research Lab showing robustness checks and a parameter heatmap](docs/images/research-lab.png)

The screenshots show historical backtests of a few hand-picked stocks. They demonstrate the tool and
are not evidence that a strategy works.

## How it works

```mermaid
flowchart LR
    UI[Next.js app] --> API[FastAPI]
    API -->|queue a run| R[(Redis)]
    R --> W[Celery worker<br/>backtest engine]
    D[(DuckDB<br/>prices and calendars)] --> W
    D --> API
    W -->|equity, fills, taxes, metrics| P[(Postgres)]
    P --> API
```

- Backtests run in a worker, so a long run doesn't block the API.
- Before a run starts, a preflight check reports missing prices, missing currency data and
  settings that conflict.
- Guests get their own signed session, with limits on active runs and request rates.

## Run it locally

Needs Docker.

```bash
cp .env.example .env
cp apps/api/.env.example apps/api/.env
cp apps/web/.env.local.example apps/web/.env.local

make up-local     # app, API, worker, Postgres and Redis
make migrate      # first time only, in a second terminal
```

The app is at http://localhost:3000 and the API docs are at http://localhost:8000/docs.

If you already run Postgres and Redis, set their addresses in `apps/api/.env` and use
`docker compose --profile dev up --build` instead.

### Market data

Price data is not included, and backtests need it. The app expects a DuckDB file at
`data/processed/simutrader.duckdb`. To build it from your own files:

1. Put daily price files under `data/raw/`.
2. Run `scripts/ingest/ingest_preprocess.py`. The top of the file lists the formats and options.
3. Run `scripts/create_calendar_views.py` to add the trading calendars.
4. Run `scripts/seed_postgres_metadata.py` to load the asset list into Postgres.
5. Run `scripts/validate_data.py` to check the result.

## Tests

```bash
cd apps/api
pip install -r requirements.txt pytest
python -m pytest -q
```

The 153 tests cover the engine, taxes, currencies, calendars, API routes and research jobs. Three of
them need Postgres and are skipped without it. GitHub Actions runs all of them on every push, plus a
type check and production build of the front end.

## Known limitations

- Runs that mix US and Indian stocks use a combined calendar, so a holiday in one market counts as a
  zero-return day. This can lower volatility and raise the Sharpe ratio slightly.
- The trades table shows rupee amounts with the portfolio's currency symbol.
- A stock can appear only once per portfolio, even if it trades in both markets.
- Per-trade explanations and a side-by-side view of out-of-sample results exist in the API but not
  yet in the app.

## Repository

| Path | Contents |
| --- | --- |
| `apps/api/app/backtest/` | Backtest engine and strategies |
| `apps/api/app/services/` | Research jobs, preflight checks, caching, reports |
| `apps/api/tests/` | Back-end tests |
| `apps/web/` | Next.js front end |
| `scripts/` | Data ingestion and validation |
| `docs/` | [API reference](docs/api.md), [strategy file format](docs/strategy_runfile_format.md), [debugging guide](docs/strategy_debug_reference.md) |

## License

[MIT](LICENSE)
