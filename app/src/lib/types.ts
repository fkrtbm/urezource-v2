export type User = {
  id: string;
  email: string;
  display_name: string;
  role?: string;
  role_mode?: string;
  verified_school?: boolean;
  contact_verified?: boolean;
  school_email?: string;
  institution_name?: string | null;
  payouts_enabled?: boolean;
  subscription_tier?: string | null;
  subscription_status?: string | null;
};

export type Package = { tier: "basic" | "standard" | "premium"; name: string; price_cents: number; description?: string };

export type Listing = {
  id: string;
  title: string;
  description: string;
  listing_type: "service" | "rental";
  category_slug: string;
  price_cents: number;
  currency: string;
  provider_id: string;
  provider_name: string;
  provider_verified?: boolean;
  provider_pro?: boolean;
  institution_name?: string | null;
  rating_avg?: number;
  rating_count?: number;
  is_boosted?: boolean;
  location?: string | null;
  cancellation_policy?: string | null;
  packages?: Package[];
  questions?: string[];
};

export type Quote = {
  price_cents: number;
  buyer_fee_cents: number;
  protection_cents: number;
  tip_cents: number;
  total_cents: number;
  rental_days: number | null;
};
