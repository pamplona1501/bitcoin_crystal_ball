from __future__ import annotations

from pathlib import Path
from datetime import date, timedelta, datetime, timezone
import sqlite3
import math
from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
import re
import streamlit as st
import streamlit.components.v1 as components
from streamlit_autorefresh import st_autorefresh
import yfinance as yf

# Bitcoin On-Chain Crystal Ball v1.4.0
# Free-first, local Streamlit app. Explore21 data is CC BY 4.0; attribute source.
# Balanced Price uses the published BGeometrics metric or a documented derived fallback.

st.set_page_config(
    page_title="Bitcoin On-Chain",
    page_icon="₿",
    layout="wide",
)

API_BASE = "https://data.explore21.com/v1"
ATTRIBUTION = "Data: Explore21 (CC BY 4.0) · 200W MA: Explore21 · Balanced Price: CoinSentry · Liquidation data: Blockmetric"

METRICS = {
    "price": {
        "id": "bitcoin-price", "title": "BTC Price", "unit": "usd",
        "description": "Daily BTC/USD close.",
    },
    "mvrv": {
        "id": "bitcoin-mvrv-ratio", "title": "MVRV Ratio", "unit": "multiple",
        "description": "Market value divided by realized value.",
    },
    "mvrv_z": {
        "id": "bitcoin-mvrv-z-score", "title": "MVRV Z-Score", "unit": "number",
        "description": "Market-cap premium over realized cap, scaled by market-cap volatility.",
    },
    "realized_price": {
        "id": "bitcoin-realized-price", "title": "Realized Price", "unit": "usd",
        "description": "Network-wide average cost basis. Explore21 also returns the STH realized price.",
    },
    "lth_realized_price": {
        "id": "bitcoin-lth-realized-price", "title": "LTH Realized Price", "unit": "usd",
        "description": "Average on-chain acquisition price of UTXOs held for at least 155 days.",
    },
    "supply_profit": {
        "id": "bitcoin-percent-supply-in-profit", "title": "Supply in Profit", "unit": "percent",
        "description": "Share of supply last moved below the current daily close.",
    },
    "puell": {
        "id": "bitcoin-puell-multiple", "title": "Puell Multiple", "unit": "multiple",
        "description": "Daily miner issuance value divided by its 365-day average.",
    },
    "ma_200w": {
        "id": "bitcoin-200-week-moving-average", "title": "200-Week Moving Average", "unit": "usd",
        "description": "Average of the last 1,400 daily closes.",
    },
    "mayer": {
        "id": "bitcoin-mayer-multiple", "title": "Mayer Multiple", "unit": "multiple",
        "description": "BTC price divided by its 200-day moving average.",
    },
    "realized_cap": {
        "id": "bitcoin-realized-cap", "title": "Realized Cap", "unit": "usd",
        "description": "Aggregate value of coins at the price when they last moved.",
    },
    "hashrate": {
        "id": "bitcoin-hashrate", "title": "Hashrate", "unit": "number",
        "description": "Network estimated hash rate, where available from the source catalog.",
    },
}

# Exact column candidates. API responses can include more than one field per metric.

DISPLAY_NAMES = {
    "mayer_derived": "Mayer Multiple",
    "price_vs_200w": "Price / 200-Week MA",
    "puell": "Puell Multiple",
    "mvrv": "MVRV Ratio",
    "mvrv_z": "MVRV Z-Score",
    "supply_profit": "Supply in Profit",
    "realized_price": "Network Realized Price",
    "lth_realized_price": "LTH Realized Price",
    "sth_realized_price": "STH Realized Price",
    "realized_cap": "Realized Cap",
    "hashrate": "Hashrate",
    "rsi_weekly": "Weekly RSI (14)",
    "slow_stoch_k": "Slow Stochastic %K (14,3,3)",
    "slow_stoch_d": "Slow Stochastic %D (14,3,3)",
    "rsi_daily": "Daily RSI (14)",
    "pi_cycle_ratio": "Pi Cycle Ratio",
    "ma_200w": "200-Week Moving Average",
    "balanced_price": "Balanced Price",
}

