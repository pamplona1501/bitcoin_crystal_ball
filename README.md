# ₿ Bitcoin On-Chain Crystal Ball — v0.5.9

Based on the working v0.5.8 release. This release intentionally keeps existing data connectors,
tabs, indicators, refresh behavior, and visual design unchanged except for the title and
the forecast consistency update below.

## Forecast consistency update
- The six-month Bottom range remains a score-conditioned distribution of fully observed
  historical 26-week forward lows (30th/50th/70th percentiles).
- The Cycle Comparison Bottom tab now also computes the same three-month Suggested Liquidity Pool
  used in Support & Resistance.
- The six-month Bottom range is reconciled with the three-month pool: its lower estimate cannot
  remain above the nearer-term pool's lower edge, and its central estimate cannot remain above
  the pool midpoint. The interval ordering is preserved.
- The UI explains when this cross-check was applied and displays the actual 3-month pool reference.
- Top range remains a forward 52-week score-conditioned historical analogue range; no artificial
  claim is made that a top is near.

This is a consistency constraint between two distinct horizons, not a guarantee or calibrated
probability. The liquidity pool describes a historical volatility-conditioned path range;
the cycle bottom estimate describes future weekly lows conditioned on similar Bottom Scores.

## Run locally
1. Extract the folder.
2. Keep `bitcoin_onchain_score_history.sqlite3` beside `app.py` to preserve local score history.
3. Run `run_windows.bat` (Windows) or `run_mac_linux.sh` (macOS/Linux).

Python compilation and unique Plotly chart keys were validated. Live API behavior still depends
on external providers and the user's network.
