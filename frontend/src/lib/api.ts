// Server-side API client. The browser never talks to FastAPI directly:
// pages are server components and feedback goes through a server action.

export const API_URL = process.env.API_URL ?? "http://localhost:8000";

export type ClientListItem = {
  id: string;
  name: string;
  main_focus: string;
  budget: number;
  budget_flexibility: string;
  market_preferences: string[];
  summary: string;
  recommended_count: number;
  excluded_count: number;
  top_deal: { deal_id: string; market: string; score: number } | null;
  needs_attention: boolean;
};

export type Signal = {
  kind: string;
  label: string;
  source: string;
  quote: string;
  value: unknown;
  strength: number;
  deal_id: string | null;
  extractor: string;
};

export type Numbers = {
  cash_needed: number;
  setup_cost: number;
  debt_service: number;
  cash_flow: { low: number; mid: number; high: number };
  coc: { low: number; mid: number; high: number };
};

export type Recommendation = {
  rank: number;
  deal_id: string;
  score: number;
  address: string;
  city: string;
  state: string;
  market: string | null;
  setting: string | null;
  price: number;
  bedrooms: number | null;
  baths: number | null;
  bedrooms_note: string | null;
  data_flags?: string[];
  numbers: Numbers;
  est_year1_tax_savings: number | null;
  highlights: string[];
  analyst_notes: string | null;
  explanation: string;
  reasons: { points: number; text: string }[];
  client_reaction: "up" | "down" | null;
  other_plans: string[];
  alternatives?: { deal_id: string; score: number; cash_needed: number; coc: Numbers["coc"] }[];
};

export type Excluded = {
  deal_id: string;
  market: string | null;
  city: string;
  state: string;
  numbers: Numbers;
  rules: { rule: string; detail: string }[];
};

export type MarketSuggestion = {
  market_id: string;
  market: string;
  state: string;
  setting: string;
  typical_traveler: string;
  score: number;
  fitting_deals: string[];
  reasons: string[];
};

export type RecommendationsResponse = {
  client_id: string;
  focus: string;
  focus_label: string;
  limits: { cash_limit: number; comfort_max: number | null; min_bedrooms: number };
  preferred_markets: string[];
  recommendations: Recommendation[];
  excluded: Excluded[];
  signals: Signal[];
  market_suggestions: MarketSuggestion[];
  notes: string[];
  action_items: string[];
  counts: { recommended: number; excluded: number; total_deals: number };
  llm?: {
    status: "off" | "cached" | "live" | "not_run" | "error";
    provider?: string;
    model?: string;
    message?: string;
    input_tokens?: number;
    output_tokens?: number;
    cost_usd?: number;
    llm_signals?: number;
    added_by_llm?: number;
  };
};

export type ClientDetail = {
  profile: Record<string, unknown> & { id: string; name: string; notes: string; wow_factors: string[] };
  summary: string;
  feedback: { id?: number; deal_id: string; reaction: "up" | "down"; comment: string; created_at: string; deal_city?: string; deal_state?: string }[];
  call_summaries: { call_date: string; summary: string }[];
  signals: Signal[];
  unmatched_preferences: string[];
};

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`API ${path} failed: ${res.status}`);
  return res.json() as Promise<T>;
}

export const api = {
  clients: () => get<ClientListItem[]>("/clients"),
  client: (id: string) => get<ClientDetail>(`/clients/${id}`),
  recommendations: (id: string) => get<RecommendationsResponse>(`/clients/${id}/recommendations`),
};
