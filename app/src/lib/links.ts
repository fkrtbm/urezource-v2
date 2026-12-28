/** Turns a notification link from the server into a route this app has, or null if there isn't one. */
export function appPath(link?: string | null): string | null {
  if (!link) return null;
  const p = link.replace(/^\/\(app\)/, "").replace(/^\/bookings\//, "/booking/");
  return /^\/(guide|listing|booking|conversation|user|support)\/[^/]+$/.test(p) ? p : null;
}
