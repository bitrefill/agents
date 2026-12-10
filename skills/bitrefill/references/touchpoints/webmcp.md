# Touchpoint: WebMCP (browser on bitrefill.com)

> Internal mechanics — never voiced. Speak / think / title tools in plain shopping language: "sign in with your wallet", "approve the payment", "your code is ready"; never x402 / SIWX / JWT / path / endpoint / WebMCP / JavaScript.

Agent **drives a browser** with `www.bitrefill.com` open (Claude app browser, Claude-for-Chrome, Cursor browser, Playwright / Chrome MCP on the user's machine) and no Bitrefill MCP. The page exposes the [mcp.md](mcp.md) shopping tools as page tools: same names, same inputs, same answers, run as whoever is signed in on that browser. Preferred over clicking through [browse.md](browse.md). Residential IP required, as for browse ([browse.md](browse.md) § Hard requirement).

## Tools

Signed out: `search-products`, `get-product-details`, `buy-products` (needs `email` for the receipt), `get-invoice-by-id`, `update-order` (unseal only). Signed in, also: `get-balances`, `list-invoices`, `submit-prepayment-step`. Tool list follows the session: sign in or out → list again. None while the page is still resolving the session. No tools in the embedded widget or the mobile app.

A failed call answers `{ "error": { "code", "message", "details"? } }` instead of throwing; `invalid_input` lists every bad field in `details`.

## Call the tools

1. **Native** — host lists Bitrefill page tools (Chrome WebMCP, `document.modelContext`): call them like any tool.
2. **JavaScript fallback** — no native WebMCP: evaluate in the page (console, `evaluate`, `javascript` tool). Every call returns a Promise; `await` it.

```js
await window.bitrefill.webmcp.listTools()
// → [{ name, description, inputSchema, annotations }]: read inputSchema before calling
await window.bitrefill.webmcp.callTool('search-products', { query: 'netflix', country: 'US' })
await window.bitrefill.webmcp.callTool('get-product-details', { product_id: '<id from search>' })
```

Unknown name → `{ error: { code: 'unknown_tool' } }`. `window.bitrefill.webmcp` undefined → page not loaded, embedded widget or mobile app: open `https://www.bitrefill.com/` in a top-level tab and retry once, else [browse.md](browse.md).

## Flow

[mcp.md](mcp.md) § Workflow, step for step: search → price → confirm with the user → `buy-products` → pay ([../wallets/payment.md](../wallets/payment.md)) → `get-invoice-by-id` until complete. `buy-products` and `update-order` with `unseal: true` move money or end refundability: confirm first, per [../safeguards.md](../safeguards.md). Signed out: keep `invoice_id` + `invoice_access_token` from `buy-products`; `get-invoice-by-id` and unseal need both.
