# Closing Auction Session (CAS) - rules as used by the system (written 1-Dec-2026)

Sources: NSE circulars NSE/CMTR/74982, 75366, 75479 (CAS go-live 3-Aug-2026; SOP NSE/CMTR/73362; F&O change NSE/CMTR/74466),
NSE/CMTR/77645 (mock of the REVISED CAS, 28-Nov-2026, refers to NSE/CMTR/77355 of 6-Nov-2026), press summaries of SEBI circular
HO/47/11/11(3)2025-MRD-POD2/I/23843/2026 (15-Oct-2026). SEBI and NSE circular PDFs other than the mock circulars could not be
fetched from this environment; items marked (press) are from news summaries only.

## Phase 1: 3-Aug-2026 to 4-Dec-2026 (live now)
- Covered: stocks with derivatives (F&O stocks). Their continuous trading stops at 3:15 PM, then the closing auction; the official
  close = auction price. Non-CAS stocks keep trading to 3:30 PM.
- Index derivatives and stock derivatives trade until 3:40 PM (NSE CAS page: F&O session 9:15-3:40).
- Seen in Upstox data: NIFTY and BANKNIFTY minute candles stay frozen at the 3:14/3:15 value until 3:28, the 3:29 candle prints the
  official close. Options and futures keep trading normally all through.
    30-Nov: NIFTY frozen 25,971.55 -> official close 26,150.55 (+0.69%); NIFTY Dec future 26,153 at 3:30.
    1-Dec:  NIFTY frozen 25,989.70 -> official close 25,893.25 (-0.37%); NIFTY Dec future 26,071 at 3:30.
  The official index close therefore carries an auction jump; futures and options do not follow it one-for-one.
## Phase 2: from 7-Dec-2026 (revised framework)
- Continuous trading for ALL stocks to 3:30 PM; CAS 3:30-3:40 PM (NSE mock 77645: CAS open +1 min, market-order restriction
  from +6 min, random close in the last 2 minutes, i.e. 3:38-3:40); post-close session 3:50-4:00 PM at the closing price.
- Reference price: VWAP of the last 15 minutes of continuous trading (press).
- Non-expiring index derivatives and all stock derivatives trade to 3:45 PM; expiring index derivatives stop at 3:30 PM (press).
- Expiry settlement: VWAP of the last 30 minutes of continuous trading (3:00-3:30 PM) of the underlying / index constituents,
  NOT the auction price (press).
- Transition rules for unexecuted limit/iceberg orders from 8-Feb-2027 (press).

## What it means for the system
- Every backtest close before Aug-2026 = NSE's old closing price (VWAP of the last 30 minutes). The CAS auction price is a different,
  noisier number (NIFTY: 0.16% average, 0.82% max jump vs the 3:14 PM price, Aug-Nov 2026; H-49).
- Paper entries for closing-price rules are made after the official close while options still trade (SYS-4.8).
