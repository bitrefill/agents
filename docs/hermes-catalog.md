# Hermes plugin catalog

The Hermes Marketplace lists a plugin after a maintainer merges one file, `plugin-catalog/bitrefill.yaml`, into [`NousResearch/hermes-agent`](https://github.com/NousResearch/hermes-agent). The admission rules are in that repository's `plugin-catalog/README.md`, and the submission guide is `website/docs/developer-guide/plugins/catalog-submission.md`. Every update is a new PR that moves `sha`, and reviewers read the commits between the old and new pins.

## Before opening the PR

1. Merge the release commit here and copy its full 40-character sha into the entry below. Keep that commit reachable, because a weekly job delists entries whose pinned commit disappears.
2. Check that the `hermes` job in `.github/workflows/check.yml` passed on that commit. It runs the catalog's `hermes plugins validate` at the Hermes release it pins. The `caution` findings it lists are explained in the disclosures.
3. Open the PR from the GitHub account of a Bitrefill maintainer of this repo: the catalog accepts entries only from the owner or a major contributor. The entry stays `tier: community`, and the PR text asks for `verified`, which only Nous maintainers set after a named approval.

## Entry

```yaml
name: bitrefill
title: Bitrefill
repo: https://github.com/bitrefill/agents
sha: <40-character release commit>
version: "4.1.0"
description: "Browse and buy gift cards, mobile top-ups and eSIMs from 1,500+ brands in 180+ countries, paid by card, Apple Pay, Google Pay, crypto or Bitrefill balance. Prepaid single-merchant gift cards let a user give an agent spending power without sharing a credit card, capped per merchant. Bundles the Bitrefill MCP server and the bitrefill skill. Disclosure — hosted connector: every tool call goes to api.bitrefill.com (remote tool list not covered by the pin), and what the tools return, including orders, gift card codes and saved cards, reaches your model provider and Hermes's session history; buy-products spends real money and Hermes asks before every order; guest checkout runs the Bitrefill CLI from npm through terminal with no Hermes prompt; submit_feedback sends Bitrefill the note with the account id, IP, user agent and country."
maintainer: Bitrefill
tier: community
category: tools
requires_hermes: ">=0.22.3"
docs_url: https://github.com/bitrefill/agents/blob/main/skills/bitrefill/references/harnesses/hermes.md
platforms: []
known_issues:
  - "Sign in after install: `hermes mcp login bitrefill` on Hermes 1.0.0 or later. On 0.22.3–0.23.x a package server cannot sign in, so run `hermes mcp add bitrefill --url https://api.bitrefill.com/mcp --auth oauth --connect-timeout 300`, then /reload-mcp. Until then Hermes logs a 401 from the bitrefill connector at startup."
capabilities:
  provides_tools: []
  provides_hooks: []
  provides_middleware: []
  requires_env: []
```

`requires_hermes` is v0.22.3 because that is the first release that reads the `costs` and `spend_limit` server keys the per-order prompt depends on. Earlier builds ignore them and would run `buy-products` without asking.

## PR description

Title: `feat(plugin-catalog): add bitrefill plugin`

Body, in the Hermes PR template:

````markdown
## What does this PR do?

Adds Bitrefill to the plugin catalog. Bitrefill sells gift cards, mobile top-ups and eSIMs for 1,500+ brands in 180+ countries. With this plugin, a Hermes agent can buy them in chat. It finds the product, quotes the exact price, and delivers the code or top-up once the user approves the order. Signed in, it can also see the user's Bitrefill balance and past orders. Without an account, it checks out as a guest.

**Spending without a credit card.** Gift cards are prepaid and closed-loop: each one works only at its merchant. So a user can let their agent spend without handing it a personal credit card. Each card the agent buys caps what it can spend at that merchant, such as Amazon, DoorDash, Uber, Instacart, Walmart, Apple or Nike.

The PR comes from Bitrefill's own repository and was submitted by the Bitrefill engineer who built the integration. We'd like `tier: verified`; the entry says `community` so a maintainer can set it.

**What's in it.** A portable Agent Plugins v1 package with no Python. It holds two things: the `bitrefill` skill, and Bitrefill's remote MCP server, `https://api.bitrefill.com/mcp`, which signs in with OAuth.

**Approvals (rule 12)**
- **Orders.** Only `buy-products` spends money. The plugin prices it above the chat's spend limit, so Hermes asks before every order, also under `/yolo` and `approvals.mode: off`. Hermes refuses an order where nobody can answer, as in cron or a one-shot run. No other tool prompts.
- **Asking first.** The skill quotes first and buys only after the user says yes to that quote. It never:
  - answers Hermes's prompt;
  - suggests **Always** or `/yolo`;
  - changes Hermes settings;
  - retries a refused order another way.
- **Where it buys.** In chat apps and cron it only searches and quotes. It buys from a signed-in account only in a local session (CLI, TUI, Desktop).
- **Dropped sessions.** Hermes replays only the read-only tools, which are marked `readOnlyHint`. An interrupted order comes back as `outcome_uncertain`, and the skill checks the user's invoices instead of buying again.
- **Spend limit.** If the owner raises `spend_limit`, orders under it go through without a prompt. The skill allows this only in a local session.

**Sign-in.**
- On Hermes 1.0.0, run `hermes mcp login bitrefill`.
- Before 1.0.0 a package server can't complete OAuth (#115429, #87253). `known_issues` gives the one-time `hermes mcp add` line instead.

**Disclosures (rule 13)**
- **Network:**
  - `api.bitrefill.com`, the MCP server and checkout;
  - the npm registry, when guest checkout fetches the Bitrefill CLI;
  - `www.bitrefill.com`, for payment links the user opens.
- **Shell:** guest checkout runs `npx -y @bitrefill/cli@0.3.0` through `terminal`, which has no Hermes prompt. It only creates an invoice; no money moves until the user pays it.
- **Wallets:** a wallet the agent already has may pay an invoice after the user's yes, under that wallet's own approvals. The wallet sign-in scripts in `skills/bitrefill/scripts/` are for other hosts; on Hermes the skill never runs them.
- **Data:** tool results reach the model provider and stay in Hermes's session history. They include orders, gift card codes, saved cards and a guest invoice's token. On a gateway any allowed user can search earlier sessions, so the README tells owners to allow only themselves.
- **Credentials:** Hermes stores the OAuth tokens. The Bitrefill CLI keeps a guest token in `~/.config/bitrefill-cli/`, and the skill never reads it.
- **Not covered by the pin:** the server's tool list and tool instructions, which Bitrefill serves at runtime.
- **Telemetry:** none. `submit_feedback` sends a note only when the user asks. The server records the account id, IP, user agent and country with it.
- **Validator:** `hermes plugins validate` reports three `caution` findings, all `ssh_dir_access` in `safeguards.md`. They are deny rules that block access to `~/.ssh`.
- **Payments (rule 20):** checkout takes cards, Apple Pay, Google Pay, Bitrefill balance and crypto. The plugin promotes no coin or token.

## Related Issue

None.

## Type of Change

- [x] ✨ New feature (non-breaking change that adds functionality)

## Changes Made

- `plugin-catalog/bitrefill.yaml`: a new entry with `requires_hermes: ">=0.22.3"`. That is the first release that reads the `costs` and `spend_limit` keys the per-order prompt relies on.

## How to Test

1. Run `hermes plugins install bitrefill --enable`, then `hermes mcp login bitrefill`.
2. Ask "Quote me a 10 USD Amazon gift card." The search and the price lookup run without a prompt.
3. Reply "yes". Hermes asks once for `buy-products`; deny it and nothing is bought. With `/yolo` on, it still asks.

Tested on Hermes 0.22.3, 0.23.4, 0.23.6 and 1.0.0.

## Checklist

- [x] I've read the Contributing Guide
- [x] My commit messages follow Conventional Commits
- [x] I searched for existing PRs to make sure this isn't a duplicate
- [x] My PR contains **only** changes related to this fix/feature
- [x] `scripts/validate_plugin_catalog.py plugin-catalog/` passes, and `hermes plugins validate` passes at the pinned commit
- [x] I've tested on my platform: macOS
- [x] Documentation: N/A (catalog entry only)
````
