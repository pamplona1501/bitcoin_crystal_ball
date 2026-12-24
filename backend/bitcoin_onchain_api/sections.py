from __future__ import annotations

from typing import Any
from threading import Lock
from time import monotonic

import numpy as np
import pandas as pd

from . import legacy_core as core
from . import overview


SECTIONS = {
    "bottom": ("Market Bottom", "Valuation, holder cost basis and miner stress signals."),
    "bottom-cycle": ("Cycle Comparison · Bottom", "Historical cycle overlays and score-aligned bottom context."),
    "top": ("Market Top", "Valuation, cycle momentum and trend resistance signals."),
    "top-cycle": ("Cycle Comparison · Top", "Historical cycle tops and score-aligned forward ranges."),
    "risk": ("Risk Metric", "The transparent 0–1 cycle-risk model and its historical price context."),
    "trend-risk": ("Price Trend Risk", "A separate trend model based on distance from the 374-day average."),
    "technical": ("Technical", "Momentum, moving averages and cycle reference levels."),
    "support-resistance": ("Support & Resistance", "Price structure, cost basis and liquidity references."),
    "network": ("Network & Holders", "Network market size, halving timing and holder cost basis."),
    "forecast": ("Cycle Forecast", "Risk-conditioned scenarios and staged take-profit planning."),
    "exit": ("Exit Strategy", "A configurable staged distribution plan across risk bands."),
}

BOTTOM_FIELDS = ["mvrv_z", "mvrv", "puell", "supply_profit", "realized_price", "balanced_price", "sth_realized_price", "ma_200w", "price_vs_200w", "rsi_weekly"]
TOP_FIELDS = ["mvrv", "mvrv_z", "supply_profit", "puell", "mayer_derived", "pi_cycle_ratio", "rsi_weekly"]
FIELD_UNITS = {"price": "usd", "ma_200w": "usd", "realized_price": "usd", "balanced_price": "usd", "sth_realized_price": "usd", "lth_realized_price": "usd", "mvrv": "multiple", "puell": "multiple", "mayer_derived": "multiple", "price_vs_200w": "multiple", "supply_profit": "percent"}
_SECTION_CACHE_TTL_SECONDS = 300
_section_cache_lock = Lock()
_section_cache: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}


