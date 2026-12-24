import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { fetchOverview, fetchSection, type Overview, type SectionSnapshot } from "./api";

const Plot = lazy(() => import("react-plotly.js"));

const ranges = [
  ["2y", "2Y"],
  ["4y", "4Y"],
  ["8y", "8Y"],
  ["all", "All"]
] as const;
const refreshOptions = [[0, "Off"], [15, "15m"], [30, "30m"]] as const;
const navIcons: Record<string, string> = {
  overview: "M2 13V3h10M4 10l2.5-2.5L9 9l4-5",
  bottom: "M3 4v9h10M8 5v6m-3-3 3 3 3-3",
  "bottom-cycle": "M13 7a5 5 0 1 0 0 3M13 7V3m0 4H9",
  top: "M3 12V3h10M8 10V4m-3 3 3-3 3 3",
  "top-cycle": "M3 8a5 5 0 1 0 2-4m-2 0V1m0 3h4",
  risk: "M2 11a6 6 0 0 1 12 0M8 10l3-3M4 13h8",
  "trend-risk": "M2 12h3l2-7 3 9 2-5h2",
  technical: "M2 8h3l2-5 3 10 2-5h2",
  "support-resistance": "M3 13V8m4 5V3m4 10V6m3 7H2",
  network: "M4 4a2 2 0 1 0 0 .1M12 4a2 2 0 1 0 0 .1M8 12a2 2 0 1 0 0 .1M5.5 5.5l1.5 4m3-4-1.5 4M6 4h4",
  forecast: "M2 12h3l2-4 3 2 4-6m-3 0h3v3",
  exit: "M2 8h10m-4-4 4 4-4 4",
};
const navGroups = [
  { label: "Market", links: [["overview", "Overview"], ["bottom", "Bottom signals"], ["bottom-cycle", "Bottom cycle"], ["top", "Top signals"], ["top-cycle", "Top cycle"]] },
  { label: "Risk models", links: [["risk", "On-chain risk"], ["trend-risk", "Price trend risk"]] },
  { label: "Indicators", links: [["technical", "Technical"], ["support-resistance", "Support & resistance"], ["network", "Network & holders"]] },
  { label: "Planning", links: [["forecast", "Cycle forecast"], ["exit", "Exit strategy"]] }
] as const;
type NavigationPage = readonly [key: string, label: string];
const pages: NavigationPage[] = navGroups.flatMap((group) => group.links as readonly NavigationPage[]);

