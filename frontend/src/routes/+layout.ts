// SPA mode: disable SSR for all routes.
// Required because API calls use axios with relative URLs,
// which only resolve in a browser context (not during Node.js SSR).
export const ssr = false;
export const prerender = false;