def get_section(section: str, range_name: str = "all", refresh: bool = False) -> dict[str, Any]:
    if section not in SECTIONS:
        raise ValueError(f"Unknown section: {section}")
    cache_key = (section, range_name)
    now = monotonic()
    with _section_cache_lock:
        if refresh:
            for key in [key for key in _section_cache if key[1] == range_name]:
                _section_cache.pop(key, None)
        else:
            cached = _section_cache.get(cache_key)
            if cached and now - cached[0] < _SECTION_CACHE_TTL_SECONDS:
                return cached[1]
    overview.get_overview(range_name, refresh=refresh)
    context = overview._cached_context
    if context is None:
        raise RuntimeError("Market snapshot is unavailable; refresh and try again.")
    data: pd.DataFrame = context["data"]
    bottom, top, risk = context["bottom"], context["top"], context["risk"]
    components: pd.DataFrame = context["components"]
    latest = data.iloc[-1]
    bottom_now = _last(bottom)
    top_now = _last(top)
    risk_now = _last(risk)
    price = _last(data["price"])
    title, description = SECTIONS[section]
    fields = _fields_for(section)
    cards = [_field_card(key, latest, components) for key in fields]
    chart_data = data.copy()
    chart_data["bottom"] = bottom
    chart_data["top"] = top
    chart_data["risk"] = risk
    charts = [_chart(chart_data, keys, label) for label, keys in _charts_for(section)]
    charts = [item for item in charts if item["series"]]
    tables: list[dict[str, Any]] = []
    extra: dict[str, Any] = {}

    if section == "bottom":
        extra["score"] = bottom_now
        extra["signal_note"] = "Higher means more available indicators are in their own lower historical percentiles."
    elif section == "top":
        extra["score"] = top_now
        extra["signal_note"] = "Higher means more available indicators are in their own upper historical percentiles."
    elif section == "risk":
        levels = [0.20, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 0.95]
        refs = core.historical_risk_price_reference(data, risk, levels, lookback_days=365, min_episodes=2)
        trigger_map = {round(float(row["Risk Metric trigger"]), 4): row for _, row in refs.iterrows()}
        region_rows = []
        for label, lower, upper in [("Very Low", 0.00, 0.20), ("Low", 0.20, 0.40), ("Moderate", 0.40, 0.60), ("High", 0.60, 0.80), ("Extreme", 0.80, 1.00)]:
            low_row = trigger_map.get(round(lower, 4)) if lower > 0 else None
            high_row = trigger_map.get(round(upper, 4)) if upper < 1 else None
            low_price = low_row.get("Estimated BTC price") if low_row is not None else None
            high_price = high_row.get("Estimated BTC price") if high_row is not None else None
            low_price = float(low_price) if low_price is not None and pd.notna(low_price) else None
            high_price = float(high_price) if high_price is not None and pd.notna(high_price) else None
            if low_price is not None and high_price is not None:
                estimate = f"${min(low_price, high_price):,.0f} – ${max(low_price, high_price):,.0f}"
            elif low_price is None and high_price is not None:
                estimate = f"Below ${high_price:,.0f}"
            elif low_price is not None and high_price is None:
                estimate = f"Above ${low_price:,.0f}"
            else:
                estimate = "N/E · insufficient historical episodes"
            region_rows.append({"Risk region": label, "Risk Metric band": f"{lower:.2f}–{upper:.2f}", "Estimated BTC price range": estimate})
        tables.append(_table("Estimated BTC price ranges by Risk Metric region", pd.DataFrame(region_rows)))
        trigger_view = refs[refs["Risk Metric trigger"].isin([0.50, 0.60, 0.70, 0.80, 0.90, 0.95])].copy()
        if not trigger_view.empty:
            trigger_view["Risk Metric trigger"] = trigger_view["Risk Metric trigger"].map(lambda value: f"{float(value):.2f}")
            trigger_view["Estimated BTC price"] = trigger_view["Estimated BTC price"].map(lambda value: "N/E" if pd.isna(value) else f"${float(value):,.0f}")
        tables.append(_table("Estimated BTC prices at take-profit triggers", trigger_view))
        if not components.empty:
            component_rows = [{"Indicator": core.DISPLAY_NAMES.get(str(key), str(key)), "Historical percentile": _json(value)} for key, value in components.iloc[-1].items()]
            tables.append(_table("Current score components", pd.DataFrame(component_rows)))
        backtest = core.historical_cycle_risk_backtest(data, core._risk_metric_baseline(bottom, top, data), risk)
        tables.append(_table("Historical cycle backtest · point-in-time comparison", backtest))
        risk_label, risk_color = core.regime(risk_now)
        risk_action, _ = core.regime_action(risk_now)
        lth_price = _last(data["lth_realized_price"]) if "lth_realized_price" in data else None
        lth_gap = ((price / lth_price) - 1) * 100 if price is not None and lth_price is not None and lth_price > 0 else None
        extra.update(risk_label=risk_label, risk_action=risk_action, risk_color=risk_color, lth_gap_percent=_json(lth_gap))
        extra["local_score_history"] = _jsonable(core.record_and_read_score_history(bottom_now, top_now, risk_now))
        charts.append(_chart(data, ["lth_realized_price", "price"], "LTH Realized Price vs BTC Spot"))
    elif section == "bottom-cycle":
        probability, n, score = core.historical_bottom_probability(data, bottom)
        projection = core.price_projection(data, bottom, "bottom", 52, price or np.nan)
        extra.update(likelihood_percent=probability, sample_count=n, current_score=score, projection=projection)
        charts.append(_chart(data, ["price"], "Normalized historical cycle overlays"))
        charts[-1] = _figure_chart(core.cycle_comparison_figure(data), "Normalized historical cycle overlays")
        tables.append(_table("Forward liquidity ranges", core.forward_liquidity_ranges(data, price or 0)))
    elif section == "top-cycle":
        probability, n, score = core.historical_event_probability(data, core.expanded_cycle_scores(data, bottom, top)[1], "top")
        projection = core.price_projection(data, core.expanded_cycle_scores(data, bottom, top)[1], "top", 52, price or np.nan)
        extra.update(likelihood_percent=probability, sample_count=n, current_score=score, projection=projection)
        charts.append(_figure_chart(core.cycle_top_comparison_figure(data), "Historical cycle tops"))
    elif section == "trend-risk":
        try:
            trend_source = core.fetch_yahoo_ohlcv("2010-01-01")
        except Exception as exc:
            trend_source = data[["price"]].copy()
            context["warnings"].append(f"Full Yahoo BTC history unavailable for Price Trend Risk: {exc}")
        trend, levels = core.calculate_price_trend_risk(trend_source, price)
        extra["trend_risk"] = _json(_last(trend["risk"])) if "risk" in trend else None
        extra["trend_ma_374"] = _json(_last(trend["ma_374"])) if "ma_374" in trend else None
        # Match the Streamlit view: use the whole history for normalization,
        # omit its first 1,001 observations from the charts, then sample weekly.
        trend_plot = trend.iloc[1001:].copy()
        if trend_plot.empty:
            trend_plot = trend.copy()
        weekly = trend_plot.resample("W-SUN").last().dropna(subset=["price", "risk"])
        trend_points = [
            {"date": index.date().isoformat(), "values": {"price": _json(row["price"]), "risk": _json(row["risk"])}}
            for index, row in weekly.iterrows()
        ]
        charts = [
            {"title": "BTC Price and Price Trend Risk", "kind": "risk-overlay", "series": trend_points},
            {"title": "BTC Price Colored by Price Trend Risk", "kind": "risk-scatter", "series": trend_points},
        ]
        tables.append(_table("Model-implied BTC prices by risk level", levels))
    elif section == "support-resistance":
        above, below, source = core.fetch_liquidation_clusters()
        supports, resistances = core.support_resistance_levels(data, above, below)
        tables.extend([_table("Support levels", supports), _table("Resistance levels", resistances)])
        extra["liquidity_source"] = source
        tables.append(_table("Forward liquidity ranges", core.forward_liquidity_ranges(data, price or 0)))
    elif section == "network":
        extra["market_cap"] = core.fetch_btc_marketcap_and_rank()
        extra["halving"] = _jsonable(core.fetch_next_halving_info())
        metadata = context.get("metadata", {})
        extra["network_sources"] = {
            key: {"provider": source.get("metric_id"), "url": source.get("chart_url"), "note": source.get("source_note")}
            for key in ("balanced_price", "lth_realized_price", "realized_price", "sth_realized_price")
            if isinstance((source := metadata.get(key)), dict)
        }
    elif section == "forecast":
        forecast_model = core.cycle_forecast_model(data, components, horizon_days=180)
        extra["forecast_model"] = _jsonable(forecast_model)
        for key in ("bottom", "top"):
            chart_model = forecast_model.get(key, {})
            if chart_model.get("available"):
                dates = chart_model.get("holdout_dates", [])
                actual = chart_model.get("holdout_actual", [])
                predicted = chart_model.get("holdout_probability", [])
                charts.append({"title": f"{key.title()} forecast · chronological holdout", "kind": "forecast-holdout", "series": [
                    {"date": str(day), "values": {"Observed outcome": _json(actual[i]), "Model probability": _json(predicted[i])}}
                    for i, day in enumerate(dates) if i < len(actual) and i < len(predicted)
                ]})
        try:
            trend_source = core.fetch_yahoo_ohlcv("2010-01-01")
            _, trend_levels = core.calculate_price_trend_risk(trend_source, price)
            extra["trend_price_levels"] = _jsonable(trend_levels.to_dict(orient="records"))
        except Exception as exc:
            extra["trend_price_levels"] = []
            context["warnings"].append(f"Price Trend Risk trigger prices unavailable for take-profit planner: {exc}")
    elif section == "exit":
        levels = core.historical_risk_price_reference(data, risk, [.5, .6, .7, .8, .9, 1.0])
        tables.append(_table("Risk-band price references", levels))

    payload = {"section": section, "title": title, "description": description, "as_of": str(data.index[-1].date()),
            "scores": {"bottom": _json(bottom_now), "top": _json(top_now), "risk": _json(risk_now), "price": _json(price)},
            "cards": cards, "charts": charts, "tables": [t for t in tables if t["rows"]], "extra": extra,
            "warnings": context["warnings"]}
    with _section_cache_lock:
        _section_cache[cache_key] = (monotonic(), payload)
    return payload


