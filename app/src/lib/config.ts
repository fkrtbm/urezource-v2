export const API_BASE = `${(process.env.EXPO_PUBLIC_BACKEND_URL ?? "http://localhost:8000").replace(/\/$/, "")}/api`;

// Public pages that must exist before store submission.
export const LEGAL = {
  terms: "https://urezource.ca/terms",
  privacy: "https://urezource.ca/privacy",
  support: "mailto:support@urezource.ca",
};
