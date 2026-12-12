# Schema contract v3

Status: **final, Daniel C., Dec 6** (v3 proposed Dec 2, replacing v2 of Nov 1 after the
Presentation Two feedback). Changes after this go through a pull request and are announced
to the team. Source of truth: `sql/01_schema.sql` (DDL), `sql/03_load_dw.sql` (full load),
`sql/05_incremental.sql` (incremental load). How the pipeline runs: `etl/run_etl.py`.

## Run order

Everything below is what `./setup.sh` / `setup_windows.bat` does:

```
python etl/fetch_dataset.py                                   # Kaggle data, pinned + checksum-verified
python etl/make_sample_backtest.py --all-tickers --max-trades 0   # data/backtest/*.csv
python etl/run_etl.py                                         # the 8 logged steps below
```

`run_etl.py` runs, in order, and logs each step to `etl.etl_run_log`:

| # | Step | What |
|---|---|---|
| 1 | schema_dw | `sql/01_schema.sql`: create schema dw if missing |
| 2 | load_staging | `etl/load_staging.py`: price CSV (+ the S&P 500 index) -> `staging.stg_market_ohlcv` |
| 3 | load_companies | `etl/load_companies.py`: company CSV -> `staging.stg_company` |
| 4 | staging_backtest | `sql/02_staging_backtest.sql`: create staging.stg_bt_* if missing, then truncate |
| 5 | copy_backtest | strategies.csv, trades.csv, results.csv -> `staging.stg_bt_*` |
| 6 | load_dw | `sql/03_load_dw.sql`: dimensions, then facts, then the derived views |
| 7 | validate | `etl/validate.py`: checks stored in `etl.validation_result` |
| 8 | tune | `sql/04_indexes_aggregates.sql`: indexes and `mv_monthly_pnl` |

**Incremental mode:** `python etl/run_etl.py --incremental` needs one full load first. Step 1
reads the watermark (the last loaded equity date) and step 6 runs `sql/05_incremental.sql`
instead of `03`: it adds only the new days, new tickers and the bars after the watermark,
reloads the trades in full and refreshes the views. Every run, full or incremental, is
recorded in `etl.load_watermark`.

## Tables and grain

v3 has **2 fact tables and 3 dimensions** (a fact constellation: both facts share DimDate and
DimInstrument). Positions and strategy results are not stored; they are views computed from
the facts.

| Object | Kind | Grain (one row per...) | Real or simulated |
|---|---|---|---|
| DimDate | dimension | calendar day in the data range | real |
| DimInstrument | dimension | ticker; hierarchy AssetClass > Sector > Industry > Symbol | real |
| DimStrategy | dimension | strategy, with the trader that runs it | simulated |
| FactMarketData | **fact** | instrument per trading day (daily bar) | real |
| FactTrades | **fact** | completed round-trip trade (entry + matching exit) by one strategy in one instrument | simulated |
| mv_daily_positions | derived (materialized view) | strategy, instrument and trading day with a non-flat end-of-day position | from FactTrades |
| v_strategy_performance | derived (view) | strategy | from FactTrades |
| mv_monthly_pnl | aggregate (tuning, step 8) | strategy per month | from FactTrades |

Size after the final full run (`docs/etl_evidence/etl_evidence.md`): FactMarketData 1,785,779 rows,
FactTrades 10,505, DimInstrument 503 (502 stocks + the S&P 500 index), DimDate 5,442 (2010 to
Nov 2024), DimStrategy 3.

## Columns