def _fields_for(section: str) -> list[str]:
    return {"bottom": BOTTOM_FIELDS, "top": TOP_FIELDS, "technical": ["rsi_daily", "rsi_weekly", "slow_stoch_k", "slow_stoch_d", "pi_cycle_ratio", "price_vs_200w"],
            "network": ["realized_price", "sth_realized_price", "lth_realized_price", "balanced_price", "ma_200w"],
            "support-resistance": ["price", "realized_price", "balanced_price", "ma_200w"], "risk": ["lth_realized_price"]}.get(section, ["price"])


def _charts_for(section: str) -> list[tuple[str, list[str]]]:
    return {"bottom": [("MVRV Z-Score", ["mvrv_z"]), ("Puell Multiple", ["puell"]), ("Supply in Profit", ["supply_profit"])],
            "top": [("MVRV Ratio", ["mvrv"]), ("Mayer Multiple", ["mayer_derived"]), ("Pi Cycle Ratio", ["pi_cycle_ratio"]), ("Bull Market Support Band", ["price", "bmsb_lower", "bmsb_upper"])],
            "risk": [("Risk Metric history", ["risk"])], "trend-risk": [("Price trend", ["price"])],
            "technical": [("Price and 200-week average", ["price", "ma_200w"]), ("Weekly RSI and Slow Stochastic", ["rsi_weekly", "slow_stoch_k", "slow_stoch_d"]), ("Daily RSI", ["rsi_daily"]), ("Pi Cycle Ratio", ["pi_cycle_ratio"]), ("Golden Ratio Multiplier references", ["price", "ma_350d", "golden_1_6x", "golden_2_4x", "golden_3_6x"]), ("Descriptive log-linear channel", ["price", "log_band_lower", "log_band_mid", "log_band_upper"])],
            "network": [("Realized Price & STH Realized Price", ["realized_price", "sth_realized_price"])],
            "support-resistance": [("BTC history", ["price", "ma_200w", "realized_price"])],
            "forecast": [], "exit": []}.get(section, [("BTC cycle history", ["price", "bottom", "top", "risk"])])


