from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from threading import Lock
from time import monotonic
from typing import Any

import numpy as np
import pandas as pd

from . import legacy_core as core


_CACHE_TTL_SECONDS = 300
_cache_lock = Lock()
_cached_at = 0.0
_cached_range: str | None = None
_cached_payload: dict[str, Any] | None = None
_cached_context: dict[str, Any] | None = None

RANGE_DAYS = {"2y": 730, "4y": 1460, "8y": 2920, "all": 6000}


def get_overview(range_name: str = "all", refresh: bool = False) -> dict[str, Any]:
    """Return the overview snapshot, keeping provider work off the HTTP event loop."""
    if range_name not in RANGE_DAYS:
        raise ValueError(f"Unsupported range: {range_name}")
    global _cached_at, _cached_range, _cached_payload, _cached_context
    now = monotonic()
    with _cache_lock:
        if (not refresh and _cached_payload is not None and _cached_range == range_name
                and now - _cached_at < _CACHE_TTL_SECONDS):
            return _cached_payload

        start = (date.today() - timedelta(days=RANGE_DAYS[range_name])).isoformat()
        data, metadata, warnings = core.load_market_data(start)
        if data.empty or "price" not in data:
            raise RuntimeError("BTC history is unavailable. Check the source warnings and retry.")

        data = data.dropna(how="all")
        price_history = pd.to_numeric(data["price"], errors="coerce").dropna()
        if price_history.empty:
            raise RuntimeError("BTC price history contained no usable observations. Retry after the source recovers.")
        try:
            balanced, balanced_source = core.fetch_balanced_price(start, data)
            data = data.join(balanced.rename("balanced_price"), how="left")
            data["balanced_price"] = pd.to_numeric(data["balanced_price"], errors="coerce").ffill()
            metadata["balanced_price"] = {
                "metric_id": "CoinSentry · Balanced Price",
                "field": "balanced_price",
                "chart_url": "https://coinsentry.app/indicators/bitcoin-balanced-price",
                "source_note": balanced_source,
            }
        except Exception as exc:
            data["balanced_price"] = np.nan
            warnings.append(f"Balanced Price unavailable from CoinSentry: {exc}")
        try:
            fear_greed = core.fetch_fear_greed_history(start)
            data = data.join(fear_greed, how="left")
            data["fear_greed"] = data["fear_greed"].ffill()
        except Exception as exc:
            data["fear_greed"] = np.nan
            warnings.append(f"Fear & Greed sentiment overlay unavailable: {exc}")

        spot, spot_source = core.fetch_live_spot()
        spot_24h, change_24h = core.fetch_btc_24h_change()
        mstr, mstr_change = core.fetch_yahoo_quote_24h("MSTR")
        dxy, dxy_change = core.fetch_yahoo_quote_24h("DX-Y.NYB", "^DXY")
        mnav, mnav_source = core.fetch_strategy_mnav()
        if spot is None and spot_24h is None:
            warnings.append("Live BTC quote unavailable; showing the latest daily close.")
        if mstr is None:
            warnings.append("MSTR quote unavailable from Yahoo Finance.")
        if dxy is None:
            warnings.append("DXY quote unavailable from Yahoo Finance.")
        if mnav is None:
            warnings.append("Published Strategy mNAV is unavailable from the current source response.")
        if spot is not None and np.isfinite(spot) and spot > 0:
            last_price_date = price_history.index[-1]
            data.loc[last_price_date, "price"] = float(spot)
            if "ma_200d" in data and pd.notna(data.loc[last_price_date, "ma_200d"]):
                data.loc[last_price_date, "mayer_derived"] = float(spot) / float(data.loc[last_price_date, "ma_200d"])
            if "ma_200w" in data and pd.notna(data.loc[last_price_date, "ma_200w"]):
                data.loc[last_price_date, "price_vs_200w"] = float(spot) / float(data.loc[last_price_date, "ma_200w"])
            if "lth_realized_price" in data:
                lth_values = pd.to_numeric(data["lth_realized_price"], errors="coerce").dropna()
                data.loc[last_price_date, "price_vs_lth_realized"] = (
                    float(spot) / float(lth_values.iloc[-1]) if not lth_values.empty else np.nan
                )

        data = core.add_point_in_time_fair_value(data)
        bottom, top, risk, _components = core.score_models(data)
        # Section services share this exact snapshot so pages stay consistent
        # with the overview and do not repeat expensive provider requests.
        _cached_context = {
            "data": data, "bottom": bottom, "top": top, "risk": risk,
            "components": _components, "metadata": metadata,
            "warnings": warnings, "spot": spot, "change_24h": change_24h,
        }
        component_count = int(_components.iloc[-1].notna().sum()) if not _components.empty else 0
        component_total = len(_components.columns)
        component_required = max(2, component_total - 1)
        bottom_now = _last_number(bottom)
        top_now = _last_number(top)
        risk_now = _last_number(risk)
        score_history = core.record_and_read_score_history(bottom_now, top_now, risk_now)
        provisional = component_total == 1 and component_count == 1
        if provisional:
            warnings.append(
                "Only one indicator series has enough history. The displayed scores are provisional and use that indicator alone."
            )
        if bottom_now is None or top_now is None or risk_now is None:
            warnings.append(
                f"Composite scores are unavailable: {component_count} of {component_total} indicator series "
                f"have usable readings; at least {component_required} are required at the latest date."
            )

        latest_date = price_history.index[-1]
        historical_price = float(price_history.iloc[-1])
        current_price = float(spot_24h) if spot_24h is not None and np.isfinite(spot_24h) else (
            float(spot) if spot is not None and np.isfinite(spot) else historical_price
        )
        risk_name, risk_color = core.regime(risk_now)
        risk_action, _ = core.regime_action(risk_now)

        mnav_change: float | None = None
        if mnav is not None and mstr_change is not None and change_24h is not None:
            if np.isfinite(mstr_change) and np.isfinite(change_24h) and (1 + change_24h / 100) > 0:
                mnav_change = ((1 + mstr_change / 100) / (1 + change_24h / 100) - 1) * 100

        series_frame = pd.DataFrame({
            "price": data["price"], "bottom": bottom, "top": top, "risk": risk,
        }).dropna(subset=["price"])
        payload = {
            "as_of": datetime.now(timezone.utc).isoformat(),
            "range": range_name,
            "latest_market_date": pd.Timestamp(latest_date).date().isoformat(),
            "cards": [
                _card("BTC Price", current_price, "usd", change_24h, spot_source or "Historical close"),
                _card("MSTR Price", mstr, "usd", mstr_change, "Yahoo Finance"),
                _card("DXY", dxy, "number", dxy_change, "Yahoo Finance"),
                _card("MSTR mNAV", mnav, "multiple", mnav_change, mnav_source, "Estimated 24h"),
            ],
            "scores": {
                "bottom": bottom_now,
                "top": top_now,
                "risk": risk_now,
                "risk_label": risk_name,
                "risk_action": risk_action,
                "risk_color": risk_color,
                "components": {
                    str(name): _json_number(value)
                    for name, value in _components.iloc[-1].dropna().items()
                } if not _components.empty else {},
                "component_names": [
                    core.DISPLAY_NAMES.get(str(name), str(name))
                    for name in _components.columns
                ],
                "component_count": component_count,
                "component_total": component_total,
                "component_required": 1 if provisional else component_required,
                "provisional": provisional,
            },
            "score_history": score_history,
            "series": [
                {
                    "date": pd.Timestamp(index).date().isoformat(),
                    "price": _json_number(row.price),
                    "bottom": _json_number(row.bottom),
                    "top": _json_number(row.top),
                    "risk": _json_number(row.risk),
                }
                for index, row in series_frame.iterrows()
            ],
            "sources": _source_list(metadata),
            "warnings": warnings,
        }
        _cached_payload = payload
        _cached_range = range_name
        _cached_at = monotonic()
        return payload


def _last_number(series: pd.Series) -> float | None:
    values = pd.to_numeric(series, errors="coerce").dropna()
    return _json_number(values.iloc[-1]) if not values.empty else None


def _json_number(value: Any) -> float | None:
    try:
        number = float(value)
        return number if np.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _card(
    name: str,
    value: Any,
    unit: str,
    change: Any,
    source: str,
    change_label: str = "24h",
) -> dict[str, Any]:
    number = _json_number(value)
    return {
        "name": name,
        "value": number,
        "display": core.fmt(number, unit) if number is not None else "Unavailable",
        "change_percent": _json_number(change),
        "change_label": change_label,
        "source": source,
    }


def _source_list(metadata: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"metric": name, "provider": details.get("metric_id", "Unknown"),
         "field": details.get("field"), "url": details.get("chart_url")}
        for name, details in metadata.items()
    ]
