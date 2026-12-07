# Security policy

`news-then-tape` is **paper-trading research code**, not a product. It is paper only by design: there is no live-trading code path, and `alpaca_client.py` refuses any request outside the Alpaca paper and market-data hosts.

## Reporting a vulnerability

Please report privately through GitHub: **Security tab -> "Report a vulnerability"** (private vulnerability reporting). Do not open a public issue with exploit details or with any credential.

Things worth reporting: a way to make the code send orders or credentials anywhere except the Alpaca paper API, a way to bypass the equity-floor rules, a secret leaking into logs, files or error messages, or a prompt-injection path from X posts into an order.

## Your own keys

- Never commit `.env`, `state.json`, journals or `xai_scan_costs.csv` (all git-ignored).
- Use **paper** Alpaca keys only. Create a spending limit for your xAI key in the xAI console.
- If you ever paste a key somewhere public, revoke it immediately and create a new one.

This is a hobby project with no warranty and no support commitment; reports are handled on a best-effort basis.
