# ₿ Bitcoin On-Chain Crystal Ball — v1.2.0

Incremental upgrade to v0.6.0. Existing dashboard tabs, indicators, Bottom/Top scoring logic, and data connectors are preserved.

## v1.2.0 changes

- Risk tab heading simplified to **BTC Risk Metric**.
- Risk tab explanatory copy and new/updated labels are in English.
- Risk history chart is displayed above the LTH Realized Price chart.
- Risk history chart starts at **January 1, 2014**, avoiding the empty pre-history period.
- Price sensitivity table no longer presents the numerical search-grid edge as a Bitcoin price target. When the model does not cross the lower or upper edge of a region, it reports an open-ended range such as **Below $X** or **Above $X**.
- Added weekly **Slow Stochastic (14, 3, 3)** to the Technical tab, calculated from weekly OHLC data.
- Combined Weekly RSI (14), Slow Stochastic %K and %D in one chart.
- Crossover markers are deliberately restricted to extreme zones: bullish %K/%D crosses when both lines are at or below 20; bearish crosses when both are at or above 80.

## Methodology notes

The Risk Metric remains the same weighted heuristic, expressed on a 0–1 scale. The price table is a sensitivity analysis, not a forecast. Price-linked indicators are repriced while inputs that cannot be recalculated without complete UTXO-level data are held constant. Unobserved price boundaries are left open rather than filled with artificial values.

Slow Stochastic uses a 14-week high/low range, 3-week smoothing for %K, and 3-week smoothing for %D. Signals are visual markers for oscillator crossovers in extreme zones, not standalone trade instructions. Weekly RSI and Stochastic values update with weekly data.

## Run locally

### Windows
Run `run_windows.bat`.

### macOS / Linux
Run `run_mac_linux.sh` (you may need `chmod +x run_mac_linux.sh`).

Keep `bitcoin_onchain_score_history.sqlite3` beside `app.py` to preserve local score history.

## Validation

`app.py` passed Python compilation. Static validation found 20 Plotly chart calls with unique keys. The price-sensitivity function was exercised with synthetic data to verify open-ended price bands. External APIs and a full live Streamlit session were not tested in this environment.


## v1.2.0
- Rebased on the v0.6.1 application layout and native horizontal Streamlit tabs.
- Fixed Market Bottom indicator grid to use a consistent 3-column layout.
- Aligned Market Top indicators in a 3-column layout.
- Added Bitcoin all-time-high daily closing price and date to Market Top.
- Translated remaining Portuguese UI strings identified in the baseline.
- Preserved the original Overview card layout and existing indicator calculations.


## v1.2.0 update
- Restored the v0.6.6 Overview card layout and made the existing cards clickable for native tab navigation.
- Added a halving countdown estimated from the long-run average block interval since block 840,000.
- Added 500-day pre/post-halving timing references.


## v1.2.0 update
- Restored the original v0.6.6 Overview layout; removed clickable cards and programmatic tab navigation.
- Added color-coded Pi Cycle Ratio and Price / 200W MA status labels to the Technical tab.


## v1.2.0 — Predictive research upgrade

- Added an experimental Cycle Forecast tab with two separate forward-outcome models:
  - Bottom opportunity proxy: probability of reaching at least +30% from the signal-day close within 180 days.
  - Top/drawdown risk proxy: probability of reaching at least -25% from the signal-day close within 180 days.
- Models use existing expanding-percentile on-chain features and NumPy-only L2 logistic regression.
- Validation is chronological with a 180-day purge between training and holdout to reduce leakage from overlapping forward labels.
- Displays ROC AUC, Brier score, Brier skill versus a holdout base-rate forecast, sample counts, and holdout predictions.
- Adds explicit low-confidence warnings when out-of-sample diagnostics do not demonstrate useful edge.
- Existing heuristic Bottom Score, Top Score, Risk Metric, indicators, charts, tabs, and SQLite history remain unchanged.
- Performance: cached score/model calculations and weekly visual downsampling for long line charts; underlying calculations remain daily.

The forecast labels are forward price outcomes, not exact cycle turning-point labels. They are experimental research estimates and are not calibrated investment probabilities or recommendations.


## v1.2.0 hotfix
- Fixed missing `math` import required by the experimental logistic-regression forecast.


## v1.2.0
- Removed the technical data/source/score detail line from the Overview Current Risk Metric Regime card. No scoring or data logic changed.


## v1.2.0 — Performance and sentiment overlay

- Replaced pandas expanding rank with an exact Fenwick-tree implementation (O(n log n)); tested against pandas expanding.rank(pct=True) including ties and missing values.
- Added Alternative.me historical Crypto Fear & Greed data, cached for six hours.
- Risk Metric now blends 85% of the existing on-chain risk score with 15% of the historical Fear & Greed percentile when sentiment history is available. If unavailable, the original risk score is retained. Bottom and Top scores are unchanged.
- Added the expanding-percentile Fear & Greed feature to the experimental forward-outcome model only; no new visible indicator or card.
- Clarified cache cadence in the sidebar. Long chart series are visually aggregated weekly only when they exceed 3,000 rows; calculations continue to use daily data.
- The model remains experimental; the sentiment feature's incremental value must be judged by out-of-sample AUC and Brier diagnostics, not assumed.


## v1.2.0 — Render market-cap fallback
- Kept CoinGecko as the primary Bitcoin market-cap source.
- Added CoinPaprika's public BTC ticker endpoint as an independent fallback when CoinGecko is blocked, rate-limited, malformed, or returns no valid market cap.
- The UI now identifies the provider currently supplying market cap.
- Global mixed-asset rank remains independently sourced from CompaniesMarketCap.
- Removed a duplicated cache decorator on the market-cap/rank fetcher.
- No changes to Risk Metric, Fear & Greed weighting, predictive model, or existing indicators.


## v1.2.0 — Point-in-time Fair Value Risk Model

- Added an expanding log-linear long-term fair-value estimate based on log(BTC price) and log(days since Bitcoin Genesis).
- The regression is strictly point-in-time: the fair value for date *t* is fitted only with observations through *t-1*. Historical future prices cannot alter past fair-value estimates.
- Added the expanding historical percentile of price / fair value as a hidden background risk feature.
- Risk Metric now blends 85% of the v1.1.1 baseline (including the existing 15% Fear & Greed overlay) with 15% of the fair-value risk percentile. Bottom Score and Top Score weights are unchanged.
- Added a historical cycle comparison in the Risk Metric tab for the 2015, 2018 and 2022 bear-market lows, with March 2020 treated separately as a stress test. The table compares baseline and fair-value-adjusted readings at the event and the minimum reading in the prior 180 days.
- Added the fair-value percentile as a feature in the experimental Cycle Forecast model when available.
- NUPL is retained only as a hidden algebraic proxy (1 - 1/MVRV); it is not separately weighted because it is mathematically redundant with MVRV.
- SOPR is not fabricated or included: the verified public Explore21 catalogue used by this app does not expose a daily SOPR series. Adding it requires a confirmed data source and credentials or a new provider integration.
- The Risk Metric and LTH chart history now start at 2016, preserving the previously requested chart window.
- Existing indicators, Bottom Score, Top Score, tabs, Overview layout, Market Cap fallback and SQLite history remain preserved.

The backtest table is calculated dynamically from the actual daily data loaded by the app. It is descriptive historical validation, not proof of predictive power. The 2020 COVID event is a stress test, not a full cycle low. No proprietary IntoTheCryptoverse formula is reproduced.
