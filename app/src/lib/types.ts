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
  subscription_source?: string | null;
  cancel_at_period_end?: boolean;
  bio?: string;
  offer?: string;
  skills?: string[];
  rating_avg?: number;
  rating_count?: number;
};

export type Review = {
  id: string;
  rating: number;
  comment?: string | null;
  reviewer_name: string;
  listing_title?: string;
  created_at: string;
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
  duration_minutes?: number | null;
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

export type BookingStatus =
  | "requested" | "confirmed" | "paid" | "awaiting_release" | "releasing" | "completed"
  | "declined" | "cancelled" | "cancelling" | "expired" | "refunded" | "disputed";

export type Booking = {
  id: string;
  status: BookingStatus;
  listing_id: string;
  listing_title: string;
  listing_type: "service" | "rental";
  provider_id: string;
  provider_name: string;
  customer_id: string;
  customer_name: string;
  amount_cents: number;
  tip_cents: number;
  buyer_fee_cents: number;
  seller_fee_cents: number;
  protection_cents: number;
  total_cents: number;
  net_cents: number;
  start_at: string;
  duration_minutes?: number | null;
  start_date?: string | null;
  end_date?: string | null;
  rental_days?: number | null;
  notes?: string | null;
  cancellation_policy?: string | null;
  pay_by?: string | null;
  release_at?: string | null;
  refunded_cents?: number;
  payout_cents?: number;
};
