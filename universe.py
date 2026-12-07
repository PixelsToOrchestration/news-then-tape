"""Catalyst-sleeve universe: S&P 100 large caps + SPDR sector ETFs (+ SMH).
No penny stocks, no leveraged/inverse ETFs, no crypto. Trend-sleeve ETFs are excluded so the two
sleeves never hold the same symbol. List reflects S&P 100 membership as of late 2025; review yearly.
catalyst.py additionally requires price >= $10, 20-day average dollar volume >= $100M and
Alpaca `fractionable` + `tradable`."""

SP100 = """AAPL ABBV ABT ACN ADBE AIG AMD AMGN AMT AMZN AVGO AXP BA BAC BK BKNG BLK BMY BRK.B C CAT
CHTR CL CMCSA COF COP COST CRM CSCO CVS CVX DE DHR DIS DUK EMR F FDX GD GE GILD GM GOOGL GS HD HON
IBM INTC INTU ISRG JNJ JPM KO LIN LLY LMT LOW MA MCD MDLZ MDT MET META MMM MO MRK MS MSFT NEE NFLX
NKE NOW NVDA ORCL PEP PFE PG PLTR PM PYPL QCOM RTX SBUX SCHW SO SPG T TGT TMO TMUS TSLA TXN UBER
UNH UNP UPS USB V VZ WFC WMT XOM""".split()

SECTOR_ETFS = "XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC SMH".split()

CATALYST_UNIVERSE = sorted(set(SP100 + SECTOR_ETFS))


def yf_symbol(s: str) -> str:
    return s.replace(".", "-")
