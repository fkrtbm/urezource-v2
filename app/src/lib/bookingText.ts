import type { Booking } from "./types";

// How long a service takes. The server accepts any length from 15 minutes to 12 hours.
export const LENGTHS: [number, string][] = [
  [30, "30 min"],
  [60, "1 hr"],
  [90, "1.5 hr"],
  [120, "2 hr"],
  [180, "3 hr"],
  [240, "4 hr"],
];

export function durationText(min: number): string {
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  const m = min % 60;
  return m ? `${h} hr ${m} min` : `${h} hr`;
}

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
  const start = new Date(b.start_at);
  if (b.duration_minutes) {
    const end = new Date(start.getTime() + b.duration_minutes * 60000);
    return `${start.toLocaleString()} to ${end.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}`;
  }
  return start.toLocaleString();
}
