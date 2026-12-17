/**
 * Resolves the FastAPI backend base URL.
 *
 * The app always talks to the same-origin `/api` prefix, exactly like running it
 * from the VS Code terminal:
 * - `vite.config.js` proxies `/api` to the local FastAPI server in development,
 *   nginx/IIS do the same for a company host deployment;
 * - Vercel proxies `/api` to the Render backend through `vercel.json`.
 *
 * Set VITE_API_URL to an absolute `https://…` URL only to bypass those proxies
 * (for example when a hosting provider cannot forward requests).
 */
const configured = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '');

const BASE_URL = /^https?:\/\//i.test(configured) ? configured : '/api';

export default BASE_URL;