function App() {
  const [range, setRange] = useState("all");
  const [refreshMinutes, setRefreshMinutes] = useState(15);
  const [snapshot, setSnapshot] = useState<Overview | null>(null);
  const [section, setSection] = useState(window.location.hash.slice(1) || "overview");
  const [sectionData, setSectionData] = useState<SectionSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const sectionSnapshots = useRef(new Map<string, SectionSnapshot>());
  const sectionRequests = useRef(new Map<string, Promise<SectionSnapshot>>());
  const handledRefreshRevision = useRef(0);
  const getSectionSnapshot = useCallback((target: string, targetRange: string, refresh = false) => {
    const key = `${target}:${targetRange}`;
    const cached = sectionSnapshots.current.get(key);
    if (!refresh && cached) return Promise.resolve(cached);
    const pending = sectionRequests.current.get(key);
    if (!refresh && pending) return pending;
    const request = fetchSection(target, targetRange, refresh).then((value) => {
      sectionSnapshots.current.delete(key);
      sectionSnapshots.current.set(key, value);
      while (sectionSnapshots.current.size > 12) sectionSnapshots.current.delete(sectionSnapshots.current.keys().next().value!);
      return value;
    }).finally(() => {
      if (sectionRequests.current.get(key) === request) sectionRequests.current.delete(key);
    });
    sectionRequests.current.set(key, request);
    return request;
  }, []);
  const prefetchSection = useCallback((target: string) => {
    if (target === "overview") return;
    void getSectionSnapshot(target, range).catch(() => undefined);
  }, [getSectionSnapshot, range]);
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    try {
      return window.localStorage.getItem("btc-dashboard-theme") === "light" ? "light" : "dark";
    } catch {
      return "dark";
    }
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem("btc-dashboard-theme", theme);
    } catch {
      // Theme switching still works for this page when browser storage is disabled.
    }
  }, [theme]);

  const load = useCallback(async () => {
    if (section !== "overview") return;
    const forceRefresh = revision !== handledRefreshRevision.current;
    handledRefreshRevision.current = revision;
    setLoading(true);
    setError(null);
    try {
      setSnapshot(await fetchOverview(range, forceRefresh));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load market data.");
    } finally {
      setLoading(false);
    }
  }, [range, revision, section]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    const onHashChange = () => setSection(window.location.hash.slice(1) || "overview");
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    if (refreshMinutes === 0) return;
    const timer = window.setInterval(() => setRevision((value) => value + 1), refreshMinutes * 60_000);
    return () => window.clearInterval(timer);
  }, [refreshMinutes]);

  useEffect(() => {
    if (section === "overview") return;
    let active = true;
    const key = `${section}:${range}`;
    const cached = sectionSnapshots.current.get(key);
    setSectionData(cached ?? null);
    setLoading(true);
    setError(null);
    const forceRefresh = revision !== handledRefreshRevision.current;
    handledRefreshRevision.current = revision;
    getSectionSnapshot(section, range, forceRefresh).then((value) => {
      if (active) { setSectionData(value); setError(null); }
    }).catch((reason) => {
      if (active) setError(reason instanceof Error ? reason.message : "Unable to load this section.");
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [getSectionSnapshot, range, revision, section]);

  const chartSeries = snapshot?.series ?? [];
  const riskPosition = snapshot?.scores.risk === null || snapshot?.scores.risk === undefined
    ? 0
    : Math.max(0, Math.min(1, snapshot.scores.risk));
  const bottomPosition = snapshot?.scores.bottom === null || snapshot?.scores.bottom === undefined
    ? 0
    : Math.max(0, Math.min(100, snapshot.scores.bottom));
  const chartPaper = theme === "dark" ? "#121d27" : "#f8faf9";
  const chartInk = theme === "dark" ? "#b8c5ce" : "#586b76";
  const chartGrid = theme === "dark" ? "#2a3945" : "#dce4e5";
  const chart = {
    data: [
      { x: chartSeries.map((row) => row.date), y: chartSeries.map((row) => row.price), name: "BTC / USD", type: "scatter" as const, mode: "lines" as const, line: { color: "#d99645", width: 2.2 } },
      { x: chartSeries.map((row) => row.date), y: chartSeries.map((row) => row.risk), name: "Risk Metric", type: "scatter" as const, mode: "lines" as const, yaxis: "y2" as const, line: { color: "#63a9aa", width: 1.7 } },
    ],
    layout: {
      autosize: true,
      height: 390,
      margin: { l: 56, r: 54, t: 22, b: 42 },
      paper_bgcolor: chartPaper,
      plot_bgcolor: chartPaper,
      font: { family: "Segoe UI Variable, Segoe UI, sans-serif", color: chartInk, size: 12 },
      hovermode: "x unified" as const,
      xaxis: { gridcolor: chartGrid, showline: false, rangeslider: { visible: false } },
      yaxis: { title: { text: "USD" }, gridcolor: chartGrid, tickprefix: "$", separatethousands: true },
      yaxis2: { title: { text: "Risk" }, overlaying: "y", side: "right", range: [0, 1], gridcolor: "transparent" },
      legend: { orientation: "h" as const, x: 0, y: 1.12 },
      showlegend: true,
    },
    config: { responsive: true, displaylogo: false, modeBarButtonsToRemove: ["lasso2d", "select2d"] },
  };

  const activeSection = pages.find(([key]) => key === section);
  const sectionCharts = sectionData?.charts.map((item) => {
    const keys = Object.keys(item.series[0]?.values ?? {});
    const colors = ["#d99645", "#43b889", "#6e9cb8", "#c76366"];
    const dates = item.series.map((point) => point.date);
    const prices = item.series.map((point) => point.values.price ?? null);
    const risks = item.series.map((point) => point.values.risk ?? null);
    const forecastColor = item.title.startsWith("Bottom") ? "#36b37e" : "#dc6666";
    const data = item.kind === "forecast-holdout"
      ? [
          { x: dates, y: item.series.map((point) => point.values["Model probability"]), name: "Predicted probability", type: "scatter" as const, mode: "lines" as const, line: { color: forecastColor, width: 2 } },
          { x: item.series.filter((point) => point.values["Observed outcome"] === 1).map((point) => point.date), y: item.series.filter((point) => point.values["Observed outcome"] === 1).map(() => 1), name: "Realized event", type: "scatter" as const, mode: "markers" as const, marker: { color: forecastColor, size: 7, symbol: "x" as const } },
        ]
      : item.kind === "risk-scatter"
      ? [{
          x: dates, y: prices, name: "BTC Price", type: "scatter" as const, mode: "markers" as const,
          marker: { size: 5, opacity: 0.85, color: risks, colorscale: "Jet" as const, cmin: 0, cmax: 1, colorbar: { title: { text: "Risk" } } },
          hovertemplate: "%{x|%Y-%m-%d}<br>BTC: $%{y:,.0f}<br>Risk: %{marker.color:.3f}<extra></extra>",
        }]
      : keys.map((key, index) => ({
          x: dates, y: item.series.map((point) => point.values[key]),
          name: key === "price" ? "BTC Price" : key === "risk" ? (item.title === "Risk Metric history" ? "Risk Metric" : "Price Trend Risk") : key === "lth_realized_price" ? "LTH Realized Price" : key.replaceAll("_", " "),
          type: "scatter" as const, mode: "lines" as const,
          ...(key === "risk" && item.title !== "Risk Metric history" ? { yaxis: "y2" as const } : {}),
          connectgaps: false,
          line: { color: item.kind === "risk-overlay" ? (key === "price" ? "#e4c45c" : theme === "dark" ? "#f8fafc" : "#1d2733") : colors[index % colors.length], width: 1.8 },
        }));
    const riskBands = [
      ...[5, 4, 3, 2, 1].map((i) => ({ type: "rect" as const, xref: "paper" as const, yref: "y2" as const, x0: 0, x1: 1, y0: (i - 1) * 0.1, y1: i * 0.1, fillcolor: "#36b37e", opacity: 0.2 + (6 - i) * 0.05, line: { width: 0 }, layer: "below" as const })),
      ...[6, 7, 8, 9].map((i) => ({ type: "rect" as const, xref: "paper" as const, yref: "y2" as const, x0: 0, x1: 1, y0: i * 0.1, y1: (i + 1) * 0.1, fillcolor: "#dc6666", opacity: 0.2 + (i - 5) * 0.1, line: { width: 0 }, layer: "below" as const })),
    ];
    const isTrendRiskChart = item.kind === "risk-overlay" || item.kind === "risk-scatter";
    const isRiskHistoryChart = item.title === "Risk Metric history";
    const isForecastChart = item.kind === "forecast-holdout";
    const layout = {
      autosize: true, height: isTrendRiskChart ? 430 : isForecastChart ? 260 : isRiskHistoryChart ? 320 : 350,
      margin: { l: isTrendRiskChart ? 62 : 56, r: isTrendRiskChart ? 70 : 42, t: 12, b: 42 },
      paper_bgcolor: chartPaper, plot_bgcolor: chartPaper, font: { color: chartInk, size: 12 },
      hovermode: item.kind === "risk-overlay" || isForecastChart ? "x unified" as const : "closest" as const,
      xaxis: { gridcolor: chartGrid },
      yaxis: isForecastChart ? { range: [0, 1] as [number, number], tickformat: ".0%", gridcolor: chartGrid } : isRiskHistoryChart ? { title: { text: "Risk Metric (0–1)" }, range: [0, 1] as [number, number], gridcolor: chartGrid } : { title: { text: "BTC price (USD)" }, type: isTrendRiskChart ? "log" as const : "linear" as const, gridcolor: chartGrid, ...(isTrendRiskChart ? {} : { tickprefix: "$", separatethousands: true }) },
      ...(item.kind === "risk-overlay" ? { yaxis2: { title: { text: "Risk (0–1)" }, overlaying: "y" as const, side: "right" as const, range: [0, 1] as [number, number], tick0: 0, dtick: 0.1, gridcolor: "transparent" }, shapes: riskBands } : {}),
      ...(!isTrendRiskChart && !isForecastChart && !isRiskHistoryChart && keys.includes("risk") ? { yaxis2: { title: { text: "Risk · 0 to 1" }, overlaying: "y" as const, side: "right" as const, range: [0, 1] as [number, number], gridcolor: "transparent" } } : {}),
      legend: { orientation: "h" as const, x: 0, y: 1.12 },
    };
    return { title: item.title, data, layout };
  }) ?? [];
  const riskHistoryChart = sectionCharts.find((item) => item.title === "Risk Metric history");
  const lthPriceChart = sectionCharts.find((item) => item.title === "LTH Realized Price vs BTC Spot");
  const renderSectionChart = (item: (typeof sectionCharts)[number], description: string) => <section className="chart-section section-chart" key={item.title}><div className="section-heading"><div><h2>{item.title}</h2><p>{description}</p></div></div><DeferredPlot data={item.data} layout={item.layout} /></section>;

  const sharedSidebar = <aside className="sidebar" aria-label="Dashboard navigation">
    <a className="brand" href="#overview" aria-label="Bitcoin On-Chain home"><span className="brand-mark">₿</span><span className="brand-copy"><strong>Bitcoin</strong><small>On-chain research</small></span></a>
    <nav className="nav-groups" aria-label="Research sections">{navGroups.map((group) => <section className="nav-group" key={group.label}><h2 className="nav-group-label">{group.label}</h2>{group.links.map(([key, label]) => <a key={key} className={`nav-link ${section === key ? "active" : ""}`} href={`#${key}`} aria-current={section === key ? "page" : undefined} onPointerEnter={() => prefetchSection(key)} onFocus={() => prefetchSection(key)}><svg className="nav-icon" viewBox="0 0 16 16" aria-hidden="true"><path d={navIcons[key]} /></svg><span>{label}</span></a>)}</section>)}</nav>
  </aside>;

  if (section !== "overview") return <div className="app-shell">{sharedSidebar}<main className="main-content">
    <header className="page-header"><div><p className="eyebrow">Bitcoin market structure</p><div className="page-title-line"><h1>{sectionData?.title ?? activeSection?.[1] ?? "Research"}</h1>{loading && sectionData && <span className="page-refreshing" role="status">Updating</span>}</div><p className="page-subtitle">{sectionData?.description ?? "Loading section data…"}</p></div>
      <div className="header-actions"><div className="toolbar-group"><span className="toolbar-label">History</span><div className="segmented-control" role="group" aria-label="History range">{ranges.map(([key, label]) => <button key={key} type="button" className={range === key ? "segment active" : "segment"} aria-pressed={range === key} onClick={() => setRange(key)}>{label}</button>)}</div></div><div className="toolbar-group"><span className="toolbar-label">Auto refresh</span><div className="segmented-control" role="group" aria-label="Refresh interval">{refreshOptions.map(([minutes, label]) => <button key={minutes} type="button" className={refreshMinutes === minutes ? "segment active" : "segment"} aria-pressed={refreshMinutes === minutes} onClick={() => setRefreshMinutes(minutes)}>{label}</button>)}</div></div><button className="toolbar-action" type="button" onClick={() => setRevision((value) => value + 1)} disabled={loading} aria-label={loading ? "Updating data" : "Refresh data"}><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M16 7a6.5 6.5 0 0 0-11.2-2L3 7m0-4v4h4M4 13a6.5 6.5 0 0 0 11.2 2L17 13m0 4v-4h-4" /></svg><span>{loading ? "Updating" : "Refresh"}</span></button><button className="toolbar-action theme-action" type="button" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}><svg viewBox="0 0 20 20" aria-hidden="true">{theme === "dark" ? <><circle cx="10" cy="10" r="3" /><path d="M10 2v2m0 12v2M2 10h2m12 0h2M4.3 4.3l1.4 1.4m8.6 8.6 1.4 1.4m0-11.4-1.4 1.4m-8.6 8.6-1.4 1.4" /></> : <path d="M16.5 12.6A7 7 0 0 1 7.4 3.5 7 7 0 1 0 16.5 12.6Z" />}</svg><span>{theme === "dark" ? "Light" : "Dark"}</span></button></div>
    </header>
    {error && <section className="error-panel" role="alert"><strong>Section data unavailable</strong><p>{error}</p><button onClick={() => setRevision((value) => value + 1)}>Try again</button></section>}
    {loading && !sectionData && <div className="loading-state" role="status">Loading market history and calculations…</div>}
    {sectionData && <>
      {section !== "network" && section !== "forecast" && section !== "top-cycle" && section !== "risk" && <div className="section-scoreline"><span>Latest observation <strong>{sectionData.as_of}</strong></span><span>BTC <strong>{sectionData.scores.price ? `$${sectionData.scores.price.toLocaleString(undefined, { maximumFractionDigits: 0 })}` : "—"}</strong></span><span>Risk <strong>{sectionData.scores.risk?.toFixed(3) ?? "—"}</strong></span></div>}
      {section !== "network" && section !== "forecast" && section !== "top-cycle" && section !== "risk" && sectionData.cards.length > 0 && <section className="section-metric-grid">{sectionData.cards.map((card) => <article className="section-metric" key={card.key}><span>{card.name}</span><strong>{card.display}</strong><small className={`signal-${card.signal.toLowerCase()}`}>{card.signal_label}</small></article>)}</section>}
      {sectionData.extra.signal_note && <p className="section-note">{sectionData.extra.signal_note}</p>}
      {section === "risk" && <section className="risk-page-hero" aria-label="Current Risk Metric" style={{ "--risk-accent": sectionData.extra.risk_color ?? "var(--risk)" } as CSSProperties}>
        <div className="risk-hero-reading"><span>Current Risk Metric</span><strong>{sectionData.scores.risk?.toFixed(3) ?? "Unavailable"}</strong><b>{sectionData.extra.risk_label ?? "Insufficient history"} <i aria-hidden="true">·</i> {sectionData.extra.risk_action ?? "HOLD ZONE"}</b></div>
        <p>Transparent heuristic model built from this project’s indicators and weights. It is not the proprietary Into The Cryptoverse indicator.</p>
        <small>Latest observation {sectionData.as_of} · BTC {sectionData.scores.price ? `$${sectionData.scores.price.toLocaleString(undefined, { maximumFractionDigits: 0 })}` : "Unavailable"}</small>
      </section>}
      {section === "risk" && <section className="risk-reference-section" aria-label="Risk Metric price references">
        <div className="risk-reference-heading"><h2>Risk price references</h2><p>Historical cycle levels · 365-day lookback</p></div>
        {sectionData.tables.filter((table) => table.title === "Estimated BTC price ranges by Risk Metric region" || table.title === "Estimated BTC prices at take-profit triggers").map((table) => <DataTableSection table={table} key={table.title} />)}
        <p className="section-note">For each upward crossing, BTC price is measured against the trailing 365-day low. The historical median multiple is applied to today’s trailing 365-day low. N/E means fewer than two independent episodes; no estimate is invented. These are historical analogues, not forecasts or guaranteed targets.</p>
      </section>}
      {section === "trend-risk" && <section className="section-metric-grid"><article className="section-metric"><span>Price Trend Risk · 0–1</span><strong>{sectionData.extra.trend_risk?.toFixed(3) ?? "Unavailable"}</strong><small>Standalone 374-day price model</small></article><article className="section-metric"><span>374-day moving average</span><strong>{sectionData.extra.trend_ma_374 ? `$${sectionData.extra.trend_ma_374.toLocaleString(undefined, { maximumFractionDigits: 0 })}` : "Unavailable"}</strong><small>Full BTC history from Yahoo Finance when available</small></article></section>}
      {section === "network" && <NetworkFacts extra={sectionData.extra} cards={sectionData.cards} spot={sectionData.scores.price} />}
      {section === "risk" && <section className="risk-cost-basis"><div><span>LTH Realized Price</span><strong>{sectionData.cards.find((card) => card.key === "lth_realized_price")?.display ?? "Unavailable"}</strong><small>155-day holder-age threshold</small></div><div><span>BTC vs LTH Cost Basis</span><strong>{typeof sectionData.extra.lth_gap_percent === "number" ? `${sectionData.extra.lth_gap_percent >= 0 ? "+" : ""}${sectionData.extra.lth_gap_percent.toFixed(1)}%` : "Unavailable"}</strong><small>Spot premium or discount to long-term holder cost basis · not guaranteed support</small></div></section>}
      {section === "top-cycle" && <section className="top-cycle-context" aria-label="Top cycle likelihood context">
        <div className="top-cycle-likelihood"><span>Top likelihood · score aligned</span><strong>{sectionData.extra.likelihood_percent === null ? "Unavailable" : `${sectionData.extra.likelihood_percent?.toFixed(1)}%`}</strong><small>Historical context only · not a calibrated probability</small></div>
        <div className="top-cycle-sample"><div><span>Current Top Composite</span><strong>{typeof sectionData.extra.current_score === "number" ? `${sectionData.extra.current_score.toFixed(1)} / 100` : "Unavailable"}</strong></div><div><span>Nearby historical observations</span><strong>{sectionData.extra.sample_count ?? "Unavailable"}</strong></div></div>
      </section>}
      {sectionData.extra.likelihood_percent !== undefined && section !== "top-cycle" && <section className="section-highlight"><span>Historical score-aligned likelihood context</span><strong>{sectionData.extra.likelihood_percent === null ? "Unavailable" : `${sectionData.extra.likelihood_percent.toFixed(1)}%`}</strong><small>{sectionData.extra.sample_count} historical observations · heuristic context, not a calibrated probability</small></section>}
      {section !== "top-cycle" && sectionData.extra.projection && <section className="section-metric-grid scenario-grid">{[["Lower analogue", sectionData.extra.projection.low], ["Median analogue", sectionData.extra.projection.mid], ["Upper analogue", sectionData.extra.projection.high]].map(([label, value]) => <article className="section-metric" key={String(label)}><span>{label}</span><strong>{typeof value === "number" ? `$${value.toLocaleString(undefined, { maximumFractionDigits: 0 })}` : "Unavailable"}</strong><small>{sectionData.extra.projection.n} completed historical analogues · {sectionData.extra.projection.horizon} weeks</small></article>)}</section>}
      {section === "forecast" && <ForecastModelSection forecast={sectionData.extra.forecast_model} />}
      {section === "forecast" && <ProfitTaker risk={sectionData.scores.risk} spot={sectionData.scores.price ?? 0} priceLevels={sectionData.extra.trend_price_levels ?? []} />}
      {section === "exit" && <ExitPlanner spot={sectionData.scores.price ?? 0} />}
      {section === "risk" && riskHistoryChart && renderSectionChart(riskHistoryChart, "Daily on-chain Risk Metric history with low and high regime bands.")}
      {section === "risk" && <DataTableSection table={sectionData.tables.find((table) => table.title.startsWith("Historical cycle backtest"))} />}
      {section === "risk" && lthPriceChart && renderSectionChart(lthPriceChart, "Long-term holder cost basis compared with daily BTC spot.")}
      {section === "risk" && sectionData.extra.local_score_history && <section className="risk-local-history"><h2>Risk Metric history recorded on this device</h2><div className="section-metric-grid"><article className="section-metric"><span>Lowest recorded</span><strong>{sectionData.extra.local_score_history.risk_min?.[0]?.toFixed(3) ?? "Collecting…"}</strong><small>{sectionData.extra.local_score_history.risk_min?.[1] ?? "No saved observations yet"}</small></article><article className="section-metric"><span>Highest recorded</span><strong>{sectionData.extra.local_score_history.risk_max?.[0]?.toFixed(3) ?? "Collecting…"}</strong><small>{sectionData.extra.local_score_history.risk_max?.[1] ?? "No saved observations yet"}</small></article><article className="section-metric"><span>Collection began</span><strong>{sectionData.extra.local_score_history.first_seen ? new Date(sectionData.extra.local_score_history.first_seen).toLocaleDateString() : "—"}</strong><small>Stored locally as the app runs</small></article></div></section>}
      {section === "risk" && <details className="risk-methodology"><summary>Model methodology and current components</summary><ul><li>The baseline Risk Metric combines 75% Top Composite and 25% inverse Bottom Composite, with the existing Fear &amp; Greed overlay.</li><li>A point-in-time fair-value deviation percentile is blended in when sufficient history exists. Each historical fair-value estimate uses only earlier closes.</li><li>NUPL is represented algebraically by MVRV and is not weighted separately. SOPR is not included because no verified historical series is available to this local app.</li></ul><DataTableSection table={sectionData.tables.find((table) => table.title === "Current score components")} /><p>The score is not a calibrated probability, price target, or buy/sell recommendation. Correlated indicators may reinforce the same underlying signal.</p></details>}
      {section !== "risk" && sectionCharts.map((item) => renderSectionChart(item, item.title === "Historical cycle tops" ? "Cycle price paths indexed to each yearly peak; day 0 marks the peak." : item.title.includes("Price Trend Risk") ? "Weekly BTC history with the original Streamlit risk scale and log price axis." : item.title.includes("holdout") ? "Predicted event probability and realized event dates in the chronological holdout." : "Daily observations from the selected history window."))}
      {section === "top-cycle" && sectionData.extra.projection && <section className="top-cycle-range" aria-labelledby="top-cycle-range-title">
        <div className="top-cycle-range-heading"><h2 id="top-cycle-range-title">Forward cycle-top price range</h2><p>12-month scenario based on completed historical cycles</p></div>
        <div className="section-metric-grid scenario-grid">{[["Lower range", sectionData.extra.projection.low], ["Central estimate", sectionData.extra.projection.mid], ["Upper range", sectionData.extra.projection.high]].map(([label, value]) => <article className="section-metric" key={String(label)}><span>{label}</span><strong>{typeof value === "number" ? `$${value.toLocaleString(undefined, { maximumFractionDigits: 0 })}` : "Unavailable"}</strong></article>)}</div>
        <p className="section-note">{sectionData.extra.projection.n} historical analogues · conditioned on similar Top Composite readings. This is a scenario range, not a signal that a cycle top is near.</p>
      </section>}
      {section === "forecast" && <ForecastMethodology />}
      {section !== "risk" && sectionData.tables.map((table) => <DataTableSection table={table} key={table.title} />)}
      {sectionData.warnings.length > 0 && <details className="source-warnings"><summary>{sectionData.warnings.length} data source warning{sectionData.warnings.length === 1 ? "" : "s"}</summary><ul>{sectionData.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul></details>}
    </>}
  </main></div>;

  return (
    <div className="app-shell">
      {sharedSidebar}

      <main className="main-content" id="overview">
        <header className="page-header">
          <div>
            <p className="eyebrow">Bitcoin market structure</p>
            <h1>Market overview</h1>
            <p className="page-subtitle">Price and cycle signals in one place.</p>
          </div>
          <div className="header-actions"><div className="toolbar-group"><span className="toolbar-label">History</span><div className="segmented-control" role="group" aria-label="History range">{ranges.map(([key, label]) => <button key={key} type="button" className={range === key ? "segment active" : "segment"} aria-pressed={range === key} onClick={() => setRange(key)}>{label}</button>)}</div></div><div className="toolbar-group"><span className="toolbar-label">Auto refresh</span><div className="segmented-control" role="group" aria-label="Refresh interval">{refreshOptions.map(([minutes, label]) => <button key={minutes} type="button" className={refreshMinutes === minutes ? "segment active" : "segment"} aria-pressed={refreshMinutes === minutes} onClick={() => setRefreshMinutes(minutes)}>{label}</button>)}</div></div><button className="toolbar-action" type="button" onClick={() => setRevision((value) => value + 1)} disabled={loading} aria-label={loading ? "Updating data" : "Refresh data"}><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M16 7a6.5 6.5 0 0 0-11.2-2L3 7m0-4v4h4M4 13a6.5 6.5 0 0 0 11.2 2L17 13m0 4v-4h-4" /></svg><span>{loading ? "Updating" : "Refresh"}</span></button><button className="toolbar-action theme-action" type="button" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}><svg viewBox="0 0 20 20" aria-hidden="true">{theme === "dark" ? <><circle cx="10" cy="10" r="3" /><path d="M10 2v2m0 12v2M2 10h2m12 0h2M4.3 4.3l1.4 1.4m8.6 8.6 1.4 1.4m0-11.4-1.4 1.4m-8.6 8.6-1.4 1.4" /></> : <path d="M16.5 12.6A7 7 0 0 1 7.4 3.5 7 7 0 1 0 16.5 12.6Z" />}</svg><span>{theme === "dark" ? "Light" : "Dark"}</span></button></div>
        </header>

        {error && <section className="error-panel" role="alert"><strong>{snapshot ? "Refresh failed" : "Market data unavailable"}</strong><p>{snapshot ? `Showing the last successful ${snapshot.range} snapshot. ${error}` : error}</p><button onClick={() => setRevision((value) => value + 1)}>Try again</button></section>}

        {loading && !snapshot && <div className="loading-state" role="status">Loading market history and cycle readings…</div>}

        {snapshot && <>
          <section className="market-strip" aria-label="Latest market readings">
            {snapshot.cards.map((card) => <article className="market-reading" key={card.name}>
              <span className="reading-label">{card.name}</span>
              <strong>{card.display}</strong>
              <span className={card.change_percent === null ? "reading-change muted" : card.change_percent >= 0 ? "reading-change up" : "reading-change down"}>
                {card.change_percent === null ? "Change unavailable" : `${card.change_percent >= 0 ? "+" : ""}${card.change_percent.toFixed(2)}% · ${card.change_label}`}
              </span>
              <span className="reading-source">{card.source}</span>
            </article>)}
          </section>

          <section className="risk-panel" aria-labelledby="risk-regime-title" style={{ "--risk-accent": snapshot.scores.risk_color } as CSSProperties}>
            <div className="risk-panel-main">
              <span id="risk-regime-title">Current Risk Metric Regime</span>
              <strong>{snapshot.scores.risk?.toFixed(3) ?? "—"}</strong>
              <b>{snapshot.scores.risk_label} <i aria-hidden="true">·</i> {snapshot.scores.risk_action}</b>
            </div>
            <div className="risk-panel-meta">
              {snapshot.scores.provisional
                ? <span className="provisional-note">Provisional · {snapshot.scores.component_names.join(", ")} only</span>
                : <span className="score-coverage">{snapshot.scores.component_count}/{snapshot.scores.component_total} indicator series available · {snapshot.scores.component_required} required</span>}
              <span>Market history through {snapshot.latest_market_date}</span>
            </div>
            <div className="risk-scale" role="meter" aria-label="Current Risk Metric" aria-valuemin={0} aria-valuemax={1} aria-valuenow={riskPosition} aria-valuetext={`${snapshot.scores.risk_label}, ${snapshot.scores.risk_action}`}>
              <div className="risk-scale-heading"><span>Cycle risk range</span><span>0 to 1</span></div>
              <div className="risk-scale-axis">
                <div className="risk-scale-bands" aria-hidden="true">
                  <span className="band-very-low" /><span className="band-low" /><span className="band-moderate" /><span className="band-high" /><span className="band-extreme" />
                </div>
                {snapshot.scores.risk !== null && <div className="risk-scale-marker" style={{ left: `clamp(24px, ${riskPosition * 100}%, calc(100% - 24px))` }} aria-hidden="true">
                  <span>{snapshot.scores.risk.toFixed(3)}</span><i />
                </div>}
              </div>
              <div className="risk-scale-regimes" aria-hidden="true"><span>Very low</span><span>Low</span><span>Moderate</span><span>High</span><span>Extreme</span></div>
              <div className="risk-scale-ticks" aria-hidden="true"><span>0.0</span><span>0.2</span><span>0.4</span><span>0.6</span><span>0.8</span><span>1.0</span></div>
            </div>
          </section>

          <section className="cycle-signals" aria-label="Cycle signal balance">
            <div className="cycle-signal-value">
              <span>{snapshot.scores.provisional ? "Bottom signal" : "Bottom composite"}</span>
              <strong>{snapshot.scores.bottom?.toFixed(2) ?? "—"}</strong>
            </div>
            <div className="cycle-signal-balance" role="img" aria-label={`Bottom signal ${snapshot.scores.bottom?.toFixed(2) ?? "unavailable"}; Top signal ${snapshot.scores.top?.toFixed(2) ?? "unavailable"}`}>
              <div style={{ width: `${bottomPosition}%` }} />
            </div>
            <div className="cycle-signal-value align-right">
              <span>{snapshot.scores.provisional ? "Top signal" : "Top composite"}</span>
              <strong>{snapshot.scores.top?.toFixed(2) ?? "—"}</strong>
            </div>
          </section>

          <section className="chart-section" aria-labelledby="history-title">
            <div className="section-heading"><div><h2 id="history-title">BTC history and risk</h2><p>Daily close with the current cycle Risk Metric.</p></div><span className="chart-key"><i /> Historical data</span></div>
            <div className="chart-frame"><Suspense fallback={<div className="chart-loading" role="status">Loading chart…</div>}><Plot data={chart.data} layout={chart.layout} config={chart.config} useResizeHandler style={{ width: "100%", height: "100%" }} /></Suspense></div>
          </section>

          {snapshot.warnings.length > 0 && <details className="source-warnings"><summary>{snapshot.warnings.length} data source warning{snapshot.warnings.length === 1 ? "" : "s"}</summary><ul>{snapshot.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul></details>}
          <footer className="page-footer"><span>Data: Explore21, Yahoo Finance, and linked sources</span><span>Scores are heuristic historical indicators, not probabilities or financial advice.</span></footer>
        </>}
      </main>
    </div>
  );
}

function DeferredPlot({ data, layout }: { data: any; layout: any }) {
  const frame = useRef<HTMLDivElement | null>(null);
  const [nearViewport, setNearViewport] = useState(false);
  useEffect(() => {
    const element = frame.current;
    if (!element || !("IntersectionObserver" in window)) {
      setNearViewport(true);
      return;
    }
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setNearViewport(true);
        observer.disconnect();
      }
    }, { rootMargin: "420px 0px" });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return <div ref={frame} className="chart-frame" style={{ height: layout.height }}>
    {nearViewport ? <Suspense fallback={<div className="chart-loading" role="status">Loading chart…</div>}><Plot data={data} layout={layout} config={{ responsive: true, displaylogo: false, modeBarButtonsToRemove: ["lasso2d", "select2d"] }} useResizeHandler style={{ width: "100%", height: "100%" }} /></Suspense> : <div className="chart-loading">Chart will load as you scroll</div>}
  </div>;
}

function DataTableSection({ table }: { table?: SectionSnapshot["tables"][number] }) {
  if (!table || !table.rows.length) return null;
  const isBacktest = table.title.startsWith("Historical cycle backtest");
  return <section className={isBacktest ? "data-table-section risk-backtest" : "data-table-section"}>
    <h2>{table.title}</h2>
    <div className="table-scroll"><table><thead><tr>{table.columns.map((column) => <th key={column}>{column}</th>)}</tr></thead><tbody>{table.rows.slice(0, 100).map((row, rowIndex) => <tr key={rowIndex}>{table.columns.map((column) => <td key={column}>{typeof row[column] === "number" ? Number(row[column]).toLocaleString(undefined, { maximumFractionDigits: 3 }) : String(row[column] ?? "—")}</td>)}</tr>)}</tbody></table></div>
    {isBacktest && <p className="section-note">2015, 2018 and 2022 are major bear-market lows; 2020 is shown as a separate shock test. Each fair-value estimate uses only closes available before that date. These comparisons are descriptive, not tradable signals.</p>}
  </section>;
}

function ExitPlanner({ spot }: { spot: number }) {
  const [btc, setBtc] = useState(1);
  const [peak, setPeak] = useState(200000);
  const [mode, setMode] = useState("Use Projected");
  const [position, setPosition] = useState("Top");
  const [strategy, setStrategy] = useState("Linear");
  const [display, setDisplay] = useState("%");
  const levels = ["0.5", "0.6", "0.7", "0.8", "0.9", "1.0"];
  const profiles = [["Conservative", 0], ["Moderate", 1], ["Aggressive", 2], ["The Hodler", 3], ["YOLO", 4], ["Sea of Tranquility", 5]] as const;
  const ratios = [[.4,.5,12771.34/50000,14737.73/50000,16914.55/50000],[.5,.6,16914.55/50000,19300.78/50000,21894.38/50000],[.6,.7,21894.38/50000,24693.8/50000,27698.55/50000],[.7,.8,27698.55/50000,30906.07/50000,34315.34/50000],[.8,.9,34315.34/50000,37925.84/50000,41736.04/50000],[.9,1,41736.04/50000,45745.95/50000,1],[1,1,1,NaN,NaN]];
  const referencePeak = mode === "Use Current" ? spot : peak;
  const positionIndex = position === "Beginning" ? 2 : position === "Middle" ? 3 : 4;
  const priceRows = ratios.map(([start, end, a, b, c]) => ({ band: start === end ? "1.0" : `${start.toFixed(1)}-${end.toFixed(1)}`, start: referencePeak * a, middle: referencePeak * b, top: referencePeak * c, selected: referencePeak * [a,b,c][positionIndex - 2] }));
  const allocationRows = profiles.map(([name, first]) => {
    const active = levels.length - first;
    const weights = strategy === "Constant" ? levels.map(() => 1) : strategy === "Exponential" ? levels.map((_, i) => 2 ** i) : levels.map((_, i) => i + 1);
    const total = weights.slice(0, active).reduce((sum, item) => sum + item, 0);
    const shares = levels.map((_, index) => index < first ? null : weights[index-first] / total * 100);
    const values = shares.map((share, index) => share === null ? "—" : display === "%" ? `${share.toFixed(0)}%` : `$${(btc * share / 100 * priceRows[index].selected).toLocaleString(undefined, { maximumFractionDigits: 0 })}`);
    return { name, values, total: display === "%" ? "100%" : `$${shares.reduce<number>((sum, share, i) => sum + (share ?? 0) * btc / 100 * priceRows[i].selected, 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}` };
  });
  return <section className="planner-panel"><div className="section-heading"><div><h2>Staged BTC take-profit planner</h2><p>Set your assumptions. Risk prices use historical trigger references where available.</p></div></div>
    <div className="planner-inputs"><label>BTC amount<input type="number" min="0" step="0.1" value={btc} onChange={(e) => setBtc(Math.max(0, Number(e.target.value)))} /></label><label>Price basis<select value={mode} onChange={(e) => setMode(e.target.value)}><option>Use Projected</option><option>Use Current</option></select></label><label>Projected peak price<input type="number" min="0" step="1000" value={peak} onChange={(e) => setPeak(Math.max(0, Number(e.target.value)))} /></label><label>Risk band position<select value={position} onChange={(e) => setPosition(e.target.value)}><option>Beginning</option><option>Middle</option><option>Top</option></select></label><label>Distribution<select value={strategy} onChange={(e) => setStrategy(e.target.value)}><option>Constant</option><option>Linear</option><option>Exponential</option></select></label><label>Display values<select value={display} onChange={(e) => setDisplay(e.target.value)}><option>%</option><option>$</option></select></label></div>
    <h3>Allocation by risk tolerance</h3><div className="table-scroll"><table><thead><tr><th>Risk tolerance</th>{levels.map((level) => <th key={level}>{level}</th>)}<th>Total</th></tr></thead><tbody>{allocationRows.map((row) => <tr key={row.name}><td>{row.name}</td>{row.values.map((value, i) => <td key={i}>{value}</td>)}<td>{row.total}</td></tr>)}</tbody></table></div>
    <h3>Risk band price references</h3><div className="table-scroll"><table><thead><tr><th>Risk band</th><th className={positionIndex === 2 ? "selected-risk-column" : undefined}>Beginning</th><th className={positionIndex === 3 ? "selected-risk-column" : undefined}>Middle</th><th className={positionIndex === 4 ? "selected-risk-column" : undefined}>Top</th></tr></thead><tbody>{priceRows.map((row) => <tr key={row.band}><td>{row.band}</td>{[row.start,row.middle,row.top].map((value, i) => <td key={i} className={i === positionIndex - 2 ? "selected-risk-column" : undefined}>{Number.isFinite(value) ? `$${value.toLocaleString(undefined,{maximumFractionDigits:0})}` : "—"}</td>)}</tr>)}</tbody></table></div>
    <p className="section-note">Band ratios preserve the original planner reference at a $50,000 projected peak. Allocations normalize within each selected risk tolerance.</p>
  </section>;
}

function ProfitTaker({ risk, spot, priceLevels }: { risk: number | null; spot: number; priceLevels: Array<Record<string, number>> }) {
  const [btc, setBtc] = useState(1);
  const [avg, setAvg] = useState(58000);
  const [peak, setPeak] = useState(200000);
  const [debt, setDebt] = useState(10000);
  const [hold, setHold] = useState(10);
  const [strategy, setStrategy] = useState("Weighted (current)");
  const [lumpTrigger, setLumpTrigger] = useState(.8);
  const levels = [.5,.6,.7,.8,.9,1];
  const weights = levels.map((_, i) => strategy === "Linear (equal)" ? 1 : (i + 1) ** 2);
  const totalWeight = weights.reduce((sum, item) => sum + item, 0);
  const allocations = strategy === "Lump sum" ? levels.map((level) => level === lumpTrigger ? 100 : 0) : strategy === "Weighted (current)" ? [5,15,20,25,20,15] : weights.map((weight) => weight / totalWeight * 100);
  const modelPrice = (level: number) => {
    if (level === 1) return peak;
    const model = priceLevels.find((row) => Math.round(row["Risk Level"] * 100) === Math.round(level * 100))?.["Model-implied BTC Price"];
    return typeof model === "number" && Number.isFinite(model) && model > 0 ? Math.min(model, peak) : null;
  };
  const sellable = btc * (1 - hold / 100);
  const interestDebt = debt * 1.06;
  let cumulativeBtc = 0;
  let cumulativeGross = 0;
  let cumulativeCostBasis = 0;
  let pricesValid = true;
  const rows = levels.map((level, index) => {
    const quantity = sellable * allocations[index] / 100;
    const price = modelPrice(level);
    cumulativeBtc += quantity;
    if (price !== null) cumulativeGross += quantity * price; else pricesValid = false;
    const costBasis = avg > 0 ? quantity * avg : null;
    if (costBasis !== null) cumulativeCostBasis += costBasis;
    const gross = pricesValid ? cumulativeGross : null;
    const debtRepaid = gross === null ? null : Math.min(interestDebt, gross);
    return {
      level, allocation: allocations[index], quantity, price, gross,
      trancheProfit: price !== null && avg > 0 ? quantity * (price - avg) : null,
      profitPercent: price !== null && avg > 0 ? (price / avg - 1) * 100 : null,
      debtRemaining: debtRepaid === null ? null : Math.max(0, interestDebt - debtRepaid),
      cashAfterDebt: gross === null || debtRepaid === null ? null : gross - debtRepaid,
      realizedPnl: gross !== null && avg > 0 ? gross - cumulativeCostBasis : null,
      surplusAfterDebtAndBasis: gross !== null && avg > 0 ? gross - interestDebt - cumulativeCostBasis : null,
      cumulativeBtc, reached: risk !== null && risk >= level,
    };
  });
  const activeRows = rows.filter((row) => row.reached);
  const targetBtc = activeRows.filter((row) => row.reached).reduce((sum, row) => sum + row.quantity, 0);
  const fullGross = pricesValid ? cumulativeGross : null;
  const fullCost = avg > 0 ? cumulativeBtc * avg : null;
  const profitPct = fullGross !== null && fullCost ? (fullGross / fullCost - 1) * 100 : null;
  const validation = btc <= 0 ? "BTC quantity must be greater than zero." : risk === null ? "Current Risk Metric is unavailable; the take-profit ladder cannot be calculated." : spot <= 0 ? "Current BTC spot is unavailable." : peak <= 0 ? "Projected peak must be greater than zero." : peak < spot ? "Projected peak must be at least as high as current BTC spot." : null;
  const money = (value: number | null) => value === null || !Number.isFinite(value) ? "N/E" : `$${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
  const totalDebtRepaid = fullGross === null ? null : Math.min(interestDebt, fullGross);
  const totalCashAfterDebt = totalDebtRepaid === null || fullGross === null ? null : fullGross - totalDebtRepaid;
  const totalCostBasis = avg > 0 ? btc * avg : null;
  const strategies = ["Linear (equal)", "Squared (increasing)", "Weighted (current)", "Lump sum"];
  const strategyHelp: Record<string, string> = { "Linear (equal)": "Split sellable BTC equally across all six triggers.", "Squared (increasing)": "Progressively larger shares with weights 1² through 6².", "Weighted (current)": "Use the existing 5/15/20/25/20/15 split.", "Lump sum": "Assign all sellable BTC to one selected trigger." };
  return <section className="planner-panel profit-taker-panel"><div className="section-heading"><div><h2>Risk Metric · Staged BTC take-profit planner</h2><p>Plan staged BTC sales as the Risk Metric rises. Trigger prices use the separate 374-day Price Trend Risk model.</p></div></div>
    <h3>Sale distribution strategy</h3>
    <div className="strategy-buttons" role="group" aria-label="Sale distribution strategy">{strategies.map((name) => <button key={name} type="button" className={strategy === name ? "strategy-button active" : "strategy-button"} aria-pressed={strategy === name} title={strategyHelp[name]} onClick={() => setStrategy(name)}>{name}</button>)}</div>
    {strategy === "Lump sum" && <label className="lump-trigger">Lump sum Risk Metric trigger<select value={lumpTrigger} onChange={(e) => setLumpTrigger(Number(e.target.value))}>{[.7,.75,.8,.85,.9,1].map((level) => <option key={level} value={level}>{level.toFixed(2)}</option>)}</select></label>}
    <div className="table-scroll strategy-distribution"><table><thead><tr><th>Strategy</th>{levels.map((level) => <th key={level}>Risk {level.toFixed(2)}</th>)}</tr></thead><tbody><tr><td>{strategy}</td>{allocations.map((allocation, i) => <td key={levels[i]}>{allocation.toFixed(1)}%</td>)}</tr></tbody></table></div>
    <p className="planner-caption">Percent of BTC available for sale assigned to each Risk Metric trigger. Allocations sum to 100%.</p>
    <div className="planner-inputs"><label>BTC Quantity<input type="number" min="0" step="0.01" value={btc} onChange={(e) => setBtc(Math.max(0, Number(e.target.value)))} /></label><label>BTC Average Price (USD)<input type="number" min="0" step="100" value={avg} onChange={(e) => setAvg(Math.max(0, Number(e.target.value)))} /></label><label>Projected peak price (USD)<input type="number" min="0" step="1000" value={peak} onChange={(e) => setPeak(Math.max(0, Number(e.target.value)))} /></label><label>Borrowed Cash (USD)<input type="number" min="0" step="100" value={debt} onChange={(e) => setDebt(Math.max(0, Number(e.target.value)))} /></label><label>% of BTC to hold, not sell<input type="number" min="0" max="100" step="1" value={hold} onChange={(e) => setHold(Math.min(100, Math.max(0, Number(e.target.value))))} /></label></div>
    {validation && <p className="section-note" role="alert">{validation}</p>}
    {!validation && <>
      <h3>Position snapshot</h3>
      <section className="section-metric-grid"><article className="section-metric"><span>BTC reserved · never sell</span><strong>{(btc * hold / 100).toFixed(6)} BTC</strong><small>Excluded from every take-profit tranche</small></article><article className="section-metric"><span>BTC available for sale</span><strong>{sellable.toFixed(6)} BTC</strong><small>After the never-sell reserve</small></article><article className="section-metric"><span>Current profit / loss on sellable BTC</span><strong>{avg > 0 ? money((spot - avg) * sellable) : "Enter average price"}</strong><small>{avg > 0 ? `${((spot / avg - 1) * 100).toFixed(2)}% vs average cost` : ""}</small></article></section>
      <h3>Current Risk Metric assessment</h3>
      <p className={activeRows.length ? "forecast-assessment reached" : "forecast-assessment pending"}>{activeRows.length ? `Risk Metric ${risk!.toFixed(3)}: ${activeRows.length} of 6 tranches reached. Cumulative target: ${targetBtc.toFixed(6)} BTC. Proceeds use each tranche’s modeled price.` : `Risk Metric ${risk!.toFixed(3)}: no take-profit tranche reached. The first trigger is ${levels[0].toFixed(2)}; current plan suggests no sale yet.`}</p>
      <h3>Projection after all scheduled sales</h3>
      <section className="section-metric-grid"><article className="section-metric"><span>Total BTC available for sale</span><strong>{cumulativeBtc.toFixed(6)} BTC</strong><small>All scheduled tranches</small></article><article className="section-metric"><span>Total sale proceeds · full strategy</span><strong>{money(fullGross)}</strong><small>Each tranche quantity × its modeled trigger price</small></article><article className="section-metric"><span>Total profit % · full strategy</span><strong>{profitPct === null ? "N/E" : `${profitPct >= 0 ? "+" : ""}${profitPct.toFixed(2)}%`}</strong><small>Sale profit divided by sold BTC cost basis; excludes loan principal</small></article></section>
      <p className="planner-caption">The selected strategy schedules all {cumulativeBtc.toFixed(6)} BTC for sale across its trigger levels. Modeled sale prices are capped at ${peak.toLocaleString()}.</p>
      <details className="forecast-details"><summary>More projection details</summary><section className="section-metric-grid"><article className="section-metric"><span>Cash after debt repayment</span><strong>{money(totalCashAfterDebt)}</strong><small>Full-strategy proceeds less debt repaid after one year at 6% simple interest</small></article><article className="section-metric"><span>Cost basis · total BTC held</span><strong>{avg > 0 ? money(totalCostBasis) : "Enter average price"}</strong><small>Includes reserved BTC and BTC available for sale</small></article><article className="section-metric"><span>Total debt · after one year at 6%</span><strong>{money(interestDebt)}</strong><small>Borrowed cash plus simple interest estimate</small></article></section></details>
      <div className="table-scroll forecast-ladder-table"><table><thead><tr>{["Risk Metric trigger", "Allocation of sellable BTC", "Estimated BTC price at trigger", "BTC sell quantity", "Profit vs average price", "% Profit vs average price", "Cumulative gross proceeds", "Debt remaining", "Cash after debt repayment", "Realized P&L vs cost basis", "Surplus after debt + cost basis", "Status"].map((head) => <th key={head}>{head}</th>)}</tr></thead><tbody>{rows.map((row) => <tr key={row.level}><td>{row.level.toFixed(2)}</td><td>{row.allocation.toFixed(0)}%</td><td>{row.price === null ? "N/E" : money(row.price)}</td><td>{row.quantity.toFixed(6)}</td><td>{money(row.trancheProfit)}</td><td>{row.profitPercent === null ? "N/E" : `${row.profitPercent >= 0 ? "+" : ""}${row.profitPercent.toFixed(2)}%`}</td><td>{money(row.gross)}</td><td>{money(row.debtRemaining)}</td><td>{money(row.cashAfterDebt)}</td><td>{money(row.realizedPnl)}</td><td>{money(row.surplusAfterDebtAndBasis)}</td><td>{row.reached ? "Reached" : "Pending"}</td></tr>)}</tbody></table></div>
      <p className="planner-caption">Risk Metric triggers are priced using corresponding levels from the separate Price Trend Risk model; the 1.00 trigger uses your projected peak. Debt repayment applies sequentially to cumulative proceeds. Interest, fees, taxes, collateral rules and previous sales are not modeled. N/E means the model did not find a supported crossing.</p>
    </>}
    <p className="planner-caption">This model estimates forward outcome risk, not the exact date or price of a cycle bottom or top.</p>
  </section>;
}

function ForecastModelSection({ forecast }: { forecast: Record<string, any> | undefined }) {
  if (!forecast?.available) return <p className="source-warnings">Forecast model is not available yet: {forecast?.reason ?? "insufficient data"}.</p>;
  const models = [["bottom", "Bottom Opportunity Proxy", "Estimated probability BTC reaches at least +30% above the current close within 180 days."], ["top", "Top / Drawdown Risk Proxy", "Estimated probability BTC falls at least 25% below the current close within 180 days."]] as const;
  return <section className="forecast-model-section">
    <p className="forecast-model-intro">A data-driven companion to the existing cycle scores. The model estimates forward outcome risk, not the exact date or price of a cycle bottom or top.</p>
    <section className="forecast-probability-grid">{models.map(([key, label, description]) => {
      const model = forecast[key];
      const probability = model?.available ? model.probability : null;
      const elevated = probability != null && probability >= .6;
      const moderate = probability != null && probability >= .4;
      const signal = key === "bottom" ? (elevated ? "ELEVATED UPSIDE OPPORTUNITY" : moderate ? "MODERATE UPSIDE OPPORTUNITY" : "LOW UPSIDE OPPORTUNITY") : (elevated ? "ELEVATED DRAWDOWN RISK" : moderate ? "MODERATE DRAWDOWN RISK" : "LOW DRAWDOWN RISK");
      const color = key === "bottom" ? (elevated ? "var(--bottom-color)" : moderate ? "var(--risk)" : "var(--muted)") : (elevated ? "var(--top-color)" : moderate ? "var(--risk)" : "var(--muted)");
      return <article className="section-metric forecast-probability" key={key}><span>{label}</span><strong>{probability == null ? "N/A" : `${(probability * 100).toFixed(1)}%`}</strong><b style={{ color }}>{probability == null ? (model?.reason ?? "Not enough events") : `● ${signal}`}</b><small>{description}</small></article>;
    })}</section>
  </section>;
}

function ForecastMethodology() {
  return <section className="forecast-methodology"><h2 className="forecast-subheading">Model design</h2><ul><li><strong>Bottom opportunity target:</strong> BTC reaches at least +30% from the signal-day close within the next 180 days.</li><li><strong>Top / drawdown target:</strong> BTC falls at least 25% from the signal-day close within the next 180 days.</li><li>Inputs: existing on-chain expanding percentiles, Fear &amp; Greed percentile, and point-in-time fair-value deviation percentile when available.</li><li>Method: regularized logistic regression implemented with NumPy; chronological holdout with a 180-day purge to reduce leakage from overlapping forward labels.</li><li>The model retrains from available history when source data changes; the existing Bottom Score, Top Score and Risk Metric remain unchanged.</li></ul><p className="forecast-validation-message warning">Experimental research signal only. Targets are forward price outcomes, not confirmed cycle turning points. AUC and Brier scores describe one historical holdout and do not guarantee future performance. Do not interpret these outputs as investment advice or calibrated certainty.</p></section>;
}

function NetworkFacts({ extra, cards, spot }: { extra: Record<string, any>; cards: SectionSnapshot["cards"]; spot: number | null }) {
  const cap = extra.market_cap ?? {};
  const halving = extra.halving ?? {};
  const sources = extra.network_sources ?? {};
  const cardByKey = new Map(cards.map((card) => [card.key, card]));
  const formatDate = (value: string | null | undefined) => value ? new Date(value).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" }) : "Unavailable";
  const formatMarketCap = (value: unknown) => {
    if (typeof value !== "number") return "Unavailable";
    if (value >= 1e12) return `$${(value / 1e12).toFixed(2)}T`;
    if (value >= 1e9) return `$${(value / 1e9).toFixed(1)}B`;
    return `$${(value / 1e6).toFixed(1)}M`;
  };
  const timingLabel = (days: number | null | undefined, future: string, past: string) => days == null ? "Unavailable" : days >= 0 ? `${future} ${days.toLocaleString()} days` : `${past} ${Math.abs(days).toLocaleString()} days ago`;
  const references = [
    ["ma_200w", "200-Week Moving Average"],
    ["balanced_price", "Balanced Price"],
    ["sth_realized_price", "STH Realized Price"],
    ["lth_realized_price", "LTH Realized Price"],
  ] as const;
  const linkStyle = { color: "var(--risk)", textDecoration: "underline", textUnderlineOffset: 3 };
  return <div className="network-page">
    <h2 className="network-page-title">Network &amp; Holder Behaviour</h2>
    <p className="network-page-intro">Network valuation, holder cost basis and Bitcoin cycle timing references.</p>
    <section className="section-metric-grid network-top-facts">
      <article className="section-metric"><span>Bitcoin Market Cap</span><strong>{formatMarketCap(cap.market_cap)}</strong><small>Source: {cap.market_cap_source ?? "Providers unavailable"}</small></article>
      <article className="section-metric"><span>Global Asset Rank</span><strong>{cap.global_rank ? `#${cap.global_rank}` : "Unavailable"}</strong><small>Among public companies, precious metals, cryptocurrencies and ETFs · {cap.global_rank_source ?? "CompaniesMarketCap"}</small><a style={linkStyle} href="https://companiesmarketcap.com/assets-by-market-cap/" target="_blank" rel="noreferrer">Open global asset ranking source ↗</a></article>
    </section>
    <h2 className="network-section-title">Next Bitcoin Halving &amp; Cycle Timing References</h2>
    {halving.estimated_date ? <>
      <section className="section-metric-grid network-halving-grid">
        <article className="section-metric"><span>Estimated Next Halving</span><strong>{formatDate(halving.estimated_date)}</strong><small>{timingLabel(halving.days_to_halving, "In", "")}</small></article>
        <article className="section-metric"><span>500 Days Before Halving</span><strong>{formatDate(halving.buy_date)}</strong><small>{halving.days_to_buy != null && Math.abs(halving.days_to_buy) <= 30 ? "BUY TIMING REFERENCE" : timingLabel(halving.days_to_buy, "In", "Occurred")}</small></article>
        <article className="section-metric"><span>500 Days After Halving</span><strong>{formatDate(halving.sell_date)}</strong><small>{halving.days_to_sell != null && Math.abs(halving.days_to_sell) <= 30 ? "SELL TIMING REFERENCE" : timingLabel(halving.days_to_sell, "In", "Occurred")}</small></article>
      </section>
      <p className="section-note">Live block height: {typeof halving.height === "number" ? halving.height.toLocaleString() : "Unavailable"} · next halving target: {typeof halving.next_height === "number" ? halving.next_height.toLocaleString() : "Unavailable"} · estimated using the average block interval since block 840,000 ({typeof halving.interval_seconds === "number" ? `${halving.interval_seconds.toFixed(1)} seconds/block` : "provider default"}). The 500-day markers are historical-cycle heuristics, not standalone trading signals. <a style={linkStyle} href="https://blockstream.info/api" target="_blank" rel="noreferrer">Blockstream API ↗</a></p>
    </> : <p className="source-warnings">Next halving estimate unavailable: {halving.error ?? "block-height provider unavailable"}</p>}
    <h2 className="network-section-title">Long-term Price References vs BTC Spot</h2>
    <section className="section-metric-grid network-reference-grid">{references.map(([key, label]) => {
      const card = cardByKey.get(key);
      const premium = card?.value != null && spot != null && spot > 0 ? (card.value / spot - 1) * 100 : null;
      const badgeColor = premium != null && premium > 0 ? "var(--up)" : "var(--down)";
      return <article className="section-metric" key={key}><span>{label}</span><strong>{card?.display ?? "Unavailable"}</strong><small className="reference-delta" style={premium == null ? undefined : { color: badgeColor, background: premium > 0 ? "color-mix(in srgb, var(--up) 13%, transparent)" : "color-mix(in srgb, var(--down) 13%, transparent)" }}>{premium == null ? "Unavailable" : `${premium >= 0 ? "+" : ""}${premium.toFixed(1)}% vs BTC spot`}</small></article>;
    })}</section>
    <p className="network-reference-note">Below BTC spot: red. Above BTC spot: green. Relative-price context, not a standalone buy signal.</p>
    <p className="network-source-links">Balanced Price: CoinSentry · LTH: {sources.lth_realized_price?.provider ?? "source shown when available"}; provider fallback may be a dated weekly UTXO snapshot, not reconstructed daily history. <a style={linkStyle} href="https://coinsentry.app/indicators/bitcoin-balanced-price" target="_blank" rel="noreferrer">Balanced Price source ↗</a> · <a style={linkStyle} href="https://nodewitness.com/en/charts/bitcoin-sth-lth-realized-price-chart/" target="_blank" rel="noreferrer">LTH methodology ↗</a>{sources.lth_realized_price?.url && <> · <a style={linkStyle} href={sources.lth_realized_price.url} target="_blank" rel="noreferrer">Current LTH data source ↗</a></>}</p>
  </div>;
}

export default App;
