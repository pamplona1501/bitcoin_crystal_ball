# ADR 0001: Separate the local web UI from Python analytics

- **Status:** Proposed
- **Date:** 2026-12-23

## Context

The current app is a 3,762-line Streamlit module. It combines source fetching, caching, analytics, persistence, and rendering. The user wants all existing features retained while moving to a more robust backend and frontend. Version one targets a local single-user app, with a possible hosted deployment later.

## Decision

Use FastAPI for the Python backend and React + TypeScript + Vite for the browser frontend. Keep analytics in Python, expose versioned JSON responses, and retain SQLite for local persistence. Use Plotly.js for interactive charts during migration.

## Rationale

This keeps the existing Python analytics ecosystem and makes the UI independent from Streamlit. A JSON seam lets the backend be deployed separately later. SQLite fits the confirmed local-first deployment and current score-history data. Plotly preserves interactions and chart types while the surrounding UI changes.

## Consequences

- The repository will need separate backend and frontend dependency manifests and a local development launcher.
- Market data and analytics must be separated from request and UI concerns before feature migration.
- The existing score-history database must remain intact until a deliberate migration is implemented.
- The current Streamlit app remains available as a reference during feature parity work.
- Hosting, authentication, and shared-user persistence are out of scope for the first version.

## Revisit when

The backend language changes, browser rendering no longer benefits from Plotly, or multi-user hosting becomes a first-version requirement.