COLUMNS = {
    "price": ["btc_close_usd", "price_usd", "close_usd", "close"],
    "mvrv": ["mvrv_ratio"],
    "mvrv_z": ["mvrv_z_score"],
    "realized_price": ["realized_price_usd"],
    "lth_realized_price": ["lth_realized_price_usd", "lth_realized_price", "long_term_holder_realized_price_usd"],
    "supply_profit": ["percent_supply_in_profit"],
    "puell": ["puell_multiple"],
    "ma_200w": ["ma_200w_usd"],
    "mayer": ["mayer_multiple"],
    "realized_cap": ["realized_cap_usd"],
    "hashrate": ["hashrate_eh_s", "hashrate_th_s", "hashrate"],
}

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
.stApp { background:#0b1220; color:#e5e7eb; font-family:'DM Sans',sans-serif; }
[data-testid="stHeader"] { background:rgba(11,18,32,.92); }
[data-testid="stMetric"] { background:linear-gradient(145deg,#142238,#101b2c); border:1px solid #2a3b54; padding:13px 15px; border-radius:13px; }
[data-testid="stMetricLabel"] { color:#aabbd0; font-size:.82rem; }
[data-testid="stMetricValue"] { color:#f8fafc; font-family:'Manrope',sans-serif; font-size:clamp(1.15rem,1.8vw,1.75rem); line-height:1.15; }
h1,h2,h3 { color:#f8fafc; font-family:'Manrope',sans-serif !important; letter-spacing:-.02em; }
.small-muted { color:#91a1b7; font-size:.86rem; }
div[data-testid="stAlert"] { border-radius:11px; }
/* Streamlit pulls text blocks up by 1rem to offset paragraph margins; HTML cards have none, so restore the gap. */
[data-testid="stMarkdownContainer"]:has(> .dash-card) { margin-bottom:0; }
[data-testid="stMarkdownContainer"]:has(> .dash-card.with-note, > .overview-metric-grid) { margin-bottom:-.5rem; }
.st-key-main_menu { background:#111b2d; border:1px solid #26364d; border-radius:14px; padding:6px; gap:4px; }
.st-key-main_menu button { background:transparent; border:1px solid transparent; border-radius:10px; padding:8px 16px; color:#aabbd0; transition:background .15s,color .15s; }
.st-key-main_menu button p { font-family:'DM Sans',sans-serif; font-size:.95rem; font-weight:600; }
.st-key-main_menu button:hover { background:#1a2a42; border-color:transparent; color:#f8fafc; }
.st-key-main_menu button[kind="primary"] { background:#f7931a; color:#0b1220; }
.st-key-main_menu button[kind="primary"]:hover { background:#ffa733; color:#0b1220; }
.st-key-main_menu button:focus-visible { outline:2px solid #f7931a; outline-offset:2px; }
[data-testid="stMenuButtonBody"], [data-testid="stMenuButtonBody"] [role="menu"] { background:#111b2d; border-color:#26364d; border-radius:12px; }
[data-testid="stMenuButtonBody"] [role="menuitem"] { color:#e5e7eb; border-radius:8px; }
[data-testid="stMenuButtonBody"] [role="menuitem"]:hover, [data-testid="stMenuButtonBody"] [role="menuitem"][data-focused] { background:#1a2a42; }
[data-testid="stPopoverButton"] { background:#111b2d; border:1px solid #26364d; border-radius:10px; color:#e5e7eb; }
[data-testid="stPopoverButton"]:hover { background:#1a2a42; border-color:#3a4f6e; color:#f8fafc; }
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=300, show_spinner=False)
def fetch_metric(metric_id: str, start_date: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Explore21 daily metric endpoint. No API key required for the public tier."""
    url = f"{API_BASE}/metrics/{metric_id}"
    response = requests.get(
        url,
        params={"from": start_date},
        headers={"User-Agent": "Bitcoin-On-Chain/1.1.0"},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    rows = payload.get("data", [])
    if isinstance(rows, dict):
        rows = rows.get("data", rows.get("series", []))
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"No data rows returned for {metric_id}")

    frame = pd.DataFrame(rows)
    if "date" not in frame.columns:
        raise ValueError(f"No 'date' field in {metric_id} response")
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", utc=True).dt.tz_localize(None)
    frame = frame.dropna(subset=["date"]).sort_values("date").drop_duplicates("date", keep="last")
    return frame, payload


def choose_column(frame: pd.DataFrame, candidates: list[str]) -> str | None:
    for col in candidates:
        if col in frame.columns:
            return col
    numeric = [
        c for c in frame.columns
        if c != "date" and pd.api.types.is_numeric_dtype(frame[c])
    ]
    return numeric[0] if numeric else None


@st.cache_data(ttl=12*3600, show_spinner=False)
def fetch_lth_realized_price(start_date: str) -> tuple[pd.Series, str, str]:
    """Fetch LTH cost basis from public cohort sources; latest-only fallback is not backfilled."""
    errors = []
    # Bitbo documents this five-column response: date, close, overall realized, STH, LTH.
    try:
        url = "https://charts.bitbo.io/api/v1/lth-sth-realized-price/"
        response = requests.get(url, params={"start_date": start_date},
                                headers={"User-Agent": "Mozilla/5.0 Bitcoin-On-Chain"}, timeout=20)
        response.raise_for_status()
        payload = response.json()
        rows = payload.get("data", []) if isinstance(payload, dict) else []
        parsed = []
        for row in rows:
            if isinstance(row, (list, tuple)) and len(row) >= 5:
                parsed.append((pd.to_datetime(row[0], errors="coerce"),
                               pd.to_numeric(row[4], errors="coerce")))
            elif isinstance(row, dict):
                dt = row.get("date") or row.get("timestamp")
                val = row.get("lth_realized_price") or row.get("lth_realized_price_usd")
                parsed.append((pd.to_datetime(dt, errors="coerce"), pd.to_numeric(val, errors="coerce")))
        frame = pd.DataFrame(parsed, columns=["date", "value"]).dropna()
        if not frame.empty:
            series = pd.Series(frame["value"].astype(float).to_numpy(),
                               index=pd.DatetimeIndex(frame["date"]), name="lth_realized_price")
            series = series[~series.index.duplicated(keep="last")].sort_index()
            series = series.loc[series.index >= pd.Timestamp(start_date)]
            if not series.empty and (series > 100).any():
                return series, "Bitbo · LTH/STH historical API", "https://bitbo.io/api/docs/endpoints/lth-sth-realized-price"
        errors.append(f"Bitbo API returned no usable LTH series (HTTP {response.status_code})")
    except Exception as exc:
        errors.append(f"Bitbo API: {exc}")

    # BGeometrics' LTH chart is real; try alternate documented chart/API slugs.
    for slug in ("realized_price_lth", "lth-realized-price", "realized-price-lth"):
        try:
            series = pd.to_numeric(fetch_bgeometrics_series(slug, start_date), errors="coerce").dropna()
            if not series.empty and (series > 100).any():
                series.name = "lth_realized_price"
                return series, f"BGeometrics · {slug}", "https://charts.bgeometrics.com/lth_realized_price.html"
        except Exception as exc:
            errors.append(f"BGeometrics {slug}: {exc}")

    # NodeWitness publishes a dated weekly UTXO snapshot; preserve it as one point only.
    try:
        url = "https://nodewitness.com/en/charts/bitcoin-sth-lth-realized-price-chart/"
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0 Bitcoin-On-Chain"}, timeout=20)
        response.raise_for_status()
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", response.text))
        match = re.search(
            r"long-term holder realized price is\s*\$([\d,]+(?:\.\d+)?)\s*\(([^)]*?)\s+snapshot",
            text, re.I)
        if match:
            value = float(match.group(1).replace(",", ""))
            date_match = re.search(r"([A-Za-z]+\s+\d{1,2},\s+\d{4})", match.group(2))
            observed = pd.to_datetime(date_match.group(1), errors="coerce") if date_match else pd.Timestamp.utcnow().normalize()
            if value > 100 and pd.notna(observed):
                series = pd.Series([value], index=[pd.Timestamp(observed).normalize()], name="lth_realized_price")
                return series, "NodeWitness · latest weekly UTXO snapshot (latest-only)", url
        errors.append("NodeWitness page did not expose a parsable LTH snapshot")
    except Exception as exc:
        errors.append(f"NodeWitness: {exc}")
    raise ValueError(" | ".join(errors))


@st.cache_data(ttl=300, show_spinner=False)
def load_market_data(start_date: str) -> tuple[pd.DataFrame, dict[str, dict[str, Any]], list[str]]:
    parts: list[pd.DataFrame] = []
    metadata: dict[str, dict[str, Any]] = {}
    errors: list[str] = []

    try:
        yahoo_market = fetch_yahoo_ohlcv(start_date)
        if not yahoo_market.empty:
            parts.append(yahoo_market)
            metadata["price"] = {"metric_id":"BTC-USD", "field":"Close",
                                 "license":"Yahoo Finance terms", "chart_url":"https://finance.yahoo.com/quote/BTC-USD/"}
    except Exception as exc:
        errors.append(f"BTC Price (Yahoo Finance): {exc}")

    for key, spec in METRICS.items():
        if key in ("price", "lth_realized_price"):
            continue
        try:
            frame, payload = fetch_metric(spec["id"], start_date)
            value_col = choose_column(frame, COLUMNS.get(key, []))
            if value_col is None:
                raise ValueError(f"No numeric value column found; fields: {list(frame.columns)}")
            selected = frame[["date", value_col]].copy()
            selected[value_col] = pd.to_numeric(selected[value_col], errors="coerce")
            selected = selected.rename(columns={value_col: key}).set_index("date")
            parts.append(selected)
            metadata[key] = {
                "metric_id": spec["id"],
                "field": value_col,
                "as_of_block": payload.get("as_of_block"),
                "license": payload.get("license", "See provider terms"),
                "chart_url": payload.get("chart_url") or payload.get("metric", {}).get("chart_url"),
            }

            # Realized-price endpoint also publishes the STH realized-price series.
            if key == "realized_price" and "sth_realized_price_usd" in frame.columns:
                sth = frame[["date", "sth_realized_price_usd"]].copy()
                sth["sth_realized_price"] = pd.to_numeric(sth.pop("sth_realized_price_usd"), errors="coerce")
                parts.append(sth.set_index("date"))
        except Exception as exc:
            if key != "lth_realized_price":
                errors.append(f'{spec["title"]}: {exc}')

    try:
        lth, lth_source, lth_url = fetch_lth_realized_price(start_date)
        parts.append(lth.to_frame("lth_realized_price"))
        metadata["lth_realized_price"] = {
            "metric_id": lth_source, "field": "lth_realized_price",
            "license": "See source terms; cite provider", "chart_url": lth_url,
        }
    except Exception as exc:
        errors.append(f"LTH Realized Price unavailable from verified sources: {exc}")

    if not parts:
        return pd.DataFrame(), metadata, errors

    data = pd.concat(parts, axis=1).sort_index()
    data = data[~data.index.duplicated(keep="last")].ffill()

    # Technical indicators calculated from the BTC daily close series.
    if "price" in data.columns:
        close = pd.to_numeric(data["price"], errors="coerce")
        data["ma_200d"] = close.rolling(200, min_periods=200).mean()
        data["ma_111d"] = close.rolling(111, min_periods=111).mean()
        data["ma_350d"] = close.rolling(350, min_periods=350).mean()
        data["ma_350d_x2"] = 2 * data["ma_350d"]
        data["pi_cycle_ratio"] = data["ma_111d"] / data["ma_350d_x2"].replace(0, np.nan)
        data["price_vs_200w"] = close / data["ma_200w"].replace(0, np.nan) if "ma_200w" in data else np.nan
        data["mayer_derived"] = close / data["ma_200d"].replace(0, np.nan)
        data["ema_20d"] = close.ewm(span=20, adjust=False, min_periods=20).mean()
        data["ema_50d"] = close.ewm(span=50, adjust=False, min_periods=50).mean()
        data["ema_200d"] = close.ewm(span=200, adjust=False, min_periods=200).mean()
        data["ma_50d"] = close.rolling(50, min_periods=50).mean()
        if {"high","low"}.issubset(data.columns):
            prev_close = close.shift(1)
            tr = pd.concat([
                pd.to_numeric(data["high"],errors="coerce")-pd.to_numeric(data["low"],errors="coerce"),
                (pd.to_numeric(data["high"],errors="coerce")-prev_close).abs(),
                (pd.to_numeric(data["low"],errors="coerce")-prev_close).abs()
            ],axis=1).max(axis=1)
            data["atr_14d"] = tr.rolling(14,min_periods=14).mean()

        # Wilder-style RSI. Weekly RSI uses weekly closing observations.
        def calc_rsi(series: pd.Series, period: int = 14) -> pd.Series:
            change = series.diff()
            avg_gain = change.clip(lower=0).ewm(alpha=1/period, adjust=False, min_periods=period).mean()
            avg_loss = (-change.clip(upper=0)).ewm(alpha=1/period, adjust=False, min_periods=period).mean()
            rs = avg_gain / avg_loss.replace(0, np.nan)
            result = 100 - 100 / (1 + rs)
            result = result.where(avg_loss.ne(0), 100)
            return result
        # Daily RSI: Wilder's original initialization (first 14-period SMA),
        # followed by Wilder smoothing. Calculate only from genuine daily closes.
        def calc_rsi_wilder(series: pd.Series, period: int = 14) -> pd.Series:
            values = pd.to_numeric(series, errors="coerce").dropna()
            delta = values.diff()
            gains = delta.clip(lower=0)
            losses = -delta.clip(upper=0)
            avg_gain = pd.Series(np.nan, index=values.index, dtype=float)
            avg_loss = pd.Series(np.nan, index=values.index, dtype=float)
            if len(values) <= period:
                return pd.Series(np.nan, index=series.index, dtype=float)
            avg_gain.iloc[period] = gains.iloc[1:period+1].mean()
            avg_loss.iloc[period] = losses.iloc[1:period+1].mean()
            for j in range(period+1, len(values)):
                avg_gain.iloc[j] = (avg_gain.iloc[j-1] * (period-1) + gains.iloc[j]) / period
                avg_loss.iloc[j] = (avg_loss.iloc[j-1] * (period-1) + losses.iloc[j]) / period
            rs = avg_gain / avg_loss.replace(0, np.nan)
            result = 100 - 100 / (1 + rs)
            result = result.where(avg_loss.ne(0), 100.0)
            result = result.where(~(avg_gain.eq(0) & avg_loss.eq(0)), 50.0)
            return result.reindex(series.index)

        # Daily RSI uses the unfilled daily close series. Weekly RSI remains on
        # weekly closes using the existing calculation, as requested.
        data["rsi_daily"] = calc_rsi_wilder(close)
        weekly_close = close.resample("W-SUN").last()
        data["rsi_weekly"] = calc_rsi(weekly_close).reindex(data.index, method="ffill")

        # Slow Stochastic (14, 3, 3), based on weekly OHLC bars.
        weekly_high = (pd.to_numeric(data["high"], errors="coerce").resample("W-SUN").max()
                       if "high" in data.columns else weekly_close)
        weekly_low = (pd.to_numeric(data["low"], errors="coerce").resample("W-SUN").min()
                      if "low" in data.columns else weekly_close)
        lowest_14w = weekly_low.rolling(14, min_periods=14).min()
        highest_14w = weekly_high.rolling(14, min_periods=14).max()
        fast_k = 100 * (weekly_close - lowest_14w) / (highest_14w - lowest_14w).replace(0, np.nan)
        slow_k = fast_k.rolling(3, min_periods=3).mean()
        slow_d = slow_k.rolling(3, min_periods=3).mean()
        cross_up = (slow_k.shift(1) <= slow_d.shift(1)) & (slow_k > slow_d)
        cross_down = (slow_k.shift(1) >= slow_d.shift(1)) & (slow_k < slow_d)
        data["slow_stoch_k"] = slow_k.reindex(data.index, method="ffill")
        data["slow_stoch_d"] = slow_d.reindex(data.index, method="ffill")
        data["slow_stoch_bull_cross"] = cross_up.reindex(data.index, method="ffill").fillna(False)
        data["slow_stoch_bear_cross"] = cross_down.reindex(data.index, method="ffill").fillna(False)

        # Bull Market Support Band: 20-week SMA and 21-week EMA on weekly closes.
        bmsb_sma = weekly_close.rolling(20, min_periods=20).mean()
        bmsb_ema = weekly_close.ewm(span=21, adjust=False, min_periods=21).mean()
        data["bmsb_sma20w"] = bmsb_sma.reindex(data.index, method="ffill")
        data["bmsb_ema21w"] = bmsb_ema.reindex(data.index, method="ffill")
        data["bmsb_lower"] = pd.concat([data["bmsb_sma20w"], data["bmsb_ema21w"]], axis=1).min(axis=1)
        data["bmsb_upper"] = pd.concat([data["bmsb_sma20w"], data["bmsb_ema21w"]], axis=1).max(axis=1)
        data["bmsb_state"] = np.select(
            [close > data["bmsb_upper"], close < data["bmsb_lower"]],
            ["Above band", "Below band"], default="Inside band"
        )

        # Golden Ratio Multiplier reference lines, based on the 350-day SMA.
        data["golden_1_6x"] = data["ma_350d"] * 1.6
        data["golden_2_4x"] = data["ma_350d"] * 2.4
        data["golden_3_6x"] = data["ma_350d"] * 3.6

        # Descriptive log-linear channel fitted over selected visible history.
        # This is not a fixed/proprietary Power Law model.
        valid = close.dropna()
        if len(valid) >= 365 and (valid > 0).all():
            x = (valid.index - valid.index.min()).days.to_numpy(dtype=float)
            y = np.log(valid.to_numpy(dtype=float))
            slope, intercept = np.polyfit(x, y, 1)
            fitted = np.exp(intercept + slope * x)
            residual = y - (intercept + slope * x)
            sigma = float(np.std(residual))
            mid = pd.Series(fitted, index=valid.index).reindex(data.index)
            data["log_band_mid"] = mid
            data["log_band_upper"] = mid * np.exp(2 * sigma)
            data["log_band_lower"] = mid * np.exp(-2 * sigma)

    if {"price", "lth_realized_price"}.issubset(data.columns):
        data["price_vs_lth_realized"] = data["price"] / data["lth_realized_price"].replace(0, np.nan)

    return data, metadata, errors


@st.cache_data(ttl=3600, show_spinner=False)
def expanding_percentile(series: pd.Series) -> pd.Series:
    """Exact expanding average-rank percentile using a Fenwick tree (O(n log n))."""
    s = pd.to_numeric(series, errors="coerce")
    values = s.to_numpy(dtype=float)
    valid = np.isfinite(values)
    result = np.full(len(values), np.nan, dtype=float)
    if valid.sum() < 180:
        return pd.Series(result, index=s.index, name=s.name)

    unique = np.unique(values[valid])
    ranks = np.searchsorted(unique, values[valid])
    tree = np.zeros(len(unique) + 1, dtype=np.int64)

    def prefix_sum(pos: int) -> int:
        total = 0
        while pos > 0:
            total += int(tree[pos])
            pos -= pos & -pos
        return total

    def add(pos: int) -> None:
        pos += 1
        while pos < len(tree):
            tree[pos] += 1
            pos += pos & -pos

    count = 0
    valid_positions = np.flatnonzero(valid)
    for position, rank in zip(valid_positions, ranks):
        less = prefix_sum(int(rank))
        less_or_equal = prefix_sum(int(rank) + 1)
        equal_including_current = less_or_equal - less + 1
        count += 1
        if count >= 180:
            average_rank = less + (equal_including_current + 1) / 2.0
            result[position] = average_rank / count * 100.0
        add(int(rank))
    return pd.Series(result, index=s.index, name=s.name)


@st.cache_data(ttl=3600, show_spinner=False)
def add_point_in_time_fair_value(data: pd.DataFrame) -> pd.DataFrame:
    """
    Expanding log-linear fair value using only observations strictly before each date.
    Regression: log(price) = alpha + beta * log(days since Bitcoin genesis).
    """
    out = data.copy()
    if "price" not in out.columns:
        return out
    close = pd.to_numeric(out["price"], errors="coerce")
    valid = close.notna() & (close > 0)
    out["long_term_fair_value"] = np.nan
    out["fair_value_ratio"] = np.nan
    out["fair_value_risk_pct"] = np.nan
    if int(valid.sum()) < 400:
        return out

    prices = close.loc[valid].to_numpy(dtype=float)
    dates = close.loc[valid].index
    genesis = pd.Timestamp("2009-01-03")
    elapsed_days = np.maximum((dates - genesis).days.to_numpy(dtype=float), 1.0)
    x = np.log(elapsed_days)
    y = np.log(prices)
    n_obs = np.arange(len(x), dtype=float)

    # Cumulative moments shifted by one observation: today's price never fits
    # today's fair value. This avoids future leakage in the historical backtest.
    sx_all = np.cumsum(x)
    sy_all = np.cumsum(y)
    sxx_all = np.cumsum(x*x)
    sxy_all = np.cumsum(x*y)
    prior_sx = np.r_[0.0, sx_all[:-1]]
    prior_sy = np.r_[0.0, sy_all[:-1]]
    prior_sxx = np.r_[0.0, sxx_all[:-1]]
    prior_sxy = np.r_[0.0, sxy_all[:-1]]
    n_prior = n_obs

    denominator = n_prior * prior_sxx - prior_sx**2
    valid_fit = (n_prior >= 365) & (denominator > 1e-12)
    slope = np.full(len(x), np.nan)
    intercept = np.full(len(x), np.nan)
    slope[valid_fit] = (
        n_prior[valid_fit] * prior_sxy[valid_fit]
        - prior_sx[valid_fit] * prior_sy[valid_fit]
    ) / denominator[valid_fit]
    intercept[valid_fit] = (
        prior_sy[valid_fit] - slope[valid_fit] * prior_sx[valid_fit]
    ) / n_prior[valid_fit]
    fair_value = np.full(len(x), np.nan)
    fair_value[valid_fit] = np.exp(
        np.clip(intercept[valid_fit] + slope[valid_fit] * x[valid_fit], -30, 30)
    )
    ratio = prices / fair_value
    fv_series = pd.Series(fair_value, index=dates).reindex(out.index)
    ratio_series = pd.Series(ratio, index=dates).reindex(out.index)
    out["long_term_fair_value"] = fv_series
    out["fair_value_ratio"] = ratio_series
    out["fair_value_risk_pct"] = expanding_percentile(ratio_series)
    return out


def historical_cycle_risk_backtest(
    data: pd.DataFrame,
    baseline_risk: pd.Series,
    adjusted_risk: pd.Series,
) -> pd.DataFrame:
    """Descriptive point-in-time comparison at major cycle lows and the 2020 stress event."""
    events = [
        ("2015 bear-market low", "2015-01-14", "Cycle low"),
        ("2018 bear-market low", "2018-12-15", "Cycle low"),
        ("2020 COVID shock", "2020-03-13", "Stress test"),
        ("2022 bear-market low", "2022-11-21", "Cycle low"),
    ]
    if "price" not in data:
        return pd.DataFrame()
    rows = []
    price = pd.to_numeric(data["price"], errors="coerce").dropna()
    for label, date_text, event_type in events:
        target = pd.Timestamp(date_text)
        if price.empty or target < price.index.min() or target > price.index.max():
            continue
        pos = int(np.argmin(np.abs((price.index - target).days)))
        event_date = price.index[pos]
        window_start = event_date - pd.Timedelta(days=180)
        price_at_event = float(price.iloc[pos])
        base_at = baseline_risk.reindex([event_date]).iloc[0] if event_date in baseline_risk.index else np.nan
        adj_at = adjusted_risk.reindex([event_date]).iloc[0] if event_date in adjusted_risk.index else np.nan
        base_window = baseline_risk.loc[(baseline_risk.index >= window_start) & (baseline_risk.index <= event_date)].dropna()
        adj_window = adjusted_risk.loc[(adjusted_risk.index >= window_start) & (adjusted_risk.index <= event_date)].dropna()
        rows.append({
            "Event": label,
            "Type": event_type,
            "Reference date": date_text,
            "Matched data date": event_date.strftime("%Y-%m-%d"),
            "BTC close": price_at_event,
            "Baseline risk at event": float(base_at) if pd.notna(base_at) else np.nan,
            "Fair-value model risk at event": float(adj_at) if pd.notna(adj_at) else np.nan,
            "Lowest baseline risk in prior 180d": float(base_window.min()) if not base_window.empty else np.nan,
            "Lowest fair-value risk in prior 180d": float(adj_window.min()) if not adj_window.empty else np.nan,
        })
    return pd.DataFrame(rows)


def _risk_metric_baseline(bottom: pd.Series, top: pd.Series, data: pd.DataFrame) -> pd.Series:
    """v1.1.1 reference model, retained unchanged for apples-to-apples comparison."""
    base = (top * 0.75 + (100 - bottom) * 0.25).clip(0, 100) / 100.0
    if "fear_greed" in data.columns and data["fear_greed"].notna().sum() >= 180:
        sentiment_pct = expanding_percentile(data["fear_greed"]) / 100.0
        base = (base * 0.85 + sentiment_pct * 0.15).where(sentiment_pct.notna(), base)
    return base


@st.cache_data(ttl=6*3600, show_spinner=False)
def fetch_fear_greed_history(start_date: str) -> pd.Series:
    """Alternative.me daily Crypto Fear & Greed history, aligned by UTC date."""
    url = "https://api.alternative.me/fng/"
    response = requests.get(
        url, params={"limit": 0, "format": "json"},
        headers={"User-Agent": "Bitcoin-On-Chain-Crystal-Ball/1.1.0"},
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()
    rows = payload.get("data", []) if isinstance(payload, dict) else []
    if not rows:
        raise ValueError("Fear & Greed API returned no historical observations")
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(
        pd.to_numeric(frame["timestamp"], errors="coerce"),
        unit="s", utc=True, errors="coerce"
    ).dt.tz_localize(None).dt.normalize()
    frame["fear_greed"] = pd.to_numeric(frame["value"], errors="coerce")
    frame = frame.dropna(subset=["date", "fear_greed"]).sort_values("date")
    series = frame.drop_duplicates("date", keep="last").set_index("date")["fear_greed"]
    series = series.loc[series.index >= pd.Timestamp(start_date)]
    series.name = "fear_greed"
    return series


@st.cache_data(ttl=900, show_spinner=False)
def score_models(data: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series, pd.DataFrame]:
    """Build bottom/top scores and a fair-value-aware 0–1 Risk Metric."""
    candidates = {
        "mvrv_z": 25,
        "mvrv": 15,
        "supply_profit": 20,
        "puell": 15,
        "mayer_derived": 10,
        "price_vs_200w": 15,
        "price_vs_lth_realized": 10,
    }
    components: dict[str, pd.Series] = {}
    weights: dict[str, float] = {}
    for key, weight in candidates.items():
        if key in data.columns and data[key].notna().sum() >= 180:
            components[key] = expanding_percentile(data[key])
            weights[key] = float(weight)

    if not components:
        empty = pd.Series(index=data.index, dtype=float)
        return empty, empty, empty, pd.DataFrame(index=data.index)

    comp = pd.DataFrame(components, index=data.index)
    total_weight = sum(weights.values())
    normalized = {k: v / total_weight for k, v in weights.items()}
    top = sum(comp[k] * normalized[k] for k in comp.columns)
    bottom = sum((100 - comp[k]) * normalized[k] for k in comp.columns)
    # Risk Metric measures elevated valuation / cycle risk; top score is its
    # more directly interpretable companion, averaged with technical risk.
    risk_base = ((top * 0.75 + (100 - bottom) * 0.25).clip(0, 100)) / 100.0
    # Preserve the v1.1.1 Risk Metric as the baseline, then add a modest
    # long-term fair-value deviation overlay when sufficient point-in-time data exists.
    if "fear_greed" in data.columns and data["fear_greed"].notna().sum() >= 180:
        fng_percentile = expanding_percentile(data["fear_greed"]) / 100.0
        baseline_risk = (risk_base * 0.85 + fng_percentile * 0.15).where(fng_percentile.notna(), risk_base)
    else:
        baseline_risk = risk_base
    if "fair_value_risk_pct" in data.columns and data["fair_value_risk_pct"].notna().sum() >= 180:
        fair_value_risk = data["fair_value_risk_pct"] / 100.0
        risk = (baseline_risk * 0.85 + fair_value_risk * 0.15).where(fair_value_risk.notna(), baseline_risk)
    else:
        risk = baseline_risk
    enough = comp.notna().sum(axis=1) >= max(2, len(comp.columns) - 1)
    top = top.where(enough)
    bottom = bottom.where(enough)
    risk = risk.where(enough)
    return bottom, top, risk, comp


def calculate_price_trend_risk(
    price_history: pd.DataFrame,
    current_price: float | None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply the Bitcoin-Risk-Metric-V2 price/SMA formula to BTC daily closes."""
    empty_history = pd.DataFrame(columns=["price", "ma_374", "preavg", "risk"])
    empty_levels = pd.DataFrame(columns=["Risk Level", "Model-implied BTC Price"])
    if price_history.empty or "price" not in price_history.columns:
        return empty_history, empty_levels

    close = pd.to_numeric(price_history["price"], errors="coerce").dropna()
    if close.empty:
        return empty_history, empty_levels
    close.index = pd.to_datetime(close.index, utc=True, errors="coerce").tz_convert(None).normalize()
    close = close[~close.index.isna()]
    close = close[close > 0].groupby(level=0).last().sort_index()
    if close.empty:
        return empty_history, empty_levels

    # Match the source model's latest-price update while avoiding a duplicate
    # daily observation when Yahoo already has a row for today.
    if current_price is not None and np.isfinite(float(current_price)) and float(current_price) > 0:
        today_utc = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
        close.loc[today_utc] = float(current_price)
        close = close.sort_index()

    ma_374 = close.rolling(374, min_periods=1).mean()
    row_index = np.arange(len(close), dtype=float)
    preavg = (np.log(close) - np.log(ma_374)) * np.power(row_index, 0.395)
    running_min = preavg.cummin()
    running_max = preavg.cummax()
    spread = (running_max - running_min).replace(0, np.nan)
    risk = ((preavg - running_min) / spread).clip(0, 1)
    history = pd.DataFrame({"price": close, "ma_374": ma_374, "preavg": preavg, "risk": risk})

    latest_index = float(len(history) - 1)
    index_factor = latest_index ** 0.395
    if index_factor <= 0 or not np.isfinite(index_factor):
        return history, empty_levels

    lo = float(running_min.iloc[-1])
    hi = float(running_max.iloc[-1])
    latest_ma = float(ma_374.iloc[-1])
    levels = np.arange(0.0, 1.0, 0.1)
    implied_prices = [
        float(np.exp((lo + level * (hi - lo)) / index_factor + np.log(latest_ma)))
        for level in levels
    ]
    price_levels = pd.DataFrame({
        "Risk Level": np.round(levels, 1),
        "Model-implied BTC Price": np.round(implied_prices).astype(int),
    })
    return history, price_levels



def _fit_logistic_regression(x: np.ndarray, y: np.ndarray, l2: float = 1.5,
                             iterations: int = 1200, learning_rate: float = 0.08) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Small deterministic L2 logistic model using NumPy only."""
    mean = np.nanmean(x, axis=0)
    scale = np.nanstd(x, axis=0)
    scale = np.where(scale < 1e-8, 1.0, scale)
    xs = np.clip((x - mean) / scale, -5, 5)
    design = np.column_stack([np.ones(len(xs)), xs])
    weights = np.zeros(design.shape[1], dtype=float)
    prevalence = float(np.clip(np.mean(y), 1e-5, 1-1e-5))
    weights[0] = math.log(prevalence / (1 - prevalence))
    for step in range(iterations):
        logits = np.clip(design @ weights, -30, 30)
        probabilities = 1.0 / (1.0 + np.exp(-logits))
        gradient = (design.T @ (probabilities - y)) / len(y)
        gradient[1:] += l2 * weights[1:] / len(y)
        weights -= learning_rate * gradient
    return weights, mean, scale


def _logistic_predict(x: np.ndarray, model: tuple[np.ndarray, np.ndarray, np.ndarray]) -> np.ndarray:
    weights, mean, scale = model
    xs = np.clip((x - mean) / scale, -5, 5)
    logits = np.clip(np.column_stack([np.ones(len(xs)), xs]) @ weights, -30, 30)
    return 1.0 / (1.0 + np.exp(-logits))


def _binary_auc(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    """Rank-based ROC AUC; returns NaN when the holdout contains one class."""
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(probabilities, dtype=float)
    positives = int(y.sum())
    negatives = len(y) - positives
    if positives == 0 or negatives == 0:
        return float("nan")
    ranks = pd.Series(p).rank(method="average").to_numpy()
    return float((ranks[y == 1].sum() - positives * (positives + 1) / 2) /
                 (positives * negatives))


@st.cache_data(ttl=1800, show_spinner=False)
def cycle_forecast_model(data: pd.DataFrame, components: pd.DataFrame,
                         horizon_days: int = 180) -> dict[str, Any]:
    """
    Experimental forward-outcome model.

    Bottom proxy: at least +30% upside from the current close is reached within
    the next horizon_days. Top proxy: at least -25% downside is reached.
    These are forward outcome labels, not exact turning-point labels.
    """
    result: dict[str, Any] = {"available": False, "reason": "Insufficient history"}
    if "price" not in data or components.empty:
        return result

    feature_cols = [c for c in [
        "mvrv_z", "mvrv", "supply_profit", "puell", "mayer_derived",
        "price_vs_200w", "price_vs_lth_realized", "fear_greed_pct", "fair_value_risk_pct"
    ] if c in components.columns]
    if len(feature_cols) < 3:
        result["reason"] = "Fewer than three usable on-chain features"
        return result

    prices = pd.to_numeric(data["price"], errors="coerce").to_numpy(dtype=float)
    x_frame = components[feature_cols].apply(pd.to_numeric, errors="coerce")
    n = min(len(prices), len(x_frame))
    prices = prices[-n:]
    x_frame = x_frame.iloc[-n:].copy()
    index = x_frame.index

    if n <= horizon_days + 500:
        result["reason"] = f"Need more than {horizon_days + 500} daily observations"
        return result

    # Forward extrema: the current day's close is excluded from its own label.
    windows = np.lib.stride_tricks.sliding_window_view(prices[1:], horizon_days)
    usable_n = len(windows)
    current_prices = prices[:usable_n]
    future_max = np.nanmax(windows, axis=1)
    future_min = np.nanmin(windows, axis=1)
    rally_y = ((future_max / current_prices) - 1.0 >= 0.30).astype(int)
    drawdown_y = ((future_min / current_prices) - 1.0 <= -0.25).astype(int)

    x_all = x_frame.iloc[:usable_n].to_numpy(dtype=float)
    valid = np.isfinite(current_prices) & (current_prices > 0) & np.isfinite(x_all).all(axis=1)
    x_all = x_all[valid]
    rally_y = rally_y[valid]
    drawdown_y = drawdown_y[valid]
    valid_index = index[:usable_n][valid]

    if len(x_all) < 500:
        result["reason"] = "Not enough complete historical feature rows"
        return result

    # Chronological holdout with a full horizon purge to prevent target leakage.
    split = int(len(x_all) * 0.80)
    train_end = max(0, split - horizon_days)
    x_train = x_all[:train_end]
    x_test = x_all[split:]
    if len(x_train) < 250 or len(x_test) < 60:
        result["reason"] = "Not enough data for a purged chronological holdout"
        return result

    outputs: dict[str, Any] = {}
    for name, y in [("bottom", rally_y), ("top", drawdown_y)]:
        y_train, y_test = y[:train_end], y[split:]
        positives_train = int(y_train.sum())
        negatives_train = int(len(y_train) - positives_train)
        positives_test = int(y_test.sum())
        negatives_test = int(len(y_test) - positives_test)
        if min(positives_train, negatives_train) < 20 or min(positives_test, negatives_test) < 5:
            outputs[name] = {
                "available": False,
                "reason": "Too few positive or negative historical events",
                "train_events": positives_train,
                "test_events": positives_test,
            }
            continue

        validation_model = _fit_logistic_regression(x_train, y_train)
        test_probability = _logistic_predict(x_test, validation_model)
        auc = _binary_auc(y_test, test_probability)
        brier = float(np.mean((test_probability - y_test) ** 2))
        baseline = float(np.mean(y_test))
        baseline_brier = float(np.mean((baseline - y_test) ** 2))
        brier_skill = (1 - brier / baseline_brier) if baseline_brier > 0 else float("nan")

        # Final model uses only samples whose complete forward outcome is already known.
        final_model = _fit_logistic_regression(x_all, y)
        latest_x = x_frame.iloc[[-1]].reindex(columns=feature_cols).to_numpy(dtype=float)
        latest_valid = np.isfinite(latest_x).all()
        current_probability = float(_logistic_predict(latest_x, final_model)[0]) if latest_valid else float("nan")

        outputs[name] = {
            "available": bool(np.isfinite(current_probability)),
            "probability": current_probability,
            "auc": auc,
            "brier": brier,
            "brier_skill": brier_skill,
            "test_n": int(len(y_test)),
            "test_events": positives_test,
            "train_events": positives_train,
            "holdout_dates": [str(pd.Timestamp(d).date()) for d in valid_index[split:]],
            "holdout_actual": y_test.astype(int).tolist(),
            "holdout_probability": test_probability.astype(float).tolist(),
        }

    result = {
        "available": any(outputs.get(k, {}).get("available", False) for k in ("bottom", "top")),
        "reason": None,
        "horizon_days": int(horizon_days),
        "feature_count": int(len(feature_cols)),
        "features": feature_cols,
        "sample_count": int(len(x_all)),
        "train_end": str(pd.Timestamp(valid_index[train_end - 1]).date()),
        "holdout_start": str(pd.Timestamp(valid_index[split]).date()),
        "bottom": outputs.get("bottom", {}),
        "top": outputs.get("top", {}),
    }
    return result


def fmt(value: Any, unit: str = "number") -> str:
    if value is None or pd.isna(value):
        return "—"
    value = float(value)
    if unit == "usd":
        return f"${value:,.0f}"
    if unit == "percent":
        return f"{value:.1f}%"
    if unit == "multiple":
        return f"{value:.2f}"
    return f"{value:.2f}"


def regime(score: Any) -> tuple[str, str]:
    if score is None or pd.isna(score):
        return "Insufficient history", "#94a3b8"
    score = float(score)
    if score < 0.20:
        return "Very Low", "#36b37e"
    if score < 0.40:
        return "Low", "#8acb88"
    if score < 0.60:
        return "Moderate", "#e4c45c"
    if score < 0.80:
        return "High", "#e89a52"
    return "Extreme", "#dc6666"




def indicator_signal(key: str, latest: pd.Series, components: pd.DataFrame) -> tuple[str, str, str]:
    """Return a consistent Bottom/Top/Neutral label and color for a metric card.

    Where the main score model already has a historical percentile component,
    use that same percentile. For supporting metrics, use explicit transparent
    thresholds or compare the value with BTC spot where appropriate.
    """
    value = latest.get(key, np.nan)
    percentile = np.nan

    if key in components.columns and components[key].notna().any():
        percentile = float(components[key].dropna().iloc[-1])

    # The score-model percentiles represent elevated readings: low percentile
    # = historically depressed (bottom-like), high percentile = elevated (top-like).
    if pd.notna(percentile):
        if percentile <= 20:
            return "BOTTOM", "BOTTOM", "#36b37e"
        if percentile >= 80:
            return "TOP", "TOP", "#dc6666"
        return "NEUTRAL", "NEUTRAL", "#718096"

    if pd.isna(value):
        return "NEUTRAL", "N/A", "#718096"

    value = float(value)
    # Supporting metrics not included in the weighted score.
    if key == "rsi_weekly":
        if value <= 35:
            return "BOTTOM", "BOTTOM", "#36b37e"
        if value >= 70:
            return "TOP", "TOP", "#dc6666"
    elif key == "pi_cycle_ratio":
        if value >= 0.90:
            return "TOP", "TOP", "#dc6666"
        if value <= 0.55:
            return "BOTTOM", "BOTTOM", "#36b37e"
    elif key == "realized_price":
        spot = latest.get("price", np.nan)
        if pd.notna(spot) and spot <= value:
            return "BOTTOM", "BOTTOM", "#36b37e"
    elif key in ("balanced_price", "sth_realized_price"):
        spot = latest.get("price", np.nan)
        if pd.notna(spot) and spot <= value:
            return "BOTTOM", "BOTTOM", "#36b37e"
        if pd.notna(spot) and spot >= value * 1.8:
            return "TOP", "TOP", "#dc6666"

    return "NEUTRAL", "NEUTRAL", "#718096"


def regime_action(score: Any) -> tuple[str,str]:
    if score is None or pd.isna(score): return "HOLD ZONE","#94a3b8"
    name,_=regime(score)
    if name in ("Very Low","Low"): return "BUY ZONE","#36b37e"
    if name in ("High","Extreme"): return "SELL ZONE","#dc6666"
    return "HOLD","#e4c45c"


def line_chart(data: pd.DataFrame, key: str, title: str, unit: str = "number",
               overlays: list[tuple[str, str, str]] | None = None, log_y: bool = False):
    # Keep full daily data for all calculations; downsample only long visual series.
    chart_data = data.resample("W-SUN").last() if len(data) > 3000 else data
    fig = go.Figure()
    if key in chart_data:
        fig.add_trace(go.Scatter(x=chart_data.index, y=chart_data[key], name=title,
                                 mode="lines", line=dict(width=2, color="#e6edf3")))
    for col, label, color in overlays or []:
        if col in chart_data:
            fig.add_trace(go.Scatter(x=chart_data.index, y=chart_data[col], name=label,
                                     mode="lines", line=dict(width=1.5, color=color, dash="dot")))
    fig.update_layout(
        template="plotly_dark", height=350, paper_bgcolor="#0b1220",
        plot_bgcolor="#0b1220", margin=dict(l=12, r=12, t=42, b=12),
        hovermode="x unified", title=title, yaxis_title=unit,
    )
    if log_y:
        fig.update_yaxes(type="log")
    return fig


def render_metric_card(data: pd.DataFrame, key: str, title: str, unit: str, help_text: str = ""):
    value = data[key].dropna().iloc[-1] if key in data and data[key].notna().any() else np.nan
    st.metric(title, fmt(value, unit), help=help_text)






@st.cache_data(ttl=300, show_spinner=False)
def fetch_yahoo_ohlcv(start_date: str) -> pd.DataFrame:
    history = yf.Ticker("BTC-USD").history(period="max", interval="1d", auto_adjust=False)
    if history.empty:
        raise ValueError("Yahoo Finance returned no BTC-USD OHLCV history")
    history.index = pd.to_datetime(history.index,utc=True).tz_localize(None).normalize()
    frame = history.rename(columns={"Open":"open","High":"high","Low":"low","Close":"price","Volume":"volume"})
    frame = frame[[c for c in ("open","high","low","price","volume") if c in frame.columns]]
    frame = frame.apply(pd.to_numeric,errors="coerce")
    return frame.loc[frame.index >= pd.Timestamp(start_date)].dropna(subset=["price"])


@st.cache_data(ttl=60, show_spinner=False)
def fetch_btc_24h_change() -> tuple[float | None, float | None]:
    """Return latest hourly BTC quote and percentage change versus ~24h ago."""
    try:
        hist = yf.Ticker("BTC-USD").history(period="3d", interval="1h", auto_adjust=False)
        if hist.empty or "Close" not in hist:
            return None, None
        close = pd.to_numeric(hist["Close"], errors="coerce").dropna()
        idx = pd.to_datetime(close.index, utc=True)
        close.index = idx
        now = pd.Timestamp.now(tz="UTC")
        target = now - pd.Timedelta(hours=24)
        prior = close.loc[close.index <= target]
        if prior.empty:
            return float(close.iloc[-1]), None
        latest_value = float(close.iloc[-1])
        prior_value = float(prior.iloc[-1])
        change = (latest_value / prior_value - 1) * 100 if prior_value > 0 else None
        return latest_value, change
    except Exception:
        return None, None


@st.cache_data(ttl=60, show_spinner=False)
def fetch_yahoo_quote_24h(symbol: str, fallback_symbol: str | None = None) -> tuple[float | None, float | None]:
    """Return latest available quote and change versus the closest observation ~24h earlier."""
    for ticker_symbol in (symbol, fallback_symbol):
        if not ticker_symbol:
            continue
        try:
            hist = yf.Ticker(ticker_symbol).history(period="7d", interval="1h", auto_adjust=False)
            if hist.empty or "Close" not in hist:
                continue
            close = pd.to_numeric(hist["Close"], errors="coerce").dropna()
            if len(close) < 2:
                continue
            idx = pd.to_datetime(close.index, utc=True)
            close.index = idx
            latest_time = close.index[-1]
            target = latest_time - pd.Timedelta(hours=24)
            # Exchange-traded assets may not have a candle at the exact 24h mark.
            distances = np.abs((close.index - target).total_seconds())
            nearest_pos = int(np.argmin(distances))
            if distances[nearest_pos] > 6 * 3600:
                # A daily close fallback is more useful across weekends/holidays.
                daily = yf.Ticker(ticker_symbol).history(period="10d", interval="1d", auto_adjust=False)
                daily_close = pd.to_numeric(daily.get("Close", pd.Series(dtype=float)), errors="coerce").dropna()
                if len(daily_close) >= 2:
                    old_value, latest_value = float(daily_close.iloc[-2]), float(daily_close.iloc[-1])
                    return latest_value, (latest_value / old_value - 1) * 100 if old_value > 0 else None
                continue
            latest_value = float(close.iloc[-1])
            prior_value = float(close.iloc[nearest_pos])
            change = (latest_value / prior_value - 1) * 100 if prior_value > 0 else None
            return latest_value, change
        except Exception:
            continue
    return None, None


@st.cache_data(ttl=300, show_spinner=False)
def fetch_strategy_mnav() -> tuple[float | None, str]:
    """Read Strategy's published mNAV; never approximate it from stale fields.

    Current definition: MSTR Class A share price divided by Net BTC Per Share ($),
    after specified senior claims and USD Assets. Accept only an explicitly
    published mNAV value from Strategy, not a market-cap/reserve proxy.
    """
    from html import unescape

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json,text/html,application/xhtml+xml,text/plain,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    def _valid(raw):
        try:
            value = float(str(raw).replace(",", "").replace("$", "").replace("x", "").strip())
            return value if np.isfinite(value) and 0.05 <= value <= 20 else None
        except Exception:
            return None

    def _find_published_mnav(obj):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if str(key).lower() in {"mnav", "mnavvalue", "publishedmnav", "marketnetassetvalue"}:
                    if isinstance(value, dict):
                        for subkey in ("value", "multiple", "current", "latest"):
                            if subkey in value:
                                found = _valid(value[subkey])
                                if found is not None:
                                    return found
                    else:
                        found = _valid(value)
                        if found is not None:
                            return found
            for value in obj.values():
                found = _find_published_mnav(value)
                if found is not None:
                    return found
        elif isinstance(obj, list):
            for value in obj:
                found = _find_published_mnav(value)
                if found is not None:
                    return found
        return None

    for url in (
        "https://api.strategy.com/btc/mstrKpiData",
        "https://api.strategy.com/btc/bitcoinKpis",
    ):
        try:
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
            found = _find_published_mnav(response.json())
            if found is not None:
                return found, "Strategy official API · published mNAV"
        except Exception:
            pass

    for url in ("https://www.strategy.com/btc", "https://www.strategy.com/"):
        try:
            response = requests.get(url, headers=headers, timeout=20)
            response.raise_for_status()
            body = unescape(response.text)
            patterns = (
                r"""(?i)["'](?:mNAV|mnavValue|publishedMnav|marketNetAssetValue)["']\s*:\s*["']?([0-9]+(?:\.[0-9]+)?)\s*x?""",
                r"""(?i)\bmNAV\b\s*[:：]?\s*([0-9]+(?:\.[0-9]+)?)\s*x\b""",
                r"""(?i)\bmNAV\b.{0,400}?([0-9]+(?:\.[0-9]+)?)\s*x\b""",
                r"""(?i)([0-9]+(?:\.[0-9]+)?)\s*x\b.{0,120}?\bmNAV\b""",
            )
            for pattern in patterns:
                match = re.search(pattern, body, flags=re.DOTALL)
                if match:
                    found = _valid(match.group(1))
                    if found is not None:
                        return found, "Strategy official BTC dashboard · published mNAV"
        except Exception:
            continue

    return None, "Strategy official published mNAV unavailable"


def fetch_bitcoin_ath() -> tuple[float | None, pd.Timestamp | None, str]:
    """Fetch BTC all-time intraday high independently of the selected chart range."""
    try:
        response = requests.get(
            "https://api.coingecko.com/api/v3/coins/bitcoin",
            params={"localization":"false","tickers":"false","market_data":"true",
                    "community_data":"false","developer_data":"false"},
            headers={"User-Agent":"Bitcoin-On-Chain-Crystal-Ball/1.3.0"}, timeout=20
        )
        response.raise_for_status()
        market = response.json().get("market_data", {})
        value = float(market.get("ath", {}).get("usd"))
        date_value = pd.to_datetime(market.get("ath_date", {}).get("usd"), utc=True, errors="coerce")
        if np.isfinite(value) and value > 0 and pd.notna(date_value):
            return value, pd.Timestamp(date_value).tz_localize(None), "CoinGecko · all-time intraday ATH"
    except Exception:
        pass
    try:
        hist = yf.Ticker("BTC-USD").history(period="max", interval="1d", auto_adjust=False)
        if not hist.empty and "High" in hist:
            highs = pd.to_numeric(hist["High"], errors="coerce").dropna()
            if not highs.empty:
                value = float(highs.max())
                return value, pd.Timestamp(highs.idxmax()).tz_localize(None), "Yahoo Finance · maximum daily high"
    except Exception:
        pass
    return None, None, "ATH provider unavailable"


@st.cache_data(ttl=300, show_spinner=False)
def fetch_yahoo_price(start_date: str) -> pd.Series:
    return fetch_yahoo_ohlcv(start_date)["price"].rename("price")


@st.cache_data(ttl=6*3600, show_spinner=False)

@st.cache_data(ttl=6*3600, show_spinner=False)
def fetch_bgeometrics_series(metric_slug: str, start_date: str) -> pd.Series:
    """Fetch one public BGeometrics daily metric, accepting common response schemas."""
    endpoints = [
        f"https://bitcoin-data.com/api/v1/{metric_slug}",
        f"https://api.bgeometrics.com/v1/{metric_slug}",
    ]
    errors = []
    headers = {"User-Agent": "Bitcoin-On-Chain-Crystal-Ball/0.6.6"}
    for url in endpoints:
        try:
            response = requests.get(url, headers=headers, timeout=25)
            response.raise_for_status()
            payload = response.json()
            rows = payload if isinstance(payload, list) else payload.get("data", payload.get("result", []))
            if isinstance(rows, dict):
                rows = rows.get("data", rows.get("series", rows.get("values", [])))
            frame = pd.DataFrame(rows)
            if frame.empty:
                raise ValueError(f"Empty response: {str(payload)[:120]}")
            date_col = next((c for c in ("d","date","time","timestamp","unixTs","datetime") if c in frame.columns), None)
            value_col = next((c for c in (
                metric_slug, metric_slug.replace("_",""), f"{metric_slug}_usd",
                "balanced_price","transferred_price","transfer_price","price","value","usd","v"
            ) if c in frame.columns), None)
            if date_col is None or value_col is None:
                numeric = [c for c in frame.columns if c != date_col and pd.api.types.is_numeric_dtype(frame[c])]
                if value_col is None and len(numeric) == 1:
                    value_col = numeric[0]
                if date_col is None or value_col is None:
                    raise ValueError(f"Unexpected fields: {list(frame.columns)}")
            if date_col in ("timestamp","unixTs") and pd.api.types.is_numeric_dtype(frame[date_col]):
                idx = pd.to_datetime(frame[date_col], unit="s", errors="coerce", utc=True).dt.tz_localize(None).normalize()
            else:
                idx = pd.to_datetime(frame[date_col], errors="coerce", utc=True).dt.tz_localize(None).normalize()
            values = pd.to_numeric(frame[value_col], errors="coerce")
            series = pd.Series(values.to_numpy(), index=idx, name=metric_slug).dropna()
            series = series[~series.index.isna()].sort_index()
            series = series[~series.index.duplicated(keep="last")]
            series = series.loc[series.index >= pd.Timestamp(start_date)]
            if series.empty:
                raise ValueError("No observations in selected date range")
            return series
        except Exception as exc:
            errors.append(f"{url}: {exc}")
    raise ValueError(" | ".join(errors))



@st.cache_data(ttl=6*3600, show_spinner=False)

def _parse_usd_display(text: Any) -> float | None:
    """Parse CoinSentry display values such as '$34,014' or '$34.0k'."""
    if text is None:
        return None
    raw = str(text).strip().lower().replace(",", "").replace("$", "").replace("usd", "").strip()
    match = re.search(r"(-?\d+(?:\.\d+)?)\s*([kmb]?)", raw)
    if not match:
        return None
    number = float(match.group(1))
    suffix = match.group(2)
    return number * {"": 1, "k": 1_000, "m": 1_000_000, "b": 1_000_000_000}[suffix]


@st.cache_data(ttl=6*3600, show_spinner=False)

@st.cache_data(ttl=6*3600, show_spinner=False)
def fetch_balanced_price(start_date: str, realized_frame: pd.DataFrame) -> tuple[pd.Series, str]:
    """Convert CoinSentry's documented BTC/Balance ratio into a USD Balanced Price."""
    url = "https://coinsentry.app/api/v1/indicators/balanced-price.json"
    response = requests.get(url, timeout=20, headers={"User-Agent":"Bitcoin-On-Chain/0.5.3"})
    response.raise_for_status()
    payload = response.json()
    if isinstance(payload, list):
        payload = next((item for item in payload if isinstance(item,dict) and item.get("code")=="balanced-price"),
                       payload[0] if payload else {})
    if not isinstance(payload, dict):
        raise ValueError(f"Unexpected CoinSentry JSON schema: {type(payload).__name__}")
    try:
        ratio = float(payload.get("value"))
    except (TypeError, ValueError):
        ratio = _parse_usd_display(payload.get("display"))
    if ratio is None or not np.isfinite(ratio) or ratio <= 0.05 or ratio >= 20:
        raise ValueError(f"CoinSentry returned an invalid BTC/Balanced-Price ratio: {payload}")
    date_text = payload.get("date")
    if not date_text:
        raise ValueError(f"CoinSentry response has no date: {payload}")
    ratio_date = pd.to_datetime(date_text, errors="coerce")
    if pd.isna(ratio_date):
        raise ValueError(f"Invalid Balanced Price ratio date: {date_text}")
    ratio_date = ratio_date.normalize()
    if "price" not in realized_frame or realized_frame["price"].dropna().empty:
        raise ValueError("BTC daily close is unavailable to convert the CoinSentry ratio into USD.")
    prices = realized_frame["price"].dropna().sort_index()
    eligible = prices.loc[prices.index.normalize() <= ratio_date]
    if eligible.empty:
        raise ValueError(f"No BTC close is available on or before {date_text}.")
    btc_close = float(eligible.iloc[-1])
    balanced_usd = btc_close / ratio
    # CoinSentry notes that the ratio for a close uses the preceding day's on-chain level.
    level_date = ratio_date - pd.Timedelta(days=1)
    series = pd.Series([balanced_usd], index=[level_date], name="balanced_price")
    return series, f"CoinSentry ratio {ratio:.4f}× converted using BTC close ${btc_close:,.0f} · ratio date {date_text}"


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_btc_marketcap_and_rank() -> dict[str, Any]:
    """BTC market cap with CoinGecko primary, CoinPaprika fallback, and global mixed-asset rank."""
    result = {
        "market_cap": None, "crypto_rank": None, "global_rank": None,
        "global_rank_source": None, "market_cap_source": None, "as_of": None,
    }
    provider_errors = []
    try:
        response = requests.get(
            "https://api.coingecko.com/api/v3/coins/markets",
            params={"vs_currency": "usd", "ids": "bitcoin"},
            timeout=12,
            headers={"User-Agent": "Bitcoin-On-Chain-Crystal-Ball/1.2.0"},
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, list) or not payload:
            raise ValueError("CoinGecko returned an empty or unexpected response")
        row = payload[0]
        market_cap = pd.to_numeric(row.get("market_cap"), errors="coerce")
        if pd.isna(market_cap) or float(market_cap) <= 0:
            raise ValueError("CoinGecko response did not contain a valid market_cap")
        result.update(
            market_cap=float(market_cap),
            crypto_rank=int(row["market_cap_rank"]) if row.get("market_cap_rank") else None,
            market_cap_source="CoinGecko",
            as_of=pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        )
    except Exception as exc:
        provider_errors.append(f"CoinGecko: {exc}")

    if result["market_cap"] is None:
        try:
            response = requests.get(
                "https://api.coinpaprika.com/v1/tickers/btc-bitcoin",
                params={"quotes": "USD"},
                timeout=12,
                headers={"User-Agent": "Bitcoin-On-Chain-Crystal-Ball/1.2.0"},
            )
            response.raise_for_status()
            payload = response.json()
            quote = payload.get("quotes", {}).get("USD", {})
            market_cap = pd.to_numeric(quote.get("market_cap"), errors="coerce")
            if pd.isna(market_cap) or float(market_cap) <= 0:
                raise ValueError("CoinPaprika response did not contain a valid USD market_cap")
            result.update(
                market_cap=float(market_cap),
                crypto_rank=int(payload["rank"]) if payload.get("rank") else None,
                market_cap_source="CoinPaprika (fallback)",
                as_of=payload.get("last_updated") or pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
            )
        except Exception as exc:
            provider_errors.append(f"CoinPaprika fallback: {exc}")

    if provider_errors:
        result["market_cap_error"] = " | ".join(provider_errors)

    try:
        from html.parser import HTMLParser
        class TableRowParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.in_tr = False
                self.in_cell = False
                self.rows = []
                self.current = []
                self.cell_text = ""
            def handle_starttag(self, tag, attrs):
                if tag == "tr":
                    self.in_tr, self.current = True, []
                elif self.in_tr and tag in ("td", "th"):
                    self.in_cell, self.cell_text = True, ""
            def handle_data(self, data):
                if self.in_tr and self.in_cell:
                    self.cell_text += data
            def handle_endtag(self, tag):
                if tag in ("td", "th") and self.in_cell:
                    self.current.append(self.cell_text.strip())
                    self.in_cell = False
                elif tag == "tr" and self.in_tr:
                    self.rows.append(self.current)
                    self.in_tr = False

        response = requests.get(
            "https://companiesmarketcap.com/assets-by-market-cap/",
            timeout=18,
            headers={"User-Agent": "Mozilla/5.0 (compatible; BitcoinOnChainDashboard/1.2.0)"},
        )
        response.raise_for_status()
        parser = TableRowParser()
        parser.feed(response.text)
        for cells in parser.rows:
            row_text = " ".join(cells)
            if re.search(r"\bBitcoin\b", row_text, re.I) or re.search(r"\bBTC\b", row_text):
                match = re.match(r"\s*#?\s*(\d{1,5})\b", cells[0] if cells else "")
                rank_text = match.group(1) if match else None
                if not rank_text:
                    prefix = re.split(r"Bitcoin", row_text, maxsplit=1, flags=re.I)[0]
                    nums = re.findall(r"(?<![A-Za-z])(\d{1,5})(?![A-Za-z])", prefix)
                    rank_text = nums[-1] if nums else None
                if rank_text:
                    rank = int(rank_text)
                    if 1 <= rank <= 50000:
                        result["global_rank"] = rank
                        result["global_rank_source"] = "CompaniesMarketCap · all asset classes"
                        break
        if result["global_rank"] is None:
            result["global_rank_error"] = "Bitcoin row not found in provider table"
    except Exception as exc:
        result["global_rank_error"] = str(exc)
    return result


@st.cache_data(ttl=60, show_spinner=False)
def fetch_live_spot() -> tuple[float | None, str]:
    """Intraday spot snapshot for the headline price; technical history remains daily."""
    try:
        hist = yf.Ticker("BTC-USD").history(period="1d", interval="5m", auto_adjust=False)
        if hist.empty or "Close" not in hist:
            return None, "Daily close fallback"
        value = float(pd.to_numeric(hist["Close"], errors="coerce").dropna().iloc[-1])
        return value, "Yahoo Finance · 5-minute snapshot"
    except Exception:
        return None, "Daily close fallback"


def price_projection(data: pd.DataFrame, score: pd.Series, direction: str,
                     horizon_weeks: int, current_price: float,
                     liquidity_anchor: dict[str, float] | None = None) -> dict[str, Any]:
    """Score-conditioned forward-extreme range, optionally reconciled with the 3M liquidity pool."""
    weekly_price = data["price"].dropna().resample("W-SUN").last().dropna()
    weekly_score = score.reindex(weekly_price.index, method="ffill")
    if len(weekly_price) < 180 or weekly_score.dropna().empty or not np.isfinite(current_price):
        return {"low":None,"mid":None,"high":None,"n":0,"horizon":horizon_weeks,
                "adjustment":"insufficient history"}
    prices = weekly_price.to_numpy(dtype=float)
    scores = weekly_score.to_numpy(dtype=float)
    outcomes, analogue_scores = [], []
    # Only fully observed forward windows are included (no look-ahead leakage).
    for i in range(len(prices)-horizon_weeks):
        if not np.isfinite(prices[i]) or prices[i] <= 0 or not np.isfinite(scores[i]):
            continue
        future = prices[i+1:i+horizon_weeks+1]
        if len(future) != horizon_weeks or not np.isfinite(future).any():
            continue
        extreme = np.nanmin(future) if direction == "bottom" else np.nanmax(future)
        ratio = float(extreme / prices[i])
        if 0.15 < ratio < 4.0:
            outcomes.append(ratio)
            analogue_scores.append(scores[i])
    if len(outcomes) < 30:
        return {"low":None,"mid":None,"high":None,"n":len(outcomes),"horizon":horizon_weeks,
                "adjustment":"insufficient analogues"}
    current_score = float(score.dropna().iloc[-1]) if score.notna().any() else np.nan
    arr = np.asarray(outcomes, dtype=float)
    sc = np.asarray(analogue_scores, dtype=float)
    if np.isfinite(current_score):
        distance = np.abs(sc-current_score)
        mask = distance <= 12
        if mask.sum() < 25:
            mask = distance <= 22
        if mask.sum() >= 25:
            arr = arr[mask]
        else:
            arr = arr[np.argsort(distance)[:min(80,len(arr))]]
    if len(arr) < 20:
        return {"low":None,"mid":None,"high":None,"n":len(arr),"horizon":horizon_weeks,
                "adjustment":"insufficient score-matched analogues"}

    # Central 30th–70th percentile band of forward extremes, conditioned on similar scores.
    q30, q50, q70 = np.quantile(arr, [0.30,0.50,0.70])
    low, mid, high = (float(current_price*q30), float(current_price*q50),
                      float(current_price*q70))
    adjustment = "score-conditioned historical range"

    # A six-month cycle-bottom range should not sit entirely above the lower edge
    # of the three-month liquidity pool. Use the same spot-price basis and preserve
    # the ordering of the interval; do not silently substitute one forecast for another.
    if direction == "bottom" and liquidity_anchor:
        pool_low = liquidity_anchor.get("lower")
        pool_mid = liquidity_anchor.get("mid")
        if pool_low is not None and np.isfinite(pool_low) and pool_low > 0:
            low = min(low, float(pool_low))
            adjustment = "reconciled with 3-month liquidity-pool lower edge"
        if pool_mid is not None and np.isfinite(pool_mid) and pool_mid > 0:
            mid = min(mid, float(pool_mid))
        mid = max(mid, low)
        high = max(high, mid)

    return {"low":low,"mid":mid,"high":high,"n":int(len(arr)),
            "horizon":horizon_weeks,"adjustment":adjustment}



@st.cache_data(ttl=900, show_spinner=False)
def expanded_cycle_scores(data: pd.DataFrame, bottom: pd.Series, top: pd.Series) -> tuple[pd.Series,pd.Series]:
    b_parts=[bottom.rename("base")]; t_parts=[top.rename("base")]
    for key in ("rsi_weekly","pi_cycle_ratio","mayer_derived"):
        if key in data:
            pct=expanding_percentile(data[key])
            b_parts.append((100-pct).rename(key)); t_parts.append(pct.rename(key))
    return (pd.concat(b_parts,axis=1).mean(axis=1,skipna=True).clip(0,100),
            pd.concat(t_parts,axis=1).mean(axis=1,skipna=True).clip(0,100))



def historical_event_probability(data: pd.DataFrame, cycle_score: pd.Series, direction: str) -> tuple[float|None,int,float]:
    """Score-aligned top likelihood proxy; not a calibrated statistical probability."""
    price = data["price"].dropna().resample("W-SUN").last().dropna()
    score = cycle_score.reindex(price.index, method="ffill")
    if score.dropna().empty:
        return None, 0, np.nan
    current = float(cycle_score.dropna().iloc[-1])
    historical = score.dropna().to_numpy(dtype=float)
    if len(historical) < 40:
        return None, len(historical), current
    nearby = int((np.abs(historical-current) <= 10).sum())
    return float(np.clip(current, 0, 100)), nearby, current


def cycle_top_comparison_figure(data: pd.DataFrame):
    fig=go.Figure()
    for year in (2011,2013,2017,2021,2025):
        window=data.loc[f"{year}-01-01":f"{year}-12-31","price"].dropna()
        if window.empty: continue
        peak=window.idxmax()
        around=data.loc[peak-pd.Timedelta(days=365):peak+pd.Timedelta(days=365),"price"].dropna()
        if around.empty: continue
        fig.add_trace(go.Scatter(x=(around.index-peak).days,y=around/float(data.loc[peak,"price"])*100,
                                 mode="lines",name=str(year),line=dict(width=2)))
    fig.add_vline(x=0,line_dash="dash",line_color="#e6edf3",opacity=.7)
    fig.add_hline(y=100,line_dash="dot",line_color="#718096",opacity=.5)
    fig.update_layout(template="plotly_dark",height=420,paper_bgcolor="#0b1220",plot_bgcolor="#0b1220",
        margin=dict(l=12,r=12,t=30,b=12),xaxis_title="Days relative to yearly cycle peak (0 = peak)",
        yaxis_title="Indexed price (peak = 100)",hovermode="x unified")
    return fig


@st.cache_data(ttl=900,show_spinner=False)
def fetch_liquidation_clusters() -> tuple[list[dict],list[dict],str]:
    url="https://api.blockmetric.io/v1/heatmap/BTC"
    r=requests.get(url,params={"tf":"15m","hours":24,"cells":"total","clusters":10},
        headers={"X-Blockmetric-Access":"public","User-Agent":"Bitcoin-On-Chain-Crystal-Ball/0.6.6"},timeout=20)
    r.raise_for_status()
    payload=r.json(); d=payload.get("data",{})
    clusters=d.get("clusters",{}) if isinstance(d,dict) else {}
    above=clusters.get("above",[]) or []; below=clusters.get("below",[]) or []
    if not above and not below: raise ValueError("No liquidation clusters in the current snapshot.")
    return above,below,"Blockmetric · posições DEX acompanhadas · janela keyless de 24h"



def support_resistance_levels(data: pd.DataFrame, liq_above=None, liq_below=None) -> tuple[pd.DataFrame,pd.DataFrame]:
    """Build broader liquidity pools from weekly pivots, weekly volume profile and macro anchors."""
    price=float(data["price"].dropna().iloc[-1])
    supports=[]; resistances=[]
    weekly=data.resample("W-SUN").agg({
        "price":"last",
        "high":"max" if "high" in data.columns else "last",
        "low":"min" if "low" in data.columns else "last",
        "volume":"sum" if "volume" in data.columns else "last",
    }).dropna(subset=["price"]).tail(156)

    def add(target,label,value,kind,weight=1.0):
        try: v=float(value)
        except Exception: return
        # Wider, cycle-relevant window; avoid levels almost identical to spot.
        if np.isfinite(v) and v>0 and 0.55 < v/price < 1.65 and abs(v/price-1)>0.008:
            target.append({"Level":v,"Source":label,"Type":kind,"Weight":weight})

    if len(weekly)>=12:
        lows=pd.to_numeric(weekly["low"],errors="coerce")
        highs=pd.to_numeric(weekly["high"],errors="coerce")
        pivot_lows=lows[lows==lows.rolling(5,center=True,min_periods=5).min()]
        pivot_highs=highs[highs==highs.rolling(5,center=True,min_periods=5).max()]
        for v in pivot_lows.tail(20): add(supports,"Weekly swing low",v,"Weekly pivot",2.0)
        for v in pivot_highs.tail(20): add(resistances,"Weekly swing high",v,"Weekly pivot",2.0)

        # Weekly volume profile over the last 2 years, weighted by weekly traded volume.
        vol=pd.to_numeric(weekly["volume"],errors="coerce").fillna(0)
        typical=(weekly["high"]+weekly["low"]+weekly["price"])/3
        mask=typical.notna() & vol.gt(0)
        if mask.sum()>=12:
            bins=np.linspace(float(typical[mask].min()),float(typical[mask].max()),32)
            bucket=np.clip(np.digitize(typical[mask],bins)-1,0,len(bins)-2)
            profile=pd.Series(vol[mask].to_numpy()).groupby(bucket).sum().sort_values(ascending=False).head(12)
            for idx,_ in profile.items():
                level=(bins[int(idx)]+bins[int(idx)+1])/2
                add(supports if level<price else resistances,"2Y weekly volume profile","%.0f"%level,"Weekly HVN",2.5)

    # Weekly moving averages and on-chain cost-basis levels are macro confluence anchors.
    for key,label in [
        ("ma_200w","200W SMA"),("realized_price","Network Realized Price"),
        ("sth_realized_price","STH Realized Price"),("balanced_price","Balanced Price"),
        ("bmsb_sma20w","20W SMA"),("bmsb_ema21w","21W EMA")
    ]:
        if key in data and data[key].notna().any():
            val=float(data[key].dropna().iloc[-1])
            add(supports if val<price else resistances,label,val,"Weekly / on-chain anchor",2.0)

    def group(rows):
        if not rows: return pd.DataFrame(columns=["Price","Confluence","Sources"])
        frame=pd.DataFrame(rows).sort_values("Level")
        # Merge nearby observations into 1.25% price zones rather than printing many adjacent lines.
        groups=[]
        for _,row in frame.iterrows():
            if not groups or abs(row["Level"]-groups[-1]["center"])/groups[-1]["center"]>0.0125:
                groups.append({"levels":[row],"center":float(row["Level"])})
            else:
                groups[-1]["levels"].append(row)
                groups[-1]["center"]=float(np.average(
                    [x["Level"] for x in groups[-1]["levels"]],
                    weights=[x["Weight"] for x in groups[-1]["levels"]]))
        result=[]
        for group_ in groups:
            rows_=group_["levels"]
            result.append({
                "Price":group_["center"],
                "Confluence":sum(x["Weight"] for x in rows_),
                "Sources":", ".join(dict.fromkeys(x["Source"] for x in rows_)),
            })
        return pd.DataFrame(result)

    sup=group(supports); res=group(resistances)
    sup=sup[sup.Price<price].sort_values("Price",ascending=False).head(6)
    res=res[res.Price>price].sort_values("Price").head(6)
    return sup,res



def forward_liquidity_ranges(data: pd.DataFrame, current_price: float) -> pd.DataFrame:
    """Historical weekly forward ranges plus observed probability of staying inside the range."""
    weekly = data["price"].dropna().resample("W-SUN").last().dropna()
    cols = ["Horizon","Lower pool","Midpoint","Upper pool","Chance in range"]
    if len(weekly) < 80 or not np.isfinite(current_price) or current_price <= 0:
        return pd.DataFrame(columns=cols)
    logret = np.log(weekly).diff()
    vol = logret.rolling(13, min_periods=8).std() * np.sqrt(52)
    current_vol = float(vol.dropna().iloc[-1]) if vol.notna().any() else np.nan
    vals, vv = weekly.to_numpy(dtype=float), vol.to_numpy(dtype=float)
    rows = []
    for weeks, label in [(4,"Next 1 month"),(8,"Next 2 months"),(13,"Next 3 months")]:
        lows, highs, vols = [], [], []
        for i in range(12, len(vals)-weeks):
            window = vals[i+1:i+weeks+1]
            if len(window) != weeks or not np.isfinite(window).all() or vals[i] <= 0 or not np.isfinite(vv[i]):
                continue
            lows.append(float(np.min(window)/vals[i]))
            highs.append(float(np.max(window)/vals[i]))
            vols.append(float(vv[i]))
        if len(lows) < 20:
            rows.append({"Horizon":label,"Lower pool":np.nan,"Midpoint":np.nan,
                         "Upper pool":np.nan,"Chance in range":np.nan})
            continue
        lo, hi, hv = np.asarray(lows), np.asarray(highs), np.asarray(vols)
        selected = np.ones(len(lo), dtype=bool)
        if np.isfinite(current_vol):
            distance = np.abs(hv-current_vol)
            selected = distance <= np.nanquantile(distance, 0.55)
        if selected.sum() < 15:
            selected = np.ones(len(lo), dtype=bool)
        lower_ratio = float(np.quantile(lo[selected], 0.20))
        upper_ratio = float(np.quantile(hi[selected], 0.80))
        lower, upper = current_price*lower_ratio, current_price*upper_ratio
        midpoint = (lower+upper)/2
        stays_inside = (lo[selected] >= lower_ratio) & (hi[selected] <= upper_ratio)
        chance = float(stays_inside.mean()*100)
        rows.append({"Horizon":label,"Lower pool":lower,"Midpoint":midpoint,
                     "Upper pool":upper,"Chance in range":chance})
    return pd.DataFrame(rows)



def historical_bottom_probability(data: pd.DataFrame, bottom_score: pd.Series) -> tuple[float | None, int, float]:
    """Score-aligned bottom likelihood proxy; historical observations are context only."""
    price = data["price"].dropna().resample("W-SUN").last().dropna()
    score = bottom_score.reindex(price.index, method="ffill")
    current = float(bottom_score.dropna().iloc[-1]) if bottom_score.notna().any() else np.nan
    if not np.isfinite(current):
        return None, 0, np.nan
    valid = score.dropna().to_numpy(dtype=float)
    if len(valid) < 40:
        return None, len(valid), current
    nearby = int((np.abs(valid-current) <= 10).sum())
    return float(np.clip(current, 0, 100)), nearby, current


def cycle_comparison_figure(data: pd.DataFrame):
    anchors = [
        ("2011", pd.Timestamp("2011-11-18")),
        ("2015", pd.Timestamp("2015-01-14")),
        ("2018", pd.Timestamp("2018-12-15")),
        ("2020", pd.Timestamp("2020-03-13")),
        ("2022", pd.Timestamp("2022-11-21")),
    ]
    fig = go.Figure()
    for label, anchor in anchors:
        if data.index.min() > anchor or data.index.max() < anchor:
            continue
        window = data.loc[anchor-pd.Timedelta(days=365):anchor+pd.Timedelta(days=365), "price"].dropna()
        if anchor not in window.index:
            if window.empty:
                continue
            nearest = window.index.get_indexer([anchor], method="nearest")[0]
            anchor_actual = window.index[nearest]
        else:
            anchor_actual = anchor
        if anchor_actual not in window.index or window.loc[anchor_actual] <= 0:
            continue
        relative_days = (window.index-anchor_actual).days
        normalized = window / float(window.loc[anchor_actual]) * 100
        fig.add_trace(go.Scatter(x=relative_days,y=normalized,mode="lines",name=label,line=dict(width=2)))
    fig.add_vline(x=0,line_dash="dash",line_color="#e6edf3",opacity=.7)
    fig.add_hline(y=100,line_dash="dot",line_color="#718096",opacity=.5)
    fig.update_layout(template="plotly_dark",height=420,paper_bgcolor="#0b1220",plot_bgcolor="#0b1220",
                      margin=dict(l=12,r=12,t=30,b=12),xaxis_title="Days relative to bottom (0 = bottom)",
                      yaxis_title="Indexed price (bottom = 100)",hovermode="x unified")
    return fig


# Persistent score history (local SQLite file beside app.py).
# Captures observations while the app is running; it does not fabricate earlier history.
SCORE_HISTORY_DB = Path(__file__).with_name("bitcoin_onchain_score_history.sqlite3")


def record_and_read_score_history(bottom_score: Any, top_score: Any, risk_score: Any) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    values = {
        "bottom": float(bottom_score) if pd.notna(bottom_score) else None,
        "top": float(top_score) if pd.notna(top_score) else None,
        "risk": float(risk_score) if pd.notna(risk_score) else None,
    }
    result: dict[str, Any] = {"bottom_year": None, "top_year": None,
                              "risk_min": None, "risk_max": None,
                              "first_seen": None}
    try:
        with sqlite3.connect(SCORE_HISTORY_DB, timeout=10) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS score_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    observed_at TEXT NOT NULL,
                    bottom REAL,
                    top REAL,
                    risk REAL
                )
            """)
            # One-time compatible migration: historical risk values were stored 0–100.
            conn.execute("UPDATE score_snapshots SET risk = risk / 100.0 WHERE risk > 1")
            last = conn.execute(
                "SELECT observed_at, bottom, top, risk FROM score_snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()

            should_insert = last is None
            if last is not None:
                try:
                    last_time = datetime.fromisoformat(last[0])
                    elapsed = (now - last_time).total_seconds()
                except Exception:
                    elapsed = 999999
                # Save at most once per 5 minutes, but always preserve a newly observed
                # all-time extreme so a brief spike/dip is not discarded.
                is_new_extreme = False
                if values["bottom"] is not None:
                    old = conn.execute("SELECT MAX(bottom) FROM score_snapshots").fetchone()[0]
                    is_new_extreme |= old is None or values["bottom"] > old
                if values["top"] is not None:
                    old = conn.execute("SELECT MAX(top) FROM score_snapshots").fetchone()[0]
                    is_new_extreme |= old is None or values["top"] > old
                if values["risk"] is not None:
                    lo, hi = conn.execute("SELECT MIN(risk), MAX(risk) FROM score_snapshots").fetchone()
                    is_new_extreme |= lo is None or values["risk"] < lo or values["risk"] > hi
                should_insert = elapsed >= 300 or is_new_extreme

            if should_insert and any(v is not None for v in values.values()):
                conn.execute(
                    "INSERT INTO score_snapshots (observed_at, bottom, top, risk) VALUES (?, ?, ?, ?)",
                    (now.isoformat(timespec="seconds"), values["bottom"], values["top"], values["risk"])
                )

            year_start = datetime(now.year, 1, 1, tzinfo=timezone.utc).isoformat()
            year_end = datetime(now.year + 1, 1, 1, tzinfo=timezone.utc).isoformat()
            bottom_row = conn.execute("""
                SELECT bottom, observed_at FROM score_snapshots
                WHERE observed_at >= ? AND observed_at < ? AND bottom IS NOT NULL
                ORDER BY bottom DESC, observed_at ASC LIMIT 1
            """, (year_start, year_end)).fetchone()
            top_row = conn.execute("""
                SELECT top, observed_at FROM score_snapshots
                WHERE observed_at >= ? AND observed_at < ? AND top IS NOT NULL
                ORDER BY top DESC, observed_at ASC LIMIT 1
            """, (year_start, year_end)).fetchone()
            risk_lo = conn.execute("""
                SELECT risk, observed_at FROM score_snapshots
                WHERE risk IS NOT NULL ORDER BY risk ASC, observed_at ASC LIMIT 1
            """).fetchone()
            risk_hi = conn.execute("""
                SELECT risk, observed_at FROM score_snapshots
                WHERE risk IS NOT NULL ORDER BY risk DESC, observed_at ASC LIMIT 1
            """).fetchone()
            first = conn.execute("SELECT MIN(observed_at) FROM score_snapshots").fetchone()[0]
            result.update(bottom_year=bottom_row, top_year=top_row,
                          risk_min=risk_lo, risk_max=risk_hi, first_seen=first)
    except Exception as exc:
        result["error"] = str(exc)
    return result



def profit_taker_historical_backtest(
    price_data: pd.DataFrame,
    risk_history: pd.Series,
    ladder: list[tuple[float, float]],
    reserve_pct: float = 10.0,
    min_episode_days: int = 30,
) -> pd.DataFrame:
    """Replay take-profit triggers on completed historical Risk Metric cycles.

    The normalized starting position is 1 BTC. Trigger execution uses the first
    observed daily close at/above each trigger. Only completed 0.20-to-0.20
    episodes are included; the current/open episode is excluded.
    """
    required = {"price"}
    if not isinstance(price_data, pd.DataFrame) or not required.issubset(price_data.columns):
        return pd.DataFrame()
    if not isinstance(risk_history, pd.Series):
        return pd.DataFrame()
    try:
        px = pd.to_numeric(price_data["price"], errors="coerce").rename("price")
        rm = pd.to_numeric(risk_history, errors="coerce").rename("risk")
        frame = pd.concat([px, rm], axis=1, join="inner").dropna().sort_index()
        frame = frame[(frame["price"] > 0) & frame["risk"].between(0, 1)]
        if len(frame) < max(400, min_episode_days * 2):
            return pd.DataFrame()

        above = (frame["risk"].shift(1) < 0.20) & (frame["risk"] >= 0.20)
        below = (frame["risk"].shift(1) >= 0.20) & (frame["risk"] < 0.20)
        starts, ends = list(frame.index[above]), list(frame.index[below])
        rows = []
        reserve = min(100.0, max(0.0, float(reserve_pct))) / 100.0

        for start_date in starts:
            end_date = next((d for d in ends if d > start_date), None)
            if end_date is None:
                continue
            episode = frame.loc[start_date:end_date]
            if len(episode) < min_episode_days:
                continue

            btc_left = 1.0
            btc_reserve = reserve
            proceeds = 0.0
            btc_sold = 0.0
            executed = 0
            for trigger, allocation in ladder:
                crossings = episode[
                    (episode["risk"].shift(1) < float(trigger))
                    & (episode["risk"] >= float(trigger))
                ]
                if crossings.empty:
                    continue
                execution_price = float(crossings["price"].iloc[0])
                quantity = (1.0 - reserve) * float(allocation) / 100.0
                quantity = min(quantity, max(0.0, btc_left - btc_reserve))
                if quantity <= 0:
                    continue
                proceeds += quantity * execution_price
                btc_left -= quantity
                btc_sold += quantity
                executed += 1

            end_price = float(episode["price"].iloc[-1])
            strategy_value = proceeds + btc_left * end_price
            hold_value = end_price
            rows.append({
                "Episode start": pd.Timestamp(start_date).strftime("%Y-%m-%d"),
                "Episode end": pd.Timestamp(end_date).strftime("%Y-%m-%d"),
                "Risk peak": float(episode["risk"].max()),
                "Tranches executed": int(executed),
                "BTC sold (per 1 BTC)": float(btc_sold),
                "BTC remaining": float(btc_left),
                "Strategy value at end": float(strategy_value),
                "Buy & hold value": float(hold_value),
                "Difference vs hold": float(strategy_value - hold_value),
                "Relative result vs hold": float((strategy_value / hold_value - 1.0) * 100.0) if hold_value > 0 else np.nan,
            })
        return pd.DataFrame(rows)
    except Exception:
        # Keep a historical analysis issue from breaking the main Cycle Forecast tab.
        return pd.DataFrame()


def bull_base_bear_scenarios(
    price_data: pd.DataFrame,
    risk_history: pd.Series,
    current_risk: float,
    horizon_days: int = 180,
    min_samples: int = 12,
) -> dict[str, Any]:
    """Empirical forward-return quantiles conditional on historical risk proximity."""
    unavailable = {"available": False, "reason": "Insufficient aligned BTC price and Risk Metric history."}
    if not isinstance(price_data, pd.DataFrame) or "price" not in price_data.columns:
        return unavailable
    if not isinstance(risk_history, pd.Series) or not np.isfinite(current_risk):
        return unavailable
    try:
        px = pd.to_numeric(price_data["price"], errors="coerce").rename("price")
        rm = pd.to_numeric(risk_history, errors="coerce").rename("risk")
        frame = pd.concat([px, rm], axis=1, join="inner").dropna().sort_index()
        frame = frame[(frame["price"] > 0) & frame["risk"].between(0, 1)]
        if len(frame) < horizon_days + 180:
            return unavailable

        # Select the last observation of each calendar month without relying on
        # pandas-version-specific month-end frequency aliases.
        monthly = frame.groupby([frame.index.year, frame.index.month], sort=True).tail(1)
        observations = []
        for signal_date, observation in monthly.iterrows():
            end_date = signal_date + pd.Timedelta(days=int(horizon_days))
            future = frame.loc[(frame.index > signal_date) & (frame.index <= end_date)]
            if future.empty or (future.index[-1] - signal_date).days < horizon_days * 0.90:
                continue
            observations.append({
                "date": signal_date,
                "risk": float(observation["risk"]),
                "price": float(observation["price"]),
                "return_pct": (float(future["price"].iloc[-1]) / float(observation["price"]) - 1.0) * 100.0,
            })
        if not observations:
            return {"available": False, "reason": "No completed forward windows are available."}

        history = pd.DataFrame(observations)
        chosen = None
        tolerance_used = None
        for tolerance in (0.05, 0.10, 0.15, 0.20):
            sample = history[(history["risk"] - float(current_risk)).abs() <= tolerance]
            if len(sample) >= int(min_samples):
                chosen, tolerance_used = sample, tolerance
                break
        if chosen is None:
            available_n = int(((history["risk"] - float(current_risk)).abs() <= 0.20).sum())
            return {
                "available": False,
                "reason": f"Only {available_n} comparable observations within ±0.20; at least {min_samples} are required.",
            }

        returns = chosen["return_pct"].to_numpy(dtype=float)
        q20, q50, q80 = np.quantile(returns, [0.20, 0.50, 0.80])
        return {
            "available": True,
            "n": int(len(returns)),
            "tolerance": float(tolerance_used),
            "bear_return": float(q20),
            "base_return": float(q50),
            "bull_return": float(q80),
            "prob_loss_25": float((returns <= -25.0).mean() * 100.0),
            "prob_gain_30": float((returns >= 30.0).mean() * 100.0),
            "sample_start": pd.Timestamp(chosen["date"].min()).strftime("%Y-%m-%d"),
            "sample_end": pd.Timestamp(chosen["date"].max()).strftime("%Y-%m-%d"),
            "horizon_days": int(horizon_days),
        }
    except Exception as exc:
        return {"available": False, "reason": f"Historical scenario calculation unavailable: {exc}"}

def historical_risk_price_reference(
    price_data: pd.DataFrame,
    risk_history: pd.Series,
    target_levels: list[float],
    lookback_days: int = 365,
    min_episodes: int = 2,
) -> pd.DataFrame:
    """Estimate trigger prices from historical cycle-relative price multiples.

    For each upward crossing of a Risk Metric threshold, measure BTC price
    relative to the trailing 365-day low at that date. The current-cycle
    reference is the current trailing 365-day low multiplied by the historical
    median ratio. No extrapolation beyond observed historical episodes is used.
    """
    if "price" not in price_data.columns or risk_history is None:
        return pd.DataFrame(columns=["Risk Metric trigger", "Estimated BTC price", "Historical range", "Episodes"])
    frame = pd.concat(
        [
            pd.to_numeric(price_data["price"], errors="coerce").rename("price"),
            pd.to_numeric(risk_history, errors="coerce").rename("risk"),
        ],
        axis=1,
    ).dropna().sort_index()
    frame = frame[(frame["price"] > 0) & (frame["risk"] >= 0) & (frame["risk"] <= 1)]
    if len(frame) < 180:
        return pd.DataFrame(columns=["Risk Metric trigger", "Estimated BTC price", "Historical range", "Episodes"])

    current_date = frame.index.max()
    current_window = frame.loc[frame.index >= current_date - pd.Timedelta(days=lookback_days)]
    if current_window.empty:
        return pd.DataFrame(columns=["Risk Metric trigger", "Estimated BTC price", "Historical range", "Episodes"])
    current_cycle_low = float(current_window["price"].min())
    if not np.isfinite(current_cycle_low) or current_cycle_low <= 0:
        return pd.DataFrame(columns=["Risk Metric trigger", "Estimated BTC price", "Historical range", "Episodes"])

    rows = []
    for level in sorted(set(float(x) for x in target_levels if 0 < float(x) < 1)):
        prior = frame["risk"].shift(1)
        crossing_dates = frame.index[(prior < level) & (frame["risk"] >= level)]
        ratios = []
        last_event = None
        for date in crossing_dates:
            # Avoid counting noisy recrossings as independent cycle episodes.
            if last_event is not None and (date - last_event).days < 180:
                continue
            hist_window = frame.loc[
                (frame.index <= date) &
                (frame.index >= date - pd.Timedelta(days=lookback_days)),
                "price",
            ]
            if len(hist_window) < 90:
                continue
            cycle_low = float(hist_window.min())
            event_price = float(frame.loc[date, "price"])
            if cycle_low > 0 and event_price > 0:
                ratios.append(event_price / cycle_low)
                last_event = date

        if len(ratios) >= min_episodes:
            q25, median, q75 = np.quantile(ratios, [0.25, 0.50, 0.75])
            estimate = current_cycle_low * float(median)
            low = current_cycle_low * float(q25)
            high = current_cycle_low * float(q75)
            price_range = f"${low:,.0f}–${high:,.0f}"
        else:
            estimate = np.nan
            price_range = "N/E · insufficient historical episodes"
        rows.append({
            "Risk Metric trigger": level,
            "Estimated BTC price": estimate,
            "Historical range": price_range,
            "Episodes": len(ratios),
        })
    return pd.DataFrame(rows)


def risk_price_sensitivity(data: pd.DataFrame, current_price: float, current_risk: float, target_levels: list[float] | None = None, return_crossings: bool = False) -> pd.DataFrame:
    """Estimate price sensitivity using the same weighted percentile model.

    Price-linked inputs are repriced while non-recomputable on-chain observations
    remain fixed. Unobserved ends of a region are reported as open-ended, never
    as the arbitrary edge of the numerical search grid.
    """
    candidates = {"mvrv_z":25,"mvrv":15,"supply_profit":20,"puell":15,
                  "mayer_derived":10,"price_vs_200w":15,"price_vs_lth_realized":10}
    available = {k:w for k,w in candidates.items() if k in data and data[k].notna().sum() >= 180}
    if len(available) < 2 or not np.isfinite(current_price) or current_price <= 0 or not np.isfinite(current_risk):
        return pd.DataFrame(columns=["Region","Risk band","Estimated BTC price range"])
    hist = data.dropna(subset=["price"]).copy()
    base = hist.iloc[-1]
    hist_price = float(base["price"])
    if hist_price <= 0:
        return pd.DataFrame()
    refs = {k: pd.to_numeric(hist[k],errors="coerce").dropna().to_numpy(float) for k in available}
    refs = {k:v[np.isfinite(v)] for k,v in refs.items() if len(v)>=180}
    available = {k:w for k,w in available.items() if k in refs}
    if not available:
        return pd.DataFrame()
    supply_fit = None
    if "supply_profit" in refs:
        z=hist[["price","supply_profit"]].apply(pd.to_numeric,errors="coerce").dropna()
        z=z[(z.price>0)&(z.supply_profit>=0)&(z.supply_profit<=100)]
        if len(z)>=180:
            supply_fit=np.polyfit(np.log(z.price.to_numpy()),z.supply_profit.to_numpy(),1)
    for extra in ("fair_value_ratio", "fear_greed"):
        if extra in hist:
            arr=pd.to_numeric(hist[extra],errors="coerce").dropna().to_numpy(float)
            if len(arr)>=180:
                refs[extra]=arr
    mvrv_z_std=float(np.nanstd(refs["mvrv_z"])) if "mvrv_z" in refs else 0.0

    def projected_score(price):
        ratio=price/current_price
        vals={}
        for k in available:
            cur=float(base[k]) if pd.notna(base.get(k)) else np.nan
            if not np.isfinite(cur):
                continue
            if k in ("mvrv","puell"):
                val=cur*ratio
            elif k=="mvrv_z":
                val=cur+(ratio-1)*max(abs(cur),mvrv_z_std*0.35)
            elif k=="supply_profit":
                val=float(np.polyval(supply_fit,np.log(price))) if supply_fit is not None else cur
                val=float(np.clip(val,0,100))
            else:
                val=cur*ratio
            vals[k]=float(np.mean(refs[k] <= val)*100)
        if len(vals)<2:
            return np.nan
        weight_sum=sum(available[k] for k in vals)
        top=sum(vals[k]*available[k] for k in vals)/weight_sum
        bottom=sum((100-vals[k])*available[k] for k in vals)/weight_sum
        baseline=(top*.75+(100-bottom)*.25)/100
        if "fear_greed" in refs and pd.notna(base.get("fear_greed")):
            fng_pct=float(np.mean(refs["fear_greed"] <= float(base["fear_greed"])))
            baseline=baseline*.85+fng_pct*.15
        if "fair_value_ratio" in refs and pd.notna(base.get("fair_value_ratio")):
            projected_fv_ratio=float(base["fair_value_ratio"])*ratio
            fv_pct=float(np.mean(refs["fair_value_ratio"] <= projected_fv_ratio))
            baseline=baseline*.85+fv_pct*.15
        return float(np.clip(baseline,0,1))

    # Wide search is for locating actual crossings, not for defining reported prices.
    grid=np.geomspace(max(100.0,current_price*.03),current_price*15.0,4001)
    scores=np.array([projected_score(x) for x in grid])
    if not np.isfinite(scores).any():
        return pd.DataFrame()
    levels=sorted(set(float(x) for x in (target_levels if target_levels is not None else [.2,.4,.6,.8]) if 0 < float(x) < 1))
    if not levels:
        return pd.DataFrame()
    def crossing(level):
        d=scores-level
        ix=np.where(np.isfinite(d[:-1]) & np.isfinite(d[1:]) & (d[:-1]*d[1:]<=0))[0]
        if not len(ix):
            return None
        j=ix[np.argmin(np.abs(np.log(grid[ix]/current_price)))]
        x1,x2=grid[j],grid[j+1]
        y1,y2=scores[j],scores[j+1]
        return float(x1+(level-y1)*(x2-x1)/(y2-y1)) if y2!=y1 else float((x1+x2)/2)

    crossings={level:crossing(level) for level in levels}
    if return_crossings:
        return pd.DataFrame([
            {"Risk Metric trigger": level, "Estimated BTC price": crossings[level]}
            for level in levels
        ])
    rows=[]
    for i,name in enumerate(["Very Low","Low","Moderate","High","Extreme"]):
        lower_level = levels[i-1] if i>0 else None
        upper_level = levels[i] if i<4 else None
        lo = crossings.get(lower_level) if lower_level is not None else None
        hi = crossings.get(upper_level) if upper_level is not None else None
        # Determine open-ended edge from the modeled score at the search limits.
        if i==0 and hi is not None and scores[0] <= .2:
            price_range=f"Below ${hi:,.0f}"
        elif i==4 and lo is not None and scores[-1] >= .8:
            price_range=f"Above ${lo:,.0f}"
        elif lo is not None and hi is not None:
            price_range=f"${min(lo,hi):,.0f} – ${max(lo,hi):,.0f}"
        else:
            price_range="Not estimable from available model crossings"
        rows.append({"Region":name,"Risk band":f"{i*.2:.2f}–{(i+1)*.2:.2f}",
                     "Estimated BTC price range":price_range})
    return pd.DataFrame(rows)


def current_inclusive_year_high(history_row: Any, current_value: Any) -> tuple[float | None, str]:
    """Return max(stored calendar-year high, current reading), with an honest timestamp label."""
    stored_value = float(history_row[0]) if history_row and history_row[0] is not None else None
    current = float(current_value) if pd.notna(current_value) else None
    if current is not None and (stored_value is None or current > stored_value):
        return current, "Current reading"
    return stored_value, history_date(history_row[1]) if history_row else "No saved observations yet"


def history_date(value: str | None) -> str:
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%d %b %Y")
    except Exception:
        return str(value)[:10]




@st.cache_data(ttl=3600, show_spinner=False)
def fetch_next_halving_info() -> dict[str, Any]:
    """Estimate block 1,050,000 using the observed average block time since block 840,000."""
    result: dict[str, Any] = {
        "height": None, "next_height": 1_050_000, "estimated_date": None,
        "days_to_halving": None, "buy_date": None, "sell_date": None,
        "days_to_buy": None, "days_to_sell": None, "interval_seconds": 600.0,
        "source": "Blockstream API"
    }
    try:
        base_url = "https://blockstream.info/api"
        headers = {"User-Agent": "Bitcoin-On-Chain-Crystal-Ball/1.1.0"}
        height_response = requests.get(f"{base_url}/blocks/tip/height", headers=headers, timeout=15)
        height_response.raise_for_status()
        height = int(height_response.text.strip())
        if height <= 840_000:
            raise ValueError("Current block height is not beyond the 2024 halving")

        # Compare the current tip timestamp with the timestamp of block 840,000.
        # This long-window average is much less noisy than a 144-block snapshot.
        halving_hash_response = requests.get(f"{base_url}/block-height/840000", headers=headers, timeout=15)
        halving_hash_response.raise_for_status()
        tip_hash_response = requests.get(f"{base_url}/block-height/{height}", headers=headers, timeout=15)
        tip_hash_response.raise_for_status()

        halving_block_response = requests.get(
            f"{base_url}/block/{halving_hash_response.text.strip()}", headers=headers, timeout=15
        )
        halving_block_response.raise_for_status()
        tip_block_response = requests.get(
            f"{base_url}/block/{tip_hash_response.text.strip()}", headers=headers, timeout=15
        )
        tip_block_response.raise_for_status()

        start_ts = int(halving_block_response.json()["timestamp"])
        tip_ts = int(tip_block_response.json()["timestamp"])
        elapsed_blocks = height - 840_000
        interval = (tip_ts - start_ts) / elapsed_blocks if elapsed_blocks > 0 else 600.0
        if not np.isfinite(interval) or not 300.0 <= interval <= 1200.0:
            interval = 600.0

        next_height = 1_050_000
        remaining_blocks = max(0, next_height - height)
        eta = datetime.now(timezone.utc) + timedelta(seconds=remaining_blocks * interval)
        today = datetime.now(timezone.utc).date()
        buy_date = eta.date() - timedelta(days=500)
        sell_date = eta.date() + timedelta(days=500)
        result.update(
            height=height, next_height=next_height, estimated_date=eta.date(),
            days_to_halving=(eta.date() - today).days,
            buy_date=buy_date, sell_date=sell_date,
            days_to_buy=(buy_date - today).days,
            days_to_sell=(sell_date - today).days,
            interval_seconds=interval
        )
    except Exception as exc:
        result["error"] = str(exc)
    return result


# Header with dashboard settings
title_col, settings_col = st.columns([5, 1], vertical_alignment="center")
title_col.title("₿ Bitcoin On-Chain Crystal Ball 🔮")
with settings_col.popover("⚙ Settings", use_container_width=True):
    range_label = st.selectbox("Historical range", ["2 years", "4 years", "8 years", "All available"], index=3)
    refresh_label = st.selectbox("Automatic refresh", ["Off", "Every 15 minutes", "Every 30 minutes"], index=1)
    if st.button("↻ Refresh data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
days = {"2 years": 730, "4 years": 1460, "8 years": 2920, "All available": 6000}
start_date = (date.today() - timedelta(days=days[range_label])).isoformat()
refresh_ms = {"Off": 0, "Every 15 minutes": 15*60*1000, "Every 30 minutes": 30*60*1000}[refresh_label]
if refresh_ms:
    st_autorefresh(interval=refresh_ms, key="btc_dashboard_autorefresh")

# Main menu: entries with one section open it directly, the others open a dropdown.
MENU = {
    "Overview": ["Overview"],
    "Bottom": ["Market Bottom", "Cycle Comparison Bottom"],
    "Top": ["Market Top", "Cycle Comparison Top"],
    "Risk": ["Risk Metric", "Price Trend Risk"],
    "Technical": ["Technical", "Support & Resistance"],
    "Network": ["Network & Holders"],
    "Forecast": ["Cycle Forecast", "Exit Strategy"],
}


def open_section(widget_key: str, only_section: str | None = None) -> None:
    st.session_state["section"] = only_section or st.session_state[widget_key]


active_section = st.session_state.setdefault("section", "Overview")
with st.container(horizontal=True, key="main_menu"):
    for menu_label, menu_sections in MENU.items():
        menu_key = f"menu_{menu_label.lower()}"
        menu_type = "primary" if active_section in menu_sections else "secondary"
        if len(menu_sections) == 1:
            st.button(menu_label, key=menu_key, type=menu_type,
                      on_click=open_section, args=(menu_key, menu_sections[0]))
        else:
            st.menu_button(menu_label, menu_sections, key=menu_key, type=menu_type,
                           on_click=open_section, args=(menu_key,))

with st.spinner("Fetching Bitcoin history from Explore21…"):
    data, metadata, errors = load_market_data(start_date)
    try:
        fear_greed_history = fetch_fear_greed_history(start_date)
        data = data.join(fear_greed_history, how="left")
        data["fear_greed"] = data["fear_greed"].ffill()
    except Exception as exc:
        data["fear_greed"] = np.nan
        errors.append(f"Fear & Greed sentiment overlay unavailable: {exc}")
    live_spot, live_source = fetch_live_spot()
    marketcap_info = fetch_btc_marketcap_and_rank()
    halving_info = fetch_next_halving_info()
    balanced_error = None
    try:
        balanced, balanced_source = fetch_balanced_price(start_date, data)
        data = data.join(balanced.rename("balanced_price"), how="left")
        data["balanced_price"] = data["balanced_price"].ffill()
    except Exception as exc:
        balanced_error = str(exc)
        balanced_source = "Unavailable"

if errors:
    with st.expander(f"Data source warnings ({len(errors)})", expanded=False):
        for error in errors:
            st.warning(error)

if data.empty or "price" not in data.columns:
    st.error(
        "Could not load the BTC price series. Check your internet connection. "
        "If the API has changed, see the warnings above and the Explore21 API documentation."
    )
    st.stop()

data = data.dropna(how="all")
display_price = live_spot if live_spot is not None else data["price"].dropna().iloc[-1]
spot_24h, change_24h = fetch_btc_24h_change()
if spot_24h is not None and np.isfinite(spot_24h):
    display_price = float(spot_24h)
mstr_price, mstr_change_24h = fetch_yahoo_quote_24h("MSTR")
dxy_price, dxy_change_24h = fetch_yahoo_quote_24h("DX-Y.NYB", "^DXY")
btc_ath_value, btc_ath_date, btc_ath_source = fetch_bitcoin_ath()
# Refresh spot-sensitive ratios on every rerun without pretending daily on-chain
# feeds or completed-candle RSI are intraday data.
if live_spot is not None and pd.notna(live_spot):
    last_price_date = data["price"].dropna().index[-1]
    data.loc[last_price_date, "price"] = float(live_spot)
    if "ma_200d" in data and pd.notna(data.loc[last_price_date, "ma_200d"]):
        data.loc[last_price_date, "mayer_derived"] = float(live_spot) / float(data.loc[last_price_date, "ma_200d"])
    if "ma_200w" in data and pd.notna(data.loc[last_price_date, "ma_200w"]):
        data.loc[last_price_date, "price_vs_200w"] = float(live_spot) / float(data.loc[last_price_date, "ma_200w"])
    if "lth_realized_price" in data:
        lth_last = data["lth_realized_price"].dropna()
        data.loc[last_price_date, "price_vs_lth_realized"] = float(live_spot) / float(lth_last.iloc[-1]) if not lth_last.empty else np.nan

# Fair-value features are computed point-in-time (each date uses only prior closes).
data = add_point_in_time_fair_value(data)
if "mvrv" in data.columns:
    mvrv_values = pd.to_numeric(data["mvrv"], errors="coerce").replace(0, np.nan)
    data["nupl_proxy"] = 1.0 - (1.0 / mvrv_values)
latest = data.iloc[-1]
last_date = data.index[-1]
bottom, top, risk, components = score_models(data)
baseline_risk = _risk_metric_baseline(bottom, top, data)
cycle_backtest = historical_cycle_risk_backtest(data, baseline_risk, risk)
components = components.copy()
if "fear_greed" in data.columns and data["fear_greed"].notna().sum() >= 180:
    components["fear_greed_pct"] = expanding_percentile(data["fear_greed"])
if "fair_value_risk_pct" in data.columns:
    components["fair_value_risk_pct"] = data["fair_value_risk_pct"]
forecast_model = cycle_forecast_model(data, components, horizon_days=180)
cycle_bottom_score, cycle_top_score = expanded_cycle_scores(data, bottom, top)

b_now = bottom.dropna().iloc[-1] if bottom.notna().any() else np.nan
t_now = top.dropna().iloc[-1] if top.notna().any() else np.nan
r_now = risk.dropna().iloc[-1] if risk.notna().any() else np.nan
risk_name, risk_color = regime(r_now)
risk_action, action_color = regime_action(r_now)
score_history = record_and_read_score_history(b_now, t_now, r_now)

# Main content is rendered from the section selected in the main menu.

# OVERVIEW
if active_section == "Overview":
    st.subheader("Market Overview")
    price_delta = f"{change_24h:+.2f}% · 24h" if change_24h is not None and np.isfinite(change_24h) else "—"
    mstr_delta = f"{mstr_change_24h:+.2f}% · 24h" if mstr_change_24h is not None and np.isfinite(mstr_change_24h) else "—"
    dxy_delta = f"{dxy_change_24h:+.2f}% · 24h" if dxy_change_24h is not None and np.isfinite(dxy_change_24h) else "—"
    mnav_value, mnav_source = fetch_strategy_mnav()
    # Estimated relative 24h mNAV move: MSTR return divided by BTC return,
    # assuming Net BTC Per Share did not change during the comparison window.
    mnav_change_24h = None
    if (mnav_value is not None and mstr_change_24h is not None and
            change_24h is not None and np.isfinite(mstr_change_24h) and
            np.isfinite(change_24h) and (1 + change_24h / 100) > 0):
        mnav_change_24h = ((1 + mstr_change_24h / 100) / (1 + change_24h / 100) - 1) * 100
    mnav_delta = f"{mnav_change_24h:+.2f}% · est. 24h" if mnav_change_24h is not None else "24h change N/D"
    mnav_text = f"{mnav_value:.2f}x" if mnav_value is not None else "N/D"

    # One unified row of native-looking metric cards. BTC, MSTR and DXY
    # preserve the original Overview appearance and open TradingView on click.
    # mNAV links to Strategy's official website.
    def _overview_card(label, value, delta, url=None, help_text="", delta_color="normal"):
        from html import escape as _escape
        label_html = _escape(str(label))
        value_html = _escape(str(value))
        delta_html = _escape(str(delta))
        positive = str(delta).startswith("+")
        negative = str(delta).startswith("-")
        is_green = (positive and delta_color == "normal") or (negative and delta_color == "inverse")
        delta_fg = "#63d6a1" if is_green else "#ef8585"
        delta_bg = "rgba(54,179,126,.13)" if is_green else "rgba(220,102,102,.14)"
        inner = (
            f'<div class="overview-metric-label">{label_html}</div>'
            f'<div class="overview-metric-value">{value_html}</div>'
            f'<div class="overview-metric-delta" style="color:{delta_fg};background:{delta_bg};">{delta_html}</div>'
        )
        if url:
            return f'<a class="overview-metric-card overview-metric-link" href="{_escape(url, quote=True)}" target="_blank" rel="noopener noreferrer" title="{_escape(help_text, quote=True)}">{inner}</a>'
        return f'<div class="overview-metric-card" title="{_escape(help_text, quote=True)}">{inner}</div>'

    cards_html = "".join([
        _overview_card("BTC Price ↗", fmt(display_price, "usd"), price_delta,
                       "https://www.tradingview.com/chart/?symbol=COINBASE%3ABTCUSD",
                       f"Source: {live_source}. Change versus approximately 24 hours earlier."),
        _overview_card("MSTR Price ↗", f"${mstr_price:,.2f}" if mstr_price is not None else "—", mstr_delta,
                       "https://www.tradingview.com/chart/?symbol=NASDAQ%3AMSTR",
                       "Strategy common stock · Yahoo Finance. Change versus approximately 24 hours earlier."),
        _overview_card("DXY ↗", f"{dxy_price:,.2f}" if dxy_price is not None else "—", dxy_delta,
                       "https://www.tradingview.com/chart/?symbol=TVC%3ADXY",
                       "U.S. Dollar Index · Yahoo Finance. Change versus approximately 24 hours earlier."),
        _overview_card("MSTR mNAV ↗", mnav_text, mnav_delta, "https://www.strategy.com/",
                       f"{mnav_source}. Official Strategy mNAV; 24h change is estimated from MSTR return relative to BTC return."),
    ])
    # Render trusted, escaped card HTML directly in Streamlit's page DOM.
    # This avoids components.html (deprecated) and, importantly, avoids the
    # `components` name collision with the score-model DataFrame above.
    # The entire BTC/MSTR/DXY card is one real anchor; mNAV opens Strategy's official website.
    overview_html = f'''<style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
      .overview-metric-grid {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:16px; width:100%; }}
      .overview-metric-card {{ display:block; box-sizing:border-box; min-width:0; min-height:91px; padding:13px 15px; border-radius:13px;
        border:1px solid #2a3b54; background:linear-gradient(145deg,#142238,#101b2c); color:#f8fafc;
        text-decoration:none !important; overflow:hidden; }}
      .overview-metric-link {{ cursor:pointer; transition:border-color .15s ease, transform .15s ease; }}
      .overview-metric-link:hover {{ border-color:#6b8db8; transform:translateY(-1px); text-decoration:none !important; }}
      .overview-metric-link:focus-visible {{ outline:2px solid #8ab4e8; outline-offset:2px; }}
      .overview-metric-label {{ color:#aabbd0; font-family:'DM Sans',Arial,sans-serif; font-size:.82rem; line-height:1.25; margin-bottom:3px; }}
      .overview-metric-value {{ color:#f8fafc; font-family:'Manrope',Arial,sans-serif; font-size:clamp(1.15rem,1.8vw,1.75rem);
        font-weight:500; line-height:1.15; white-space:nowrap; }}
      .overview-metric-delta {{ display:inline-block; margin-top:5px; padding:2px 6px; border-radius:5px;
        font-family:'DM Sans',Arial,sans-serif; font-size:.76rem; line-height:1.25; }}
      @media(max-width:850px) {{ .overview-metric-grid {{ grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }} }}
      @media(max-width:480px) {{ .overview-metric-grid {{ grid-template-columns:1fr; }} }}
    </style><div class="overview-metric-grid">{cards_html}</div>'''
    st.markdown(overview_html, unsafe_allow_html=True)
    st.caption("mNAV: Strategy's published market-derived ratio. A value below 1.0x indicates a discount to Net BTC Per Share, not an automatic buy signal. Estimated 24h change assumes Net BTC Per Share did not change during the period.")

    # Overview keeps the single composite Risk Metric card; detailed Bottom/Top scores remain in their own tabs.
    risk_band_name, risk_band_color = regime(r_now)

    def overview_score_card(column, label, value, color, sublabel=None):
        value_text = f"{float(value):.3f}" if label == "Risk Metric" and pd.notna(value) else (f"{float(value):.1f}/100" if pd.notna(value) else "—")
        extra = f'<div style="font-size:.72rem;color:{color};margin-top:4px;">{sublabel}</div>' if sublabel else ""
        column.markdown(
            f'<div style="background:#121e31;border:1px solid #26364d;border-radius:11px;'
            f'padding:12px 14px;min-height:91px;">'
            f'<div style="font-size:.78rem;color:#9fb0c6;margin-bottom:7px;">{label}</div>'
            f'<div style="font-size:1.55rem;font-weight:700;color:{color};line-height:1.2;">{value_text}</div>'
            f'{extra}</div>',
            unsafe_allow_html=True,
        )

    # Single compact card combines the numeric score and its dynamic regime.
    risk_col = st.columns(1)[0]
    risk_value_text = f"{float(r_now):.3f}" if pd.notna(r_now) else "—"
    risk_col.markdown(
        f'<div style="background:#121e31;border:1px solid #26364d;border-left:5px solid {risk_color};'
        f'padding:13px 18px;border-radius:12px;margin:0 0 18px 0;">'
        f'<div style="color:#9fb0c6;font-size:.82rem;margin-bottom:7px;">CURRENT RISK METRIC REGIME</div>'
        f'<div style="font-size:1.35rem;font-weight:700;color:{risk_color};line-height:1.15;">{risk_value_text}</div>'
        f'<div style="font-size:1.35rem;font-weight:700;color:{risk_color};margin-top:5px;">'
        f'{risk_name} · <span style="color:{action_color};">{risk_action}</span></div>'
        f'</div>',
        unsafe_allow_html=True,
    )
    st.plotly_chart(line_chart(data.assign(risk=risk, bottom_score=bottom, top_score=top),
                               "price", "Bitcoin Price (USD)", "USD",
                               overlays=[("ma_200w", "200W Moving Average", "#36b37e")], log_y=True),
                    use_container_width=True, key="btc_plotly_01")
    st.subheader("Cycle scores over time")
    score_frame = pd.DataFrame({"Bottom": bottom, "Top": top, "Risk Metric": risk}).dropna(how="all")
    score_fig = go.Figure()
    score_fig.add_hrect(y0=0, y1=20, fillcolor="#36b37e", opacity=.08, line_width=0)
    score_fig.add_hrect(y0=80, y1=100, fillcolor="#dc6666", opacity=.08, line_width=0)
    for col, color in [("Bottom", "#36b37e"), ("Top", "#e89a52")]:
        score_fig.add_trace(go.Scatter(x=score_frame.index, y=score_frame[col], name=col,
                                       line=dict(width=2, color=color)))
    score_fig.add_trace(go.Scatter(x=score_frame.index, y=score_frame["Risk Metric"], name="Risk Metric (0–1)",
                                   yaxis="y2", line=dict(width=2, color="#58a6ff")))
    score_fig.update_layout(template="plotly_dark", height=320, yaxis=dict(range=[0, 100]),
                            yaxis2=dict(title="Risk Metric",overlaying="y",side="right",range=[0,1]),
                            paper_bgcolor="#0b1220", plot_bgcolor="#0b1220",
                            margin=dict(l=12, r=12, t=25, b=12), hovermode="x unified")
    st.plotly_chart(score_fig, use_container_width=True, key="btc_plotly_02")
    st.caption("Scores are independent heuristic gauges. High Bottom Score means bottom-like conditions; high Top/Risk Score means elevated cycle risk.")
    st.subheader("Key on-chain readings")
    cols = st.columns(5)
    quick = [("mvrv", "MVRV", "multiple"), ("mvrv_z", "MVRV Z-Score", "number"),
             ("realized_price", "Realized Price", "usd"), ("ma_200w", "200W Moving Average", "usd"),
             ("supply_profit", "Supply in Profit", "percent")]
    for col, (key, label, unit) in zip(cols, quick):
        value = latest.get(key, np.nan)
        col.metric(label, fmt(value, unit))

# BOTTOM
if active_section == "Market Bottom":
    st.subheader("Market Bottom Signals")
    st.caption("Focus: historically depressed valuation, holder losses and miner stress. A signal is context, not a confirmed bottom.")
    bottom_current_col, bottom_history_col = st.columns([1.15, 1])
    bottom_current_col.metric("Bottom Score", f"{b_now:.1f}/100" if pd.notna(b_now) else "—",
                              help="Higher means more of the available indicators are in their own lower historical percentiles.",
                              height="stretch")
    year_bottom = score_history.get("bottom_year")
    bottom_high_value, bottom_high_date = current_inclusive_year_high(year_bottom, b_now)
    bottom_history_col.metric(f"Highest Bottom Score · {datetime.now().year}",
                              f"{bottom_high_value:.1f}/100" if bottom_high_value is not None else "Collecting…",
                              bottom_high_date, height="stretch")
    bottom_items = [
        ("mvrv_z", "MVRV Z-Score", "number", "Lower historical readings have often appeared during deep bear-market conditions."),
        ("mvrv", "MVRV Ratio", "multiple", "Below or near 1 indicates market value near/below aggregate realized value."),
        ("puell", "Puell Multiple", "multiple", "Low miner issuance revenue relative to its annual average can reflect miner stress."),
        ("supply_profit", "Supply in Profit", "percent", "Lower values indicate a larger share of supply is underwater."),
        ("realized_price", "Network Realized Price", "usd", "Aggregate cost-basis reference, not a hard floor."),
        ("balanced_price", "Balanced Price", "usd", "Realized Price minus Transferred Price; external BGeometrics series, updated by provider."),
        ("sth_realized_price", "STH Realized Price", "usd", "Short-term holder cost basis; not the LTH cost basis."),
        ("ma_200w", "200-Week Moving Average", "usd", "Long-term trend reference; compare BTC spot with the 200-week average."),
        ("price_vs_200w", "Price / 200W MA", "multiple", "Below 1 means price is under its 200-week average."),
        ("rsi_weekly", "Weekly RSI (14)", "number", "Low weekly RSI can indicate deeply oversold momentum."),
    ]
    for i, (key, label, unit, help_text) in enumerate(bottom_items):
        if i % 3 == 0:  # one set of columns per row keeps the rows aligned
            grid = st.columns(3)
        val = latest.get(key, np.nan)
        signal_key = "price_vs_200w" if key == "ma_200w" else key
        state, state_label, state_color = indicator_signal(signal_key, latest, components)
        value_text = fmt(val, unit)
        grid[i % 3].markdown(
            f'<div class="dash-card with-note" style="background:#121e31;border:1px solid {state_color};border-left:5px solid {state_color};'
            f'padding:12px 14px;border-radius:11px;min-height:112px;">'
            f'<div style="font-size:.76rem;color:#9fb0c6;margin-bottom:5px;">{label}</div>'
            f'<div style="font-size:1.55rem;font-weight:700;color:#f8fafc;">{value_text}</div>'
            f'<div style="font-size:.72rem;font-weight:700;color:{state_color};margin-top:5px;">{state_label}</div>'
            f'</div>', unsafe_allow_html=True)
        grid[i % 3].caption(help_text)
    st.plotly_chart(line_chart(data, "mvrv_z", "MVRV Z-Score"), use_container_width=True, key="btc_plotly_03")
    st.plotly_chart(line_chart(data, "puell", "Puell Multiple"), use_container_width=True, key="btc_plotly_04")
    st.plotly_chart(line_chart(data, "supply_profit", "Supply in Profit (%)"), use_container_width=True, key="btc_plotly_05")


# TOP
if active_section == "Market Top":
    st.subheader("Market Top Signals")
    st.caption("Focus: elevated valuation, broad unrealized profits and overheated cycle momentum.")
    top_current_col, top_history_col, ath_col = st.columns(3)
    top_current_col.metric("Top Score", f"{t_now:.1f}/100" if pd.notna(t_now) else "—",
                           help="Higher means more of the available indicators are in their own upper historical percentiles.",
                           height="stretch")
    year_top = score_history.get("top_year")
    top_high_value, top_high_date = current_inclusive_year_high(year_top, t_now)
    top_history_col.metric(f"Highest Top Score · {datetime.now().year}",
                           f"{top_high_value:.1f}/100" if top_high_value is not None else "Collecting…",
                           top_high_date, height="stretch")
    if btc_ath_value is not None and btc_ath_date is not None:
        ath_col.metric("Bitcoin All-Time High", fmt(btc_ath_value, "usd"),
                       pd.Timestamp(btc_ath_date).strftime("%d %b %Y"),
                       help=f"All-time intraday high, independent of the selected historical range. Source: {btc_ath_source}.",
                       height="stretch")
    else:
        ath_col.metric("Bitcoin All-Time High", "N/A", "ATH provider unavailable", height="stretch")
    top_items = [
        ("mvrv", "MVRV Ratio", "multiple"),
        ("mvrv_z", "MVRV Z-Score", "number"),
        ("supply_profit", "Supply in Profit", "percent"),
        ("puell", "Puell Multiple", "multiple"),
        ("mayer_derived", "Mayer Multiple", "multiple"),
        ("pi_cycle_ratio", "Pi Cycle Top Ratio", "multiple"),
        ("rsi_weekly", "Weekly RSI", "number"),
    ]
    for i, (key, label, unit) in enumerate(top_items):
        if i % 3 == 0:
            cols = st.columns(3)
        state, state_label, state_color = indicator_signal(key, latest, components)
        value_text = fmt(latest.get(key), unit)
        cols[i % 3].markdown(
            f'<div class="dash-card" style="background:#121e31;border:1px solid {state_color};border-left:5px solid {state_color};'
            f'padding:12px 14px;border-radius:11px;min-height:112px;">'
            f'<div style="font-size:.76rem;color:#9fb0c6;margin-bottom:5px;">{label}</div>'
            f'<div style="font-size:1.55rem;font-weight:700;color:#f8fafc;">{value_text}</div>'
            f'<div style="font-size:.72rem;font-weight:700;color:{state_color};margin-top:5px;">{state_label}</div>'
            f'</div>', unsafe_allow_html=True)
    st.plotly_chart(line_chart(data, "mvrv", "MVRV Ratio"), use_container_width=True, key="btc_plotly_06")
    st.plotly_chart(line_chart(data, "mayer_derived", "Mayer Multiple (derived)"), use_container_width=True, key="btc_plotly_07")
    st.plotly_chart(line_chart(data, "pi_cycle_ratio", "Pi Cycle Top Ratio (111D / 2 × 350D)"), use_container_width=True, key="btc_plotly_08")
    bmsb_low = latest.get("bmsb_lower", np.nan)
    bmsb_high = latest.get("bmsb_upper", np.nan)
    if pd.notna(bmsb_low) and pd.notna(bmsb_high):
        if display_price > bmsb_high:
            bmsb_label, bmsb_color = "ABOVE BAND · BULL", "#36b37e"
        elif display_price < bmsb_low:
            bmsb_label, bmsb_color = "BELOW BAND · BEAR", "#dc6666"
        else:
            bmsb_label, bmsb_color = "INSIDE BAND", "#e4c45c"
        c1,c2,c3=st.columns(3)
        c1.metric("Bull Market Support Band · 20W SMA",fmt(latest.get("bmsb_sma20w"),"usd"))
        c2.metric("Bull Market Support Band · 21W EMA",fmt(latest.get("bmsb_ema21w"),"usd"))
        c3.metric("BTC vs band",bmsb_label)
        st.caption("Above both weekly averages supports a bull-market regime classification; below both indicates a weaker/bear regime. It is a trend filter, not a standalone top signal.")
        bandfig=go.Figure()
        band_hist=data.tail(700)
        bandfig.add_trace(go.Scatter(x=band_hist.index,y=band_hist["bmsb_upper"],name="BMSB upper",line=dict(color="#36b37e",width=1.5)))
        bandfig.add_trace(go.Scatter(x=band_hist.index,y=band_hist["bmsb_lower"],name="BMSB lower",line=dict(color="#58a6ff",width=1.5),fill="tonexty",fillcolor="rgba(54,179,126,.12)"))
        bandfig.add_trace(go.Scatter(x=band_hist.index,y=band_hist["price"],name="BTC Price",line=dict(color="#f8fafc",width=1.8)))
        bandfig.update_layout(template="plotly_dark",height=350,paper_bgcolor="#0b1220",plot_bgcolor="#0b1220",hovermode="x unified",margin=dict(l=12,r=12,t=25,b=12))
        st.plotly_chart(bandfig,use_container_width=True, key="btc_plotly_19")

# RISK
if active_section == "Risk Metric":
    st.subheader("BTC Risk Metric")
    st.caption(f"Transparent heuristic model using the same indicators and weights. Current regime: {risk_name} · {risk_action}. This is not the proprietary Into The Cryptoverse indicator.")
    st.metric("Current Risk Metric", f"{r_now:.3f}" if pd.notna(r_now) else "—", f"{risk_name} · {risk_action}")
    st.markdown("#### Estimated BTC price ranges by Risk Metric region")
    # Keep the full regional range view, but derive every boundary from the
    # same historical-cycle engine used by the Take Profit planner.
    # Include the 0.50–0.95 sell triggers so the detailed table aligns exactly.
    shared_trigger_levels = [0.20, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 0.95]
    shared_trigger_prices = historical_risk_price_reference(
        data, risk, shared_trigger_levels,
        lookback_days=365,
        min_episodes=2,
    )
    if not shared_trigger_prices.empty:
        trigger_map = {
            round(float(row["Risk Metric trigger"]), 4): row
            for _, row in shared_trigger_prices.iterrows()
        }

        def _risk_price_text(level):
            row = trigger_map.get(round(float(level), 4))
            if row is None or pd.isna(row["Estimated BTC price"]) or not np.isfinite(row["Estimated BTC price"]):
                return None
            return float(row["Estimated BTC price"])

        region_specs = [
            ("Very Low", 0.00, 0.20),
            ("Low", 0.20, 0.40),
            ("Moderate", 0.40, 0.60),
            ("High", 0.60, 0.80),
            ("Extreme", 0.80, 1.00),
        ]
        region_rows = []
        for region_name, lower, upper in region_specs:
            lower_price = _risk_price_text(lower) if lower > 0 else None
            upper_price = _risk_price_text(upper) if upper < 1 else None
            if lower_price is not None and upper_price is not None:
                range_text = f"${min(lower_price, upper_price):,.0f} – ${max(lower_price, upper_price):,.0f}"
            elif lower_price is None and upper_price is not None:
                range_text = f"Below ${upper_price:,.0f}"
            elif lower_price is not None and upper_price is None:
                range_text = f"Above ${lower_price:,.0f}"
            else:
                range_text = "N/E · insufficient historical episodes"
            region_rows.append({
                "Risk region": region_name,
                "Risk Metric band": f"{lower:.2f}–{upper:.2f}",
                "Estimated BTC price range": range_text,
            })
        st.dataframe(pd.DataFrame(region_rows), use_container_width=True, hide_index=True)

        st.markdown("#### Estimated BTC prices at take-profit triggers")
        risk_price_table = shared_trigger_prices[
            shared_trigger_prices["Risk Metric trigger"].isin([0.50, 0.60, 0.70, 0.80, 0.90, 0.95])
        ][["Risk Metric trigger", "Estimated BTC price", "Historical range", "Episodes"]].copy()
        risk_price_table["Estimated BTC price"] = risk_price_table["Estimated BTC price"].map(
            lambda value: "N/E" if pd.isna(value) or not np.isfinite(value) else f"${value:,.0f}"
        )
        risk_price_table["Risk Metric trigger"] = risk_price_table["Risk Metric trigger"].map(lambda value: f"{value:.2f}")
        st.dataframe(risk_price_table, use_container_width=True, hide_index=True)
        st.caption(
            "Both tables use the same historical-cycle method as Cycle Forecast · Profit Taker. "
            "For each upward crossing, BTC price is measured against the trailing 365-day low at that date; "
            "the historical median multiple is applied to the current trailing 365-day low. "
            "The regional ranges are bounded by these same historical trigger estimates. "
            "N/E means there are fewer than two independent historical episodes; no price is invented. "
            "These are historical analogs, not forecasts or guaranteed targets."
        )
    else:
        st.info("Insufficient historical Risk Metric crossings to estimate regional price ranges.")
    if score_history.get("error"):
        st.warning(f"Could not save score history locally: {score_history['error']}")
    lth_value = latest.get("lth_realized_price", np.nan)
    lth_gap = ((float(display_price) / float(lth_value)) - 1) * 100 if pd.notna(lth_value) and float(lth_value) > 0 else np.nan
    lth_col1, lth_col2 = st.columns(2)
    lth_col1.metric("LTH Realized Price", fmt(lth_value, "usd"))
    lth_col2.metric("BTC vs LTH Cost Basis", f"{lth_gap:+.1f}%" if pd.notna(lth_gap) else "N/D",
                    help="Spot premium/discount versus the average cost basis of long-term holders (UTXOs aged 155+ days).")
    if pd.notna(lth_value):
        st.caption("LTH Realized Price uses a 155-day holder-age threshold. It is an on-chain cohort cost basis, not a guaranteed support level.")
    risk_fig = go.Figure()
    risk_fig.add_trace(go.Scatter(x=risk.index, y=risk, name="Risk Metric", line=dict(width=2, color="#58a6ff")))
    risk_fig.add_hrect(y0=0, y1=.2, fillcolor="#36b37e", opacity=.07, line_width=0)
    risk_fig.add_hrect(y0=.8, y1=1, fillcolor="#dc6666", opacity=.07, line_width=0)
    risk_fig.update_layout(template="plotly_dark", title="Risk Metric history", height=350,
                           yaxis=dict(range=[0,1],tickformat=".2f"),paper_bgcolor="#0b1220",
                           plot_bgcolor="#0b1220",margin=dict(l=12,r=12,t=42,b=12),hovermode="x unified",
                           xaxis=dict(range=["2016-01-01", risk.index.max() if len(risk.index) else None]))
    st.plotly_chart(risk_fig, use_container_width=True, key="btc_plotly_09")
    st.markdown("#### Historical cycle backtest · point-in-time comparison")
    if not cycle_backtest.empty:
        backtest_view = cycle_backtest.copy()
        for col in ["BTC close"]:
            backtest_view[col] = backtest_view[col].map(lambda v: f"${v:,.0f}" if pd.notna(v) else "N/A")
        for col in [
            "Baseline risk at event", "Fair-value model risk at event",
            "Lowest baseline risk in prior 180d", "Lowest fair-value risk in prior 180d",
        ]:
            backtest_view[col] = backtest_view[col].map(lambda v: f"{v:.3f}" if pd.notna(v) else "N/A")
        st.dataframe(backtest_view, use_container_width=True, hide_index=True)
        st.caption(
            "The 2015, 2018 and 2022 rows are major bear-market lows; 2020 is a separate shock/stress test. "
            "Each fair-value estimate uses only closes available before that date. The 180-day minimum is descriptive, "
            "not a tradable signal. Dates are matched to the nearest available daily close."
        )
    else:
        st.info("Cycle backtest unavailable for the selected historical range. Select 'All available' to include 2015–2022.")
    st.plotly_chart(line_chart(data.loc[data.index >= pd.Timestamp("2016-01-01")], "lth_realized_price", "LTH Realized Price (USD)", "USD",
                               overlays=[("price", "BTC Spot / Daily", "#f8fafc")]),
                    use_container_width=True, key="btc_plotly_21")
    st.markdown("#### Risk Metric history")
    rr1, rr2 = st.columns(2)
    risk_low = score_history.get("risk_min")
    risk_high = score_history.get("risk_max")
    rr1.metric("Lowest Risk Metric · since installation", f"{risk_low[0]:.3f}" if risk_low else "Collecting…",
               history_date(risk_low[1]) if risk_low else "No saved observations")
    rr2.metric("Highest Risk Metric · since installation", f"{risk_high[0]:.3f}" if risk_high else "Collecting…",
               history_date(risk_high[1]) if risk_high else "No saved observations")
    if score_history.get("first_seen"):
        st.caption(f"Local history since {history_date(score_history['first_seen'])}. Historical values converted to the 0–1 scale; SQLite database preserved.")
    st.markdown("""
    **Model methodology · v1.2.0**
    - Bottom Score and Top Score retain the v1.1.1 indicators and weights.
    - The baseline Risk Metric remains 75% Top Score + 25% inverse Bottom Score, with the existing 15% Fear & Greed sentiment overlay.
    - A 15% point-in-time Long-Term Fair Value deviation percentile is blended into the baseline Risk Metric when sufficient history exists.
    - Fair Value is an expanding log-linear regression of log(price) against log(days since Bitcoin Genesis). Every date is estimated using only earlier daily closes; no future observations enter the historical estimate.
    - NUPL is available as an algebraic proxy from MVRV (1 − 1/MVRV), but is not separately weighted because it is mathematically redundant with MVRV.
    - SOPR is not included in this release: the current verified public Explore21 mapping does not expose a SOPR history series, and alternative providers require separate API credentials. No synthetic SOPR values are fabricated.

    The historical cycle table compares the v1.1.1 baseline with the fair-value overlay at the 2015, 2018 and 2022 bear-market lows, plus the 2020 COVID shock as a separate stress test.
    """)
    st.warning("The score is not a calibrated probability, price target, or buy/sell recommendation. Correlated indicators may reinforce the same underlying signal.")

# PRICE TREND RISK — port of Bitcoin-Risk-Metric-V2's price/SMA model
if active_section == "Price Trend Risk":
    st.subheader("Price Trend Risk")
    st.caption("A separate price-trend model based on BTC's distance from its 374-day moving average. It does not replace the existing on-chain Risk Metric.")
    try:
        trend_source = fetch_yahoo_ohlcv("2010-01-01")
        trend_history, trend_price_levels = calculate_price_trend_risk(trend_source, display_price)
    except Exception as exc:
        trend_history = pd.DataFrame(columns=["price", "ma_374", "preavg", "risk"])
        trend_price_levels = pd.DataFrame(columns=["Risk Level", "Model-implied BTC Price"])
        st.error(f"Could not load the full BTC price history for Price Trend Risk: {exc}")

    if trend_history.empty or trend_history["risk"].dropna().empty:
        st.info("Price Trend Risk needs a longer BTC price history to calculate its running range.")
    else:
        current_trend = trend_history.dropna(subset=["risk"]).iloc[-1]
        current_trend_risk = float(current_trend["risk"])
        trend_cols = st.columns(3)
        trend_cols[0].metric("Price Trend Risk", f"{current_trend_risk:.3f}",
                             help="Normalized 0–1 score. A higher reading means price is more extended relative to its 374-day moving average and historical range.")
        trend_cols[1].metric("374-day Moving Average", fmt(current_trend["ma_374"], "usd"))
        trend_cols[2].metric("BTC Price Used", fmt(current_trend["price"], "usd"))

        # Match the source project's display window: keep the first 1,001
        # observations in the normalization, but omit them from both charts.
        trend_plot = trend_history.iloc[1001:].copy()
        if trend_plot.empty:
            trend_plot = trend_history.copy()
        chart_data = trend_plot.resample("W-SUN").last().dropna(subset=["price", "risk"])

        overlay_fig = make_subplots(specs=[[{"secondary_y": True}]])
        for i in range(5, 0, -1):
            overlay_fig.add_hrect(
                y0=(i - 1) * 0.1, y1=i * 0.1,
                fillcolor="#36b37e", opacity=0.2 + (6 - i) * 0.05,
                line_width=0, secondary_y=True,
            )
        for i in range(6, 10):
            overlay_fig.add_hrect(
                y0=i * 0.1, y1=(i + 1) * 0.1,
                fillcolor="#dc6666", opacity=0.2 + (i - 5) * 0.1,
                line_width=0, secondary_y=True,
            )
        overlay_fig.add_trace(
            go.Scatter(x=chart_data.index, y=chart_data["price"], name="BTC Price",
                       line=dict(color="#e4c45c", width=1.8)),
            secondary_y=False,
        )
        overlay_fig.add_trace(
            go.Scatter(x=chart_data.index, y=chart_data["risk"], name="Price Trend Risk",
                       line=dict(color="#f8fafc", width=1.8)),
            secondary_y=True,
        )
        overlay_fig.update_layout(
            template="plotly_dark", title="BTC Price and Price Trend Risk",
            height=430, paper_bgcolor="#0b1220", plot_bgcolor="#0b1220",
            margin=dict(l=12, r=12, t=42, b=12), hovermode="x unified",
        )
        overlay_fig.update_yaxes(title_text="BTC price (USD)", type="log", secondary_y=False)
        overlay_fig.update_yaxes(title_text="Risk (0–1)", range=[0, 1], tick0=0, dtick=0.1, secondary_y=True)
        st.plotly_chart(overlay_fig, use_container_width=True, key="btc_price_trend_risk_overlay")

        scatter_fig = go.Figure(go.Scatter(
            x=chart_data.index, y=chart_data["price"], mode="markers", name="BTC Price",
            marker=dict(
                size=5, opacity=0.85, color=chart_data["risk"], colorscale="Jet",
                cmin=0, cmax=1, colorbar=dict(title="Risk"),
            ),
            hovertemplate="%{x|%Y-%m-%d}<br>BTC: $%{y:,.0f}<br>Risk: %{marker.color:.3f}<extra></extra>",
        ))
        scatter_fig.update_layout(
            template="plotly_dark", title="BTC Price Colored by Price Trend Risk",
            height=430, paper_bgcolor="#0b1220", plot_bgcolor="#0b1220",
            margin=dict(l=12, r=12, t=42, b=12),
        )
        scatter_fig.update_yaxes(title="BTC price (USD)", type="log")
        st.plotly_chart(scatter_fig, use_container_width=True, key="btc_price_trend_risk_scatter")

        st.markdown("#### Model-implied BTC prices by risk level")
        if not trend_price_levels.empty:
            level_view = trend_price_levels.copy()
            level_view["Risk Level"] = level_view["Risk Level"].map(lambda v: f"{v:.1f}")
            level_view["Model-implied BTC Price"] = level_view["Model-implied BTC Price"].map(lambda v: f"${v:,.0f}")
            st.dataframe(level_view, use_container_width=True, hide_index=True)
            st.caption("These prices invert the current model equation at risk levels 0.0–0.9, using the latest 374-day average and historical running extrema. They are sensitivity levels, not forecasts or price targets.")
        else:
            st.info("Not enough valid history to calculate the risk-level price table.")

        st.markdown("#### How this Risk Metric is calculated")
        st.markdown(
            "Using daily BTC prices, the model first calculates the 374-observation moving average. "
            "For each daily row *i*, it computes `Preavg = (ln(price) − ln(MA₃₇₄)) × i^0.395`. "
            "It then maps Preavg to a 0–1 range using the running minimum and maximum observed up to that date: "
            "`Risk = (Preavg − running_min) / (running_max − running_min)`. "
            "The price table solves this same equation for selected risk levels using the latest moving average and running extrema."
        )
        st.markdown("#### How it differs from the existing Risk Metric")
        st.markdown(
            "The existing Risk Metric uses expanding percentiles for seven inputs, weighted before renormalization: "
            "MVRV Z-Score (25%), MVRV (15%), Supply in Profit (20%), Puell Multiple (15%), Mayer Multiple (10%), "
            "Price / 200-week MA (15%), and Price / LTH Realized Price (10%). Its Bottom Score is the inverse of its Top Score, "
            "so the stated 75% Top + 25% inverse-Bottom baseline algebraically reduces to the Top Score. When available, "
            "the baseline is blended 85/15 with the Fear & Greed percentile, then 85/15 with the point-in-time fair-value percentile. "
            "Price Trend Risk uses only BTC price, a 374-day moving average, elapsed row count, and historical running extrema; "
            "it has no on-chain or sentiment inputs. Both are normalized to 0–1, but that shared scale does not make their values equivalent."
        )
        st.info(
            "This tab uses the full BTC-USD daily history available through Yahoo Finance, already used elsewhere in this app, "
            "and the latest available spot price. The source BtcRiskMetricV2 project uses Nasdaq Data Link's BCHAIN/MKPRU series, "
            "so differences in provider data and history coverage can produce different readings. The first 1,001 observations are "
            "retained for calculation but omitted from the charts, following that project's display behavior."
        )

def rsi_state(value: Any) -> tuple[str, str]:
    """Classic RSI zones: <=30 oversold, >=70 overbought, otherwise neutral."""
    if value is None or pd.isna(value):
        return "Unavailable", "#8b949e"
    value = float(value)
    if value <= 30:
        return "OVERSOLD", "#36b37e"
    if value >= 70:
        return "OVERBOUGHT", "#e05b67"
    return "NEUTRAL", "#d6b84c"


# TECHNICAL
if active_section == "Technical":
    st.subheader("Technical & Cycle Indicators")
    tech_cols = st.columns(4)
    for col, label, key in [
        (tech_cols[0], "Weekly RSI (14)", "rsi_weekly"),
        (tech_cols[1], "Daily RSI (14)", "rsi_daily"),
    ]:
        value = latest.get(key)
        state_label, state_color = rsi_state(value)
        col.metric(label, fmt(value, "number"))
        col.markdown(
            f"<div style='margin-top:-10px;color:{state_color};font-size:0.78rem;font-weight:700'>● {state_label}</div>",
            unsafe_allow_html=True
        )
    pi_value = latest.get("pi_cycle_ratio")
    ma200w_value = latest.get("price_vs_200w")
    tech_cols[2].metric("Pi Cycle Ratio", fmt(pi_value, "multiple"))
    pi_state = "TOP THRESHOLD NOT REACHED" if pd.notna(pi_value) and float(pi_value) < 1.0 else ("CYCLE TOP RISK" if pd.notna(pi_value) else "UNAVAILABLE")
    pi_color = "#36b37e" if pd.notna(pi_value) and float(pi_value) < 1.0 else "#dc6666"
    tech_cols[2].markdown(
        f"<div style='margin-top:-10px;color:{pi_color};font-size:0.78rem;font-weight:700'>● {pi_state}</div>",
        unsafe_allow_html=True
    )
    tech_cols[3].metric("Price / 200W MA", fmt(ma200w_value, "multiple"))
    ma_state = "BELOW 200W MA · BEARISH" if pd.notna(ma200w_value) and float(ma200w_value) < 1.0 else ("ABOVE 200W MA · BULLISH" if pd.notna(ma200w_value) else "UNAVAILABLE")
    ma_color = "#dc6666" if pd.notna(ma200w_value) and float(ma200w_value) < 1.0 else "#36b37e"
    tech_cols[3].markdown(
        f"<div style='margin-top:-10px;color:{ma_color};font-size:0.78rem;font-weight:700'>● {ma_state}</div>",
        unsafe_allow_html=True
    )
    st.caption("RSI zones: Oversold ≤ 30 · Neutral 30–70 · Overbought ≥ 70. Daily RSI uses the latest daily close; weekly RSI updates with the latest completed weekly candle. Pi Cycle Ratio below 1 means the classic crossover threshold has not been reached; 1 or above signals elevated cycle-top risk. Price / 200W MA below 1 means price is below its long-term trend; above 1 means it is above the trend.")
    st.plotly_chart(line_chart(data, "price", "BTC Price & 200W Moving Average", "USD",
                               overlays=[("ma_200w", "200W MA", "#36b37e")], log_y=True),
                    use_container_width=True, key="btc_plotly_10")
    stoch_cols = st.columns(2)
    stoch_cols[0].metric("Slow Stochastic %K (14,3,3)", fmt(latest.get("slow_stoch_k"), "number"))
    stoch_cols[1].metric("Slow Stochastic %D (14,3,3)", fmt(latest.get("slow_stoch_d"), "number"))
    st.caption("Slow Stochastic uses weekly 14-period %K smoothed 3 weeks and %D smoothed 3 weeks. Signals are marked only on bullish crosses in the extreme oversold zone (both lines ≤ 20) or bearish crosses in the extreme overbought zone (both lines ≥ 80).")
    weekly_osc = data.resample("W-SUN").last()
    weekly_osc = weekly_osc.loc[weekly_osc.index >= pd.Timestamp("2014-01-01")]
    bull_mask = (weekly_osc["slow_stoch_bull_cross"].fillna(False).astype(bool) &
                 (weekly_osc["slow_stoch_k"] <= 20) & (weekly_osc["slow_stoch_d"] <= 20))
    bear_mask = (weekly_osc["slow_stoch_bear_cross"].fillna(False).astype(bool) &
                 (weekly_osc["slow_stoch_k"] >= 80) & (weekly_osc["slow_stoch_d"] >= 80))
    osc_fig = go.Figure()
    osc_fig.add_trace(go.Scatter(x=weekly_osc.index, y=weekly_osc["rsi_weekly"], name="Weekly RSI (14)",
                                 line=dict(color="#58a6ff", width=2)))
    osc_fig.add_trace(go.Scatter(x=weekly_osc.index, y=weekly_osc["slow_stoch_k"], name="Slow Stochastic %K",
                                 line=dict(color="#36b37e", width=1.8)))
    osc_fig.add_trace(go.Scatter(x=weekly_osc.index, y=weekly_osc["slow_stoch_d"], name="Slow Stochastic %D",
                                 line=dict(color="#e89a52", width=1.8)))
    osc_fig.add_trace(go.Scatter(x=weekly_osc.index[bull_mask], y=weekly_osc.loc[bull_mask, "slow_stoch_k"],
                                 mode="markers", name="Bullish cross · oversold",
                                 marker=dict(symbol="triangle-up", size=12, color="#36b37e")))
    osc_fig.add_trace(go.Scatter(x=weekly_osc.index[bear_mask], y=weekly_osc.loc[bear_mask, "slow_stoch_k"],
                                 mode="markers", name="Bearish cross · overbought",
                                 marker=dict(symbol="triangle-down", size=12, color="#dc6666")))
    osc_fig.add_hrect(y0=0, y1=20, fillcolor="#36b37e", opacity=.08, line_width=0)
    osc_fig.add_hrect(y0=80, y1=100, fillcolor="#dc6666", opacity=.08, line_width=0)
    osc_fig.add_hline(y=30, line_dash="dot", line_color="#58a6ff", opacity=.45)
    osc_fig.add_hline(y=70, line_dash="dot", line_color="#58a6ff", opacity=.45)
    osc_fig.update_layout(template="plotly_dark", title="Weekly RSI & Slow Stochastic (14,3,3)",
                          height=390, yaxis=dict(range=[0,100], title="Oscillator"),
                          paper_bgcolor="#0b1220", plot_bgcolor="#0b1220",
                          margin=dict(l=12,r=12,t=42,b=12), hovermode="x unified")
    st.plotly_chart(osc_fig, use_container_width=True, key="btc_plotly_11")
    st.plotly_chart(line_chart(data, "pi_cycle_ratio", "Pi Cycle Top Ratio"), use_container_width=True, key="btc_plotly_12")
    st.plotly_chart(line_chart(data, "price", "Golden Ratio Multiplier reference levels", "USD",
                               overlays=[("ma_350d", "350D MA", "#58a6ff"),
                                         ("golden_1_6x", "1.6×", "#36b37e"),
                                         ("golden_2_4x", "2.4×", "#e4c45c"),
                                         ("golden_3_6x", "3.6×", "#e89a52")],
                               log_y=True), use_container_width=True, key="btc_plotly_13")
    if "log_band_mid" in data and data["log_band_mid"].notna().any():
        fig = go.Figure()
        for key, name, color in [
            ("log_band_upper", "+2σ", "#e89a52"),
            ("log_band_mid", "Fitted log trend", "#58a6ff"),
            ("log_band_lower", "−2σ", "#36b37e"),
            ("price", "BTC price", "#f8fafc"),
        ]:
            fig.add_trace(go.Scatter(x=data.index, y=data[key], name=name,
                                     line=dict(color=color, width=1.6, dash="dot" if "σ" in name else "solid")))
        fig.update_layout(title="Descriptive Log-Linear Regression Channel", template="plotly_dark",
                          height=360, yaxis_type="log", paper_bgcolor="#0b1220",
                          plot_bgcolor="#0b1220", margin=dict(l=12, r=12, t=42, b=12),
                          hovermode="x unified")
        st.plotly_chart(fig, use_container_width=True, key="btc_plotly_20")
        st.caption("This regression is refitted to the selected history window. It is not a canonical or fixed Power Law model.")

# NETWORK & HOLDERS
if active_section == "Network & Holders":
    st.subheader("Network & Holder Behaviour")
    st.caption("Some network metrics are not included in the initial Explore21 mapping. They will be connected after confirming the current catalogue IDs.")
    n1, n2 = st.columns(2)
    mc_value = marketcap_info.get("market_cap")
    if mc_value is None:
        mc_display = "N/D"
    elif mc_value >= 1e12:
        mc_display = f"${mc_value/1e12:.2f}T"
    elif mc_value >= 1e9:
        mc_display = f"${mc_value/1e9:.1f}B"
    else:
        mc_display = f"${mc_value/1e6:.1f}M"
    n1.metric("Bitcoin Market Cap", mc_display)
    global_rank_text = f"#{marketcap_info['global_rank']}" if marketcap_info.get("global_rank") else "N/D"
    n2.metric("Global Asset Rank", global_rank_text,
              help="Ranking among public companies, precious metals, cryptocurrencies and ETFs on CompaniesMarketCap.")
    st.caption(f"Bitcoin market cap: {marketcap_info.get('market_cap_source') or 'providers unavailable'}. Global rank: {marketcap_info.get('global_rank_source') or 'CompaniesMarketCap (unavailable)'}; this mixed-asset rank updates with the provider.")
    st.markdown("[Open global asset ranking source](https://companiesmarketcap.com/assets-by-market-cap/)")

    st.markdown("#### Next Bitcoin Halving & Cycle Timing References")
    if halving_info.get("estimated_date") is not None:
        halving_date = halving_info["estimated_date"]
        buy_date = halving_info["buy_date"]
        sell_date = halving_info["sell_date"]
        days_halving = int(halving_info["days_to_halving"])
        days_buy = int(halving_info["days_to_buy"])
        days_sell = int(halving_info["days_to_sell"])

        def timing_label(days: int, future_text: str, past_text: str) -> str:
            return f"{future_text} {days} days" if days >= 0 else f"{past_text} {abs(days)} days ago"

        h1, h2, h3 = st.columns(3)
        h1.metric("Estimated Next Halving", halving_date.strftime("%d %b %Y"),
                  f"{days_halving:,} days remaining" if days_halving >= 0 else f"{abs(days_halving):,} days past")
        buy_status = "BUY TIMING REFERENCE" if abs(days_buy) <= 30 else timing_label(days_buy, "In", "Occurred")
        sell_status = "SELL TIMING REFERENCE" if abs(days_sell) <= 30 else timing_label(days_sell, "In", "Occurred")
        h2.metric("500 Days Before Halving", buy_date.strftime("%d %b %Y"), buy_status,
                  delta_color="normal", help="Historical cycle-timing reference often discussed as an accumulation window; not a guaranteed buy signal.")
        h3.metric("500 Days After Halving", sell_date.strftime("%d %b %Y"), sell_status,
                  delta_color="inverse", help="Historical cycle-timing reference often discussed as a distribution window; not a guaranteed sell signal.")
        st.caption(
            f"Live block height: {halving_info['height']:,} · next halving target: block {halving_info['next_height']:,} · "
            f"estimated using the average block interval since block 840,000 ({halving_info['interval_seconds']:.1f} seconds/block). "
            "The 500-day markers are historical-cycle heuristics, not standalone trading signals."
        )
    else:
        st.warning(f"Next halving estimate unavailable: {halving_info.get('error', 'block-height provider unavailable')}")
    st.markdown("#### Long-term price references vs BTC spot")
    reference_cols = st.columns(4)
    reference_prices = [
        ("ma_200w", "200-Week Moving Average"),
        ("balanced_price", "Balanced Price"),
        ("sth_realized_price", "STH Realized Price"),
        ("lth_realized_price", "LTH Realized Price"),
    ]
    spot_reference = float(display_price) if display_price is not None and np.isfinite(float(display_price)) else np.nan
    for col, (key, label) in zip(reference_cols, reference_prices):
        ref_value = latest.get(key, np.nan)
        if pd.notna(ref_value) and float(ref_value) > 0 and pd.notna(spot_reference):
            # Requested display convention: reference below BTC spot = red;
            # reference above BTC spot = green.
            reference_premium = (float(ref_value) / spot_reference - 1.0) * 100.0
            delta_text = f"{reference_premium:+.1f}% vs BTC spot"
            badge_bg = "rgba(54,179,126,.16)" if reference_premium > 0 else "rgba(220,102,102,.16)"
            badge_fg = "#63d6a1" if reference_premium > 0 else "#ef8585"
        else:
            delta_text, badge_bg, badge_fg = "—", "rgba(148,163,184,.14)", "#9fb0c6"
        col.markdown(
            f'<div class="dash-card with-note" style="background:#121e31;border:1px solid #26364d;border-radius:11px;'
            f'padding:12px 14px;min-height:112px;">'
            f'<div style="font-size:.76rem;color:#9fb0c6;margin-bottom:5px;">{label}</div>'
            f'<div style="font-family:Manrope,sans-serif;font-size:1.55rem;font-weight:500;color:#f8fafc;line-height:1.2;">{fmt(ref_value, "usd")}</div>'
            f'<div style="display:inline-block;margin-top:7px;padding:3px 8px;border-radius:6px;'
            f'background:{badge_bg};color:{badge_fg};font-size:.78rem;font-weight:600;">{delta_text}</div></div>',
            unsafe_allow_html=True,
        )
        col.caption("Below BTC spot: red. Above BTC spot: green. Relative-price context, not a standalone buy signal.")
    st.caption("Balanced Price: CoinSentry. LTH: source shown below; NodeWitness fallback is a dated weekly UTXO snapshot, not a reconstructed daily history.")
    st.markdown("[Balanced Price source](https://coinsentry.app/indicators/bitcoin-balanced-price) · [LTH methodology](https://nodewitness.com/en/charts/bitcoin-sth-lth-realized-price-chart/)")
    st.plotly_chart(line_chart(data, "realized_price", "Realized Price & STH Realized Price", "USD",
                               overlays=[("sth_realized_price", "STH Realized Price", "#e89a52")]),
                    use_container_width=True, key="btc_plotly_14")
    lth_meta = metadata.get("lth_realized_price", {})
    if lth_meta.get("metric_id"):
        st.caption(f"LTH source: {lth_meta['metric_id']} · {lth_meta.get('chart_url', '')}")





# CYCLE COMPARISON — bottom
if active_section == "Cycle Comparison Bottom":
    st.subheader("Cycle Comparison Bottom")
    st.caption("Historical cycle overlays and a bottom likelihood proxy aligned to the current composite score.")
    probability, sample_n, current_score = historical_bottom_probability(data, bottom)
    if probability is None:
        st.metric("Bottom Likelihood (score-aligned)", "N/D")
        st.info("There are not enough completed historical samples to estimate the frequency of comparable events.")
    else:
        st.metric("Bottom Likelihood (score-aligned)", f"{probability:.1f}%", help="Likelihood proxy aligned with the current Bottom Composite (0–100). This is not a calibrated statistical probability; historical samples provide context.")
        st.caption(f"Current Bottom Score: {current_score:.1f}/100 · historical observations near this score: {sample_n}.")
    st.plotly_chart(cycle_comparison_figure(data), use_container_width=True, key="btc_plotly_16")
    st.caption("Cycles are aligned to their respective reference lows and price is normalized to 100 on that date. 2020 is an intermediate shock low, not necessarily a macro cycle bottom.")
    st.markdown("#### Estimated future bottom price range")
    # Shared 3-month liquidity scenario: its lower edge is a constraint/reference
    # for the longer six-month cycle-bottom estimate.
    bottom_liquidity = forward_liquidity_ranges(data, float(display_price))
    bottom_pool_anchor = None
    if not bottom_liquidity.empty:
        pool_3m = bottom_liquidity.loc[bottom_liquidity["Horizon"] == "Next 3 months"]
        if not pool_3m.empty and pd.notna(pool_3m.iloc[0]["Lower pool"]):
            bottom_pool_anchor = {
                "lower": float(pool_3m.iloc[0]["Lower pool"]),
                "mid": float(pool_3m.iloc[0]["Midpoint"]),
            }
    bottom_projection = price_projection(
        data, bottom, "bottom", 26, float(display_price),
        liquidity_anchor=bottom_pool_anchor
    )
    if bottom_projection["low"] is not None:
        p1,p2,p3=st.columns(3)
        p1.metric("Bottom range · lower",fmt(bottom_projection["low"],"usd"))
        p2.metric("Central estimate",fmt(bottom_projection["mid"],"usd"))
        p3.metric("Bottom range · upper",fmt(bottom_projection["high"],"usd"))
        st.caption(
            f"Estimated horizon: next 6 months · {bottom_projection['n']} completed historical analogues · "
            "central 30th–70th percentile of subsequent 26-week lows, conditioned on similar Bottom Scores. "
            f"Range consistency: {bottom_projection.get('adjustment','score-conditioned range')}."
        )
        if bottom_pool_anchor:
            st.caption(
                f"Cross-check: 3-month suggested pool lower edge {fmt(bottom_pool_anchor['lower'],'usd')} "
                f"and midpoint {fmt(bottom_pool_anchor['mid'],'usd')}. The 6-month bottom range is "
                "constrained so its lower/central estimates do not contradict that nearer-term liquidity scenario."
            )
    else:
        st.info("Insufficient completed historical analogues to produce a bottom price range.")
    st.warning("The percentage follows the Bottom Composite (0–100); it is a cycle-condition indicator, not a calibrated statistical probability or confirmation of a bottom.")

if active_section == "Cycle Comparison Top":
    st.subheader("Cycle Comparison Top")
    st.caption("Compares cycle tops and presents a likelihood proxy aligned with the current Top Composite.")
    probability_top, sample_top, current_top_score = historical_event_probability(data, cycle_top_score, "top")
    if probability_top is None:
        st.metric("Top Likelihood (score-aligned)", "N/D")
        st.info("Insufficient completed history to calculate a comparable frequency.")
    else:
        st.metric("Top Likelihood (score-aligned)", f"{probability_top:.1f}%",
                  help="Likelihood proxy aligned with the current Top Composite (0–100). This is not a calibrated statistical probability; historical samples provide context.")
        st.caption(f"Current Top Composite: {current_top_score:.1f}/100 · historical observations near this score: {sample_top}.")
    st.plotly_chart(cycle_top_comparison_figure(data), use_container_width=True, key="btc_plotly_17")
    st.markdown("#### Forward cycle-top price range")
    top_projection = price_projection(data, cycle_top_score, "top", 52, float(display_price))
    if top_projection["low"] is not None:
        p1,p2,p3=st.columns(3)
        p1.metric("Top range · lower",fmt(top_projection["low"],"usd"))
        p2.metric("Central estimate",fmt(top_projection["mid"],"usd"))
        p3.metric("Top range · upper",fmt(top_projection["high"],"usd"))
        st.caption(f"Estimated horizon: next 12 months · {top_projection['n']} historical analogues · central 30th–70th percentile of subsequent 52-week highs, conditioned on similar Top Scores. It is a forward-cycle scenario, not a claim that a top is near.")
    else:
        st.info("Insufficient completed historical analogues to produce a future top price range.")
    st.warning("The percentage follows the Top Composite (0–100); it is a cycle-condition indicator, not a calibrated statistical probability or confirmation of a top.")

if active_section == "Support & Resistance":
    st.subheader("Support & Resistance Map")
    st.caption("Confluence of price structure, volume, moving averages and on-chain cost-basis levels. The liquidation layer is an additional reference when the source is available.")
    liq_above, liq_below, liq_source = [], [], "Unavailable"
    liq_error = None
    try:
        liq_above, liq_below, liq_source = fetch_liquidation_clusters()
    except Exception as exc:
        liq_error = str(exc)
    supports, resistances = support_resistance_levels(data, liq_above, liq_below)
    current_price = float(display_price) if display_price is not None and np.isfinite(float(display_price)) else float(data["price"].dropna().iloc[-1])
    c1,c2,c3 = st.columns(3)
    sr_btc_delta = f"{change_24h:+.2f}% · 24h" if change_24h is not None and np.isfinite(change_24h) else "—"
    nearest_support = float(supports.iloc[0]["Price"]) if not supports.empty else np.nan
    nearest_resistance = float(resistances.iloc[0]["Price"]) if not resistances.empty else np.nan
    support_delta = (nearest_support / current_price - 1.0) * 100.0 if pd.notna(nearest_support) else None
    resistance_delta = (nearest_resistance / current_price - 1.0) * 100.0 if pd.notna(nearest_resistance) else None

    def sr_metric_card(column, label, value, delta, color, background, note=None):
        column.markdown(
            f'<div class="dash-card{" with-note" if note else ""}" style="background:#121e31;border:1px solid #26364d;border-radius:11px;'
            f'padding:14px 16px;min-height:112px;">'
            f'<div style="font-size:.78rem;color:#9fb0c6;margin-bottom:5px;">{label}</div>'
            f'<div style="font-family:Manrope,sans-serif;font-size:1.75rem;font-weight:600;color:#f8fafc;line-height:1.2;">{value}</div>'
            f'<div style="display:inline-block;margin-top:7px;padding:3px 8px;border-radius:6px;'
            f'background:{background};color:{color};font-size:.78rem;font-weight:600;">{delta}</div>'
            f'</div>', unsafe_allow_html=True)
        if note:
            column.caption(note)

    btc_delta_color = "#ef8585" if change_24h is not None and change_24h < 0 else "#63d6a1"
    btc_delta_bg = "rgba(220,102,102,.16)" if change_24h is not None and change_24h < 0 else "rgba(54,179,126,.16)"
    sr_metric_card(c1, "BTC Price", fmt(current_price, "usd"), sr_btc_delta,
                   btc_delta_color, btc_delta_bg)
    support_is_below = support_delta is not None and support_delta < 0
    support_color = "#ef8585" if support_is_below else "#63d6a1"
    support_bg = "rgba(220,102,102,.16)" if support_is_below else "rgba(54,179,126,.16)"
    sr_metric_card(c2, "Nearest Support", fmt(nearest_support, "usd") if pd.notna(nearest_support) else "N/D",
                   f"{support_delta:+.2f}% vs BTC" if support_delta is not None else "—",
                   support_color, support_bg,
                   "Support below BTC spot is red; a level above spot is green.")
    resistance_is_above = resistance_delta is not None and resistance_delta > 0
    resistance_color = "#63d6a1" if resistance_is_above else "#ef8585"
    resistance_bg = "rgba(54,179,126,.16)" if resistance_is_above else "rgba(220,102,102,.16)"
    sr_metric_card(c3, "Nearest Resistance",
                   fmt(nearest_resistance, "usd") if pd.notna(nearest_resistance) else "N/D",
                   f"{resistance_delta:+.2f}% vs BTC" if resistance_delta is not None else "—",
                   resistance_color, resistance_bg,
                   "Resistance above BTC spot is green; a level below spot is red.")
    srfig=go.Figure()
    weekly_chart=data.resample("W-SUN").agg({
        "price":"last",
        "open":"first" if "open" in data.columns else "last",
        "high":"max" if "high" in data.columns else "max",
        "low":"min" if "low" in data.columns else "min",
    }).dropna(subset=["price"]).tail(156)
    # Weekly candles aggregate daily OHLC; if an OHLC field is unavailable, use close as fallback.
    if "open" not in data.columns: weekly_chart["open"]=weekly_chart["price"]
    if "high" not in data.columns: weekly_chart["high"]=weekly_chart["price"]
    if "low" not in data.columns: weekly_chart["low"]=weekly_chart["price"]
    srfig.add_trace(go.Candlestick(x=weekly_chart.index,open=weekly_chart["open"],
        high=weekly_chart["high"],low=weekly_chart["low"],
        close=weekly_chart["price"],name="BTC weekly"))
    for _,row in supports.head(4).iterrows():
        srfig.add_hline(y=float(row["Price"]),line_color="#36b37e",line_dash="dot",
                        annotation_text=f"S ${row['Price']:,.0f}",annotation_position="bottom right")
    for _,row in resistances.head(4).iterrows():
        srfig.add_hline(y=float(row["Price"]),line_color="#dc6666",line_dash="dot",
                        annotation_text=f"R ${row['Price']:,.0f}",annotation_position="top right")
    for key,label,color in [("realized_price","Realized Price","#d7a64b"),("balanced_price","Balanced Price","#58a6ff"),("ma_200w","200W MA","#b48ead")]:
        if key in data and data[key].notna().any():
            weekly_series = data[key].resample("W-SUN").last().reindex(weekly_chart.index)
            srfig.add_trace(go.Scatter(x=weekly_chart.index,y=weekly_series,name=label,
                mode="lines",line=dict(width=1.4,dash="dash",color=color)))
    srfig.update_layout(template="plotly_dark",height=560,paper_bgcolor="#0b1220",plot_bgcolor="#0b1220",
        xaxis_rangeslider_visible=False,hovermode="x unified",margin=dict(l=12,r=12,t=30,b=12),
        xaxis_title="Weekly candles · last 3 years",yaxis_title="BTC price (USD)",
        font=dict(size=11),legend=dict(font=dict(size=10)))
    st.plotly_chart(srfig,use_container_width=True, key="btc_plotly_18")
    left,right=st.columns(2)
    with left:
        st.markdown("#### Support levels")
        if supports.empty: st.info("No valid support levels below the current price.")
        else:
            show=supports.copy()
            show["Distance vs BTC"] = ((pd.to_numeric(show["Price"], errors="coerce") / current_price) - 1.0) * 100.0
            show["Price"]=show["Price"].map(lambda x:f"${x:,.0f}")
            show["Distance vs BTC"] = show["Distance vs BTC"].map(lambda x:f"{x:+.2f}%" if pd.notna(x) else "N/D")
            st.dataframe(show.style.map(lambda _: "color: #dc6666; font-weight: 500;", subset=["Distance vs BTC"]),use_container_width=True,hide_index=True)
    with right:
        st.markdown("#### Resistance levels")
        if resistances.empty: st.info("No valid resistance levels above the current price.")
        else:
            show=resistances.copy()
            show["Distance vs BTC"] = ((pd.to_numeric(show["Price"], errors="coerce") / current_price) - 1.0) * 100.0
            show["Price"]=show["Price"].map(lambda x:f"${x:,.0f}")
            show["Distance vs BTC"] = show["Distance vs BTC"].map(lambda x:f"{x:+.2f}%" if pd.notna(x) else "N/D")
            st.dataframe(show.style.map(lambda _: "color: #36b37e; font-weight: 500;", subset=["Distance vs BTC"]),use_container_width=True,hide_index=True)
    st.markdown("#### Suggested liquidity pools · forward horizons")
    liquidity_ranges=forward_liquidity_ranges(data,current_price)
    if not liquidity_ranges.empty and liquidity_ranges["Lower pool"].notna().any():
        formatted=liquidity_ranges.copy()
        for col in ("Lower pool","Midpoint","Upper pool"):
            formatted[col]=formatted[col].map(lambda v: f"${v:,.0f}" if pd.notna(v) else "N/D")
        formatted["Chance in range"]=formatted["Chance in range"].map(lambda v: f"{v:.1f}%" if pd.notna(v) else "N/D")
        st.dataframe(formatted,use_container_width=True,hide_index=True)
        st.caption("Chance in range = historical share of comparable-volatility weekly windows where the entire price path stayed between the displayed lower and upper levels. It is an empirical backtest statistic, not a forecast guarantee.")
    else:
        st.info("There is not enough weekly history to calculate forward ranges yet.")
    st.markdown("#### Method & source coverage")
    st.caption("Weekly structure: 5-week confirmed swing pivots and 2-year weekly volume profile. Macro anchors: 200W SMA, 20W SMA, 21W EMA and on-chain cost-basis levels (Realized Price, STH Realized Price and Balanced Price). Distance is measured from current BTC spot: supports below spot are shown in green (relatively attractive levels), while resistances above spot are shown in red. Nearby levels are merged into broader zones and ranked by confluence.")
    st.caption(f"Liquidation source: {liq_source}.")
    if liq_error:
        st.warning(f"Liquidation map indisponível: {liq_error}")
    st.warning("These are weekly/monthly liquidity zones for scenario planning, not guaranteed resting orders or a complete exchange liquidation map. The free liquidation feed is partial (tracked DEX positions); use position sizing and independent risk limits.")

# CYCLE FORECAST — profit taker and cycle outlook
if active_section == "Cycle Forecast":
    st.subheader("Cycle Forecast · Profit Taker")
    st.caption(
        "Plan staged BTC sales as the Risk Metric rises. The calculator estimates historical price levels for each trigger, "
        "keeps your never-sell BTC reserve separate, and models proceeds, debt repayment and profit/loss against your average cost."
    )

    st.markdown("#### Risk Metric · Staged BTC take-profit planner")

    st.markdown("""
    <style>
    /* Keep number fields keyboard-editable, but hide the mouse stepper controls. */
    div[data-testid="stForm"] button[data-testid="stNumberInputStepDown"],
    div[data-testid="stForm"] button[data-testid="stNumberInputStepUp"],
    div[data-testid="stForm"] button[aria-label="Decrement"],
    div[data-testid="stForm"] button[aria-label="Increment"] {
        display: none !important;
    }
    div[data-testid="stForm"] button[kind="primary"] {
        background: #239b65 !important;
        border-color: #239b65 !important;
        color: #ffffff !important;
    }
    div[data-testid="stForm"] button[kind="primary"]:hover {
        background: #1d8054 !important;
        border-color: #1d8054 !important;
    }
    div[data-testid="stForm"] [data-testid="stTooltipIcon"] button {
        background: transparent !important;
        border: 0 !important;
        color: #aeb9c8 !important;
    }
    </style>
    """, unsafe_allow_html=True)

    tp_strategy_options = ["Linear (equal)", "Squared (increasing)", "Weighted (current)", "Lump sum"]
    if "tp_strategy" not in st.session_state:
        st.session_state["tp_strategy"] = "Weighted (current)"
    st.markdown("**Sale distribution strategy**")
    strategy_buttons = st.columns(4)
    for strategy_col, strategy_name in zip(strategy_buttons, tp_strategy_options):
        if strategy_col.button(
            strategy_name,
            key=f"tp_strategy_button_{strategy_name}",
            type="primary" if st.session_state["tp_strategy"] == strategy_name else "secondary",
            use_container_width=True,
            help={
                "Linear (equal)": "Split sellable BTC equally across all six triggers.",
                "Squared (increasing)": "Allocate progressively larger shares using weights 1² through 6².",
                "Weighted (current)": "Use the existing 5/15/20/25/20/15 split.",
                "Lump sum": "Assign all sellable BTC to one selected trigger.",
            }[strategy_name],
        ):
            st.session_state["tp_strategy"] = strategy_name
    tp_strategy = st.session_state["tp_strategy"]
    tp_thresholds = [0.50, 0.60, 0.70, 0.80, 0.90, 1.00]
    tp_lump_trigger = 0.80
    if tp_strategy == "Lump sum":
        tp_lump_trigger = st.select_slider(
            "Lump sum Risk Metric trigger",
            options=[0.70, 0.75, 0.80, 0.85, 0.90, 1.00],
            value=0.80,
            format_func=lambda value: f"{value:.2f}",
            key="tp_lump_trigger",
            help="Risk Metric level where the entire sellable allocation is scheduled.",
        )

    def tp_strategy_allocations(strategy, thresholds, lump_trigger):
        if strategy == "Linear (equal)":
            return [100.0 / len(thresholds)] * len(thresholds)
        if strategy == "Squared (increasing)":
            weights = [(index + 1) ** 2 for index in range(len(thresholds))]
            return [weight / sum(weights) * 100.0 for weight in weights]
        if strategy == "Lump sum":
            return [100.0 if threshold == lump_trigger else 0.0 for threshold in thresholds]
        return [5.0, 15.0, 20.0, 25.0, 20.0, 15.0]

    tp_allocations = tp_strategy_allocations(tp_strategy, tp_thresholds, tp_lump_trigger)
    tp_strategy_distribution = pd.DataFrame([{
        "Strategy": tp_strategy,
        **{f"Risk {threshold:.2f}": f"{allocation:.1f}%" for threshold, allocation in zip(tp_thresholds, tp_allocations)},
    }])
    st.dataframe(tp_strategy_distribution, use_container_width=True, hide_index=True)
    st.caption("Percent of BTC available for sale assigned to each Risk Metric trigger. Allocations sum to 100%.")

    with st.form("btc_take_profit_pilot_form"):
        tp1, tp2 = st.columns(2)
        with tp1:
            tp_btc_qty = st.number_input(
                "BTC Quantity", min_value=0.0, value=1.0, step=0.01, format="%.6f",
                help="Total BTC currently held before any sales in this plan.",
            )
            tp_avg_price = st.number_input(
                "BTC Average Price (USD)", min_value=0.0, value=58000.0, step=100.0, format="%.2f",
                help="Your average acquisition price per BTC. Enter 0 only if you do not want P&L estimates.",
            )
            tp_projected_peak_price = st.number_input(
                "Projected peak price (USD)", min_value=0.0, value=200000.0, step=1000.0, format="%.2f",
                help="Required for calculation: this is the BTC price at Risk Metric 1.00 and the ceiling for earlier modeled trigger prices.",
            )
        with tp2:
            tp_borrowed_cash = st.number_input(
                "Borrowed Cash (USD)", min_value=0.0, value=10000.0, step=100.0, format="%.2f",
                help="Outstanding DeFi loan principal used to acquire additional BTC. Enter 0 if none.",
            )
            tp_hold_pct = st.number_input(
                "% of BTC to hold, not sell", min_value=0.0, max_value=100.0,
                value=10.0, step=1.0, format="%.1f",
                help="This share of your original BTC quantity is permanently excluded from the take-profit ladder.",
            )
        tp_submit = st.form_submit_button("Calculate KPI boxes", type="primary")

    if tp_submit:
        if tp_btc_qty <= 0:
            st.error("BTC Quantity must be greater than zero.")
        elif not np.isfinite(r_now):
            st.error("The current Risk Metric is unavailable; the take-profit ladder cannot be calculated.")
        elif not np.isfinite(display_price) or display_price <= 0:
            st.error("Current BTC spot price is unavailable.")
        elif tp_projected_peak_price <= 0:
            st.error("Enter a Projected peak price greater than zero to calculate the 1.00 Risk Metric trigger.")
        elif tp_projected_peak_price < display_price:
            st.error("Projected peak price must be at least as high as the current BTC spot price.")
        else:
            tp_hold_btc = tp_btc_qty * tp_hold_pct / 100.0
            tp_sellable_btc = max(0.0, tp_btc_qty - tp_hold_btc)
            tp_spot = float(display_price)
            tp_risk = float(r_now)
            # Use a one-year simple-interest estimate for the entered loan balance.
            tp_debt_with_interest = tp_borrowed_cash * 1.06

            tp_ladder = list(zip(tp_thresholds, tp_allocations))
            try:
                trend_source = fetch_yahoo_ohlcv("2010-01-01")
                _, trend_price_levels = calculate_price_trend_risk(trend_source, display_price)
            except Exception as exc:
                trend_price_levels = pd.DataFrame(columns=["Risk Level", "Model-implied BTC Price"])
                st.error(f"Could not load Price Trend Risk model prices: {exc}")
            trend_price_map = {}
            if not trend_price_levels.empty:
                trend_price_map = {
                    round(float(row["Risk Level"]), 2): float(row["Model-implied BTC Price"])
                    for _, row in trend_price_levels.iterrows()
                }
            else:
                st.error("Price Trend Risk model prices are unavailable; trigger prices will show N/E.")
            tp_rows = []
            cumulative_btc = 0.0
            cumulative_gross = 0.0
            cumulative_cost_basis = 0.0
            for threshold, allocation_pct in tp_ladder:
                tranche_btc = tp_sellable_btc * allocation_pct / 100.0
                cumulative_btc += tranche_btc
                model_price = tp_projected_peak_price if threshold == 1.00 else trend_price_map.get(round(threshold, 2))
                price_ok = model_price is not None and np.isfinite(model_price) and model_price > 0
                estimated_price = (
                    min(float(model_price), tp_projected_peak_price)
                    if price_ok else np.nan
                )
                tranche_proceeds = tranche_btc * float(estimated_price) if price_ok else np.nan
                if price_ok:
                    cumulative_gross += tranche_proceeds
                else:
                    cumulative_gross = np.nan
                tranche_cost_basis = tranche_btc * tp_avg_price if tp_avg_price > 0 else np.nan
                if tp_avg_price > 0:
                    cumulative_cost_basis += tranche_cost_basis
                debt_repaid = min(tp_debt_with_interest, cumulative_gross) if np.isfinite(cumulative_gross) else np.nan
                debt_remaining = max(0.0, tp_debt_with_interest - debt_repaid) if np.isfinite(debt_repaid) else np.nan
                net_after_debt = cumulative_gross - debt_repaid if np.isfinite(debt_repaid) else np.nan
                realized_pnl = cumulative_gross - cumulative_cost_basis if tp_avg_price > 0 and np.isfinite(cumulative_gross) else np.nan
                surplus_after_debt_and_basis = (
                    cumulative_gross - tp_debt_with_interest - cumulative_cost_basis
                    if tp_avg_price > 0 and np.isfinite(cumulative_gross) else np.nan
                )
                is_active = tp_risk >= threshold
                tp_rows.append({
                    "Risk Metric trigger": f"{threshold:.2f}",
                    "Allocation of sellable BTC": f"{allocation_pct:.0f}%",
                    "Estimated BTC price at trigger": float(estimated_price) if price_ok else np.nan,
                    "BTC sell quantity": tranche_btc,
                    # Retained internally for cumulative projection calculations;
                    # the presentation layer drops this column from the visible table.
                    "Cumulative BTC sold": cumulative_btc,
                    "Profit vs average price": (
                        tranche_btc * (float(estimated_price) - tp_avg_price)
                        if price_ok and tp_avg_price > 0 else np.nan
                    ),
                    "% Profit vs average price": (
                        (float(estimated_price) / tp_avg_price - 1.0) * 100.0
                        if price_ok and tp_avg_price > 0 else np.nan
                    ),
                    "Cumulative gross proceeds": cumulative_gross,
                    "Debt repaid": debt_repaid,
                    "Debt remaining": debt_remaining,
                    "Cash after debt repayment": net_after_debt,
                    "Realized P&L vs cost basis": realized_pnl,
                    "Surplus after debt + cost basis": surplus_after_debt_and_basis,
                    "Status": "Reached" if is_active else "Pending",
                })

            active_rows = [row for row, (threshold, _) in zip(tp_rows, tp_ladder) if tp_risk >= threshold]
            active_count = len(active_rows)
            latest_active = active_rows[-1] if active_rows else None
            current_target_btc = float(latest_active["Cumulative BTC sold"]) if latest_active else 0.0
            current_target_proceeds = float(latest_active["Cumulative gross proceeds"]) if latest_active and np.isfinite(latest_active["Cumulative gross proceeds"]) else 0.0
            current_debt_repaid = min(tp_debt_with_interest, current_target_proceeds)
            current_debt_remaining = max(0.0, tp_debt_with_interest - current_debt_repaid)
            current_net_cash = max(0.0, current_target_proceeds - current_debt_repaid)
            current_realized_pnl = (
                current_target_proceeds - current_target_btc * tp_avg_price
                if tp_avg_price > 0 and latest_active is not None else None
            )
            current_surplus_after_debt_and_basis = (
                current_target_proceeds - tp_debt_with_interest - current_target_btc * tp_avg_price
                if tp_avg_price > 0 and latest_active is not None else None
            )
            next_trigger = next((threshold for threshold in tp_ladder if tp_risk < threshold[0]), None)

            current_unrealized_pnl = (
                (tp_spot - tp_avg_price) * tp_sellable_btc
                if tp_avg_price > 0 else None
            )
            st.markdown("##### Position snapshot")
            p1, p2, p3 = st.columns(3)
            p1.metric("BTC reserved · never sell", f"{tp_hold_btc:.6f} BTC",
                      help="This amount is permanently excluded from every take-profit tranche.")
            p2.metric("BTC available for sale", f"{tp_sellable_btc:.6f} BTC")
            p3.metric(
                "Current profit / loss on sellable BTC",
                f"${current_unrealized_pnl:,.2f}" if current_unrealized_pnl is not None else "Enter average price",
                delta=(f"{((tp_spot / tp_avg_price) - 1) * 100:+.2f}% vs average cost"
                       if tp_avg_price > 0 else None),
                delta_color="normal",
                help="Unrealized profit or loss at the current BTC spot price, calculated only on BTC available for sale (excluding the never-sell reserve)."
            )

            st.markdown("##### Current Risk Metric assessment")
            if active_count:
                st.success(
                    f"Risk Metric {tp_risk:.3f}: {active_count} of 6 tranches reached. "
                    f"Cumulative target: {current_target_btc:.6f} BTC. "
                    "The proceeds shown use the modeled price at each trigger."
                )
            else:
                st.info(
                    f"Risk Metric {tp_risk:.3f}: no take-profit tranche reached. "
                    f"The first trigger is {tp_ladder[0][0]:.2f}; current plan suggests no sale yet."
                )

            # Full-ladder projection includes every scheduled sale through 0.95.
            target_all_rows = tp_rows
            target_all_btc = float(target_all_rows[-1]["Cumulative BTC sold"]) if target_all_rows else 0.0
            target_all_gross = (
                float(target_all_rows[-1]["Cumulative gross proceeds"])
                if target_all_rows and np.isfinite(target_all_rows[-1]["Cumulative gross proceeds"]) else None
            )
            target_all_debt_repaid = min(tp_debt_with_interest, target_all_gross) if target_all_gross is not None else None
            target_all_cost = target_all_btc * tp_avg_price if tp_avg_price > 0 else None
            target_all_profit_pct = (
                ((target_all_gross - target_all_cost) / target_all_cost) * 100.0
                if target_all_gross is not None and target_all_cost is not None and target_all_cost > 0
                else None
            )
            target_all_cash_after_debt = (
                target_all_gross-target_all_debt_repaid
                if target_all_gross is not None and target_all_debt_repaid is not None else None
            )
            total_cost_basis = tp_btc_qty * tp_avg_price if tp_avg_price > 0 else None
            st.markdown("##### Projection after all scheduled sales")
            k1, k2, k3 = st.columns(3)
            k1.metric("Total BTC available for sale", f"{target_all_btc:.6f} BTC")
            k2.metric("Total sale proceeds · full strategy", f"${target_all_gross:,.2f}" if target_all_gross is not None else "N/E",
                      help="Sum of the BTC sold at each trigger multiplied by that trigger's modeled BTC price, across the full selected strategy.")
            k3.metric("Total profit % · full strategy", f"{target_all_profit_pct:+.2f}%" if target_all_profit_pct is not None else "N/E",
                      help="Cumulative modeled sale profit across all scheduled sales divided by the acquisition cost of BTC sold. Excludes loan principal; debt is shown separately as a cash-flow liability.")
            st.caption(
                "Sale proceeds add each tranche's BTC quantity × its own trigger price. "
                f"The selected strategy schedules all {target_all_btc:.6f} BTC available for sale across its trigger levels. "
                + (f"Modeled sale prices are capped at ${tp_projected_peak_price:,.2f}." if tp_projected_peak_price > 0 else "Modeled sale prices have no user-set ceiling.")
            )

            with st.expander("More projection details"):
                d1, d2, d3 = st.columns(3)
                d1.metric("Cash after debt repayment", f"${target_all_cash_after_debt:,.2f}" if target_all_cash_after_debt is not None else "N/E",
                          help="Full-strategy sale proceeds minus debt repaid, including one year of 6% simple interest. Cash is floored at zero if proceeds do not cover the debt.")
                d2.metric("Cost basis · total BTC held", f"${total_cost_basis:,.2f}" if total_cost_basis is not None else "Enter average price",
                          help="Total BTC quantity multiplied by BTC Average Price. Includes reserved BTC and BTC available for sale.")
                d3.metric("Total debt · after one year at 6%", f"${tp_debt_with_interest:,.2f}",
                          help="Entered borrowed cash plus one year of 6% simple interest. Actual accrued interest depends on loan duration and compounding.")

            tp_table = pd.DataFrame(tp_rows)
            tp_table = tp_table.drop(
                columns=["Historical price range", "Debt repaid", "Tranche proceeds", "Cumulative BTC sold"],
                errors="ignore",
            )
            tp_table = tp_table.rename(columns={
                "BTC in tranche": "BTC sell quantity",
            })
            for col in ["Estimated BTC price at trigger", "Profit vs average price", "Cumulative gross proceeds",
                        "Debt remaining", "Cash after debt repayment",
                        "Realized P&L vs cost basis", "Surplus after debt + cost basis"]:
                if col in tp_table.columns:
                    tp_table[col] = tp_table[col].map(
                        lambda x: "N/E" if pd.isna(x) else f"${x:,.2f}"
                    )
            if "% Profit vs average price" in tp_table.columns:
                tp_table["% Profit vs average price"] = tp_table["% Profit vs average price"].map(
                    lambda x: "N/E" if pd.isna(x) else f"{x:+.2f}%"
                )
            if "BTC sell quantity" in tp_table.columns:
                tp_table["BTC sell quantity"] = tp_table["BTC sell quantity"].map(lambda x: f"{x:.6f}")
            st.dataframe(tp_table, use_container_width=True, hide_index=True)
            st.caption(
                "Take-profit triggers use the dashboard Risk Metric. BTC prices at 0.50–0.90 use the corresponding "
                "Model-implied BTC Prices from the Price Trend Risk model, capped at the Projected peak price. "
                "Risk Metric and Price Trend Risk are separate scores; matching numeric levels are used here as the price reference. "
                "The 1.00 trigger uses the Projected peak price. "
                 "All BTC sale quantities are calculated only from the sellable allocation; "
                "the never-sell reserve is excluded. 'Profit vs average price' is the tranche's modeled dollar gain/loss, "
                "and '% Profit vs average price' is that gain/loss divided by its acquisition cost. "
                "Debt repayment is applied sequentially to cumulative modeled sale proceeds. 'Realized P&L vs cost "
                "basis' subtracts the average acquisition cost of BTC sold; 'Surplus after debt + cost basis' also "
                "subtracts the full entered loan principal to show a conservative cash-surplus view. Interest, fees, "
                "taxes, collateral rules and previous sales are not modeled. N/E means the model did not find a "
                "supported crossing for that Risk Metric trigger."
            )

    else:
        st.info("Enter your position details and calculate the ladder to see the staged take-profit plan.")

    st.caption(
        "A data-driven companion to the existing cycle scores. The model estimates forward outcome risk, "
        "not the exact date or price of a cycle bottom or top."
    )
    if not forecast_model.get("available"):
        st.info(f"Forecast model is not available yet: {forecast_model.get('reason', 'insufficient data')}.")
    else:
        bottom_model = forecast_model.get("bottom", {})
        top_model = forecast_model.get("top", {})
        f1, f2 = st.columns(2)
        if bottom_model.get("available"):
            bp = float(bottom_model["probability"])
            f1.metric("Bottom Opportunity Proxy", f"{bp:.1%}",
                      help="Estimated probability that BTC reaches at least +30% above the current close at some point within the next 180 days.")
            b_label = "ELEVATED UPSIDE OPPORTUNITY" if bp >= .60 else ("MODERATE UPSIDE OPPORTUNITY" if bp >= .40 else "LOW UPSIDE OPPORTUNITY")
            b_color = "#36b37e" if bp >= .60 else ("#e4c45c" if bp >= .40 else "#8b949e")
            f1.markdown(f"<div style='color:{b_color};font-size:.78rem;font-weight:700'>● {b_label}</div>", unsafe_allow_html=True)
        else:
            f1.metric("Bottom Opportunity Proxy", "N/A", bottom_model.get("reason", "Not enough events"))
        if top_model.get("available"):
            tp = float(top_model["probability"])
            f2.metric("Top / Drawdown Risk Proxy", f"{tp:.1%}",
                      help="Estimated probability that BTC falls at least 25% below the current close at some point within the next 180 days.")
            t_label = "ELEVATED DRAWDOWN RISK" if tp >= .60 else ("MODERATE DRAWDOWN RISK" if tp >= .40 else "LOW DRAWDOWN RISK")
            t_color = "#dc6666" if tp >= .60 else ("#e4c45c" if tp >= .40 else "#8b949e")
            f2.markdown(f"<div style='color:{t_color};font-size:.78rem;font-weight:700'>● {t_label}</div>", unsafe_allow_html=True)
        else:
            f2.metric("Top / Drawdown Risk Proxy", "N/A", top_model.get("reason", "Not enough events"))

        st.markdown("#### Out-of-sample validation · chronological holdout")
        validation_rows = []
        for label, model in [("Bottom opportunity", bottom_model), ("Top / drawdown risk", top_model)]:
            if model.get("available"):
                validation_rows.append({
                    "Target": label,
                    "ROC AUC": f"{model['auc']:.3f}" if np.isfinite(model.get("auc", np.nan)) else "N/A",
                    "Brier score": f"{model['brier']:.3f}" if np.isfinite(model.get("brier", np.nan)) else "N/A",
                    "Brier skill vs baseline": f"{model['brier_skill']:+.1%}" if np.isfinite(model.get("brier_skill", np.nan)) else "N/A",
                    "Holdout events": f"{model['test_events']} / {model['test_n']}",
                })
        if validation_rows:
            st.dataframe(pd.DataFrame(validation_rows), use_container_width=True, hide_index=True)
        weak_validation = any(
            model.get("available") and (
                (not np.isfinite(model.get("auc", np.nan))) or model.get("auc", 0.5) <= 0.55
                or (not np.isfinite(model.get("brier_skill", np.nan))) or model.get("brier_skill", 0.0) <= 0
            )
            for model in (bottom_model, top_model)
        )
        if weak_validation:
            st.warning(
                "At least one forecast has not demonstrated a meaningful out-of-sample edge "
                "(ROC AUC ≤ 0.55 or non-positive Brier skill). Treat its current estimate as low-confidence "
                "research output, not as a standalone signal."
            )
        else:
            st.success("Both forecasts show positive validation diagnostics on the current chronological holdout. This still does not guarantee future performance.")
        st.caption(
            f"Training samples: {forecast_model['sample_count']:,} · features: {forecast_model['feature_count']} · "
            f"training outcomes complete through {forecast_model['train_end']} · "
            f"untouched chronological holdout starts {forecast_model['holdout_start']}."
        )

        # Visualize holdout probabilities against realized forward-outcome labels.
        for model_key, chart_title, color in [
            ("bottom", "Bottom opportunity · holdout predictions", "#36b37e"),
            ("top", "Drawdown risk · holdout predictions", "#dc6666"),
        ]:
            model = forecast_model.get(model_key, {})
            if model.get("available") and model.get("holdout_dates"):
                dates = pd.to_datetime(model["holdout_dates"])
                probabilities = np.asarray(model["holdout_probability"], dtype=float)
                actual = np.asarray(model["holdout_actual"], dtype=int)
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=dates, y=probabilities, name="Predicted probability",
                                         line=dict(color=color, width=2)))
                event_dates = dates[actual == 1]
                fig.add_trace(go.Scatter(x=event_dates, y=np.full(len(event_dates), 1.0),
                                         mode="markers", name="Realized event",
                                         marker=dict(color=color, size=6, symbol="x")))
                fig.update_layout(template="plotly_dark", title=chart_title, height=260,
                                  yaxis=dict(range=[0,1], tickformat=".0%"),
                                  paper_bgcolor="#0b1220", plot_bgcolor="#0b1220",
                                  margin=dict(l=12,r=12,t=42,b=12), hovermode="x unified")
                st.plotly_chart(fig, use_container_width=True, key=f"btc_forecast_{model_key}")

    st.markdown("#### Model design")
    st.markdown(
        "- **Bottom opportunity target:** BTC reaches at least +30% from the signal-day close within the next 180 days.\n"
        "- **Top / drawdown target:** BTC falls at least 25% from the signal-day close within the next 180 days.\n"
        "- Inputs: existing on-chain expanding percentiles, Fear & Greed percentile, and the point-in-time fair-value deviation percentile when available.\n"
        "- Method: regularized logistic regression implemented with NumPy; chronological holdout with a 180-day purge to reduce leakage from overlapping forward labels.\n"
        "- The model is retrained from the available history when source data changes; the existing Bottom Score, Top Score and Risk Metric remain unchanged."
    )
    st.warning(
        "Experimental research signal only. The targets are forward price outcomes, not confirmed cycle turning points. "
        "AUC and Brier scores describe one historical holdout and do not guarantee future performance. "
        "Do not interpret these outputs as investment advice or calibrated certainty."
    )

with st.expander("About the data", expanded=False):
    st.caption("Explore21 public API · BTC spot: Yahoo Finance · LTH Realized Price: Explore21/BGeometrics when available · Global rank: CompaniesMarketCap · Auto refresh: 15/30 min")
    st.caption("Cache: market / Explore21 5 min · Fear & Greed 6h · scores 15 min · forecast 30 min. Long chart series are visually downsampled; calculations remain daily.")
    st.caption("All model scores are heuristic historical percentiles, not probabilities.")

# EXIT STRATEGY — risk-band sale allocation planner
if active_section == "Exit Strategy":
    st.subheader("Exit Strategy")
    st.caption(
        "Enter the amount of coins you want to sell and the projected peak price you expect. "
        "Experiment with different exit strategies according to when each risk band is reached. "
        "Values are approximate and are stored locally in this browser session."
    )

    # These ratios reproduce the reference table at a $50,000 projected peak.
    exit_band_ratios = [
        (0.4, 0.5, 12771.34 / 50000, 14737.73 / 50000, 16914.55 / 50000),
        (0.5, 0.6, 16914.55 / 50000, 19300.78 / 50000, 21894.38 / 50000),
        (0.6, 0.7, 21894.38 / 50000, 24693.80 / 50000, 27698.55 / 50000),
        (0.7, 0.8, 27698.55 / 50000, 30906.07 / 50000, 34315.34 / 50000),
        (0.8, 0.9, 34315.34 / 50000, 37925.84 / 50000, 41736.04 / 50000),
        (0.9, 1.0, 41736.04 / 50000, 45745.95 / 50000, 1.0),
        (1.0, 1.0, 1.0, np.nan, np.nan),
    ]
    exit_risk_labels = ["0.5", "0.6", "0.7", "0.8", "0.9", "1.0"]
    exit_profiles = [
        ("Conservative", 0), ("Moderate", 1), ("Aggressive", 2),
        ("The Hodler", 3), ("YOLO", 4), ("Sea of Tranquility", 5),
    ]

    input_cols = st.columns([1.35, 1.0, 1.45, 1.2, 1.5])
    with input_cols[0]:
        st.markdown("**Enter amount of BTC**")
        exit_amount = st.number_input("BTC amount", min_value=0.0, value=1.0, step=0.1, format="%.6f", key="exit_amount")
    with input_cols[1]:
        st.markdown("**Prices**")
        exit_price_mode = st.radio("Price basis", ["Use Projected", "Use Current"], horizontal=True, key="exit_price_mode", label_visibility="collapsed")
    with input_cols[2]:
        st.markdown("&nbsp;", unsafe_allow_html=True)
        exit_peak = st.number_input("Projected peak price", min_value=0.0, value=200000.0, step=1000.0, format="%.2f", key="exit_projected_peak")
    with input_cols[3]:
        st.markdown("**Selling at Risk Band's**")
        exit_position = st.radio("Risk band position", ["Beginning", "Middle", "Top"], index=2, horizontal=True, key="exit_band_position", label_visibility="collapsed")
    with input_cols[4]:
        st.markdown("**Strategy**")
        exit_distribution = st.radio("Distribution", ["Constant", "Linear", "Exponential"], index=1, horizontal=True, key="exit_distribution", label_visibility="collapsed")
        st.caption("y + 2y + 3y + 4y …" if exit_distribution == "Linear" else ("y + 2y + 4y + 8y …" if exit_distribution == "Exponential" else "Equal amount per band"))

    st.markdown("**Display values as**")
    exit_display = st.radio("Display values", ["$", "%"], index=1, horizontal=True, key="exit_display", label_visibility="collapsed")

    exit_reference_peak = float(exit_peak)
    if exit_price_mode == "Use Current":
        exit_reference_peak = float(display_price) if np.isfinite(display_price) and display_price > 0 else 0.0
    exit_position_index = {"Beginning": 2, "Middle": 3, "Top": 4}[exit_position]
    exit_band_price_rows = []
    for band_start, band_end, start_ratio, middle_ratio, top_ratio in exit_band_ratios:
        ratios = [start_ratio, middle_ratio, top_ratio]
        exit_band_price_rows.append({
            "Risk band": "1.0" if band_start == band_end else f"{band_start:.1f}-{band_end:.1f}",
            "Start": exit_reference_peak * start_ratio if np.isfinite(start_ratio) and exit_reference_peak > 0 else np.nan,
            "Middle": exit_reference_peak * middle_ratio if np.isfinite(middle_ratio) and exit_reference_peak > 0 else np.nan,
            "Top": exit_reference_peak * top_ratio if np.isfinite(top_ratio) and exit_reference_peak > 0 else np.nan,
            "Selected price": exit_reference_peak * ratios[exit_position_index - 2] if np.isfinite(ratios[exit_position_index - 2]) and exit_reference_peak > 0 else np.nan,
        })

    exit_allocation_rows = []
    for strategy_name, first_index in exit_profiles:
        active_count = len(exit_risk_labels) - first_index
        if exit_distribution == "Constant":
            weights = [1.0] * active_count
        elif exit_distribution == "Exponential":
            weights = [2.0 ** index for index in range(active_count)]
        else:
            weights = [float(index + 1) for index in range(active_count)]
        allocations = [weight / sum(weights) * 100.0 for weight in weights]
        table_row = {"Risk tolerance": strategy_name}
        for index, risk_label in enumerate(exit_risk_labels):
            if index < first_index:
                table_row[risk_label] = ""
                continue
            allocation = allocations[index - first_index]
            if exit_display == "%":
                table_row[risk_label] = f"{allocation:.0f}%"
            else:
                sale_amount = exit_amount * allocation / 100.0
                band_price = exit_band_price_rows[index]["Selected price"]
                table_row[risk_label] = f"${sale_amount * band_price:,.2f}" if np.isfinite(band_price) else "N/E"
        table_row["Total"] = "100%" if exit_display == "%" else (
            f"${sum(exit_amount * allocation / 100.0 * exit_band_price_rows[first_index + offset]["Selected price"]
                    for offset, allocation in enumerate(allocations)
                    if np.isfinite(exit_band_price_rows[first_index + offset]["Selected price"])):,.2f}"
            if all(np.isfinite(exit_band_price_rows[first_index + offset]["Selected price"]) for offset in range(active_count))
            else "N/E"
        )
        exit_allocation_rows.append(table_row)

    left_table, right_table = st.columns([2.0, 1.0])
    with left_table:
        exit_allocation_df = pd.DataFrame(exit_allocation_rows, columns=["Risk tolerance", *exit_risk_labels, "Total"])
        st.dataframe(exit_allocation_df, use_container_width=True, hide_index=True)
    with right_table:
        exit_price_df = pd.DataFrame(exit_band_price_rows, columns=["Risk band", "Start", "Middle", "Top"])
        for column in ["Start", "Middle", "Top"]:
            exit_price_df[column] = exit_price_df[column].map(lambda value: "—" if pd.isna(value) else f"${value:,.2f}")
        st.dataframe(exit_price_df, use_container_width=True, hide_index=True)

    st.caption(
        f"Band prices scale with the {'projected peak' if exit_price_mode == 'Use Projected' else 'current BTC price'}; "
        "the reference ratios match the screenshot at a $50,000 peak. Allocations are normalized within each risk tolerance."
    )
