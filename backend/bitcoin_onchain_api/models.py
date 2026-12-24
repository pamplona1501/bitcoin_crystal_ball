from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class MarketCard(BaseModel):
    name: str
    value: float | None
    display: str
    change_percent: float | None
    change_label: str
    source: str


class ScoreSummary(BaseModel):
    bottom: float | None
    top: float | None
    risk: float | None
    risk_label: str
    risk_action: str
    risk_color: str
    components: dict[str, float | None]
    component_names: list[str]
    component_count: int
    component_total: int
    component_required: int
    provisional: bool


class SeriesPoint(BaseModel):
    date: str
    price: float | None
    bottom: float | None
    top: float | None
    risk: float | None


class DataSource(BaseModel):
    metric: str
    provider: str
    field: str | None = None
    url: str | None = None


class OverviewResponse(BaseModel):
    as_of: str
    range: str
    latest_market_date: str
    cards: list[MarketCard]
    scores: ScoreSummary
    series: list[SeriesPoint]
    sources: list[DataSource]
    warnings: list[str]
    score_history: dict[str, Any]
