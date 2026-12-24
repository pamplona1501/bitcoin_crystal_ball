# Web app refactor plan

## Goal

Replace the Streamlit presentation with a local web app while preserving every existing dashboard section, calculation, source attribution, and user-facing caveat. Keep the existing app available as a reference during migration. Do not remove it until feature parity is reviewed.

## Proposed shape

- **Backend:** Python + FastAPI. Keep the existing NumPy/Pandas analytics in Python. Move provider access behind adapters and let request handlers return typed, versioned JSON models.
- **Frontend:** React + TypeScript + Vite. Treat browser state (active section, chart range, planner inputs) separately from backend market data. Build charts from API data with Plotly.js to retain familiar interactions.
- **Persistence:** SQLite for score history and local settings. Preserve the existing score-history database and introduce an explicit migration path before changing its schema.
- **Runtime:** One local command starts the API and serves the built frontend. The backend remains independently deployable so a hosted mode can be added later without changing domain calculations.

## Backend modules

- `market_data`: source adapters, validation, timeouts, cache policy, attribution, and partial-failure reporting.
- `analytics`: score models, trend/cycle analysis, forecasts, support/resistance, and price planning as Python functions with no UI dependency.
- `history`: SQLite access for score history and settings.
- `application`: use cases that combine analytics and provider results into view-ready responses.
- `http`: versioned routes, request validation, response models, and consistent error responses.

The interface between provider adapters and analytics will be normalized daily market series plus source metadata. External fetch failures should mark only dependent readings unavailable; unrelated dashboard sections should still load.

## Frontend information architecture

Keep the current concepts and sections: Overview; Market Bottom and Bottom Cycle Comparison; Market Top and Top Cycle Comparison; Risk Metric and Price Trend Risk; Technical; Support & Resistance; Network & Holders; Cycle Forecast; and Exit Strategy. Use direct URLs for sections, a compact navigation rail, a chart-first content column, and a narrow context column for current readings and source status. On small screens, collapse navigation and stack chart controls above charts.

Initial design direction: a Bitcoin research instrument with a deep blue-gray canvas, warm paper-like chart surfaces, and restrained Bitcoin amber for active selection and meaningful thresholds. Use a readable sans family for controls and body copy, with tabular numerals for market values. Keep labels sentence case, reserve color for actual signals, and preserve explicit source, uncertainty, and methodology text.

## Layout exploration

- **A · Research rail:** Persistent section navigation on the left, live readings across the top, then one wide chart or analysis surface. Compact and suited to repeated movement across twelve research sections.
- **B · Comparison matrix:** A top filter bar and a dense grid of equally weighted metric panels. Fast for scanning many indicators together, but it weakens the hierarchy between primary and supporting signals.
- **C · Signal narrative:** A single vertical sequence from market context to risk, evidence, and actions. Easier to read as a story, but slower for analysts who return to a specific tool or chart.

Choose A for the first implementation. It gives the existing section model direct navigation and keeps a large chart as the dominant surface. Avoid the usual tiled-card dashboard by limiting cards to top-line readings and reserving larger surfaces for evidence, comparisons, and planning tools.

For the Overview risk block, compare a calibrated 0–1 threshold band, a signal-history sparkline, and a table of regime ranges. Use the threshold band: it explains the score's scale and current regime at a glance and gives the panel a useful second visual anchor. The current score, action zone, data coverage, and market date remain the primary reading; the indicator balance is a secondary strip below it.

## Migration sequence

1. Establish the backend/frontend project layout and the normalized market-data contract.
2. Move market fetching and shared analytics out of the Streamlit module without changing formulas.
3. Build the Overview and shared navigation, chart, loading, empty, stale-data, and source-warning states.
4. Migrate each existing section in its current functional group, retaining calculations and comparing outputs with the Streamlit reference.
5. Move score history and local settings behind SQLite repositories; preserve and migrate the current database safely.
6. Replace Streamlit launch scripts only after every section and planner is present.

## First migration boundary

The first vertical slice should be the Overview: live BTC, MSTR, DXY, and mNAV readings; latest Bottom/Top/Risk scores; score history; and the market-history chart. Its API response should include availability and source metadata so the UI can explain stale or partial data without hiding working readings.
