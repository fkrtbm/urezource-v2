export const PRO_PRODUCT_ID = "ca.urezource.app.pro.monthly";
export const PRICE_TIERS = [299, 499, 799, 999, 1499];

export type Guide = {
  id: string;
  title: string;
  body?: string;
  preview?: string;
  locked: boolean;
  paid: boolean;
  price_cents: number;
  pro_library?: boolean;
  author_id: string;
  author_name: string;
  co_authors?: { id: string; display_name: string; email?: string }[];
  tags?: string[];
  institution_name?: string | null;
  access?: "free" | "author" | "purchased" | "pro" | null;
  bookmarks?: number;
  purchases?: number;
  status?: string;
};

/** Rough author earnings per sale: the store keeps about 30%, then uRezource keeps 20% (8% for Pro authors). */
export function estimateEarnings(priceCents: number, authorIsPro: boolean): number {
  return Math.round(priceCents * 0.7 * (authorIsPro ? 0.92 : 0.8));
}