def _chart(data: pd.DataFrame, keys: list[str], title: str) -> dict[str, Any]:
    rows = []
    keep = [key for key in keys if key in data.columns]
    if not keep:
        return {"title": title, "series": []}
    for index, row in data[keep].iloc[::max(1, len(data) // 1200)].iterrows():
        values = {key: _json(row[key]) for key in keep}
        if any(value is not None for value in values.values()):
            rows.append({"date": index.date().isoformat(), "values": values})
    return {"title": title, "series": rows}


def _figure_chart(figure: Any, title: str) -> dict[str, Any]:
    traces = []
    numeric_x = True
    for trace in figure.data:
        x = getattr(trace, "x", None)
        if x is not None and any(not isinstance(value, (int, float, np.integer, np.floating)) for value in x):
            numeric_x = False
            break
    for trace in figure.data:
        x, y = getattr(trace, "x", None), getattr(trace, "y", None)
        if x is None or y is None: continue
        points = []
        for date_value, value in zip(x, y):
            try: date_text = f"{float(date_value):g}" if numeric_x else pd.Timestamp(date_value).date().isoformat()
            except Exception: continue
            points.append({"date": date_text, "values": {str(trace.name or "Series"): _json(value)}})
        traces.append((str(trace.name or "Series"), points))
    dates = {point["date"] for _, series in traces for point in series}
    dates = sorted(dates, key=(lambda value: float(value)) if numeric_x else None)
    values = []
    for date_text in dates:
        row: dict[str, Any] = {"date": date_text, "values": {}}
        for name, series in traces:
            point = next((p for p in series if p["date"] == date_text), None)
            row["values"][name] = point["values"][name] if point else None
        values.append(row)
    return {"title": title, "series": values}


def _field_card(key: str, latest: pd.Series, components: pd.DataFrame) -> dict[str, Any]:
    value = _json(latest.get(key))
    signal, label, _ = core.indicator_signal(key, latest, components)
    return {"key": key, "name": core.DISPLAY_NAMES.get(key, key.replace("_", " ").title()), "value": value,
            "display": core.fmt(value, FIELD_UNITS.get(key, "number")) if value is not None else "Unavailable",
            "signal": signal, "signal_label": label}


def _table(title: str, frame: pd.DataFrame) -> dict[str, Any]:
    if frame is None or frame.empty:
        return {"title": title, "columns": [], "rows": []}
    safe = frame.replace({np.nan: None, np.inf: None, -np.inf: None})
    return {"title": title, "columns": [str(c) for c in safe.columns], "rows": _jsonable(safe.to_dict(orient="records"))}


def _last(series: pd.Series) -> float | None:
    values = pd.to_numeric(series, errors="coerce").dropna()
    return _json(values.iloc[-1]) if not values.empty else None


def _json(value: Any) -> float | None:
    try:
        number = float(value)
        return number if np.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict): return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [_jsonable(v) for v in value]
    if isinstance(value, (np.integer,)): return int(value)
    if isinstance(value, np.bool_): return bool(value)
    if isinstance(value, (np.floating, float)): return _json(value)
    if isinstance(value, (pd.Timestamp,)): return value.isoformat()
    if pd.isna(value) if not isinstance(value, (str, bool)) else False: return None
    return value
