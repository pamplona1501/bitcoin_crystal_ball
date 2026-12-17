from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import re
import streamlit as st
from streamlit_autorefresh import st_autorefresh
import yfinance as yf

# Bitcoin On-Chain v0.5.0
# Free-first, local Streamlit app. Explore21 data is CC BY 4.0; attribute source.
# Balanced Price uses the published BGeometrics metric or a documented derived fallback.

st.set_page_config(
    page_title="Bitcoin On-Chain",
    page_icon="₿",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_BASE = "https://data.explore21.com/v1"
ATTRIBUTION = "Data: Explore21 (CC BY 4.0) · Balanced Price: CoinSentry · Liquidation data: Blockmetric"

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
    "realized_price": "Realized Price",
    "sth_realized_price": "STH Realized Price",
    "realized_cap": "Realized Cap",
    "hashrate": "Hashrate",
    "rsi_weekly": "Weekly RSI (14)",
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
[data-testid="stSidebar"] { background:#111b2d; border-right:1px solid #26364d; }
[data-testid="stMetric"] { background:linear-gradient(145deg,#142238,#101b2c); border:1px solid #2a3b54; padding:13px 15px; border-radius:13px; }
[data-testid="stMetricLabel"] { color:#aabbd0; font-size:.82rem; }
[data-testid="stMetricValue"] { color:#f8fafc; font-family:'Manrope',sans-serif; font-size:clamp(1.15rem,1.8vw,1.75rem); line-height:1.15; }
h1,h2,h3 { color:#f8fafc; font-family:'Manrope',sans-serif !important; letter-spacing:-.02em; }
.small-muted { color:#91a1b7; font-size:.86rem; }
div[data-testid="stAlert"] { border-radius:11px; }
.stTabs [data-baseweb="tab-list"] { gap:6px; border-bottom:1px solid #26364e; }
.stTabs [data-baseweb="tab"] { background:#101a2b; border-radius:8px 8px 0 0; padding:9px 13px; }
.stTabs [aria-selected="true"] { background:#1a2a42 !important; }
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=300, show_spinner=False)
def fetch_metric(metric_id: str, start_date: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Explore21 daily metric endpoint. No API key required for the public tier."""
    url = f"{API_BASE}/metrics/{metric_id}"
    response = requests.get(
        url,
        params={"from": start_date},
        headers={"User-Agent": "Bitcoin-On-Chain/0.5.0"},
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
        if key == "price":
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
            errors.append(f'{spec["title"]}: {exc}')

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

    return data, metadata, errors


def expanding_percentile(series: pd.Series) -> pd.Series:
    s = pd.to_numeric(series, errors="coerce")
    return s.expanding(min_periods=180).rank(pct=True) * 100


def score_models(data: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series, pd.DataFrame]:
    """Build transparent heuristic bottom/top/risk scores from historical percentiles."""
    candidates = {
        "mvrv_z": 25,
        "mvrv": 15,
        "supply_profit": 20,
        "puell": 15,
        "mayer_derived": 10,
        "price_vs_200w": 15,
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
    risk = (top * 0.75 + (100 - bottom) * 0.25).clip(0, 100)
    enough = comp.notna().sum(axis=1) >= max(2, len(comp.columns) - 1)
    top = top.where(enough)
    bottom = bottom.where(enough)
    risk = risk.where(enough)
    return bottom, top, risk, comp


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
    if score < 20:
        return "Very Low", "#36b37e"
    if score < 40:
        return "Low", "#8acb88"
    if score < 60:
        return "Moderate", "#e4c45c"
    if score < 80:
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
    fig = go.Figure()
    if key in data:
        fig.add_trace(go.Scatter(x=data.index, y=data[key], name=title,
                                 mode="lines", line=dict(width=2, color="#e6edf3")))
    for col, label, color in overlays or []:
        if col in data:
            fig.add_trace(go.Scatter(x=data.index, y=data[col], name=label,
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
    headers = {"User-Agent": "BTC-Cycle-Terminal/0.4.9"}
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
    """BTC market cap from CoinGecko and global rank from AssetMarketCap's leaderboard."""
    result = {"market_cap": None, "crypto_rank": None, "global_rank": None,
              "global_rank_source": None, "as_of": None}
    try:
        r = requests.get(
            "https://api.coingecko.com/api/v3/coins/markets",
            params={"vs_currency":"usd","ids":"bitcoin","price_change_percentage":"24h"},
            timeout=15, headers={"User-Agent":"Bitcoin-On-Chain/0.5.3"}
        )
        r.raise_for_status()
        row = r.json()[0]
        result.update(market_cap=float(row["market_cap"]),
                      crypto_rank=int(row["market_cap_rank"]),
                      as_of=pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"))
    except Exception:
        pass

    # The page's rendered table includes the rank as a separate early column;
    # the previous parser only inspected the first cell (usually a blank star column).
    for url in ("https://assetmarketcap.com/", "https://assetmarketcap.com/?category=Company"):
        try:
            html = requests.get(url, timeout=20,
                                headers={"User-Agent":"Mozilla/5.0 (compatible; BitcoinOnChain/0.5.2)"}).text
            tables = pd.read_html(html)
            found = False
            for table in tables:
                if isinstance(table.columns, pd.MultiIndex):
                    table.columns = [" ".join(str(x) for x in col if str(x) != "nan").strip()
                                     for col in table.columns]
                text_cols = [c for c in table.columns if table[c].dtype == object]
                if not text_cols:
                    continue
                mask = table[text_cols].astype(str).apply(
                    lambda col: col.str.contains(r"Bitcoin|BTC-USD", case=False, regex=True, na=False)
                ).any(axis=1)
                if not mask.any():
                    continue
                row = table.loc[mask].iloc[0]
                values = [str(v).strip() for v in row.tolist()]
                rank_val = None
                # On the leaderboard the first two cells are UI controls and the third is rank.
                for candidate in values[:6]:
                    cleaned = re.sub(r"[,#\s]", "", candidate)
                    if re.fullmatch(r"\d{1,5}", cleaned):
                        rank_val = int(cleaned)
                        break
                if rank_val is None:
                    for col in table.columns:
                        if any(token in str(col).lower() for token in ("rank", "position")):
                            cleaned = re.sub(r"[^0-9]", "", str(row[col]))
                            if cleaned:
                                rank_val = int(cleaned)
                                break
                if rank_val and 1 <= rank_val <= 50000:
                    result["global_rank"] = rank_val
                    result["global_rank_source"] = "AssetMarketCap · global assets"
                    found = True
                    break
            if found:
                break
        except Exception:
            continue
    # Fallback: CoinVictor publishes a mixed global asset ranking.
    # Only accept a row explicitly matching Bitcoin; never substitute crypto-only rank.
    if result.get("global_rank") is None:
        try:
            page = requests.get(
                "https://coinvictor.com/data", timeout=20,
                headers={"User-Agent":"Mozilla/5.0 (compatible; BitcoinOnChain/0.5.4)"}
            ).text
            tables = pd.read_html(page)
            for table in tables:
                if isinstance(table.columns, pd.MultiIndex):
                    table.columns = [" ".join(str(x) for x in col if str(x) != "nan").strip()
                                     for col in table.columns]
                obj_cols = [c for c in table.columns if table[c].dtype == object]
                if not obj_cols:
                    continue
                mask = table[obj_cols].astype(str).apply(
                    lambda col: col.str.contains(r"Bitcoin|BTC", case=False, regex=True, na=False)
                ).any(axis=1)
                if not mask.any():
                    continue
                row = table.loc[mask].iloc[0]
                rank_value = None
                for candidate in [str(x).strip() for x in row.tolist()[:6]]:
                    cleaned = re.sub(r"[^0-9]", "", candidate)
                    if cleaned and len(cleaned) <= 5 and not re.search(r"bitcoin|btc", candidate, re.I):
                        rank_value = int(cleaned)
                        break
                if rank_value and 1 <= rank_value <= 50000:
                    result["global_rank"] = rank_value
                    result["global_rank_source"] = "CoinVictor · mixed global asset ranking"
                    break
        except Exception:
            pass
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
                     horizon_weeks: int, current_price: float) -> dict[str, Any]:
    """Historical analogue price range using completed forward extremes and nearby model scores."""
    weekly_price = data["price"].dropna().resample("W-SUN").last().dropna()
    weekly_score = score.reindex(weekly_price.index, method="ffill")
    if len(weekly_price) < 180 or weekly_score.dropna().empty or not np.isfinite(current_price):
        return {"low":None,"mid":None,"high":None,"n":0,"horizon":horizon_weeks}
    prices = weekly_price.to_numpy(dtype=float)
    scores = weekly_score.to_numpy(dtype=float)
    outcomes, analogue_scores = [], []
    # Exclude incomplete forward windows; this prevents look-ahead leakage.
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
        return {"low":None,"mid":None,"high":None,"n":len(outcomes),"horizon":horizon_weeks}
    current_score = float(score.dropna().iloc[-1]) if score.notna().any() else np.nan
    arr = np.asarray(outcomes, dtype=float)
    sc = np.asarray(analogue_scores, dtype=float)
    if np.isfinite(current_score):
        mask = np.abs(sc-current_score) <= 12
        if mask.sum() < 25:
            mask = np.abs(sc-current_score) <= 22
        if mask.sum() >= 25:
            arr = arr[mask]
        else:
            arr = arr[np.argsort(np.abs(sc-current_score))[:min(80,len(arr))]]
    if len(arr) < 20:
        return {"low":None,"mid":None,"high":None,"n":len(arr),"horizon":horizon_weeks}
    # Central 30th–70th percentile band: informative without presenting extremes as certainty.
    q30, q50, q70 = np.quantile(arr, [0.30,0.50,0.70])
    return {"low":float(current_price*q30),"mid":float(current_price*q50),
            "high":float(current_price*q70),"n":int(len(arr)),"horizon":horizon_weeks}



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
        headers={"X-Blockmetric-Access":"public","User-Agent":"BTC-Cycle-Terminal/0.4.9"},timeout=20)
    r.raise_for_status()
    payload=r.json(); d=payload.get("data",{})
    clusters=d.get("clusters",{}) if isinstance(d,dict) else {}
    above=clusters.get("above",[]) or []; below=clusters.get("below",[]) or []
    if not above and not below: raise ValueError("Sem clusters de liquidação no snapshot atual.")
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
                      margin=dict(l=12,r=12,t=30,b=12),xaxis_title="Dias em relação ao fundo (0 = fundo)",
                      yaxis_title="Preço indexado (fundo = 100)",hovermode="x unified")
    return fig


# Sidebar controls
st.sidebar.markdown("## ₿ BITCOIN ON-CHAIN")
st.sidebar.caption("Bitcoin on-chain & market-cycle analytics")
range_label = st.sidebar.selectbox("Historical range", ["2 years", "4 years", "8 years", "All available"], index=3)
days = {"2 years": 730, "4 years": 1460, "8 years": 2920, "All available": 6000}
start_date = (date.today() - timedelta(days=days[range_label])).isoformat()
refresh_label = st.sidebar.selectbox("Automatic refresh", ["Off", "Every 15 minutes", "Every 30 minutes"], index=1)
refresh_ms = {"Off": 0, "Every 15 minutes": 15*60*1000, "Every 30 minutes": 30*60*1000}[refresh_label]
if refresh_ms:
    st_autorefresh(interval=refresh_ms, key="btc_dashboard_autorefresh")
if st.sidebar.button("↻ Refresh data", use_container_width=True):
    st.cache_data.clear()
    st.rerun()
st.sidebar.markdown("---")
st.sidebar.caption("Cache: 5 min market data · on-chain series refresh every 6h. Auto refresh updates the dashboard view.")
st.sidebar.caption("All model scores are heuristic historical percentiles, not probabilities.")
st.sidebar.markdown("---")
st.sidebar.markdown("**Data source**")
st.sidebar.caption("Explore21 public API · no key required · CC BY 4.0 · Price: Yahoo Finance BTC-USD · Balanced Price: CoinSentry (direct or derived) · Auto refresh: selectable 15/30 min")

st.title("₿ Bitcoin On-Chain")
st.markdown('<div class="small-muted">Overview · Bottom signals · Top signals · Risk model · Technical cycle · Network</div>',
            unsafe_allow_html=True)

with st.spinner("Fetching Bitcoin history from Explore21…"):
    data, metadata, errors = load_market_data(start_date)
    live_spot, live_source = fetch_live_spot()
    marketcap_info = fetch_btc_marketcap_and_rank()
    balanced_error = None
    try:
        balanced, balanced_source = fetch_balanced_price(start_date, data)
        data = data.join(balanced.rename("balanced_price"), how="left")
        data["balanced_price"] = data["balanced_price"].ffill()
    except Exception as exc:
        balanced_error = str(exc)
        balanced_source = "Indisponível"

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
latest = data.iloc[-1]
last_date = data.index[-1]
bottom, top, risk, components = score_models(data)
cycle_bottom_score, cycle_top_score = expanded_cycle_scores(data, bottom, top)
display_price = live_spot if live_spot is not None else latest.get("price")

b_now = bottom.dropna().iloc[-1] if bottom.notna().any() else np.nan
t_now = top.dropna().iloc[-1] if top.notna().any() else np.nan
r_now = risk.dropna().iloc[-1] if risk.notna().any() else np.nan
risk_name, risk_color = regime(r_now)
risk_action, action_color = regime_action(r_now)

tabs = st.tabs(["Overview", "Market Bottom", "Market Top", "Risk Metric", "Cycle Comparison Bottom", "Cycle Comparison Top", "Support & Resistance", "Technical", "Network & Holders", "Data & Methodology"])

# OVERVIEW
with tabs[0]:
    st.subheader("Market Overview")
    a, b, c, d = st.columns(4)
    a.metric("BTC Price", fmt(display_price, "usd"), help=f"Fonte: {live_source}.")

    # Overview-only color rules: bottom >80 green; top >80 red;
    # Risk Metric follows the five regimes (0–20, 20–40, ... 80–100).
    risk_band_name, risk_band_color = regime(r_now)
    bottom_card_color = "#36b37e" if pd.notna(b_now) and float(b_now) > 80 else "#f8fafc"
    top_card_color = "#dc6666" if pd.notna(t_now) and float(t_now) > 80 else "#f8fafc"

    def overview_score_card(column, label, value, color, sublabel=None):
        value_text = f"{float(value):.1f}/100" if pd.notna(value) else "—"
        extra = f'<div style="font-size:.72rem;color:{color};margin-top:4px;">{sublabel}</div>' if sublabel else ""
        column.markdown(
            f'<div style="background:#121e31;border:1px solid #26364d;border-radius:11px;'
            f'padding:12px 14px;min-height:91px;">'
            f'<div style="font-size:.78rem;color:#9fb0c6;margin-bottom:7px;">{label}</div>'
            f'<div style="font-size:1.55rem;font-weight:700;color:{color};line-height:1.2;">{value_text}</div>'
            f'{extra}</div>',
            unsafe_allow_html=True,
        )

    overview_score_card(b, "Risk Metric", r_now, risk_band_color, risk_band_name)
    overview_score_card(c, "Bottom Score", b_now, bottom_card_color)
    overview_score_card(d, "Top Score", t_now, top_card_color)
    st.markdown(
        f'<div style="background:#121e31;border:1px solid #26364d;border-left:5px solid {risk_color};'
        f'padding:14px 18px;border-radius:12px;margin:10px 0 18px 0;">'
        f'<span style="color:#9fb0c6;font-size:.82rem;">CURRENT RISK METRIC REGIME</span>'
        f'<div style="font-size:1.5rem;font-weight:700;color:{risk_color};">{risk_name} · <span style="color:{action_color};">{risk_action}</span></div>'
        f'<span style="color:#9fb0c6;">Daily data: {last_date.date()} · preço: {live_source} · score {r_now:.1f}/100</span></div>',
        unsafe_allow_html=True,
    )
    st.plotly_chart(line_chart(data.assign(risk=risk, bottom_score=bottom, top_score=top),
                               "price", "Bitcoin Price (USD)", "USD",
                               overlays=[("ma_200w", "200W MA", "#36b37e"), ("balanced_price", "Balanced Price", "#d7a64b")], log_y=True),
                    use_container_width=True, key="btc_plotly_01")
    st.subheader("Cycle scores over time")
    score_frame = pd.DataFrame({"Bottom": bottom, "Top": top, "Risk Metric": risk}).dropna(how="all")
    score_fig = go.Figure()
    score_fig.add_hrect(y0=0, y1=20, fillcolor="#36b37e", opacity=.08, line_width=0)
    score_fig.add_hrect(y0=80, y1=100, fillcolor="#dc6666", opacity=.08, line_width=0)
    for col, color in [("Bottom", "#36b37e"), ("Top", "#e89a52"), ("Risk Metric", "#58a6ff")]:
        if col in score_frame:
            score_fig.add_trace(go.Scatter(x=score_frame.index, y=score_frame[col], name=col,
                                           line=dict(width=2, color=color)))
    score_fig.update_layout(template="plotly_dark", height=320, yaxis=dict(range=[0, 100]),
                            paper_bgcolor="#0b1220", plot_bgcolor="#0b1220",
                            margin=dict(l=12, r=12, t=25, b=12), hovermode="x unified")
    st.plotly_chart(score_fig, use_container_width=True, key="btc_plotly_02")
    st.caption("Scores are independent heuristic gauges. High Bottom Score means bottom-like conditions; high Top/Risk Score means elevated cycle risk.")
    st.subheader("Key on-chain readings")
    cols = st.columns(5)
    quick = [("mvrv", "MVRV", "multiple"), ("mvrv_z", "MVRV Z-Score", "number"),
             ("realized_price", "Realized Price", "usd"), ("balanced_price", "Balanced Price", "usd"),
             ("supply_profit", "Supply in Profit", "percent")]
    for col, (key, label, unit) in zip(cols, quick):
        value = latest.get(key, np.nan)
        col.metric(label, fmt(value, unit))

# BOTTOM
with tabs[1]:
    st.subheader("Market Bottom Signals")
    st.caption("Focus: historically depressed valuation, holder losses and miner stress. A signal is context, not a confirmed bottom.")
    st.metric("Bottom Score", f"{b_now:.0f}/100" if pd.notna(b_now) else "—",
              help="Higher means more of the available indicators are in their own lower historical percentiles.")
    bottom_items = [
        ("mvrv_z", "MVRV Z-Score", "number", "Lower historical readings have often appeared during deep bear-market conditions."),
        ("mvrv", "MVRV Ratio", "multiple", "Below or near 1 indicates market value near/below aggregate realized value."),
        ("puell", "Puell Multiple", "multiple", "Low miner issuance revenue relative to its annual average can reflect miner stress."),
        ("supply_profit", "Supply in Profit", "percent", "Lower values indicate a larger share of supply is underwater."),
        ("realized_price", "Network Realized Price", "usd", "Aggregate cost-basis reference, not a hard floor."),
        ("balanced_price", "Balanced Price", "usd", "Realized Price minus Transferred Price; external BGeometrics series, updated by provider."),
        ("sth_realized_price", "STH Realized Price", "usd", "Short-term holder cost basis; not the LTH cost basis."),
        ("price_vs_200w", "Price / 200W MA", "multiple", "Below 1 means price is under its 200-week average."),
        ("rsi_weekly", "Weekly RSI (14)", "number", "Low weekly RSI can indicate deeply oversold momentum."),
    ]
    grid = st.columns(4)
    for i, (key, label, unit, help_text) in enumerate(bottom_items):
        val = latest.get(key, np.nan)
        state, state_label, state_color = indicator_signal(key, latest, components)
        value_text = fmt(val, unit)
        grid[i % 4].markdown(
            f'<div style="background:#121e31;border:1px solid {state_color};border-left:5px solid {state_color};'
            f'padding:12px 14px;border-radius:11px;min-height:112px;">'
            f'<div style="font-size:.76rem;color:#9fb0c6;margin-bottom:5px;">{label}</div>'
            f'<div style="font-size:1.55rem;font-weight:700;color:#f8fafc;">{value_text}</div>'
            f'<div style="font-size:.72rem;font-weight:700;color:{state_color};margin-top:5px;">{state_label}</div>'
            f'</div>', unsafe_allow_html=True)
        grid[i % 4].caption(help_text)
    st.plotly_chart(line_chart(data, "mvrv_z", "MVRV Z-Score"), use_container_width=True, key="btc_plotly_03")
    st.plotly_chart(line_chart(data, "puell", "Puell Multiple"), use_container_width=True, key="btc_plotly_04")
    st.plotly_chart(line_chart(data, "supply_profit", "Supply in Profit (%)"), use_container_width=True, key="btc_plotly_05")


# TOP
with tabs[2]:
    st.subheader("Market Top Signals")
    st.caption("Focus: elevated valuation, broad unrealized profits and overheated cycle momentum.")
    st.metric("Top Score", f"{t_now:.0f}/100" if pd.notna(t_now) else "—",
              help="Higher means more of the available indicators are in their own upper historical percentiles.")
    top_items = [
        ("mvrv", "MVRV Ratio", "multiple"),
        ("mvrv_z", "MVRV Z-Score", "number"),
        ("supply_profit", "Supply in Profit", "percent"),
        ("puell", "Puell Multiple", "multiple"),
        ("mayer_derived", "Mayer Multiple", "multiple"),
        ("pi_cycle_ratio", "Pi Cycle Top Ratio", "multiple"),
        ("rsi_weekly", "Weekly RSI", "number"),
    ]
    cols = st.columns(4)
    for i, (key, label, unit) in enumerate(top_items):
        state, state_label, state_color = indicator_signal(key, latest, components)
        value_text = fmt(latest.get(key), unit)
        cols[i % 4].markdown(
            f'<div style="background:#121e31;border:1px solid {state_color};border-left:5px solid {state_color};'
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
with tabs[3]:
    st.subheader("BTC Risk Metric")
    st.caption(f"Transparent, reproducible heuristic model. Current regime: {risk_name} · {risk_action}. Not the proprietary Into The Cryptoverse metric.")
    st.metric("Risk Metric Score", f"{r_now:.1f}/100" if pd.notna(r_now) else "—", f"{risk_name} · {risk_action}")
    st.markdown("#### Current component percentiles")
    if not components.empty:
        latest_components = components.dropna(how="all").iloc[-1]
        cols = st.columns(max(1, len(latest_components)))
        for i, (key, value) in enumerate(latest_components.items()):
            cols[i].metric(METRICS.get(key, {}).get("title", DISPLAY_NAMES.get(key, key.replace("_", " ").title())), f"{value:.0f}/100" if pd.notna(value) else "—")
    st.plotly_chart(line_chart(pd.DataFrame({"risk": risk, "bottom": bottom, "top": top}),
                               "risk", "Bottom / Top / Risk Metric", "Score (0–100)",
                               overlays=[("bottom", "Bottom Score", "#36b37e"),
                                         ("top", "Top Score", "#e89a52")]),
                    use_container_width=True, key="btc_plotly_09")
    st.markdown("""
    **Current model design**
    - Inputs: MVRV Z-Score, MVRV, Supply in Profit, Puell Multiple, Mayer Multiple and Price / 200W MA.
    - Each input is converted to an expanding historical percentile (minimum 180 observations).
    - Bottom Score: weighted inverse percentile (higher = more bottom-like).
    - Top Score: weighted percentile (higher = more top-like).
    - Risk Metric: 75% Top Score + 25% inverse Bottom Score.

    Weights before normalization: MVRV Z 25%, MVRV 15%, Supply in Profit 20%,
    Puell 15%, Mayer 10%, Price/200W 15%. Missing inputs are excluded and
    remaining weights are renormalized.
    """)
    st.warning("The score is not a calibrated probability, price target, or buy/sell instruction. Correlated metrics can reinforce the same underlying signal.")

# TECHNICAL
with tabs[7]:
    st.subheader("Technical & Cycle Indicators")
    tech_cols = st.columns(4)
    for col, label, key, unit in [
        (tech_cols[0], "Weekly RSI (14)", "rsi_weekly", "number"),
        (tech_cols[1], "Daily RSI (14)", "rsi_daily", "number"),
        (tech_cols[2], "Pi Cycle Ratio", "pi_cycle_ratio", "multiple"),
        (tech_cols[3], "Price / 200W MA", "price_vs_200w", "multiple"),
    ]:
        col.metric(label, fmt(latest.get(key), unit))
    st.plotly_chart(line_chart(data, "price", "BTC Price & 200W Moving Average", "USD",
                               overlays=[("ma_200w", "200W MA", "#36b37e")], log_y=True),
                    use_container_width=True, key="btc_plotly_10")
    st.plotly_chart(line_chart(data, "rsi_weekly", "Weekly RSI (14)"), use_container_width=True, key="btc_plotly_11")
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
with tabs[8]:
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
              help="Ranking among global assets covered by AssetMarketCap, including companies, metals and cryptocurrencies.")
    st.caption("Bitcoin market cap: CoinGecko. Global rank: AssetMarketCap global leaderboard (all asset classes). Crypto-only rank has been removed.")
    st.markdown("[Open global asset ranking source](https://assetmarketcap.com/)")
    bp_col, rp_col, sth_col = st.columns(3)
    bp_col.metric("Balanced Price", fmt(latest.get("balanced_price"), "usd"))
    rp_col.metric("Network Realized Price", fmt(latest.get("realized_price"), "usd"))
    sth_col.metric("STH Realized Price", fmt(latest.get("sth_realized_price"), "usd"))
    st.caption("Balanced Price is the latest published daily value from CoinSentry, sourced from its own Bitcoin node; history is not backfilled from a single reading.")
    st.markdown("[Balanced Price source & methodology](https://coinsentry.app/indicators/bitcoin-balanced-price)")
    st.plotly_chart(line_chart(data, "realized_price", "Realized Price & STH Realized Price", "USD",
                               overlays=[("sth_realized_price", "STH Realized Price", "#e89a52")]),
                    use_container_width=True, key="btc_plotly_14")
    st.info("Next data additions: LTH supply / HODL waves, SOPR & aSOPR, LTH-SOPR, exchange netflows, hash rate and difficulty. These will be enabled only after matching each series to a documented provider field.")

# DATA & METHODOLOGY
with tabs[9]:
    st.subheader("Data Sources & Methodology")
    st.markdown(f"**Primary source:** [Explore21 public Bitcoin API](https://charts.explore21.com/data)  \n**Attribution:** {ATTRIBUTION}")
    st.markdown("""
    **Refresh behaviour**
    - The sidebar allows automatic reruns every 15 minutes, every 30 minutes, or Off.
    - BTC spot uses a 5-minute Yahoo Finance snapshot when available; the chart history remains daily. BTC market cap and crypto rank use CoinGecko; global-asset rank is sourced from AssetMarketCap when its table is accessible.
    - Market and mapped metric responses are cached for 5 minutes. Balanced Price daily JSON reading is cached for 6 hours because they update daily.
    - Automatic refresh reruns the dashboard; it does not force a refresh of data still inside its cache window. Use Refresh data to clear the cache.

    **Coverage and limitations**
    - Balanced Price is read from CoinSentry's public daily JSON endpoint, which publishes its own full-node-derived reading. It is displayed as a latest daily value; no historical series is fabricated.
    - Explore21's realized-price response includes the network realized price and STH realized price.
    - Weekly RSI, daily RSI, Pi Cycle ratio, Golden Ratio reference lines, Bull Market Support Band and log-linear channel are calculated locally from daily BTC closes.
    - Pi Cycle ratio is 111-day SMA divided by 2 × 350-day SMA. Values near 1 indicate convergence; this is a historical heuristic.
    - Golden Ratio levels are multiples of the 350-day SMA, not a prediction.
    - The log-linear channel is a descriptive regression fitted to the selected time window.
    """)
    if metadata:
        st.markdown("#### Loaded metric endpoints")
        rows = []
        for key, meta in metadata.items():
            rows.append({
                "Metric": METRICS[key]["title"],
                "Endpoint ID": meta["metric_id"],
                "Field": meta["field"],
                "As-of block": meta.get("as_of_block"),
                "Chart": meta.get("chart_url") or "",
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    if errors:
        st.markdown("#### Data warnings")
        for err in errors:
            st.warning(err)
    st.caption(f"Balanced Price source status: {balanced_source}")
    if balanced_error:
        st.warning(f"Balanced Price indisponível: {balanced_error}")
    st.markdown("[Explore21 data licence & FAQ](https://charts.explore21.com/faq) · [BGeometrics API (other metrics)](https://bgeometrics.com/api/) · [Balanced Price methodology](https://coinsentry.app/indicators/bitcoin-balanced-price)")

st.caption(f"Latest loaded date: {last_date.date()} · Refresh: {refresh_label} · {live_source} · {ATTRIBUTION}")




# CYCLE COMPARISON — bottom
with tabs[4]:
    st.subheader("Cycle Comparison Bottom")
    st.caption("Historical cycle overlays and a bottom likelihood proxy aligned to the current composite score.")
    probability, sample_n, current_score = historical_bottom_probability(data, bottom)
    left, right = st.columns(2)
    if probability is None:
        left.metric("Bottom Likelihood (score-aligned)", "N/D")
        right.metric("Risk Metric", f"{r_now:.1f}/100" if pd.notna(r_now) else "N/D")
        st.info("Ainda não há amostras históricas concluídas suficientes para estimar a frequência de eventos comparáveis.")
    else:
        left.metric("Bottom Likelihood (score-aligned)", f"{probability:.1f}%", help="Proxy de likelihood alinhado ao Bottom Composite atual (0–100). Não é uma probabilidade estatística calibrada; as amostras históricas são contexto.")
        right.metric("Risk Metric", f"{r_now:.1f}/100" if pd.notna(r_now) else "N/D", risk_name)
        st.caption(f"Bottom Score atual: {current_score:.1f}/100 · observações históricas próximas do score: {sample_n}.")
    st.plotly_chart(cycle_comparison_figure(data), use_container_width=True, key="btc_plotly_16")
    st.caption("Os ciclos são alinhados pelo respetivo mínimo de referência e o preço é normalizado para 100 nesse dia. 2020 é um mínimo de choque intermédio, não necessariamente um fundo macro do ciclo.")
    st.markdown("#### Estimated future bottom price range")
    bottom_projection = price_projection(data, bottom, "bottom", 26, float(display_price))
    if bottom_projection["low"] is not None:
        p1,p2,p3=st.columns(3)
        p1.metric("Bottom range · lower",fmt(bottom_projection["low"],"usd"))
        p2.metric("Central estimate",fmt(bottom_projection["mid"],"usd"))
        p3.metric("Bottom range · upper",fmt(bottom_projection["high"],"usd"))
        st.caption(f"Estimated horizon: next 6 months · {bottom_projection['n']} historical analogues · central 30th–70th percentile of subsequent 26-week lows, conditioned on similar Bottom Scores.")
    else:
        st.info("Insufficient completed historical analogues to produce a bottom price range.")
    st.warning("A percentagem acompanha o Bottom Composite (0–100); é um indicador de condição do ciclo, não uma probabilidade estatística calibrada nem confirmação de fundo.")

with tabs[5]:
    st.subheader("Cycle Comparison Top")
    st.caption("Compara ciclos de topo e apresenta um likelihood proxy alinhado ao Top Composite atual.")
    probability_top, sample_top, current_top_score = historical_event_probability(data, cycle_top_score, "top")
    left, right = st.columns(2)
    if probability_top is None:
        left.metric("Top Likelihood (score-aligned)", "N/D")
        right.metric("Risk Metric", f"{r_now:.1f}/100" if pd.notna(r_now) else "N/D", risk_name)
        st.info("Histórico concluído insuficiente para calcular uma frequência comparável.")
    else:
        left.metric("Top Likelihood (score-aligned)", f"{probability_top:.1f}%",
                    help="Proxy de likelihood alinhado ao Top Composite atual (0–100). Não é uma probabilidade estatística calibrada; as amostras históricas são contexto.")
        right.metric("Risk Metric", f"{r_now:.1f}/100" if pd.notna(r_now) else "N/D", risk_name)
        st.caption(f"Top composite atual: {current_top_score:.1f}/100 · observações históricas próximas do score: {sample_top}.")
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
    st.warning("A percentagem acompanha o Top Composite (0–100); é um indicador de condição do ciclo, não uma probabilidade estatística calibrada nem confirmação de topo.")

with tabs[6]:
    st.subheader("Support & Resistance Map")
    st.caption("Confluência de estrutura de preço, volume, médias móveis e níveis de custo on-chain. A camada de liquidações é uma referência adicional quando a fonte está disponível.")
    liq_above, liq_below, liq_source = [], [], "Não disponível"
    liq_error = None
    try:
        liq_above, liq_below, liq_source = fetch_liquidation_clusters()
    except Exception as exc:
        liq_error = str(exc)
    supports, resistances = support_resistance_levels(data, liq_above, liq_below)
    current_price = float(data["price"].dropna().iloc[-1])
    c1,c2,c3 = st.columns(3)
    c1.metric("BTC Price",fmt(current_price,"usd"))
    c2.metric("Nearest Support",fmt(supports.iloc[0]["Price"],"usd") if not supports.empty else "N/D")
    c3.metric("Nearest Resistance",fmt(resistances.iloc[0]["Price"],"usd") if not resistances.empty else "N/D")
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
        if supports.empty: st.info("Sem níveis de suporte válidos abaixo do preço atual.")
        else:
            show=supports.copy(); show["Price"]=show["Price"].map(lambda x:f"${x:,.0f}")
            st.dataframe(show,use_container_width=True,hide_index=True)
    with right:
        st.markdown("#### Resistance levels")
        if resistances.empty: st.info("Sem níveis de resistência válidos acima do preço atual.")
        else:
            show=resistances.copy(); show["Price"]=show["Price"].map(lambda x:f"${x:,.0f}")
            st.dataframe(show,use_container_width=True,hide_index=True)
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
        st.info("Ainda não há histórico semanal suficiente para calcular as faixas futuras.")
    st.markdown("#### Method & source coverage")
    st.caption("Weekly structure: 5-week confirmed swing pivots and 2-year weekly volume profile. Macro anchors: 200W SMA, 20W SMA, 21W EMA and on-chain cost-basis levels (Realized Price, STH Realized Price and Balanced Price). Nearby levels are merged into broader zones and ranked by confluence.")
    st.caption(f"Liquidation source: {liq_source}.")
    if liq_error:
        st.warning(f"Liquidation map indisponível: {liq_error}")
    st.warning("These are weekly/monthly liquidity zones for scenario planning, not guaranteed resting orders or a complete exchange liquidation map. The free liquidation feed is partial (tracked DEX positions); use position sizing and independent risk limits.")
