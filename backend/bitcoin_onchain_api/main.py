from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .models import OverviewResponse
from .overview import get_overview
from .sections import SECTIONS, get_section


def create_app() -> FastAPI:
    app = FastAPI(
        title="Bitcoin On-Chain API",
        version="1.0.0",
        description="Local data and analytics API for Bitcoin On-Chain Crystal Ball.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.get("/api/v1/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "app": "bitcoin-onchain"}

    @app.get("/api/v1/overview", response_model=OverviewResponse, tags=["dashboard"])
    def overview(
        range_name: str = Query(default="all", alias="range", pattern="^(2y|4y|8y|all)$"),
        refresh: bool = False,
    ) -> OverviewResponse:
        try:
            return OverviewResponse.model_validate(get_overview(range_name, refresh=refresh))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/sections", tags=["dashboard"])
    def sections() -> dict[str, dict[str, str]]:
        return {key: {"title": value[0], "description": value[1]} for key, value in SECTIONS.items()}

    @app.get("/api/v1/sections/{section}", tags=["dashboard"])
    def section(
        section: str,
        range_name: str = Query(default="all", alias="range", pattern="^(2y|4y|8y|all)$"),
        refresh: bool = False,
    ) -> dict:
        try:
            return get_section(section, range_name, refresh)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")

    return app


app = create_app()
