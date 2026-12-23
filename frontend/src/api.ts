export type MarketCard = {
  name: string;
  value: number | null;
  display: string;
  change_percent: number | null;
  change_label: string;
  source: string;
};

export type Overview = {
  as_of: string;
  range: string;
  latest_market_date: string;
  cards: MarketCard[];
  scores: {
    bottom: number | null;
    top: number | null;
    risk: number | null;
    risk_label: string;
    risk_action: string;
    risk_color: string;
    components: Record<string, number | null>;
    component_names: string[];
    component_count: number;
    component_total: number;
    component_required: number;
    provisional: boolean;
  };
  series: Array<{
    date: string;
    price: number | null;
    bottom: number | null;
    top: number | null;
    risk: number | null;
  }>;
  sources: Array<{ metric: string; provider: string; field?: string; url?: string }>;
  warnings: string[];
};

export type SectionSnapshot = {
  section: string; title: string; description: string; as_of: string;
  scores: Record<string, number | null>;
  cards: Array<{ key: string; name: string; value: number | null; display: string; signal: string; signal_label: string }>;
  charts: Array<{ title: string; kind?: "risk-overlay" | "risk-scatter" | "forecast-holdout"; series: Array<{ date: string; values: Record<string, number | null> }> }>;
  tables: Array<{ title: string; columns: string[]; rows: Array<Record<string, unknown>> }>;
  extra: Record<string, any>; warnings: string[];
};

export async function fetchSection(section: string, range: string, refresh = false): Promise<SectionSnapshot> {
  const query = new URLSearchParams({ range, refresh: String(refresh) });
  const response = await fetch(`/api/v1/sections/${section}?${query}`, { cache: "no-store" });
  if (!response.ok) {
    let reason = `Request failed (${response.status})`;
    try { reason = (await response.json()).detail ?? reason; } catch { /* use status */ }
    throw new Error(reason);
  }
  return response.json() as Promise<SectionSnapshot>;
}

export async function fetchOverview(range: string, refresh = false): Promise<Overview> {
  const query = new URLSearchParams({ range, refresh: String(refresh) });
  const response = await fetch(`/api/v1/overview?${query}`, { cache: "no-store" });
  if (!response.ok) {
    let reason = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      reason = body.detail ?? reason;
    } catch {
      // Keep the HTTP status when the server does not return JSON.
    }
    throw new Error(reason);
  }
  return response.json() as Promise<Overview>;
}
