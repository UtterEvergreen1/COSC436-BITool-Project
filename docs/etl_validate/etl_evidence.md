# ETL evidence: run 1

Exported 2026-12-06 21:40 by `etl/export_evidence.py` from the `etl` schema (`etl.v_last_run`, `etl.v_last_validation`, `etl.etl_reject`).

## Summary

|  |  |
|---|---|
| Run | 1 |
| Result | PASSED |
| Started | 2026-12-07 04:28:13 |
| Total run time | 7 min 54 s |
| Steps succeeded | 8 of 8 |
| Graded checks passed | 7 of 7 |
| INFO checks reported | 3 |
| Rows rejected | 0 |
| FactMarketData rows | 1,785,779 |
| FactTrades rows | 10,505 |
| DimInstrument rows | 503 |
| DimStrategy rows | 3 |
| DimDate rows | 5,442 |

## Run log (8 steps)

| # | Step | Status | Rows read | Rows loaded | Rows rejected | Time | Message |
|--:|---|---|--:|--:|--:|--:|---|
| 1 | schema_dw | SUCCESS |  |  |  | 0.4 s | 01_schema.sql |
| 2 | load_staging | SUCCESS | 1,889,773 | 1,785,779 | 0 | 2 min 6 s | sp500_stocks.csv -> staging.stg_market_ohlcv; 103,994 blank rows skipped (company not listed yet); adj_close from sourc… |
| 3 | load_companies | SUCCESS | 503 | 504 | 0 | 2.3 s | sp500_companies.csv -> staging.stg_company; exchanges: NYSE=349, NASDAQ=152, Cboe BZX=1, NASDAQ Global Market=1; ignore… |
| 4 | staging_backtest | SUCCESS |  |  |  | 13.6 s | 02_staging_backtest.sql |
| 5 | copy_backtest | SUCCESS | 10,511 | 10,511 | 0 | 6.5 s | strategies.csv=3, trades.csv=10,505, results.csv=3 |
| 6 | load_dw | SUCCESS |  |  |  | 4 min 18 s | 03_load_dw.sql |
| 7 | validate | SUCCESS |  |  |  | 25.9 s | 7 of 7 graded checks passed; 3 info |
| 8 | tune | SUCCESS |  |  |  | 26.0 s | 04_indexes_aggregates.sql |

## Validation

| Check | Name | Expected | Actual | Status |
|---|---|--:|--:|---|
| 1 | Staging market rows = FactMarketData rows | 1,785,779 | 1,785,779 | PASS |
| 2 | Staged trades = FactTrades rows | 10,505 | 10,505 | PASS |
| 3 | Trades whose entry or exit price differs from that day's Close | 0 | 0 | PASS |
| 4 | Trades entered or exited on a non-trading day | 0 | 0 | PASS |
| 5 | Instruments without exactly one NULL DailyReturn | 0 | 0 | PASS |
| 6 | Duplicate (ticker, date) pairs in staging | 0 | 0 | PASS |
| 7 | Reconciliation: v_strategy_performance vs results.csv (mismatches) | 0 | 0 | PASS |
| I1 | Source rows with high < low (loaded as-is) |  | 0 | INFO |
| I2 | Source rows with a null open, high or low (loaded as-is) |  | 2,517 | INFO |
| I3 | Instruments with Sector = 'Unknown' (no company row) |  | 0 | INFO |

Details:

- **3** (PASS): 10505 trades checked
- **4** (PASS): 10505 trades checked
- **5** (PASS): 503 instruments checked
- **7** (PASS): 3 strategies x 6 metrics compared (trades exact, money within 0.01, ratios within 0.0001)
- **I2** (INFO): open 2517, high 2517, low 2517

Graded checks decide whether the run passes; INFO checks report known quirks of the source data that are loaded as they are.

## Rejected rows

None: every source row was loaded (blank padding rows are counted in the load_staging message, not rejected).
