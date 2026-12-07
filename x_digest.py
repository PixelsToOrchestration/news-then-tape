"""Compact digest of saved X tool results (search_news / search_posts_all / trends) for the catalyst scan.

The routine saves each X call's result to a file (write_to_file) and runs:
  venv/bin/python x_digest.py <file> [<file> ...]
It prints one line per story/post, newest first, tagging any catalyst-universe ticker or company it
mentions, and the story URL. Read-only helper; it never calls X itself.
"""
from __future__ import annotations
import json, re, sys
from universe import CATALYST_UNIVERSE

NAMES = {
    "apple": "AAPL", "abbvie": "ABBV", "abbott": "ABT", "accenture": "ACN", "adobe": "ADBE", "aig": "AIG",
    "amd": "AMD", "advanced micro": "AMD", "amgen": "AMGN", "american tower": "AMT", "amazon": "AMZN",
    "broadcom": "AVGO", "american express": "AXP", "amex": "AXP", "boeing": "BA", "bank of america": "BAC",
    "bny": "BK", "booking holdings": "BKNG", "blackrock": "BLK", "bristol": "BMY", "berkshire": "BRK.B",
    "citigroup": "C", "citi ": "C", "caterpillar": "CAT", "charter comm": "CHTR", "colgate": "CL",
    "comcast": "CMCSA", "capital one": "COF", "conocophillips": "COP", "costco": "COST", "salesforce": "CRM",
    "cisco": "CSCO", "cvs": "CVS", "chevron": "CVX", "deere": "DE", "danaher": "DHR", "disney": "DIS",
    "duke energy": "DUK", "emerson": "EMR", "ford": "F", "fedex": "FDX", "general dynamics": "GD",
    "ge aerospace": "GE", "general electric": "GE", "gilead": "GILD", "general motors": "GM", "alphabet": "GOOGL",
    "google": "GOOGL", "goldman": "GS", "home depot": "HD", "honeywell": "HON", "ibm": "IBM", "intel": "INTC",
    "intuit": "INTU", "intuitive surgical": "ISRG", "johnson & johnson": "JNJ", "jpmorgan": "JPM",
    "coca-cola": "KO", "linde": "LIN", "eli lilly": "LLY", "lilly": "LLY", "lockheed": "LMT", "lowe's": "LOW",
    "mastercard": "MA", "mcdonald": "MCD", "mondelez": "MDLZ", "medtronic": "MDT", "metlife": "MET",
    "meta platforms": "META", "facebook": "META", "3m": "MMM", "altria": "MO", "merck": "MRK",
    "morgan stanley": "MS", "microsoft": "MSFT", "nextera": "NEE", "netflix": "NFLX", "nike": "NKE",
    "servicenow": "NOW", "nvidia": "NVDA", "oracle": "ORCL", "pepsi": "PEP", "pfizer": "PFE",
    "procter": "PG", "palantir": "PLTR", "philip morris": "PM", "paypal": "PYPL", "qualcomm": "QCOM",
    "rtx": "RTX", "raytheon": "RTX", "starbucks": "SBUX", "schwab": "SCHW", "southern co": "SO",
    "simon property": "SPG", "at&t": "T", "target corp": "TGT", "thermo fisher": "TMO", "t-mobile": "TMUS",
    "tesla": "TSLA", "texas instruments": "TXN", "uber": "UBER", "unitedhealth": "UNH", "union pacific": "UNP",
    "ups": "UPS", "u.s. bancorp": "USB", "visa": "V", "verizon": "VZ", "wells fargo": "WFC", "walmart": "WMT",
    "exxon": "XOM", "semiconductor": "SMH", "chipmaker": "SMH",
}
TICK = re.compile(r"\$([A-Z]{1,5}(?:\.[A-Z])?)\b")


def tags(text: str) -> list[str]:
    t = text or ""
    found = {m for m in TICK.findall(t) if m in CATALYST_UNIVERSE}
    low = t.lower()
    for k, v in NAMES.items():
        if re.search(r"(?<![a-z])" + re.escape(k.strip()) + r"(?![a-z])", low):
            found.add(v)
    return sorted(found)


def load(path):
    t = open(path).read()
    i = t.find("{")
    return json.loads(t[i:t.rfind("}") + 1])


def main(paths):
    rows = []
    for p in paths:
        d = load(p)
        for n in d.get("data", []) or []:
            if "name" in n and ("summary" in n or "hook" in n or "cluster_posts_results" in n):   # news story
                txt = f"{n.get('name', '')}. {n.get('summary', '')}"
                ids = [c.get("post_id") for c in (n.get("cluster_posts_results") or [])][:3]
                rows.append((n.get("updated_at", ""), "NEWS", tags(txt), n.get("name", ""),
                             (n.get("summary") or "")[:260], n.get("url", ""), ids))
            elif "text" in n:                                               # post
                rows.append((n.get("created_at", ""), "POST", tags(n["text"]), n["text"][:200].replace("\n", " "),
                             "", n.get("url", ""), []))
            elif "trend_name" in n or "name" in n:                          # trend
                rows.append(("", "TREND", tags(n.get("trend_name") or n.get("name", "")),
                             n.get("trend_name") or n.get("name", ""), str(n.get("post_count", "")), "", []))
    rows.sort(key=lambda r: r[0], reverse=True)
    seen = set()
    for when, kind, tg, title, summ, url, ids in rows:
        key = (title[:80], url)
        if key in seen:
            continue
        seen.add(key)
        print(f"[{kind}] {when[:16]} {('<' + ','.join(tg) + '> ') if tg else ''}{title}")
        if summ:
            print(f"        {summ}")
        if url:
            print(f"        {url}" + (f"  post_ids={','.join(ids)}" if ids else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
