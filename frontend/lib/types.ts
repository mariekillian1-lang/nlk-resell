export type Est = {
  resale: number; revenue: number; buy_price: number; ship_in: number; platform_fees: number; ship_out: number;
  packaging: number; social: number; other: number; net: number; capital: number; roi_pct: number | null; margin_pct: number | null;
};
export type Valuation = {
  sold: number; sold_90: number; asking: number; resale: number | null; low: number | null; high: number | null;
  spread: number | null; last_days: number | null; days_to_sell: number | null;
};
export type Opp = {
  id: number; status: string; qualified: boolean; resale: number | null; cost: number | null; fees: number | null; net: number | null;
  net_low: number | null; roi_pct: number | null; margin_pct: number | null; score: number; confidence: string;
  title: string; url: string; image: string | null; price: number; shipping: number | null; condition: string; marketplace: string;
  connector: string; seller: string | null; seller_score: number | null; seller_reviews: number | null; competitors: number | null;
  brand: string | null; ref_brand: string | null; ref_model: string | null; ref_label: string | null; category_label: string | null;
  verified_at: string; first_seen: string;
  analysis: {
    est: Est | null; est_low: Est | null; explanation: string; reasons: string[]; hypotheses: string[]; valuation: Valuation;
    risks: { niveau: string; texte: string }[]; parts: { critere: string; points: number; max: number; detail: string }[];
  };
};
export type OppFull = Opp & {
  item_id: number | null; history: { at: string; price: number }[];
  ref_prices: { kind: string; price: number; source: string; observed_on: string }[];
};
export type Item = {
  id: number; title: string; category: string; category_label: string; source: string; source_url: string | null; status: string;
  committed: number; est_resale: number | null; est_net: number | null; paid_price: number | null; paid_shipping: number | null;
  other_costs: number; refund: number; purchased_on: string | null; tracking_in: string | null; received_state: string | null;
  notes: string | null; sale_platform: string | null; sale_url: string | null; listed_on: string | null; sale_price: number | null;
  sale_shipping: number | null; sale_fees: number | null; ship_out_paid: number | null; packaging_paid: number | null;
  social_charges: number | null; sold_on: string | null; tracking_out: string | null; real_net: number | null; photo_id: number | null;
};
export type Draft = { platform: string; title: string; description: string; price: number | null; keywords: string[]; missing: string[]; engine: string };
export type ItemFull = Item & { next: string[]; events: { at: string; to_status: string }[]; photos: number[]; drafts: Draft[] };
export type Category = { slug: string; label: string; ebay_fee_pct: number; counterfeit_risk: boolean; enabled: boolean };
export type Budget = { cash: number; committed: number; reserve: number; available: number };
export type Point = { day: string; value: number };
export type Verdict = {
  break_even: number | null; goal_price: number | null; goal: number; capital: number; available: number; over_budget: boolean; sold: number;
  verdict: "inconnu" | "incoherent" | "non" | "prudence" | "oui"; est: Est | null; net_low: number | null;
};
export type Product = {
  key: string; label: string; category: string; category_label: string; counterfeit_risk: boolean; group: string;
  proof: { millions: number; by: string; url: string; at: string; note: string } | null;
  sold: { id: number; price: number; own: boolean }[]; resale: number | null; low: number | null; high: number | null; mixed: boolean;
  max_total: number | null; goal: number; links: { sold: string; leboncoin: string; ebay: string };
};
export type Deal = {
  key: string; label: string; resale: number | null; basis: "ventes" | "boutiques" | null; count: number; max_total: number | null; goal: number;
  offers: { title: string; url: string; shop: string; price: number; shipping: number | null; image: string | null; foreign: boolean; over_budget: boolean; net: number | null }[];
  links: Product["links"];
};
export type Dash = {
  setup: { prices: boolean; watches: boolean; alerts: boolean };
  budget: Budget; invested: number; spent: number; revenue: number; overheads: number; realised: number; expected: number; locked: number;
  bought: number; sold: number; in_stock: number; detected: number; pending: number; capital: Point[]; profits: Point[];
  best: { id: number; score: number; net: number; confidence: string; title: string; price: number; image: string | null; marketplace: string }[];
  by_category: { label: string; n: number; value: number }[]; by_source: { label: string; n: number; value: number; avg_net: number }[];
  gap: { avg_net: number | null; avg_est: number | null; avg_gap: number | null };
};
export type Ref = {
  id: number; label: string; brand: string | null; model: string | null; category: string; include: string[]; exclude: string[]; condition: string;
  valuation: Valuation; prices: { id: number; kind: string; price: number; source: string; observed_on: string; item_id: number | null }[];
};
export type Watch = {
  id: number; label: string; connector: string; query: string; params: Record<string, string>; max_price: number | null; interval_s: number;
  enabled: boolean; next_run: string; last_run: string | null; last_status: string | null; last_error: string | null; found: number | null;
  fresh: number | null; min_interval_s: number;
};
export type FieldDef = { name: string; label: string; set: boolean };
