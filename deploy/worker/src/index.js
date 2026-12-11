// Passes the UI's /api/* calls on to the API (on Railway), as nginx does in Docker Compose; the UI's own files are
// served by Cloudflare before this code runs (wrangler.jsonc). Cloudflare Access sits in front of the Worker: its
// Cf-Access-Jwt-Assertion header goes on with the request's other headers, and the API checks it.
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!url.pathname.startsWith("/api/")) return env.ASSETS.fetch(request);
    if (!env.API_ORIGIN) return new Response("API_ORIGIN is not set (wrangler deploy --var API_ORIGIN:...)", { status: 500 });
    const target = new URL(url.pathname.slice("/api".length) + url.search, env.API_ORIGIN);
    // The body and the answer stream through (uploads skip the API; the chat's answers come as server-sent events).
    // Redirects go back to the browser: a video's playback answers with a signed link to the bucket.
    return fetch(new Request(target, request), { redirect: "manual" });
  },
};
