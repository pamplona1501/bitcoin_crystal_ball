# ₿ Bitcoin On-Chain Crystal Ball — Web Edition

Local-first Bitcoin market research dashboard. The web edition uses FastAPI, React, TypeScript, Vite and Plotly. Existing Python data adapters and score formulas power the API; the old Streamlit `app.py` is retained as a migration reference.

## Start the app on Windows

Run `run_windows.bat`. On first launch it checks for Node.js/npm, installs Node.js LTS with WinGet if needed, creates `.venv`, installs dependencies, starts the API and frontend, and opens the local dashboard.

You can also run `setup_web_windows.bat` once, then start the API and frontend in separate terminals:

```powershell
.\.venv\Scripts\python.exe -m uvicorn bitcoin_onchain_api.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

```powershell
Set-Location .\frontend
npm run dev
```

Open `http://127.0.0.1:5173`. Dark mode is the default; the theme toggle remembers your choice in browser storage. The SQLite score-history file remains beside the project and is preserved.

## Sections and methods

The app includes Overview, Market Bottom, Bottom Cycle Comparison, Market Top, Top Cycle Comparison, Risk Metric, Price Trend Risk, Technical, Support & Resistance, Network & Holders, Cycle Forecast, and Exit Strategy. Shared histories and cycle calculations are served by FastAPI; planner controls are local to the browser. Forecast and composite values are historical heuristics, not calibrated probabilities or investment advice.

## Data notes

Market metrics depend on upstream public APIs and can be missing or delayed. Keep `bitcoin_onchain_score_history.sqlite3` beside the project to preserve previously recorded scores. Browser planner inputs are not sent to a server or saved to the database.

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
