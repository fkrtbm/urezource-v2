export const money = (cents: number): string => (cents === 0 ? "Free" : `$${(cents / 100).toFixed(cents % 100 === 0 ? 0 : 2)}`);

/** Turns "2027-01-15 14:30" (local time) into an ISO string with the right UTC offset. */
export function localToIso(text: string): string | null {
  const m = text.trim().match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})$/);
  if (!m) return null;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5]));
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

export const isDate = (s: string): boolean => /^\d{4}-\d{2}-\d{2}$/.test(s.trim());
