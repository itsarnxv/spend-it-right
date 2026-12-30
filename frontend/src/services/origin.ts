// Empty means Vite's same-origin API proxy during local development.
export const apiOrigin = (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/+$/, "");
