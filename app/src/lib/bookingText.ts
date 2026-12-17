import type { Booking } from "./types";

export function statusLabel(b: Booking, asProvider: boolean): string {
  switch (b.status) {
    case "requested": return asProvider ? "New request" : "Waiting for seller";
    case "confirmed": return b.amount_cents > 0 ? (asProvider ? "Waiting for payment" : "Accepted \u00b7 payment due") : "Confirmed";
    case "paid": return "Paid";
    case "awaiting_release": return asProvider ? "Waiting for customer to confirm" : "Please confirm";
    case "releasing": return "Processing payout";
    case "completed": return "Completed";
    case "declined": return "Declined";
    case "cancelled":
    case "cancelling": return "Cancelled";
    case "expired": return "Expired";
    case "refunded": return "Refunded";
    case "disputed": return "Under review";
    default: return b.status;
  }
}

export function whenText(b: Booking): string {
  if (b.listing_type === "rental" && b.start_date) {
    const days = b.rental_days ? ` (${b.rental_days} day${b.rental_days === 1 ? "" : "s"})` : "";
    return `${b.start_date} to ${b.end_date}${days}`;
  }
  return new Date(b.start_at).toLocaleString();
}
