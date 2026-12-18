# ₿ Bitcoin On-Chain Crystal Ball — v0.6.9

Incremental upgrade to v0.6.0. Existing dashboard tabs, indicators, Bottom/Top scoring logic, and data connectors are preserved.

## v0.6.9 changes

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


## v0.6.9
- Rebased on the v0.6.1 application layout and native horizontal Streamlit tabs.
- Fixed Market Bottom indicator grid to use a consistent 3-column layout.
- Aligned Market Top indicators in a 3-column layout.
- Added Bitcoin all-time-high daily closing price and date to Market Top.
- Translated remaining Portuguese UI strings identified in the baseline.
- Preserved the original Overview card layout and existing indicator calculations.


## v0.6.9 update
- Restored the v0.6.6 Overview card layout and made the existing cards clickable for native tab navigation.
- Added a halving countdown estimated from the long-run average block interval since block 840,000.
- Added 500-day pre/post-halving timing references.


## v0.6.9 update
- Restored the original v0.6.6 Overview layout; removed clickable cards and programmatic tab navigation.
- Added color-coded Pi Cycle Ratio and Price / 200W MA status labels to the Technical tab.
