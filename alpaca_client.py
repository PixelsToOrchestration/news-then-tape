"""Thin Alpaca REST adapter (official Trading API v2 + Market Data v2). Uses `requests` only.

Credentials come ONLY from environment variables and are never printed or logged:
  ALPACA_PAPER_KEY_ID / ALPACA_PAPER_SECRET_KEY   -> https://paper-api.alpaca.markets

PAPER TRADING ONLY. This open-source edition has no live endpoint and no live credentials. The only
trading base URL in this file is the Alpaca paper API, and the constructor refuses anything else.
Pointing this code at a real-money account would require deliberately editing this file (see README,
"Paper only, by design").
"""
from __future__ import annotations
import os, time, math
import requests
from urllib.parse import urlparse

BASES = {"paper": "https://paper-api.alpaca.markets"}   # intentionally no "live" entry
DATA_BASE = "https://data.alpaca.markets"
ALLOWED_HOSTS = {"paper-api.alpaca.markets", "data.alpaca.markets"}   # defense in depth: checked on EVERY request
TERMINAL = {"filled", "canceled", "expired", "rejected", "done_for_day", "replaced"}


class AlpacaError(Exception):
    """Any broker/API problem. Message is safe to print (contains no credentials)."""


class AlpacaClient:
    def __init__(self, environment: str, timeout: float = 15.0):
        if environment != "paper":
            raise AlpacaError(f"environment {environment!r} is not supported: this edition is PAPER TRADING ONLY")
        pre = "ALPACA_PAPER"
        kid, sec = os.environ.get(f"{pre}_KEY_ID"), os.environ.get(f"{pre}_SECRET_KEY")
        if not kid or not sec:
            raise AlpacaError(f"missing env vars {pre}_KEY_ID / {pre}_SECRET_KEY")
        self.environment, self.base, self.timeout = environment, BASES[environment], timeout
        self.s = requests.Session()
        self.s.headers.update({"APCA-API-KEY-ID": kid, "APCA-API-SECRET-KEY": sec,
                               "accept": "application/json"})

    # ---------------- low level ----------------
    def _req(self, method, url, retries=3, **kw):
        host = urlparse(url).hostname
        if not url.startswith("https://") or host not in ALLOWED_HOSTS:
            # Credentials are only ever sent to the paper trading API and the market-data API.
            raise AlpacaError(f"refusing request to {host!r}: this edition is PAPER TRADING ONLY")
        last = None
        for i in range(retries if method == "GET" else 1):  # never auto-retry writes
            try:
                r = self.s.request(method, url, timeout=self.timeout, **kw)
            except requests.RequestException as e:
                last = f"network error: {type(e).__name__}"
            else:
                if r.status_code in (401, 403):
                    raise AlpacaError(f"Alpaca {'auth error' if r.status_code == 401 else 'rejected'} (HTTP {r.status_code}) on {method} "
                                      f"{url.split('.markets')[-1]}: {self._msg(r)}")
                if r.status_code == 429 or r.status_code >= 500:
                    last = f"HTTP {r.status_code}"
                elif r.status_code >= 400:
                    raise AlpacaError(f"Alpaca HTTP {r.status_code} on {method} "
                                      f"{url.split('.markets')[-1]}: {self._msg(r)}")
                else:
                    return r.json() if r.content else None
            if method == "GET" and i < retries - 1:
                time.sleep(1.5 * (i + 1))
        raise AlpacaError(f"Alpaca request failed ({last}) on {method} {url.split('.markets')[-1]}")

    @staticmethod
    def _msg(r):
        try:
            return str(r.json().get("message", ""))[:200]
        except Exception:
            return r.text[:200]

    def _t(self, path, method="GET", **kw):
        return self._req(method, self.base + path, **kw)

    # ---------------- account / market ----------------
    def account(self) -> dict:
        a = self._t("/v2/account")
        return {"status": a.get("status"), "trading_blocked": bool(a.get("trading_blocked")),
                "account_blocked": bool(a.get("account_blocked")), "equity": float(a["equity"]),
                "last_equity": float(a.get("last_equity") or a["equity"]), "cash": float(a["cash"]),
                "buying_power": float(a["buying_power"]), "multiplier": a.get("multiplier"),
                "shorting_enabled": a.get("shorting_enabled"), "pattern_day_trader": a.get("pattern_day_trader")}

    def positions(self) -> list[dict]:
        out = []
        for p in self._t("/v2/positions"):
            out.append({"symbol": p["symbol"], "qty": float(p["qty"]), "side": p.get("side", "long"),
                        "market_value": float(p["market_value"]), "current_price": float(p["current_price"]),
                        "avg_entry_price": float(p["avg_entry_price"])})
        return out

    def clock(self) -> dict:
        c = self._t("/v2/clock")
        return {"is_open": bool(c["is_open"]), "timestamp": c["timestamp"],
                "next_open": c["next_open"], "next_close": c["next_close"]}

    def calendar(self, start: str, end: str) -> list[dict]:
        return self._t("/v2/calendar", params={"start": start, "end": end})

    def latest_prices(self, symbols: list[str]) -> dict[str, float]:
        """Latest trade price from the free IEX feed (works with paper keys)."""
        if not symbols:
            return {}
        d = self._req("GET", f"{DATA_BASE}/v2/stocks/trades/latest",
                      params={"symbols": ",".join(symbols), "feed": "iex"})
        tr = d.get("trades", {})
        return {s: float(tr[s]["p"]) for s in symbols if s in tr}

    def snapshots(self, symbols: list[str]) -> dict:
        """Per symbol: latestTrade, dailyBar (today's session so far, or last session if closed),
        prevDailyBar, minuteBar. IEX feed."""
        out = {}
        for i in range(0, len(symbols), 100):
            chunk = symbols[i:i + 100]
            d = self._req("GET", f"{DATA_BASE}/v2/stocks/snapshots",
                          params={"symbols": ",".join(chunk), "feed": "iex"})
            out.update({k: v for k, v in (d or {}).items() if v})
        return out

    def daily_bars(self, symbols: list[str], start: str) -> dict[str, list[dict]]:
        """Daily OHLCV bars since `start` (YYYY-MM-DD), IEX feed, paginated."""
        out: dict[str, list] = {}
        for i in range(0, len(symbols), 100):
            params = {"symbols": ",".join(symbols[i:i + 100]), "timeframe": "1Day", "start": start,
                      "feed": "iex", "limit": 10000, "adjustment": "split"}
            while True:
                d = self._req("GET", f"{DATA_BASE}/v2/stocks/bars", params=params)
                for k, v in (d.get("bars") or {}).items():
                    out.setdefault(k, []).extend(v)
                tok = d.get("next_page_token")
                if not tok:
                    break
                params["page_token"] = tok
        return out

    def intraday_bars(self, symbols: list[str], start_iso: str, timeframe: str = "5Min") -> dict[str, list[dict]]:
        """Today's intraday bars (IEX feed, real-time on the free plan) since start_iso (RFC3339)."""
        out: dict[str, list] = {}
        params = {"symbols": ",".join(symbols), "timeframe": timeframe, "start": start_iso,
                  "feed": "iex", "limit": 10000, "adjustment": "raw"}
        while True:
            d = self._req("GET", f"{DATA_BASE}/v2/stocks/bars", params=params)
            for k, v in (d.get("bars") or {}).items():
                out.setdefault(k, []).extend(v)
            tok = d.get("next_page_token")
            if not tok:
                break
            params["page_token"] = tok
        return out

    # ---------------- options (paper sleeve) ----------------
    def option_contracts(self, underlying: str, exp_gte: str, exp_lte: str, kind: str | None = None) -> list[dict]:
        params = {"underlying_symbols": underlying, "expiration_date_gte": exp_gte, "expiration_date_lte": exp_lte,
                  "status": "active", "limit": 10000}
        if kind:
            params["type"] = kind
        out = []
        while True:
            d = self._t("/v2/options/contracts", params=params)
            out += d.get("option_contracts", [])
            if not d.get("next_page_token"):
                return out
            params["page_token"] = d["next_page_token"]

    def option_chain(self, underlying: str, expiration: str, strike_lo: float, strike_hi: float) -> dict:
        """Snapshots (quote, greeks, IV) for one expiry and strike band. Free 'indicative' feed."""
        out, params = {}, {"feed": "indicative", "expiration_date": expiration, "strike_price_gte": f"{strike_lo:.2f}",
                           "strike_price_lte": f"{strike_hi:.2f}", "limit": 1000}
        while True:
            d = self._req("GET", f"{DATA_BASE}/v1beta1/options/snapshots/{underlying}", params=params)
            out.update(d.get("snapshots") or {})
            if not d.get("next_page_token"):
                return out
            params["page_token"] = d["next_page_token"]

    def option_quotes(self, symbols: list[str]) -> dict:
        """Snapshots for specific contracts (indicative feed)."""
        if not symbols:
            return {}
        d = self._req("GET", f"{DATA_BASE}/v1beta1/options/snapshots",
                      params={"symbols": ",".join(symbols), "feed": "indicative"})
        return d.get("snapshots") or {}

    def place_mleg_order(self, legs: list[dict], qty: int, limit_price: float, client_order_id: str) -> dict:
        """Multi-leg LIMIT DAY order. limit_price > 0 = net DEBIT, < 0 = net CREDIT (Alpaca convention;
        checked on paper Dec 8, 2026). legs: [{symbol, side, position_intent, ratio_qty}]."""
        body = {"order_class": "mleg", "qty": str(int(qty)), "type": "limit", "time_in_force": "day",
                "limit_price": f"{limit_price:.2f}", "client_order_id": client_order_id,
                "legs": [{"symbol": l["symbol"], "ratio_qty": str(l.get("ratio_qty", 1)), "side": l["side"],
                          "position_intent": l["position_intent"]} for l in legs]}
        try:
            return self._t("/v2/orders", method="POST", json=body)
        except AlpacaError as e:
            if "network error" in str(e) or "failed (" in str(e):
                o = self.get_order_by_client_id(client_order_id)
                if o:
                    return o
            raise

    def asset(self, symbol: str) -> dict:
        return self._t(f"/v2/assets/{symbol}")

    # ---------------- orders ----------------
    def open_orders(self) -> list[dict]:
        return self._t("/v2/orders", params={"status": "open", "limit": 100})

    def place_market_order(self, symbol, side, client_order_id, notional=None, qty=None) -> dict:
        """Market DAY order. Exactly one of notional (2dp) or qty (<=9dp). Regular hours only."""
        if (notional is None) == (qty is None):
            raise AlpacaError("give exactly one of notional or qty")
        body = {"symbol": symbol, "side": side, "type": "market", "time_in_force": "day",
                "client_order_id": client_order_id}
        if notional is not None:
            body["notional"] = f"{math.floor(notional * 100) / 100:.2f}"
        else:
            body["qty"] = f"{math.floor(qty * 1e9) / 1e9:.9f}".rstrip("0").rstrip(".")
        try:
            return self._t("/v2/orders", method="POST", json=body)
        except AlpacaError as e:
            # network failure on POST: the order may exist. Look it up by our own id.
            if "network error" in str(e) or "failed (" in str(e):
                o = self.get_order_by_client_id(client_order_id)
                if o:
                    return o
            raise

    def place_stop_order(self, symbol, qty, stop_price, client_order_id, tif=None) -> dict:
        """Protective stop SELL. Whole-share quantities rest GTC (survive overnight); fractional
        quantities must be DAY (Alpaca rule)."""
        whole = abs(qty - round(qty)) < 1e-9 and round(qty) >= 1
        tif = tif or ("gtc" if whole else "day")
        if whole:
            qty = float(round(qty))
        body = {"symbol": symbol, "side": "sell", "type": "stop", "time_in_force": tif,
                "stop_price": f"{stop_price:.2f}", "client_order_id": client_order_id,
                "qty": f"{math.floor(qty * 1e9) / 1e9:.9f}".rstrip("0").rstrip(".")}
        return self._t("/v2/orders", method="POST", json=body)

    def get_order(self, order_id) -> dict:
        return self._t(f"/v2/orders/{order_id}")

    def get_order_by_client_id(self, cid) -> dict | None:
        try:
            return self._t("/v2/orders:by_client_order_id", params={"client_order_id": cid})
        except AlpacaError:
            return None

    def cancel_order(self, order_id) -> None:
        try:
            self._t(f"/v2/orders/{order_id}", method="DELETE")
        except AlpacaError:
            pass  # already filled/cancelled; caller re-reads status

    def wait_for_order(self, order_id, timeout=120, poll=3) -> dict:
        """Poll until terminal. On timeout, cancel and re-read so the result is final."""
        t0 = time.time()
        while True:
            o = self.get_order(order_id)
            if o["status"] in TERMINAL:
                return o
            if time.time() - t0 > timeout:
                self.cancel_order(order_id)
                time.sleep(2)
                return self.get_order(order_id)
            time.sleep(poll)

    @staticmethod
    def fill_of(o: dict) -> tuple[float, float]:
        """(filled_qty, filled_avg_price) from an order dict."""
        q = float(o.get("filled_qty") or 0)
        p = float(o.get("filled_avg_price") or 0)
        return q, p
