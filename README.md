# Shared Market Data

Shared Parquet cache for trader projects. Both `gamma` and `leveraged-etf-rebalance` read from this directory to avoid redundant API calls.

## Structure

```
shared-data/
  stock/
    daily/          SPY, TQQQ, SOXL, IWM, QQQ, etc. (.parquet)
    intraday/       {TICKER}/{YYYY-MM-DD}.parquet (5-min bars)
  index/
    daily/          SPX, VIX (.parquet)
    intraday/       SPX/{YYYY-MM-DD}.parquet (SPY-scaled)
  options/
    chains/         {YYYY-MM-DD}.parquet (SPX EOD chains)
  docs/
    gamma_research_archive.md
```

## Data Sources

| Source | Tier | Data |
|---|---|---|
| Theta Data | Options Standard | EOD options chains, greeks, OI |
| Theta Data | Stocks Value | Stock daily/intraday bars |
| Polygon.io | Paid | Tick data (alternative to Theta) |

## Usage

Both projects check this directory first, then fall back to their own local `data/` directory.

- **gamma**: configured via `GAMMA_SHARED_DATA_DIR` env var or `shared_data_dir` in Settings (default: `../shared-data`)
- **leveraged-etf-rebalance**: configured via `SHARED_DATA_DIR` env var (default: `../shared-data`)

## Parquet Files

Parquet files are gitignored by default (260MB+). This repo tracks the directory structure and documentation only. The data lives on disk and is populated by each project's fetch commands.

To migrate data from project-local caches into shared:
```bash
cd ../gamma
python scripts/migrate_to_shared_data.py
```
