export const money = (n: number | null | undefined) =>
  n == null ? "-" : n >= 1_000_000 ? `$${(n / 1_000_000).toFixed(2)}M` : `$${Math.round(n / 1000).toLocaleString()}K`;

export const pct = (n: number) => `${(n * 100).toFixed(1)}%`;

export const FOCUS: Record<string, string> = {
  cash_flow: "Cash flow",
  tax_savings: "Tax savings",
  appreciation: "Appreciation",
  lifestyle: "Lifestyle",
};

export const SETTING: Record<string, string> = {
  lake_mountain: "Lake / mountain",
  beach_coastal: "Beach / coastal",
  urban_hybrid: "Urban / hybrid",
};

export const RULE: Record<string, string> = {
  over_budget: "Over budget",
  avoided_market: "Avoided market",
  too_few_bedrooms: "Too few bedrooms",
  does_not_pencil: "Doesn't pencil",
  client_passed: "Client passed",
};