**DimDate:** DateKey (yyyymmdd, PK), FullDate, Year, Quarter, Month, MonthName, MonthStart, Day, DayOfWeek (ISO 1=Mon), DayName, IsWeekend, IsTradingDay, IsMonthEnd (last *trading* day of the month), TradingDayNum
**DimInstrument:** InstrumentKey (PK), Symbol (unique), AssetClass ('Equity', or 'Index' for `^GSPC`), FirstDate, LastDate, BarCount, CompanyName, Sector, Industry, Exchange, Headquarters (all NOT NULL; 'Unknown' when there is no company record)
**DimStrategy:** StrategyKey (PK), StrategyName (unique), StrategyType, StrategyDescription, Parameters, TraderName, TraderType ('System' or 'Human'), InitialCapital (default 100,000)
**FactMarketData:** MarketDataKey (PK), InstrumentKey, DateKey, Open, High, Low, Close, Volume, AdjClose, DailyReturn (NULL on each instrument's first bar); unique (InstrumentKey, DateKey)
**FactTrades:** TradeKey (PK), InstrumentKey, StrategyKey, EntryDateKey, ExitDateKey, Side ('BUY' = long, 'SELL' = short), Quantity, EntryPrice, ExitPrice, HoldingDays, **ProfitLoss and ReturnPct (computed by the database)**

Derived:
**mv_daily_positions:** StrategyKey, InstrumentKey, DateKey, Quantity (signed), MarketValue (at that day's Close)
**v_strategy_performance:** StrategyKey, StrategyName, TraderName, StartDateKey, EndDateKey, NumTrades, WinRate, TotalPnL, TotalReturn, MaxDrawdown, Sharpe, AvgHoldingDays

### What changed from v2 (Milestone 2)

| Before (v2) | Now (v3) | Why |
|---|---|---|
| 4 fact tables | 2 fact tables | Feedback: reduce fact tables. Only real business events (a daily price, a trade) are facts. |
| FactPositions | `mv_daily_positions` (view) | Every row could be computed from FactTrades + FactMarketData, so storing it duplicated data that could drift out of sync. |
| FactBacktestResults | `v_strategy_performance` (view) | One summary row per strategy is an aggregate, not a fact. The warehouse now computes it, and validation compares it with the backtest's own `results.csv`. |
| DimTrader | TraderName, TraderType in DimStrategy | Every strategy had exactly one trader (1:1): a separate dimension added a join and no information. |
| DimInstrument: Symbol, AssetClass | + CompanyName, Sector, Industry, Exchange, Headquarters | Gives a Sector > Industry > Symbol hierarchy for roll-up and drill-down. NOT NULL with 'Unknown', so GROUP BY and filters never drop tickers. |
| DimDate | + MonthStart, IsMonthEnd | Month-end exposure and monthly charts without date arithmetic in every query. |
| FactMarketData: OHLCV | + AdjClose, DailyReturn | Return is computed once in the ETL, so every report uses the same definition. |
| FactTrades: TraderKey, ProfitLoss | TraderKey removed; + HoldingDays, ReturnPct | Trader comes through DimStrategy. ReturnPct is generated like ProfitLoss, so it cannot disagree with the prices. |
| Kaggle 2013-2018 file | Kaggle "S&P 500 Stocks" (andrewmvd, version 999) | Current data (to Nov 2024), adjusted prices, sector/industry for every ticker, and the S&P 500 index as a benchmark. |
| Full reload only | Full reload, or `--incremental` | Adds only the days after the watermark; checks 8-9 prove nothing was lost or duplicated. |

Orders are not modelled: each trade row stands for one entry order and one exit order.

## Staging tables and backtest output (Dan)

**Staging tables** (the loaders write them, `03_load_dw.sql` reads them):
- `staging.stg_market_ohlcv`: ticker, trade_date, open_price, high_price, low_price, close_price, adj_close, volume. Columns are matched by name, so both Kaggle price files load. Rows where every price is empty (the company was not listed yet) are skipped and counted, not rejected.
- The S&P 500 index (`sp500_index.csv`) is staged as ticker `^GSPC` with a close only, so its open, high and low are empty (validation check I2 counts these rows).
- `staging.stg_company`: symbol, company_name, sector, industry, exchange, headquarters, asset_class. An empty table is valid: every ticker then loads as 'Unknown' / 'Equity'. `^GSPC` gets one extra row with asset_class 'Index'.

**Backtest output** (three CSVs, with a header row, dates as YYYY-MM-DD):

**strategies.csv**: `strategy_name, strategy_type, description, parameters, trader_name, trader_type[, initial_capital]`
One row per strategy. `trader_type` is `System` or `Human`. Strategy names must be unique. `initial_capital` is optional (default 100,000).

**trades.csv**: `strategy_name, symbol, side, entry_date, exit_date, quantity, entry_price, exit_price`
- `side` is `BUY` (long) or `SELL` (short). Not `LONG`/`SHORT`.
- Entry and exit both happen at that day's **Close**. `entry_price` and `exit_price` must equal the real Close for that symbol and date (validation check 3).
- `entry_date` and `exit_date` must be trading days, and `exit_date >= entry_date`.
- Every trade is **closed** by the last bar of the data. No open trades in the file.
- `quantity > 0`. Profit/loss is not sent; the database computes it.
- **Position sizing:** each entry buys `floor(5% of capital / entry price)` shares, and a strategy holds at most 20 open positions; further signals are skipped. Exposure at cost therefore stays within 100% of capital (at market value it can grow above it as positions gain).
- Fixed parameters, so a re-run gives the same file. Tickers with fewer bars than the longest lookback, and the index `^GSPC`, are skipped.

**results.csv**: `strategy_name, start_date, end_date, num_trades, win_rate, total_pnl, total_return, max_drawdown, sharpe`
- Not loaded into the warehouse. Validation compares it with `v_strategy_performance` (check 7).
- `win_rate` is a fraction 0-1; `total_return` and `max_drawdown` are fractions (drawdown negative).
- Sharpe: daily realised P&L / capital over every trading day from the first entry to the last exit, mean / sample std x sqrt(252), risk-free rate 0. The view uses the same formula.

## Validation checks (John; stored in etl.validation_result)

Already enforced by the database (the load fails, nothing is silently dropped): primary and foreign keys, `ExitDateKey >= EntryDateKey`, `Quantity/EntryPrice/ExitPrice > 0`, `HoldingDays >= 0`, side in BUY/SELL, unique grain per fact table, FactTrades row count equals staged trades.

Graded checks (PASS / FAIL; a failure stops the run before tuning):
1. Staging market rows = FactMarketData rows.
2. Staged trades = FactTrades rows.
3. FactTrades EntryPrice/ExitPrice equal FactMarketData Close on the entry/exit date (expect 0 mismatches).
4. Entry and exit dates are trading days (`DimDate.IsTradingDay`).
5. Exactly one NULL DailyReturn per instrument (its first bar).
6. No duplicate (ticker, date) in staging.
7. `v_strategy_performance` matches `results.csv`: trade count exactly, money within 0.01, ratios within 0.0001.
8. *(incremental runs only)* FactMarketData rows after = rows before + new staged bars.
9. *(incremental runs only)* No duplicate (instrument, date) rows in FactMarketData.

Informational checks (INFO, reported, not graded; counts depend on the dataset):
- I1: source bars with high < low (loaded, never deleted).
- I2: source bars with a null open, high or low. In the final dataset these are the 2,517 `^GSPC` rows, which have a close only.
- I3: instruments with Sector = 'Unknown'.
